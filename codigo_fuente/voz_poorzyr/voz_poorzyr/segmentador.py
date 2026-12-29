"""Decide dónde empieza, se corta y termina cada frase. No toca micrófono ni red."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

import numpy as np

FRECUENCIA = 16_000
MUESTRAS_CUADRO = 512  # 32 ms: el tamaño de cuadro de Silero VAD
CUADROS_POR_SEGUNDO = FRECUENCIA / MUESTRAS_CUADRO


def a_cuadros(segundos: float) -> int:
    return max(1, round(segundos * CUADROS_POR_SEGUNDO))


@dataclass(frozen=True)
class Trozo:
    """Audio listo para transcribir; una frase larga sale en varios."""

    frase: int
    audio: np.ndarray
    marca: tuple[int, int] = field(default=(0, 0), compare=False)  # = la de una Pausa: es el mismo audio


@dataclass(frozen=True)
class Pausa:
    """Callaste `corte_rapido_s`: lo dicho hasta ahora, para transcribirlo ya (la frase puede seguir).

    Mejora 5: si ya se ve terminada, `Segmentador.cortar` la cierra sin esperar `silencio_fin_s`;
    si no, el Trozo que salga al cerrar tiene la misma `marca` (no hubo voz nueva) y se reusa el texto.
    """

    frase: int
    audio: np.ndarray
    marca: tuple[int, int] = field(compare=False)
    momento: float = field(default_factory=time.monotonic, compare=False)


@dataclass(frozen=True)
class FinFrase:
    frase: int
    momento: float = field(default_factory=time.monotonic, compare=False)  # cuándo se dio por terminada (tiempos.py)


class DetectorVoz:
    """Convierte la probabilidad de voz de cada cuadro en sí/no, sin saltar por un clic suelto."""

    def __init__(self, umbral: float = 0.5, umbral_salida: float = 0.35, arranque_s: float = 0.1):
        self.umbral = umbral
        self.umbral_salida = umbral_salida
        self.cuadros_arranque = a_cuadros(arranque_s)
        self.reiniciar()

    def reiniciar(self) -> None:
        self._hablando = False
        self._racha = 0

    def hay_voz(self, probabilidad: float) -> bool:
        if self._hablando:
            self._hablando = probabilidad >= self.umbral_salida
            if not self._hablando:
                self._racha = 0
            return self._hablando
        self._racha = self._racha + 1 if probabilidad >= self.umbral else 0
        self._hablando = self._racha >= self.cuadros_arranque
        return self._hablando


class Segmentador:
    """Agrupa cuadros en frases.

    - La frase termina tras `silencio_fin_s` sin voz.
    - Si se habla sin parar, cada `trozo_s` sale un trozo, cortado en la pausa más larga
      de los últimos `busqueda_corte_s` (o en el punto de menos volumen si no hubo pausa).
    - Las pausas largas se recortan a `pausa_conservada_s`: Whisper inventa texto con el silencio.
    - Tras `corte_rapido_s` sin voz sale una Pausa con lo dicho (0 = nunca).
    """

    def __init__(
        self,
        silencio_fin_s: float = 10.0,
        trozo_s: float = 30.0,
        busqueda_corte_s: float = 10.0,
        pausa_conservada_s: float = 0.6,
        preludio_s: float = 0.4,
        voz_minima_s: float = 0.15,
        corte_rapido_s: float = 0.0,
    ):
        if silencio_fin_s <= pausa_conservada_s:
            raise ValueError("silencio_fin_s debe ser mayor que pausa_conservada_s")
        if busqueda_corte_s >= trozo_s:
            raise ValueError("busqueda_corte_s debe ser menor que trozo_s")
        if not 0 <= corte_rapido_s < silencio_fin_s:
            raise ValueError("corte_rapido_s debe ser menor que silencio_fin_s")
        self.cuadros_corto = a_cuadros(corte_rapido_s) if corte_rapido_s else 0
        self.cuadros_fin = a_cuadros(silencio_fin_s)
        self.cuadros_trozo = int(trozo_s * CUADROS_POR_SEGUNDO)  # hacia abajo: Whisper ve 30 s
        self.cuadros_busqueda = a_cuadros(busqueda_corte_s)
        self.cuadros_pausa = a_cuadros(pausa_conservada_s)
        self.cuadros_voz_minima = a_cuadros(voz_minima_s)
        self._preludio: deque[np.ndarray] = deque(maxlen=a_cuadros(preludio_s))
        self._frase = 0
        self._vaciar()

    def _vaciar(self) -> None:
        self._cuadros: list[tuple[np.ndarray, bool]] = []
        self._silencio = 0
        self._en_frase = False
        self._trozos_emitidos = 0
        self._voz_total = 0  # cuadros con voz de la frase: si no cambió, no se dijo nada nuevo
        self._sacados = 0

    @property
    def _marca(self) -> tuple[int, int]:
        return self._voz_total, self._sacados

    @property
    def en_frase(self) -> bool:
        return self._en_frase

    @property
    def frase(self) -> int:
        """Número de la frase en curso (o de la última)."""
        return self._frase

    @property
    def segundos_para_cerrar(self) -> float:
        """Cuánto silencio falta para dar la frase por terminada."""
        return (self.cuadros_fin - self._silencio) / CUADROS_POR_SEGUNDO

    def procesar(self, cuadro: np.ndarray, voz: bool) -> list[Trozo | FinFrase]:
        if voz:
            if not self._en_frase:
                self._en_frase = True
                self._frase += 1
            self._silencio = 0
            self._voz_total += 1
            self._cuadros.extend((previo, False) for previo in self._preludio)
            self._preludio.clear()
            self._cuadros.append((cuadro, True))
        else:
            if self._en_frase:
                self._silencio += 1
            if self._en_frase and self._silencio <= self.cuadros_pausa:
                self._cuadros.append((cuadro, False))
            else:
                self._preludio.append(cuadro)

        eventos: list[Trozo | FinFrase] = []
        while len(self._cuadros) >= self.cuadros_trozo:
            eventos += self._sacar(self._punto_de_corte())
        if self._en_frase and self._silencio >= self.cuadros_fin:
            eventos += self.cerrar()
        elif self._en_frase and self.cuadros_corto and self._silencio == self.cuadros_corto \
                and sum(voz for _, voz in self._cuadros) >= self.cuadros_voz_minima:
            eventos.append(Pausa(self._frase, np.concatenate([c for c, _ in self._cuadros]), self._marca))
        return eventos

    def vigente(self, frase: int, marca: tuple[int, int]) -> bool:
        """¿Seguís callado desde esa Pausa, y la frase sigue abierta?"""
        return self._en_frase and frase == self._frase and marca == self._marca

    def cortar(self, frase: int, marca: tuple[int, int]) -> bool:
        """Da por terminada la frase de esa Pausa si desde entonces no hubo voz (sin sacar el audio: ya está
        transcripto). False si la frase siguió o ya se cerró."""
        if not self.vigente(frase, marca):
            return False
        self._vaciar()
        return True

    def cerrar(self) -> list[Trozo | FinFrase]:
        """Termina ya la frase en curso, si la hay."""
        if not self._en_frase:
            return []
        eventos = self._sacar(len(self._cuadros))
        if self._trozos_emitidos:
            eventos.append(FinFrase(self._frase))
        self._vaciar()
        return eventos

    def _sacar(self, hasta: int) -> list[Trozo | FinFrase]:
        # Solo el trozo con todo lo que queda es el mismo audio que una Pausa.
        marca = self._marca if hasta == len(self._cuadros) else (-1, -1)
        sacados, self._cuadros = self._cuadros[:hasta], self._cuadros[hasta:]
        self._sacados += 1
        if sum(voz for _, voz in sacados) < self.cuadros_voz_minima:
            return []
        self._trozos_emitidos += 1
        return [Trozo(self._frase, np.concatenate([cuadro for cuadro, _ in sacados]), marca)]

    def _punto_de_corte(self) -> int:
        inicio = len(self._cuadros) - self.cuadros_busqueda
        mejor_largo, mejor_corte, largo = 0, 0, 0
        for i in range(inicio, len(self._cuadros)):
            largo = 0 if self._cuadros[i][1] else largo + 1
            if largo and largo >= mejor_largo:
                mejor_largo, mejor_corte = largo, i + 1 - largo // 2
        if mejor_largo:
            return mejor_corte
        energia = np.array([float(np.mean(cuadro**2)) for cuadro, _ in self._cuadros[inicio:]])
        suavizada = np.convolve(energia, np.ones(3) / 3, mode="valid")
        return inicio + int(np.argmin(suavizada)) + 2  # tras el cuadro central del valle
