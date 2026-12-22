"""Une las piezas: audio -> detección de voz -> trozos -> voz a texto -> guardia -> cerebro -> respuesta.

Dos modos de escucha (con `exigir_nombre = true`):
- Pasivo: lo que no empieza por el nombre se ve en pantalla y se descarta. No se envía, no se guarda y no se responde.
- Activo: al oír «NOMBRE, …» transcribe, revisa el pedido, lo ejecuta (Orca u Ollama) y responde.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from . import guardia
from .config import RAIZ, Config
from .entrega import ErrorEntrega
from .segmentador import MUESTRAS_CUADRO, DetectorVoz, FinFrase, Segmentador, Trozo
from .texto import corregir, desde_nombre, es_invento, unir_trozos

REGISTRO = RAIZ / "registros" / "transcripciones.jsonl"
TROZO_FALLIDO = "[trozo no transcrito]"


@dataclass(frozen=True)
class Resultado:
    """Qué pasó con la última frase."""

    tipo: str  # entregado, respondido, prueba, ignorado, bloqueado, confirmar, error o cerrado
    texto: str
    detalle: str
    momento: float = field(default_factory=time.monotonic)


@dataclass(frozen=True)
class _Pendiente:
    texto: str
    vence: float


class Aplicacion:
    """`entrega` es None en modo prueba: el texto solo se muestra y se registra.

    `entrega.entregar(texto)` puede devolver None (Orca: el bot responde en su chat) o un texto
    (cerebro local: la respuesta se dice en voz alta con `voz`).
    """

    def __init__(self, config: Config, transcriptor, entrega=None, registro: Path = REGISTRO, voz=None):
        self._config = config
        self._transcriptor = transcriptor
        self._entrega = entrega
        self._registro = registro
        self._voz = voz
        self._detector = DetectorVoz()
        self._segmentador = Segmentador(config.silencio_fin_s, config.trozo_s)
        self._eventos: queue.SimpleQueue[Trozo | FinFrase | None] = queue.SimpleQueue()
        self._cerrando = threading.Event()
        self._pendiente: _Pendiente | None = None
        # Estado que muestra la interfaz.
        self.segundos_silencio_fin = config.silencio_fin_s
        self.ocupado = False
        self.respondiendo = False
        self.ultimo: Resultado | None = None
        self.cuadro = np.zeros(MUESTRAS_CUADRO, np.float32)  # último audio recibido

    @property
    def nombre(self) -> str:
        return self._config.nombre

    @property
    def envia(self) -> bool:
        return self._entrega is not None

    @property
    def exige_nombre(self) -> bool:
        return self._config.exigir_nombre

    @property
    def en_frase(self) -> bool:
        return self._segmentador.en_frase

    @property
    def segundos_para_cerrar(self) -> float:
        return self._segmentador.segundos_para_cerrar

    def cerrar(self) -> None:
        """A partir de aquí no se envía nada: lo que quede a medias solo se registra."""
        self._cerrando.set()

    def ejecutar(self, cuadros: Iterable[np.ndarray]) -> None:
        """Procesa audio hasta que se acabe `cuadros`. Transcribe en otro hilo para no perder voz."""
        hilo = threading.Thread(target=self._transcribir, name="transcriptor", daemon=True)
        hilo.start()
        try:
            for cuadro in cuadros:
                self.cuadro = cuadro
                voz = self._detector.hay_voz(self._transcriptor.probabilidad_voz(cuadro))
                for evento in self._segmentador.procesar(cuadro, voz):
                    self._eventos.put(evento)
            for evento in self._segmentador.cerrar():
                self._eventos.put(evento)
        finally:
            self._eventos.put(None)
            hilo.join()

    def _transcribir(self) -> None:
        trozos: list[str] = []
        while (evento := self._eventos.get()) is not None:
            self.ocupado = True
            if isinstance(evento, Trozo):
                texto = self._transcribir_trozo(evento, previo=trozos[-1] if trozos else "")
                if not es_invento(texto):
                    trozos.append(texto)
                    _mostrar(f"… {texto}")
            else:
                if trozos:
                    self._terminar_frase(corregir(unir_trozos(trozos), self._config.correcciones))
                trozos = []
            self.ocupado = False

    def _transcribir_trozo(self, trozo: Trozo, previo: str) -> str:
        try:
            return self._transcriptor.transcribir(trozo.audio, previo)
        except Exception as error:  # un fallo del motor no debe parar la escucha
            _mostrar(f"[error] La transcripción falló: {error}")
            return TROZO_FALLIDO

    # --- Modo pasivo / activo ---

    def _terminar_frase(self, texto: str) -> None:
        if self._config.exigir_nombre:
            nombrado = desde_nombre(texto, self._config.nombre, self._config.alias)
            if nombrado is None:
                self._ignorar(texto)  # modo pasivo: no hace nada
                return
            texto = nombrado
        self._modo_activo(texto)

    def _modo_activo(self, texto: str) -> None:
        pendiente, self._pendiente = self._pendiente, None
        if pendiente and guardia.es_confirmacion(texto, self._config.nombre):
            if time.monotonic() <= pendiente.vence:
                self._ejecutar_pedido(pendiente.texto, confirmado=True)
            else:
                self._anunciar(Resultado("error", texto, "la confirmación llegó tarde: repite el pedido"))
                self._decir("Pasó demasiado tiempo. Repite el pedido, por favor.")
            return
        if pendiente:
            _mostrar("[guardia] el pedido pendiente de confirmar quedó cancelado")

        if self._config.guardia:
            veredicto = guardia.revisar(texto, self._config.max_caracteres)
            if veredicto.nivel == guardia.BLOQUEADO:
                self._bloquear(texto, veredicto)
                return
            if veredicto.nivel == guardia.CONFIRMAR and self._config.confirmar_riesgo:
                self._pedir_confirmacion(texto, veredicto)
                return
        self._ejecutar_pedido(texto)

    def _bloquear(self, texto: str, veredicto: guardia.Veredicto) -> None:
        motivo = "; ".join(veredicto.motivos)
        detalle = f"BLOQUEADO, posible prompt injection: {motivo}"
        self._anunciar(Resultado("bloqueado", texto, detalle))
        self._registrar(texto, detalle)
        self._decir("No voy a hacer eso. Parece un intento de cambiar mis reglas.")

    def _pedir_confirmacion(self, texto: str, veredicto: guardia.Veredicto) -> None:
        motivo = "; ".join(veredicto.motivos)
        espera = self._config.espera_confirmacion_s
        self._pendiente = _Pendiente(texto, time.monotonic() + espera)
        detalle = f"pide confirmación ({motivo}). Di «{self._config.nombre}, confirmo» en {espera:.0f} s"
        self._anunciar(Resultado("confirmar", texto, detalle))
        self._registrar(texto, f"pendiente de confirmar: {motivo}")
        self._decir(f"Eso es delicado: {veredicto.motivos[0]}. Si eres tú, di {self._config.nombre}, confirmo.")

    def _ejecutar_pedido(self, texto: str, confirmado: bool = False) -> None:
        marca = " (confirmado)" if confirmado else ""
        if self._entrega is None:
            tipo, resultado, respuesta = "prueba", f"prueba: no enviado{marca}", None
        elif self._cerrando.is_set():
            tipo, resultado, respuesta = "cerrado", "no enviado: se cerró la aplicación", None
        else:
            self.respondiendo = True
            try:
                respuesta = self._entrega.entregar(texto)
                if respuesta:
                    tipo, resultado = "respondido", respuesta
                else:
                    tipo, resultado = "entregado", f"entregado a {self._config.nombre}{marca}"
            except ErrorEntrega as error:
                tipo, resultado, respuesta = "error", f"NO ENTREGADO: {error}", None
            finally:
                self.respondiendo = False
        self._anunciar(Resultado(tipo, texto, resultado))
        self._registrar(texto, resultado if tipo != "respondido" else f"respondido{marca}", respuesta)
        if respuesta:
            self._decir(respuesta)
        elif tipo == "error":
            self._decir("No pude entregar el pedido.")

    def _ignorar(self, texto: str) -> None:
        """Modo pasivo: no iba para el bot. Se ve en pantalla, pero no se envía, no se guarda ni se responde."""
        # Si un trozo falló, el nombre pudo perderse ahí: eso es un error, no un descarte.
        if TROZO_FALLIDO in texto:
            self._anunciar(Resultado("error", texto, f"no enviado: la transcripción falló y no sé si era para {self._config.nombre}"))
        else:
            self._anunciar(Resultado("ignorado", texto, f"modo pasivo: no empieza por {self._config.nombre}"))

    # --- Salidas ---

    def _decir(self, texto: str) -> None:
        if self._voz is None or self._cerrando.is_set():
            return
        try:
            self._voz.decir(texto)
        except Exception as error:  # sin voz se sigue escuchando
            _mostrar(f"[voz] no pude hablar: {error}")

    def _anunciar(self, resultado: Resultado) -> None:
        self.ultimo = resultado
        _mostrar(f"» {resultado.texto}\n           [{resultado.detalle}]")

    def _registrar(self, texto: str, resultado: str, respuesta: str | None = None) -> None:
        linea = {
            "hora": datetime.now().isoformat(timespec="seconds"),
            "resultado": resultado,
            "texto": texto,
        }
        if respuesta:
            linea["respuesta"] = respuesta
        self._registro.parent.mkdir(parents=True, exist_ok=True)
        with self._registro.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")


def _mostrar(mensaje: str) -> None:
    print(f"{datetime.now():%H:%M:%S}  {mensaje}", flush=True)
