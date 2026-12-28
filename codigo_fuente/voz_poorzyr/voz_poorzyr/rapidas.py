"""Respuestas al instante, sin modelo ni tokens: la hora, la fecha, el volumen y abrir programas conocidos.

Solo pedidos cortos y claros («¿qué hora es?», «subí el volumen», «abrí la calculadora»); todo lo demás va al cerebro.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from datetime import datetime

from .guardia import normalizar

_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre")
# Nombre dicho -> programa. Se amplía con [rapidas] en config.toml (p. ej. blender = 'C:\...\blender.exe').
PROGRAMAS = {
    "calculadora": "calc", "bloc de notas": "notepad", "notepad": "notepad", "explorador": "explorer",
    "explorador de archivos": "explorer", "paint": "mspaint", "terminal": "wt", "configuracion": "ms-settings:",
}
_HORA = re.compile(r"^(que hora es|que hora tenes|decime la hora|dime la hora|la hora)$")
_FECHA = re.compile(r"^(que dia es( hoy)?|que fecha es( hoy)?|decime la fecha|dime la fecha|la fecha)$")
_ABRIR = re.compile(r"^(abri|abre|abrime|abrir|ejecuta|inicia|arranca)( (el|la|los|las))? (.{2,40})$")

# Volumen de la salida del sistema (volumen.py). Frases cortas que nombran el volumen o el sonido.
_SONIDO = r"(?:(?:el|al) )?(?:volumen|sonido|audio)"
_CUANTO = r"(?:un poco|un poquito|poquito|bastante|mucho|un monton)"
_SUBIR = re.compile(rf"^(?:subi|subile|subime|sube|subir|aumenta|aumentale|subilo)(?: (?P<antes>{_CUANTO}))?(?: {_SONIDO})?"
                    rf"(?: (?P<despues>{_CUANTO}))?$|^mas (?:volumen|fuerte)(?: (?P<mas>{_CUANTO}))?$")
_BAJAR = re.compile(rf"^(?:baja|bajale|bajame|bajar|disminui|disminuye|bajalo)(?: (?P<antes>{_CUANTO}))?(?: {_SONIDO})?"
                    rf"(?: (?P<despues>{_CUANTO}))?$|^(?:menos volumen|mas bajo|mas despacio)(?: (?P<mas>{_CUANTO}))?$")
_PONER = re.compile(rf"^(?:(?:pone|pon|deja|dejame|cambia|subi|sube|baja|bajale|subile) )?{_SONIDO} (?:al|a|en|en el) "
                    r"(?P<nivel>.+?)(?: (?:por ciento|porciento|ciento))?$")  # «por» ya se quitó como relleno de «por favor»
_SILENCIAR = re.compile(rf"^(?:silencia|silenciame|mutea|apaga|quita|saca|sacale) {_SONIDO}$|^(?:mute|sin sonido)$")
_ACTIVAR = re.compile(rf"^(?:activa|desmutea|desilencia|prende|encende|reactiva|volve a poner|devolveme) {_SONIDO}$"
                      r"|^(?:unmute|con sonido)$")
_CONSULTA = re.compile(rf"^(?:que|cuanto|en cuanto|a cuanto|como)(?: esta| tiene| es)? {_SONIDO}(?: esta| tiene)?$"
                       rf"|^(?:en cuanto|a cuanto|como) esta {_SONIDO}$")
_PASOS = {None: 10, "un poco": 5, "un poquito": 5, "poquito": 5, "bastante": 20, "mucho": 25, "un monton": 25}
_DECENAS = {"cero": 0, "diez": 10, "quince": 15, "veinte": 20, "veinticinco": 25, "treinta": 30, "cuarenta": 40,
            "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100,
            "maximo": 100, "tope": 100, "la mitad": 50, "mitad": 50, "minimo": 5}
_UNIDADES = {"uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9}


def responder(texto: str, nombre: str = "", programas: dict[str, str] | None = None, ahora: datetime | None = None,
              abrir=None, volumen=None) -> str | None:
    """Lo que se dice en voz si el pedido es instantáneo; None si debe ir al cerebro.

    `volumen`: módulo con `leer()` y `poner()` (en los tests, uno falso).
    """
    sobran = {"por", "favor", "porfa", "ahora", *normalizar(nombre).split()}
    limpio = " ".join(w for w in normalizar(texto).split() if w not in sobran)
    ahora = ahora or datetime.now()
    if _HORA.match(limpio):
        return f"Son las {ahora:%H:%M}."
    if _FECHA.match(limpio):
        return f"Hoy es {_DIAS[ahora.weekday()]} {ahora.day} de {_MESES[ahora.month - 1]}."
    dicho = _volumen(limpio, volumen)
    if dicho is not None:
        return dicho
    pedido = _ABRIR.match(limpio)
    if pedido:
        conocidos = {normalizar(k): v for k, v in (PROGRAMAS | (programas or {})).items()}
        destino = conocidos.get(pedido.group(4))
        if destino and (abrir or _abrir)(destino):
            return f"Abro {pedido.group(4)}."
    return None


def _volumen(limpio: str, sistema=None) -> str | None:
    """«subí el volumen», «bajalo un poco», «volumen al 30», «silenciá el sonido», «¿cuánto está el volumen?»."""
    poner = _PONER.match(limpio)
    nivel_pedido = _nivel(poner.group("nivel")) if poner else None
    subir = _SUBIR.match(limpio) if nivel_pedido is None else None
    bajar = _BAJAR.match(limpio) if nivel_pedido is None else None
    silenciar, activar, consulta = _SILENCIAR.match(limpio), _ACTIVAR.match(limpio), _CONSULTA.match(limpio)
    if not (subir or bajar or nivel_pedido is not None or silenciar or activar or consulta):
        return None
    sistema = sistema or _volumen_del_sistema()
    actual = sistema.leer()
    if actual is None:
        return "No puedo leer el volumen de esta PC."
    nivel, mudo = actual
    if consulta:
        return f"El volumen está en {nivel}{', silenciado' if mudo else ''}."
    if silenciar:
        return "Sonido silenciado." if sistema.poner(mudo=True) else "No pude silenciar el sonido."
    if activar:
        return f"Sonido activado, al {nivel}." if sistema.poner(mudo=False) else "No pude activar el sonido."
    if nivel_pedido is None:
        pedido = subir or bajar
        paso = _PASOS[pedido.group("antes") or pedido.group("despues") or pedido.group("mas")]
        nivel_pedido = nivel + paso if subir else nivel - paso
    nivel_pedido = max(0, min(100, nivel_pedido))
    # Con el sonido silenciado, cambiar el volumen no se oiría: se activa también.
    if not sistema.poner(nivel_pedido, mudo=False if mudo else None):
        return "No pude cambiar el volumen."
    return f"Volumen al {nivel_pedido}."


def _volumen_del_sistema():
    from . import volumen

    return volumen


def _nivel(dicho: str) -> int | None:
    """«30», «treinta», «treinta y cinco», «la mitad», «el máximo» -> 0-100; None si no es un nivel."""
    dicho = dicho.strip().removeprefix("el ")
    if dicho.isdigit():
        return int(dicho) if int(dicho) <= 100 else None
    if dicho in _DECENAS:
        return _DECENAS[dicho]
    if dicho in _UNIDADES:
        return _UNIDADES[dicho]
    decena, _, unidad = dicho.partition(" y ")
    if decena in _DECENAS and unidad in _UNIDADES and _DECENAS[decena] + _UNIDADES[unidad] <= 100:
        return _DECENAS[decena] + _UNIDADES[unidad]
    return None


def _abrir(destino: str) -> bool:
    try:
        if sys.platform == "win32":
            if ":" in destino and not os.path.isfile(destino) or shutil.which(destino) or os.path.isfile(destino):
                os.startfile(destino)  # noqa: S606 (solo nombres de la lista o de config.toml)
                return True
            return False
        if shutil.which(destino) or os.path.isfile(destino):
            subprocess.Popen([destino], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except OSError:
        pass
    return False
