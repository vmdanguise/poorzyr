"""Elige con qué modelo piensa el bot según cómo se pide, sin modelo extra (solo reglas, ~0 ms).

- Sin decir nada: el modelo base del chat (rápido y barato).
- «pensalo bien / un poco»: nivel medio. «pensá mucho / a fondo / en profundidad»: nivel alto.
- «con Opus», «con Kimi»…: ese modelo. «con un modelo gratis»: el gratuito.
- Si el tema es delicado (seguridad, claves, dinero, clientes, código privado) nunca va a un modelo gratis.
Antes de usar otro modelo, el bot pregunta: «Para esto voy a usar Opus 5.5. ¿Te parece bien?».
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .guardia import normalizar

BASE, MEDIO, ALTO, GRATIS = "base", "medio", "alto", "gratis"

# Nivel -> (id de Orca, nombre para decir). Se pueden cambiar en config.toml, [modelos].
NIVELES = {
    MEDIO: ("litellm-gateway/claude-sonnet-5-6", "Sonnet 5.6"),
    ALTO: ("litellm-gateway/claude-opus-5-5", "Opus 5.5"),
    GRATIS: ("opencode/deepseek-v4.1-flash-free", "DeepSeek 4.1 flash, gratis"),
}
# Nombre dicho -> (id, nombre para decir, es gratis).
NOMBRADOS = {
    "opus": ("litellm-gateway/claude-opus-5-5", "Opus 5.5", False),
    "sonnet": ("litellm-gateway/claude-sonnet-5-6", "Sonnet 5.6", False),
    "haiku": ("litellm-gateway/claude-haiku-4-5", "Haiku 4.5", False),
    "kimi": ("litellm-gateway/kimi-k3", "Kimi K3", False),
    "deepseek": ("opencode/deepseek-v4.1-flash-free", "DeepSeek 4.1 flash, gratis", True),
    "nemotron": ("opencode/nemotron-3.5-super-vl-free", "Nemotron 3.5, gratis", True),
}
# Cómo suele oír Parakeet algunos nombres de modelos.
_OIDOS = {"opus": r"opus|opos|o pus", "sonnet": r"sonnet|sonet|sone|soneto", "haiku": r"haiku|jaiku|haik[uo]",
          "kimi": r"kimi|kimmy|quimi", "deepseek": r"deep ?seek|dip ?sik|dipsik", "nemotron": r"nemotron"}

_VERBO = r"\b(pens|piens|razon|analiz|reflexion)\w*\b"
_ALTO = re.compile(_VERBO + r".{0,15}\b(mucho|a fondo|en profundidad|bien a fondo|con todo|al maximo)\b"
                   r"|\b(a fondo|en profundidad|con todo tu razonamiento|modelo (mas )?(fuerte|potente|alto|grande))\b")
_MEDIO = re.compile(_VERBO + r".{0,12}\b(un poco|bien|con calma|despacio)\b"
                    r"|\b(modelo (intermedio|medio|mejor))\b")
_GRATIS = re.compile(r"\b(modelo|modelos) (gratis|gratuito|gratuitos|libre|libres)\b|\bcon (uno|algo) gratis\b")
_BARATO = re.compile(r"\b(modelo (rapido|barato|debil|chico|basico|liviano)|rapidito)\b")
_DELICADO = re.compile(r"\b(seguridad|segur[oa]s?|contrasenas?|claves?|passwords?|tokens?|credenciales?|privad[oa]s?"
                       r"|datos personales|banco|bancari[oa]s?|dinero|plata|pagos?|tarjetas?|clientes?|contratos?|legal"
                       r"|vulnerabilidad\w*|hack\w*|cifrad\w*|encriptad\w*|\[[a-z]+_\d+\])\b")
_NOMBRADO = {clave: re.compile(rf"\b(con|usa|usando|en|pasale a|pasalo a)\s+(el\s+)?(modelo\s+)?({oido})\b") for clave, oido in _OIDOS.items()}
_SEGURO_SI_DELICADO = ("litellm-gateway/claude-sonnet-5-6", "Sonnet 5.6")


@dataclass(frozen=True)
class Eleccion:
    modelo: str = ""  # id de Orca; vacío = el modelo base del chat
    nombre: str = ""
    motivo: str = ""


def elegir(texto: str, niveles: dict | None = None) -> Eleccion:
    niveles = niveles or NIVELES
    limpio = normalizar(texto)
    delicado = bool(_DELICADO.search(limpio))
    for clave, patron in _NOMBRADO.items():
        if patron.search(limpio):
            modelo, nombre, gratis = NOMBRADOS[clave]
            if gratis and delicado:
                return Eleccion(*_SEGURO_SI_DELICADO, f"pediste {nombre}, pero el tema es delicado y no uso modelos gratis")
            return Eleccion(modelo, nombre, "lo nombraste")
    if _ALTO.search(limpio):
        return Eleccion(*niveles[ALTO], "pediste pensar mucho")
    if _MEDIO.search(limpio):
        return Eleccion(*niveles[MEDIO], "pediste pensarlo bien")
    if _GRATIS.search(limpio):
        if delicado:
            return Eleccion(*_SEGURO_SI_DELICADO, "el tema es delicado y no uso modelos gratis")
        return Eleccion(*niveles[GRATIS], "pediste un modelo gratis")
    if _BARATO.search(limpio):
        return Eleccion(motivo="pediste uno rápido: el base")
    return Eleccion()


def cambiar_eleccion(texto: str, nombre_bot: str, actual: Eleccion) -> Eleccion | None:
    """Respuesta a «¿Te parece bien?»: «sí» -> la misma; «con Sonnet» -> otra; «no» o «normal» -> el base; otra cosa -> None."""
    limpio = " ".join(normalizar(texto).replace(normalizar(nombre_bot), " ").split())
    if limpio in {"si", "dale", "ok", "okay", "de acuerdo", "si dale", "perfecto", "va", "bueno", "si usalo", "usalo"}:
        return actual
    if limpio in {"no", "no gracias", "normal", "el normal", "el base", "con el base", "con el normal", "rapido", "el rapido"}:
        return Eleccion(motivo="preferiste el base")
    otra = elegir(f"con {limpio}" if not limpio.startswith(("con ", "usa ")) else limpio)
    return otra if otra.modelo and len(limpio.split()) <= 4 else None


def instruccion(eleccion: Eleccion) -> str:
    """Lo que se agrega al pedido para que el bot delegue en un subagente con ese modelo."""
    return (f"(Para este pedido usa el modelo {eleccion.modelo}: delega la tarea en un subagente con ese modelo "
            "y responde con su resultado, siguiendo el formato pedido.)")
