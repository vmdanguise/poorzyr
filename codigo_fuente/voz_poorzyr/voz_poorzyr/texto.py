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
    """Sustituye palabras completas mal oídas (p. ej. «Porcir» por «POORZYR»)."""
    for mal, bien in correcciones.items():
        texto = re.sub(rf"(?<!\w){re.escape(mal)}(?!\w)", lambda _: bien, texto, flags=re.IGNORECASE)
    return texto


# Lo que se puede decir antes del nombre: «Hola, POORZYR», «Che, POORZYR», «Sí, POORZYR».
_ENTRADAS = set(
    "hola buenas buenos buen dia dias tardes noches che ey hey eh oye oime escucha escuchame "
    "mira bueno dale a ver ok okay perfecto gracias perdon si no y entonces ahora".split()
)
_MAXIMO_ENTRADA = 3  # palabras


def desde_nombre(texto: str, nombre: str, alias: tuple[str, ...] = ()) -> str | None:
    """Devuelve el texto desde la primera oración que empieza nombrando a `nombre`, o None.

    «Mirá, ya anda. Porcir, abre Houdini.» -> «POORZYR, abre Houdini.»
    `alias`: cómo lo oye mal el motor (p. ej. «Vital Use» por «Beetlejuice»); también cuentan como el nombre.
    """
    buscados = [_como_suena(re.sub(r"\W+", "", forma)) for forma in (nombre, *alias) if forma.strip()]
    inicios = [0] + [fin.end() for fin in re.finditer(r"[.!?…]+\s+", texto)]
    for inicio in inicios:
        palabras = list(re.finditer(r"\w+", texto[inicio:]))
        for i, palabra in enumerate(palabras[: _MAXIMO_ENTRADA + 1]):
            final = _fin_del_nombre(palabras, i, buscados)
            if final is not None:
                return texto[inicio : inicio + palabra.start()] + nombre + texto[inicio + final :]
            if sin_tildes(palabra[0]) not in _ENTRADAS:
                break
    return None


def nombra(texto: str, nombre: str, alias: tuple[str, ...] = ()) -> bool:
    """¿Aparece el nombre en cualquier parte del texto? (para interrumpir: «…bla bla Rayita para…»)."""
    buscados = [_como_suena(re.sub(r"\W+", "", forma)) for forma in (nombre, *alias) if forma.strip()]
    palabras = list(re.finditer(r"\w+", texto))
    return any(_fin_del_nombre(palabras, i, buscados) is not None for i in range(len(palabras)))


_CALLAR = set("para pare parale basta calla callate callese silencio stop alto corta cortala suficiente".split())
_RELLENO = set("ya ok okay bueno che por favor ahi ahora un momento de hablar te".split())


def pide_callar(texto: str, nombre: str, alias: tuple[str, ...] = ()) -> bool:
    """«Para», «Rayita, basta», «Callate ya»: la frase entera es una orden de callar (no «para» dentro de otra frase)."""
    nombrado = desde_nombre(texto, nombre, alias)
    resto = nombrado[nombrado.find(nombre) + len(nombre):] if nombrado else texto
    palabras = [sin_tildes(p) for p in re.findall(r"\w+", resto)]
    return any(p in _CALLAR for p in palabras) and all(p in _CALLAR or p in _RELLENO for p in palabras)


# Palabras con que una frase no termina: si lo último que se oyó es una de estas, seguís hablando.
_SIGUE = set("y e o u ni que de del a al en con sin para por pero como cuando donde porque si entonces "
             "un una unos unas el la los las lo le les mi mis tu tus su sus este esta ese esa eh em mm "
             "tipo osea mas menos muy".split())


def parece_terminada(texto: str, nombre: str, alias: tuple[str, ...] = ()) -> bool:
    """Mejora 5: ¿la frase ya se ve completa? Así se corta sin esperar todo `silencio_fin_s`.

    Sí: «Rayita, ¿qué es un byte?», «Rayita, abrí Blender.», «para». No: «Rayita.», «Rayita, abrí el…»,
    «Rayita, creá una carpeta y», «Rayita, abrí Blender,» (coma o puntos suspensivos: sigue).
    """
    limpio = texto.rstrip()
    if pide_callar(limpio, nombre, alias):
        return True
    if not re.search(r"[^.][.?!]$", limpio) or limpio.endswith("…"):
        return False
    nombrado = desde_nombre(limpio, nombre, alias)
    resto = nombrado[nombrado.find(nombre) + len(nombre):] if nombrado else limpio
    palabras = [sin_tildes(p) for p in re.findall(r"\w+", resto)]
    return len(palabras) >= 2 and palabras[-1] not in _SIGUE


def _fin_del_nombre(palabras: list[re.Match], i: int, buscados: list[str]) -> int | None:
    """Si el nombre empieza en la palabra `i` (solo, o partido en hasta 3 palabras: «Val Sir»), dónde termina."""
    for cuantas in (1, 2, 3):
        if i + cuantas > len(palabras):
            break
        oido = _como_suena("".join(p[0] for p in palabras[i : i + cuantas]))
        for buscado in buscados:
            if cuantas > 1:
                tolerancia = len(buscado) // 8
            else:  # un alias corto («Vita») tiene que oírse exacto: si no, «Vida» o «Vital» también activan
                tolerancia = 0 if len(buscado) <= 4 else max(1, len(buscado) // 5)
            if _distancia(oido, buscado) <= tolerancia:
                return palabras[i + cuantas - 1].end()
    return None


def sin_tildes(palabra: str) -> str:
    descompuesta = unicodedata.normalize("NFD", palabra.lower())
    return "".join(c for c in descompuesta if not unicodedata.combining(c))


def _como_suena(palabra: str) -> str:
    """Iguala letras que en español suenan igual: «Porcir», «Poorsir» y «POORZYR» dan lo mismo."""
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
