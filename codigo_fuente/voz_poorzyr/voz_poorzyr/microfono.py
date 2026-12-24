"""Captura continua del micrófono, con silencio y reconexión."""

from __future__ import annotations

import queue
import threading
import time

import numpy as np
import sounddevice as sd

from .segmentador import FRECUENCIA, MUESTRAS_CUADRO

ESPERA_SIN_AUDIO_S = 3.0


def elegir_dispositivo(nombre: str) -> int | None:
    """Índice del micrófono cuyo nombre contiene `nombre`; None = el predeterminado de Windows."""
    if not nombre:
        return None
    entradas = [
        (i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0
    ]
    for indice, nombre_dispositivo in entradas:
        if nombre.lower() in nombre_dispositivo.lower():
            return indice
    raise RuntimeError(
        f"No hay ningún micrófono que contenga «{nombre}». "
        f"Disponibles: {', '.join(sorted({n for _, n in entradas})) or 'ninguno'}"
    )


_NO_SON_MICROFONOS = ("asignador", "mapper", "mezcla", "stereo mix", "controlador primario", "primary sound")


def candidatos(nombre: str) -> list[int | None]:
    """El micrófono pedido (o el predeterminado) y, de reserva, los demás micrófonos de MME.

    Algunos headsets USB no abren en ningún formato hasta reconectarlos; así se sigue escuchando con otro.
    """
    primero = elegir_dispositivo(nombre)
    reserva = [
        i for i, d in enumerate(sd.query_devices())
        if d["max_input_channels"] > 0 and d["hostapi"] == 0 and i != primero  # 0 = MME (Windows), CoreAudio o ALSA
        and not any(n in d["name"].lower() for n in _NO_SON_MICROFONOS)
    ]
    return [primero, *reserva]


def nombre_de(indice: int | None) -> str:
    return sd.query_devices(indice, "input")["name"]


class Microfono:
    """Pone cuadros de audio en `cuadros`. Silenciado, entrega ceros: la voz no pasa de aquí."""

    def __init__(self, dispositivo: str, silenciado: bool):
        self.cuadros: queue.SimpleQueue[np.ndarray] = queue.SimpleQueue()
        self.conectado = False
        self.silenciado = silenciado
        self.pausado = False  # mientras el programa habla, para no oírse a sí mismo
        self._dispositivo = dispositivo
        self.nombre = ""  # el micrófono que se está usando de verdad
        self._ultimo = 0.0
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._mantener_abierto, name="microfono", daemon=True)

    def iniciar(self) -> None:
        self._hilo.start()

    def detener(self) -> None:
        self._parar.set()
        self._hilo.join(timeout=5)

    def alternar_silencio(self) -> None:
        self.silenciado = not self.silenciado

    def _recibir(self, datos: np.ndarray, _muestras, _tiempo, _estado) -> None:
        self._ultimo = time.monotonic()
        mudo = self.silenciado or self.pausado
        self.cuadros.put(np.zeros(MUESTRAS_CUADRO, np.float32) if mudo else datos[:, 0].copy())

    def _abrir(self) -> sd.InputStream:
        errores = []
        for indice in candidatos(self._dispositivo):
            try:
                flujo = sd.InputStream(
                    samplerate=FRECUENCIA,
                    blocksize=MUESTRAS_CUADRO,
                    channels=1,
                    dtype="float32",
                    device=indice,
                    callback=self._recibir,
                )
            except sd.PortAudioError as error:
                errores.append(f"{nombre_de(indice)}: {error}")
                continue
            nombre = nombre_de(indice)
            if errores and nombre != self.nombre:
                print(f"[micrófono] no pude abrir el predeterminado ({errores[0]}). Uso: {nombre}", flush=True)
            self.nombre = nombre
            return flujo
        raise RuntimeError("ningún micrófono abre. " + " | ".join(errores))

    def _mantener_abierto(self) -> None:
        while not self._parar.is_set():
            try:
                with self._abrir():
                    self._ultimo = time.monotonic()
                    self.conectado = True
                    while not self._parar.wait(0.5):
                        if time.monotonic() - self._ultimo > ESPERA_SIN_AUDIO_S:
                            break  # desconectado: reabrir
            except (sd.PortAudioError, RuntimeError, ValueError) as error:
                if self.conectado or self._ultimo == 0:
                    print(f"[micrófono] {error}", flush=True)
                self._ultimo = -1
            self.conectado = False
            if not self._parar.wait(2):
                # PortAudio solo ve los dispositivos que había al iniciarse.
                sd._terminate()
                sd._initialize()
