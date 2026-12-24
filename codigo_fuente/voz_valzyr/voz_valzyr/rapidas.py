"""Respuestas al instante, sin modelo ni tokens: la hora, la fecha y abrir programas conocidos.

Solo pedidos cortos y claros («¿qué hora es?», «abrí la calculadora»); todo lo demás va al cerebro.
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


def responder(texto: str, nombre: str = "", programas: dict[str, str] | None = None, ahora: datetime | None = None,
              abrir=None) -> str | None:
    """Lo que se dice en voz si el pedido es instantáneo; None si debe ir al cerebro."""
    sobran = {"por", "favor", "porfa", "ahora", *normalizar(nombre).split()}
    limpio = " ".join(w for w in normalizar(texto).split() if w not in sobran)
    ahora = ahora or datetime.now()
    if _HORA.match(limpio):
        return f"Son las {ahora:%H:%M}."
    if _FECHA.match(limpio):
        return f"Hoy es {_DIAS[ahora.weekday()]} {ahora.day} de {_MESES[ahora.month - 1]}."
    pedido = _ABRIR.match(limpio)
    if pedido:
        conocidos = {normalizar(k): v for k, v in (PROGRAMAS | (programas or {})).items()}
        destino = conocidos.get(pedido.group(4))
        if destino and (abrir or _abrir)(destino):
            return f"Abro {pedido.group(4)}."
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
