"""Separa la respuesta del bot en lo que se dice en voz (una síntesis corta) y lo que solo se muestra escrito."""

from __future__ import annotations

import re
from dataclasses import dataclass

FORMATO = (
    "(Formato de respuesta: corta, directa y con sentido, sin relleno ni cortesías. "
    "Empieza con «VOZ:» y una síntesis de una o dos frases que se dirá en voz alta. "
    "Solo si hace falta más detalle (pasos, código, listas, datos), agrega después «TEXTO:» con ese detalle, "
    "también conciso; se muestra escrito, no se lee.)"
)

MAXIMO_VOZ = 220  # caracteres: más que esto ya no es una síntesis
# En mayúsculas a propósito: «texto:» dentro de una frase normal no debe partir la respuesta.
_VOZ = re.compile(r"^[\s*_#>-]*VOZ\s*:[\s*_]*")
_TEXTO = re.compile(r"[\s*_#>-]*\bTEXTO\s*:[\s*_]*")
_FIN_FRASE = re.compile(r"(?<=[.!?…])\s+")


@dataclass(frozen=True)
class Respuesta:
    voz: str
    escrito: str = ""


def separar(texto: str) -> Respuesta:
    texto = texto.strip()
    partes = _TEXTO.split(texto, maxsplit=1)
    voz = " ".join(_VOZ.sub("", partes[0]).split())
    escrito = partes[1].strip() if len(partes) > 1 else ""
    if len(voz) > MAXIMO_VOZ or "\n" in _VOZ.sub("", partes[0]).strip():
        # El bot no respetó el formato: se dice la primera frase y el resto queda escrito.
        cuerpo = _VOZ.sub("", partes[0]).strip()
        frases = _FIN_FRASE.split(" ".join(cuerpo.split()), maxsplit=1)
        voz = frases[0] if len(frases[0]) <= MAXIMO_VOZ else frases[0][:MAXIMO_VOZ].rsplit(" ", 1)[0] + "…"
        escrito = "\n\n".join(p for p in (cuerpo, escrito) if p)
    return Respuesta(voz, escrito)
