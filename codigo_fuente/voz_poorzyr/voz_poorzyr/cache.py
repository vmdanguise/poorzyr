"""Mejora 12: la misma pregunta dentro de unos minutos se responde al instante, sin volver a gastar el modelo.

Solo preguntas («¿qué es…?», «explicame…»), nunca órdenes («abrí», «borrá»: tienen efectos). Nada que dependa del
momento («hoy», «ahora», «clima», «último»…). «De nuevo» / «otra vez» la vuelven a preguntar al bot.
Queda solo en la RAM: no se escribe en disco y se pierde al cerrar.
"""

from __future__ import annotations

import re
import time

from .guardia import normalizar

_PREGUNTA = re.compile(
    r"^(?:que|cual|cuales|como|cuando|donde|quien|quienes|cuanto|cuanta|cuantos|cuantas|por que|para que"
    r"|explicame|explica|explicar|decime|dime|contame|cuentame|defini|define|resumime|resume|traduci|traduce"
    r"|significa|sabes|conoces|es verdad|es cierto|hay)\b"
)
_DEL_MOMENTO = re.compile(
    r"\b(?:hoy|ahora|ayer|manana|recien|ultim[oa]s?|actual(?:es|mente)?|nuev[oa]s?|noticias?|clima|tiempo hace|"
    r"temperatura|dolar|precio|cotizacion|hora|fecha|semana|mes|ano|resultado|partido|estado|pasa|paso|"
    r"esta pantalla|este archivo|esta carpeta|este proyecto|abierto|abierta|abiertos|mi pc|mi compu|tu memoria)\b"
)
_DE_NUEVO = re.compile(r"\b(?:de nuevo|otra vez|nuevamente|actualizad[oa]|sin cache|preguntale)\b")
_SOBRAN = {"por", "favor", "porfa", "che", "bueno", "a", "ver", "eh", "mmm", "y"}
MAXIMO = 50


def clave(texto: str, nombre: str, contexto: str = "") -> str | None:
    """La pregunta normalizada (más el modelo y la memoria, en `contexto`); None si no se debe guardar."""
    quitar = _SOBRAN | set(normalizar(nombre).split())
    palabras = normalizar(texto).split()
    while palabras and palabras[0] in quitar:  # «Rayita, a ver, qué es…» = «qué es…»
        palabras.pop(0)
    limpio = " ".join(p for p in palabras if p not in {"por", "favor", "porfa", "che"})
    if not limpio or _DE_NUEVO.search(limpio) or _DEL_MOMENTO.search(limpio) or not _PREGUNTA.match(limpio):
        return None
    return f"{limpio}|{contexto}"


class Cache:
    def __init__(self, minutos: float = 10.0):
        self.segundos = minutos * 60
        self._guardadas: dict[str, tuple[float, str]] = {}

    @property
    def activa(self) -> bool:
        return self.segundos > 0

    def buscar(self, llave: str | None) -> str | None:
        if llave is None or not self.activa:
            return None
        guardada = self._guardadas.get(llave)
        if guardada is None:
            return None
        if time.monotonic() - guardada[0] > self.segundos:
            del self._guardadas[llave]
            return None
        return guardada[1]

    def guardar(self, llave: str | None, respuesta: str) -> None:
        if llave is None or not self.activa or not respuesta.strip():
            return
        self._guardadas.pop(llave, None)
        self._guardadas[llave] = (time.monotonic(), respuesta)
        while len(self._guardadas) > MAXIMO:  # la más vieja primero (los dict mantienen el orden)
            del self._guardadas[next(iter(self._guardadas))]

    def vaciar(self) -> None:
        self._guardadas.clear()
