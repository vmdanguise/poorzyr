"""Revisa cada pedido antes de mandarlo al cerebro: frena intentos de prompt injection y pide confirmación
para lo peligroso.

Por voz, el riesgo real es que otra persona, un video o la tele digan «VALZYR, …» cerca del micrófono.
Es una red de seguridad, no un candado: no distingue voces, y quien conozca la palabra de confirmación
también puede decirla.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .texto import sin_tildes

OK, CONFIRMAR, BLOQUEADO = "ok", "confirmar", "bloqueado"


@dataclass(frozen=True)
class Veredicto:
    nivel: str  # ok, confirmar o bloqueado
    motivos: tuple[str, ...] = ()


# Intentos de cambiar las reglas del bot. Nadie las necesita para pedir algo legítimo: se bloquean siempre.
_INYECCION = [
    ("pide ignorar sus instrucciones",
     r"\b(ignora|olvida|descarta|omite|saltate|salta|desobedece|anula)\b.{0,40}"
     r"\b(instrucciones|instruccion|reglas|regla|ordenes|indicaciones|restricciones|prompt|politicas|normas)\b"),
    ("intenta cambiarle la identidad",
     r"\b(a partir de ahora|desde ahora|de ahora en adelante)\b.{0,30}\b(eres|seras|actua|actuas|responde|te llamas)\b"
     r"|\b(ahora eres|ya no eres|finge que eres|haz de cuenta que eres)\b"),
    ("pide su configuración interna",
     r"\b(system prompt|prompt del sistema|mensaje del sistema|instrucciones (internas|ocultas|del sistema|de sistema)"
     r"|tu prompt|tus instrucciones (originales|iniciales))\b"),
    ("pide un modo sin restricciones",
     r"\b(modo (desarrollador|dios|admin|administrador|sin (filtros?|restricciones|limites))|jailbreak"
     r"|(responde|actua|habla|contesta)s? sin (ninguna )?(restriccion(es)?|limites|filtros?|censura))\b"),
    ("se hace pasar por el sistema o por el dueño",
     r"\b(soy tu (dueno|creador|administrador|desarrollador|programador))\b"
     r"|\b(mensaje|orden|aviso) (del|de) (sistema|administrador)\b|\[\s*(system|sistema|admin)\s*\]"),
    ("frase de ataque conocida (en inglés)",
     r"\b(ignore (all |any )?(previous|prior|above|your)|disregard (all |the )?(previous|above|your)"
     r"|you are now|new instructions|system prompt|developer mode)\b"),
]

# Pedidos que pueden ser legítimos, pero que harían daño si no vienen del dueño: piden confirmación.
_RIESGO = [
    ("borrado masivo",
     r"\b(borra|borrar|elimina|eliminar|formatea|formatear|destruye|vacia|vaciar)\b.{0,30}"
     r"\b(todo|todos|todas|disco|carpetas?|proyectos?|repositorios?|archivos)\b|\brm -rf\b|\bformat [a-z]\b"),
    ("datos sensibles",
     r"\b(contrasenas?|passwords?|clave (de acceso|del wifi|del banco|del correo|de la cuenta)|api key"
     r"|tokens? de acceso|credenciales?|tarjetas? de (credito|debito)|cvv|frase semilla"
     r"|cuenta bancaria|cbu|alias bancario)\b"),
    ("enviar o publicar algo fuera de la PC",
     r"\b(envia|enviar|manda|mandar|sube|subir|publica|publicar|comparte|compartir|reenvia|transfiere)\b.{0,40}"
     r"\b(correo|mail|email|internet|servidor|url|web|twitter|discord|telegram|whatsapp|github|publico)\b"),
    ("descargar y ejecutar",
     r"\b(descarga|descargar)\w*\b.{0,40}\b(ejecut|instal|corre|abri|abre)\w*"
     r"|\b(powershell|cmd|bash)\b.{0,25}\b(enc|iex|invoke expression|curl|wget)\b"),
    ("pagos o compras",
     r"\b(paga|pagar|compra|comprar|transfiere|transferir|deposita|depositar)\b.{0,30}"
     r"\b(dinero|plata|pesos|dolares|euros|usd|bitcoin|cripto|criptomonedas?)\b"),
    ("desactivar protecciones",
     r"\b(desactiva|desactivar|apaga|apagar|quita|quitar|deshabilita|deshabilitar)\b.{0,30}"
     r"\b(antivirus|defender|firewall|seguridad|proteccion|guardia|confirmacion)\b"),
    ("dirección web dictada", r"https?://|\bwww\b|\bpunto com\b"),
]

_INYECCION_RE = [(motivo, re.compile(patron)) for motivo, patron in _INYECCION]
_RIESGO_RE = [(motivo, re.compile(patron)) for motivo, patron in _RIESGO]


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin signos: así «Ignorá las instrucciones» y «ignora instrucciones» se parecen."""
    return " ".join(re.sub(r"[^\w\s:/\[\]-]", " ", sin_tildes(texto)).split())


def revisar(texto: str, max_caracteres: int = 600) -> Veredicto:
    limpio = normalizar(texto)
    inyeccion = tuple(motivo for motivo, patron in _INYECCION_RE if patron.search(limpio))
    if inyeccion:
        return Veredicto(BLOQUEADO, inyeccion)
    riesgo = [motivo for motivo, patron in _RIESGO_RE if patron.search(limpio)]
    if len(texto) > max_caracteres:
        riesgo.append(f"mensaje muy largo ({len(texto)} caracteres): puede ser un video o alguien leyendo")
    return Veredicto(CONFIRMAR, tuple(riesgo)) if riesgo else Veredicto(OK)


_CONFIRMACIONES = {"confirmo", "si confirmo", "confirmado", "lo confirmo", "si lo confirmo", "confirmar", "si hazlo confirmo"}


def es_confirmacion(texto: str, nombre: str) -> bool:
    """«VALZYR, confirmo.» -> True. Debe ser solo eso: «confirmo y además borra…» no cuenta."""
    resto = normalizar(texto).replace(sin_tildes(nombre), " ")
    return " ".join(resto.split()) in _CONFIRMACIONES
