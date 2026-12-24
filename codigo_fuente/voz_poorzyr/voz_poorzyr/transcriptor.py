"""Voz a texto y detección de voz, en local, con el mismo motor que usa el dictado de Orca.

Parakeet o Whisper tiny, siempre en el procesador.
"""

from __future__ import annotations

import os
from contextlib import contextmanager

import numpy as np

from .config import Config
from .segmentador import FRECUENCIA, MUESTRAS_CUADRO


@contextmanager
def _sin_avisos_nativos():
    """La biblioteca lista las GPU por stderr al importarse, antes de poder callarla."""
    original = os.dup(2)
    nulo = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nulo, 2)
    try:
        yield
    finally:
        os.dup2(original, 2)
        os.close(nulo)
        os.close(original)


with _sin_avisos_nativos():
    import transcribe_cpp as motor

motor.set_log_callback(lambda *_: None)

CARACTERES_PREVIOS = 200  # cola del trozo anterior que se pasa como contexto


class Transcriptor:
    def __init__(self, config: Config):
        for ruta in (config.modelo, config.modelo_vad):
            if not ruta.is_file():
                raise FileNotFoundError(
                    f"No encuentro el modelo {ruta}. Ejecuta el instalador o cambia la ruta en config.toml."
                )
        self._config = config
        self.dispositivo = elegir_dispositivo(motor.backends())
        with _sin_avisos_nativos():
            self._modelo = motor.Model(config.modelo, device=self.dispositivo)
            self._sesion = self._modelo.session(n_threads=config.hilos)
            self._vad = motor.Model(config.modelo_vad, backend="cpu").vad_session()
        # Parakeet no admite contexto; Whisper sí. Pasárselo a un modelo que no lo admite solo genera avisos.
        self._usa_contexto = self._modelo.supports("context_prompt")
        # La primera pasada prepara el motor; mejor ahora que con la primera frase.
        self._ejecutar(np.zeros(FRECUENCIA, np.float32), "")

    def probabilidad_voz(self, cuadro: np.ndarray) -> float:
        assert len(cuadro) == MUESTRAS_CUADRO
        return self._vad.stream_feed(cuadro).probs[0]

    def transcribir(self, audio: np.ndarray, previo: str = "") -> str:
        return self._ejecutar(audio, previo[-CARACTERES_PREVIOS:])

    def _ejecutar(self, audio: np.ndarray, previo: str) -> str:
        contexto = f"{self._config.contexto} {previo}".strip() if self._usa_contexto else ""
        try:
            resultado = self._sesion.run(audio, language=self._config.idioma, prompt=contexto or None)
        except motor.OutputTruncated as error:  # incluye los bucles de repetición
            resultado = error.partial_result
        return resultado.text.strip() if resultado else ""


def elegir_dispositivo(dispositivos):
    """POORZYR corre siempre en el procesador, aunque el equipo tenga GPU."""
    cpu = next((d for d in dispositivos if d.kind == "cpu"), None)
    if cpu is None:
        raise RuntimeError("El motor de voz no ofrece CPU en este equipo.")
    return cpu
