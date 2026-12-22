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


class Microfono:
    """Pone cuadros de audio en `cuadros`. Silenciado, entrega ceros: la voz no pasa de aquí."""

    def __init__(self, dispositivo: str, silenciado: bool):
        self.cuadros: queue.SimpleQueue[np.ndarray] = queue.SimpleQueue()
        self.conectado = False
        self.silenciado = silenciado
        self.pausado = False  # mientras el programa habla, para no oírse a sí mismo
        self._dispositivo = dispositivo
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

    def _mantener_abierto(self) -> None:
        while not self._parar.is_set():
            try:
                with sd.InputStream(
                    samplerate=FRECUENCIA,
                    blocksize=MUESTRAS_CUADRO,
                    channels=1,
                    dtype="float32",
                    device=elegir_dispositivo(self._dispositivo),
                    callback=self._recibir,
                ):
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
