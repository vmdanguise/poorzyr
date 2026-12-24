"""Separa la respuesta del bot en lo que se dice en voz (una síntesis corta) y lo que solo se muestra escrito."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Corto a propósito: va en cada pedido y cada palabra extra es tiempo del modelo.
FORMATO = ("(Responde «VOZ:» + 4–5 renglones de frases cortas, no uno solo, sin relleno. "
           "Si hace falta detalle, después «TEXTO:» + el detalle, conciso.)")

MAXIMO_VOZ = 600  # caracteres, unos 5 o 6 renglones: más que esto ya no es una síntesis
# En mayúsculas a propósito: «texto:» dentro de una frase normal no debe partir la respuesta.
_VOZ = re.compile(r"^[\s*_#>-]*VOZ\s*:[\s*_]*")
_TEXTO = re.compile(r"[\s*_#>-]*\bTEXTO\s*:[\s*_]*")
_FIN_FRASE = re.compile(r"(?<=[.!?…])\s+")
TEXTO_EMPEZADO = re.compile(r"\bTEXTO\s*:")  # mientras el bot escribe: la parte VOZ ya está completa


@dataclass(frozen=True)
class Respuesta:
    voz: str  # lo que falta decir ("" si ya se dijo mientras el bot escribía)
    escrito: str = ""
    dicha: str = ""

    @property
    def mostrar(self) -> str:
        return self.voz or self.dicha


def frases(voz: str) -> list[str]:
    return [f for f in _FIN_FRASE.split(voz) if f.strip()]


def frases_listas(parcial: str) -> list[str]:
    """Mientras el bot escribe: las frases de la parte «VOZ:» que ya están completas, para decirlas sin esperar.

    La última solo cuenta cuando ya empezó otra o empezó «TEXTO:» (si no, puede estar a medio escribir).
    """
    lista = frases(separar(parcial).voz)
    return lista if TEXTO_EMPEZADO.search(parcial) else lista[:-1]


def separar(texto: str) -> Respuesta:
    texto = texto.strip()
    partes = _TEXTO.split(texto, maxsplit=1)
    cuerpo = _VOZ.sub("", partes[0]).strip()
    voz = " ".join(cuerpo.split())
    escrito = partes[1].strip() if len(partes) > 1 else ""
    if len(voz) > MAXIMO_VOZ:
        # Se pasó de largo: se dicen las frases enteras que entran y todo queda además escrito.
        corte = max((m.start() for m in _FIN_FRASE.finditer(voz) if m.start() <= MAXIMO_VOZ), default=0)
        voz = voz[:corte] if corte else voz[:MAXIMO_VOZ].rsplit(" ", 1)[0] + "…"
        escrito = "\n\n".join(p for p in (cuerpo, escrito) if p)
    return Respuesta(voz, escrito)
