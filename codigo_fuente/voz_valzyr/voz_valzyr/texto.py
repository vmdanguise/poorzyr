"""Limpieza y unión del texto que devuelve Whisper."""

from __future__ import annotations

import re
import unicodedata

# Frases que Whisper inventa cuando no hay voz real. Solo se descartan si son TODO el texto.
# "Gracias" no está: es algo que el dueño puede decir de verdad.
_INVENTOS = re.compile(
    r"(subt[ií]tulos (realizados |creados )?por la comunidad de amara\.?org"
    r"|(muchas )?gracias por ver (el|este) v[ií]deo"
    r"|suscr[ií]b(e|a)te( al canal)?"
    r"|¡?nos vemos en el pr[oó]ximo v[ií]deo)",
    re.IGNORECASE,
)


def es_invento(texto: str) -> bool:
    limpio = texto.strip(" .,!¡¿?…\n")
    return not limpio or _INVENTOS.fullmatch(limpio) is not None


def unir_trozos(trozos: list[str]) -> str:
    """Une los trozos de una frase larga en un solo texto corrido.

    Whisper suele poner punto al final de un trozo aunque la frase siga; si el
    siguiente empieza en minúscula, ese punto sobra.
    """
    unido = ""
    for trozo in (" ".join(t.split()) for t in trozos):
        if not trozo:
            continue
        if unido and trozo[0].islower():
            unido = re.sub(r"(\.{3}|…|\.)$", "", unido)
        unido = f"{unido} {trozo}" if unido else trozo
    return unido


def corregir(texto: str, correcciones: dict[str, str]) -> str:
    """Sustituye palabras completas mal oídas (p. ej. «Valsir» por «VALZYR»)."""
    for mal, bien in correcciones.items():
        texto = re.sub(rf"(?<!\w){re.escape(mal)}(?!\w)", lambda _: bien, texto, flags=re.IGNORECASE)
    return texto


# Lo que se puede decir antes del nombre: «Hola, VALZYR», «Che, VALZYR», «Sí, VALZYR».
_ENTRADAS = set(
    "hola buenas buenos buen dia dias tardes noches che ey hey eh oye oime escucha escuchame "
    "mira bueno dale a ver ok okay perfecto gracias perdon si no y entonces ahora".split()
)
_MAXIMO_ENTRADA = 3  # palabras


def desde_nombre(texto: str, nombre: str) -> str | None:
    """Devuelve el texto desde la primera oración que empieza nombrando a `nombre`, o None.

    «Mirá, ya anda. Balcir, abre Houdini.» -> «VALZYR, abre Houdini.»
    """
    buscado = _como_suena(nombre)
    inicios = [0] + [fin.end() for fin in re.finditer(r"[.!?…]+\s+", texto)]
    for inicio in inicios:
        palabras = list(re.finditer(r"\w+", texto[inicio:]))
        for i, palabra in enumerate(palabras[: _MAXIMO_ENTRADA + 1]):
            final = None
            if _distancia(_como_suena(palabra[0]), buscado) <= 1:
                final = palabra.end()
            elif i + 1 < len(palabras) and _como_suena(palabra[0] + palabras[i + 1][0]) == buscado:
                final = palabras[i + 1].end()  # oído como dos palabras: «Val Sir»
            if final is not None:
                return texto[inicio : inicio + palabra.start()] + nombre + texto[inicio + final :]
            if sin_tildes(palabra[0]) not in _ENTRADAS:
                break
    return None


def sin_tildes(palabra: str) -> str:
    descompuesta = unicodedata.normalize("NFD", palabra.lower())
    return "".join(c for c in descompuesta if not unicodedata.combining(c))


def _como_suena(palabra: str) -> str:
    """Iguala letras que en español suenan igual: «Balcir», «Valsir» y «VALZYR» dan lo mismo."""
    return sin_tildes(palabra).translate(str.maketrans("bwczy", "vvssi"))


def _distancia(a: str, b: str) -> int:
    """Letras que hay que cambiar, poner o quitar para pasar de una palabra a otra."""
    fila = list(range(len(b) + 1))
    for i, letra_a in enumerate(a, 1):
        anterior, fila[0] = fila[0], i
        for j, letra_b in enumerate(b, 1):
            anterior, fila[j] = fila[j], min(
                fila[j] + 1, fila[j - 1] + 1, anterior + (letra_a != letra_b)
            )
    return fila[-1]


def partir(texto: str, maximo: int) -> list[str]:
    """Divide un texto que no cabe en un solo envío, por final de oración o por espacio."""
    partes = []
    while len(texto) > maximo:
        corte = max(texto.rfind(signo, 0, maximo) for signo in (". ", "? ", "! ")) + 1
        if corte <= 0:
            corte = texto.rfind(" ", 0, maximo)
        if corte <= 0:
            corte = maximo
        partes.append(texto[:corte].strip())
        texto = texto[corte:].strip()
    return partes + [texto] if texto else partes
