"""Oculta los datos personales antes de mandar el pedido al cerebro y los repone en la respuesta.

Solo reglas, sin modelo: datos con forma reconocible (tarjetas con su dígito de control, CBU, CUIT, DNI,
mails, teléfonos, IPs, claves de API, contraseñas dictadas y rutas con el usuario de Windows).
El bot recibe «[MAIL_1]» y nunca ve el dato; al volver, «[MAIL_1]» se cambia por el dato real.
Nombres de personas o direcciones no tienen forma fija: esos no se ocultan.
"""

from __future__ import annotations

import os
import re

_DIGITOS = r"\d(?:[ .-]?\d)"  # dígitos que el oído puede separar con espacios, puntos o guiones


def _luhn(numero: str) -> bool:
    """El dígito de control de las tarjetas: evita tapar cualquier número largo."""
    suma = 0
    for i, digito in enumerate(int(c) for c in reversed(numero)):
        if i % 2:
            digito = digito * 2 - 9 if digito > 4 else digito * 2
        suma += digito
    return suma % 10 == 0


def _solo_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto)


# (tipo, patrón, validación). El orden importa: lo más específico primero.
_REGLAS: list[tuple[str, re.Pattern, object]] = [
    ("CLAVE_API", re.compile(
        r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}"
        r"|xox[abpr]-[A-Za-z0-9-]{10,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,})"), None),
    ("CONTRASENA", re.compile(
        r"(?i)\b(?:contrase[ñn]a|password|clave|pin)\b(?:\s+(?:del?|de la|es|era|sera|será|:|nueva|actual|wifi|correo|banco)){1,4}"
        r"\s*[:=]?\s*(?P<dato>[^\s,;]{2,}[^\s,;.!?])"), None),
    ("DNI", re.compile(r"(?i)\b(?:dni|documento)\b(?:\s+(?:es|numero|número|nro|n°|:))*\s*(?P<dato>\d{1,2}\.?\d{3}\.?\d{3})\b"), None),
    ("MAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), None),
    ("MAIL", re.compile(
        r"(?i)\b[\w.+-]+(?:\s+(?:punto|guion|guión)\s+[\w-]+)*\s+arroba\s+[\w-]+(?:\s+punto\s+[a-z]{2,6})+\b"), None),
    ("TARJETA", re.compile(rf"\b{_DIGITOS}{{12,18}}\b"), lambda d: 13 <= len(_solo_digitos(d)) <= 19 and _luhn(_solo_digitos(d))),
    ("CBU", re.compile(rf"\b{_DIGITOS}{{21}}\b"), lambda d: len(_solo_digitos(d)) == 22),
    ("CUIT", re.compile(r"\b(?:20|23|24|27|30|33|34)[ .-]?\d{8}[ .-]?\d\b"), None),
    ("IP", re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"), None),
    # Con «+» o de 10 a 15 dígitos: un número de 8 cifras suelto puede ser cualquier cosa.
    ("TELEFONO", re.compile(r"\+\d{1,3}(?:[ .-]?\d){6,13}\b|\b(?:\d[ .-]?){9,14}\d\b"), lambda d: d.startswith("+") or 10 <= len(_solo_digitos(d)) <= 15),
    ("DNI", re.compile(r"\b\d{1,2}\.\d{3}\.\d{3}\b"), None),  # con puntos: 30.123.456
]


class Ofuscador:
    """Guarda qué marca corresponde a qué dato durante toda la sesión: el mismo dato, la misma marca."""

    def __init__(self, extra: dict[str, str] | None = None):
        self._marcas: dict[str, str] = {}   # marca -> dato
        self._datos: dict[str, str] = {}    # dato -> marca
        self._cuenta: dict[str, int] = {}
        usuario = os.environ.get("USERNAME", "")
        self._fijos = dict(extra or {})
        if len(usuario) >= 3:
            self._fijos.setdefault(usuario, "USUARIO")

    def ocultar(self, texto: str) -> tuple[str, list[str]]:
        """Devuelve el texto con marcas y los tipos de dato que tapó (para avisar en pantalla)."""
        tapados: list[str] = []
        for dato, tipo in self._fijos.items():
            patron = re.compile(rf"(?i)(?<![\w]){re.escape(dato)}(?![\w])")
            if patron.search(texto):
                texto = patron.sub(lambda m: self._marca(tipo, m[0]), texto)
                tapados.append(tipo)
        for tipo, patron, valido in _REGLAS:
            texto, cuantos = self._tapar(texto, tipo, patron, valido)
            tapados += [tipo] * cuantos
        return texto, tapados

    def reponer(self, texto: str | None) -> str | None:
        if not texto:
            return texto
        return re.sub(r"\[[A-Z_]+_\d+\]", lambda m: self._marcas.get(m[0], m[0]), texto)

    def _tapar(self, texto: str, tipo: str, patron: re.Pattern, valido) -> tuple[str, int]:
        cuantos = 0

        def cambiar(m: re.Match) -> str:
            nonlocal cuantos
            grupo = "dato" if "dato" in patron.groupindex else 0
            dato = m[grupo]
            if dato.startswith("[") or (valido and not valido(dato)):
                return m[0]
            cuantos += 1
            inicio, fin = m.span(grupo)
            return m[0][: inicio - m.start()] + self._marca(tipo, dato) + m[0][fin - m.start():]

        return patron.sub(cambiar, texto), cuantos

    def _marca(self, tipo: str, dato: str) -> str:
        if dato in self._datos:
            return self._datos[dato]
        self._cuenta[tipo] = self._cuenta.get(tipo, 0) + 1
        marca = f"[{tipo}_{self._cuenta[tipo]}]"
        self._marcas[marca], self._datos[dato] = dato, marca
        return marca
