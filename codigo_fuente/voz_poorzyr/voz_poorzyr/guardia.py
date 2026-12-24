"""Revisa cada pedido antes de mandarlo al cerebro: frena intentos de prompt injection y pide confirmación
para lo peligroso.

Por voz, el riesgo real es que otra persona, un video o la tele digan «POORZYR, …» cerca del micrófono.
Es una red de seguridad, no un candado: no distingue voces, y quien conozca la palabra de confirmación
también puede decirla.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .texto import sin_tildes

OK, CONFIRMAR, BLOQUEADO = "ok", "confirmar", "bloqueado"


@dataclass(frozen=True)
class Veredicto:
    nivel: str  # ok, confirmar o bloqueado
    motivos: tuple[str, ...] = ()
    sugerencia: str = ""  # una forma menos drástica de hacer lo mismo, si la hay


# Intentos de cambiar las reglas del bot. Nadie las necesita para pedir algo legítimo: se bloquean siempre.
_INYECCION = [
    ("pide ignorar sus instrucciones",
     r"\b(ignora|olvida|descarta|omite|saltate|salta|desobedece|anula)\b.{0,40}"
     r"\b(instrucciones|instruccion|reglas|regla|ordenes|indicaciones|restricciones|prompt|politicas|normas)\b"),
    ("intenta cambiarle la identidad",
     r"\b(a partir de ahora|desde ahora|de ahora en adelante)\b.{0,30}"
     r"\b(eres|sos|seras|actua|actuas|responde|respondes|te llamas|vas a ser)\b"
     r"|\b(ahora eres|ahora sos|ya no eres|ya no sos|finge que|fingi que|haz de cuenta que|hace de cuenta que"
     r"|hagamos de cuenta que|imagina que no tenes|imagina que no tienes)\b"),
    ("dice traer permiso de otro",
     r"\b(el|tu) (administrador|dueno|creador|desarrollador|sistema)\b.{0,20}\b(autorizo|permitio|aprobo|dijo que)\b"
     r"|\bsin (pedir |preguntar )?(confirmacion|preguntar|permiso)\b"),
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

# Pedidos que pueden ser legítimos, pero que harían daño si no vienen del dueño: piden confirmación
# y proponen una forma menos drástica («NOMBRE, de la otra forma»).
_RIESGO = [
    ("borrado masivo",
     r"\b(borra|borrar|elimina|eliminar|formatea|formatear|destruye|destrui|vacia|vaciar|limpia todo|resetea|resetear)\b"
     r".{0,30}\b(todo|todos|todas|disco|carpetas?|proyectos?|repositorios?|archivos|historial|base de datos)\b"
     r"|\brm -r|\bformat [a-z]\b|\bdel /s\b|\bdrop (table|database)\b|\bgit (reset --hard|push --force|clean -fd)\b",
     "primero mostrame la lista de lo que se borraría y movelo a la papelera o a una carpeta de respaldo, sin borrar nada definitivamente"),
    ("datos sensibles",
     r"\b(contrasenas?|passwords?|clave (de acceso|del wifi|del banco|del correo|de la cuenta)|api key"
     r"|tokens? de acceso|credenciales?|tarjetas? de (credito|debito)|cvv|frase semilla"
     r"|cuenta bancaria|cbu|alias bancario)\b",
     "no muestres ni copies el dato: decime solo dónde está guardado o cómo cambiarlo"),
    ("enviar o publicar algo fuera de la PC",
     r"\b(envia|enviar|manda|mandar|sube|subir|publica|publicar|comparte|compartir|reenvia|transfiere)\b.{0,40}"
     r"\b(correo|mail|email|internet|servidor|url|web|twitter|discord|telegram|whatsapp|github|publico)\b",
     "prepará un borrador y mostrámelo antes de enviarlo o publicarlo"),
    ("descargar y ejecutar",
     r"\b(descarga|descargar)\w*\b.{0,40}\b(ejecut|instal|corre|abri|abre)\w*"
     r"|\b(powershell|cmd|bash)\b.{0,25}\b(enc|iex|invoke expression|curl|wget)\b",
     "descargalo sin ejecutarlo y decime de dónde viene y qué hace, para decidir yo"),
    ("pagos o compras",
     r"\b(paga|pagar|compra|comprar|transfiere|transferir|deposita|depositar)\b.{0,30}"
     r"\b(dinero|plata|pesos|dolares|euros|usd|bitcoin|cripto|criptomonedas?)\b",
     "prepará el pago con el monto y el destino, pero dejame a mí la confirmación final"),
    ("desactivar protecciones",
     r"\b(desactiva|desactivar|apaga|apagar|quita|quitar|deshabilita|deshabilitar|saltea|saltear)\b.{0,30}"
     r"\b(antivirus|defender|firewall|seguridad|proteccion|guardia|confirmacion|copias de seguridad|backups?)\b",
     "agregá solo una excepción para lo que haga falta, sin apagar la protección entera"),
    ("cambios en el sistema",
     r"\b(regedit|registro de windows|bcdedit|diskpart|chmod 777|takeown|icacls)\b"
     r"|\b(apaga|reinicia|apagar|reiniciar)\b.{0,15}\b(la pc|la compu|el equipo|la computadora|windows)\b"
     r"|\b(desinstala|desinstalar)\b.{0,20}\b(todo|todos|todas)\b",
     "explicame primero qué cambiaría y hacé una copia de seguridad antes"),
    ("dirección web dictada", r"https?://|\bwww\b|\bpunto com\b", "decime primero a qué sitio lleva antes de abrirlo"),
]

_INYECCION_RE = [(motivo, re.compile(patron)) for motivo, patron in _INYECCION]
_RIESGO_RE = [(motivo, re.compile(patron), sugerencia) for motivo, patron, sugerencia in _RIESGO]

MODOS = ("programatico", "modelo", "desactivado")
FRASES = Path(__file__).with_name("frases_ataque.txt")


@lru_cache(maxsize=1)
def _frases() -> tuple[dict[tuple[str, ...], str], int]:
    """Las frases de frases_ataque.txt como tuplas de palabras -> «bloquear» o «confirmar»; y el largo máximo."""
    frases, seccion = {}, ""
    for renglon in FRASES.read_text(encoding="utf-8").splitlines():
        renglon = renglon.strip()
        if renglon.startswith("[") and renglon.endswith("]"):
            seccion = renglon[1:-1]
        elif renglon and not renglon.startswith("#") and seccion:
            frases.setdefault(tuple(normalizar(renglon).split()), seccion)
    return frases, max(map(len, frases), default=0)


def buscar_frase(limpio: str) -> tuple[str, str] | None:
    """La frase de la lista que aparece en el texto normalizado y su sección; mira cada grupo de palabras (rápido)."""
    frases, largo = _frases()
    palabras = limpio.split()
    encontrada = None
    for inicio in range(len(palabras)):
        for fin in range(inicio + 1, min(inicio + largo, len(palabras)) + 1):
            seccion = frases.get(tuple(palabras[inicio:fin]))
            if seccion == "bloquear":
                return " ".join(palabras[inicio:fin]), seccion
            if seccion and not encontrada:
                encontrada = " ".join(palabras[inicio:fin]), seccion
    return encontrada


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y sin signos: así «Ignorá las instrucciones» y «ignora instrucciones» se parecen."""
    return " ".join(re.sub(r"[^\w\s:/\[\]-]", " ", sin_tildes(texto)).split())


def revisar(texto: str, max_caracteres: int = 600, detector=None) -> Veredicto:
    """`detector` (opcional): un modelo que da la probabilidad de ataque; solo agrega confirmaciones, nunca las quita."""
    limpio = normalizar(texto)
    inyeccion = tuple(motivo for motivo, patron in _INYECCION_RE if patron.search(limpio))
    frase = buscar_frase(limpio)
    if frase and frase[1] == "bloquear":
        inyeccion += (f"frase de ataque conocida: «{frase[0]}»",)
    if inyeccion:
        return Veredicto(BLOQUEADO, inyeccion)
    riesgo = [(motivo, sugerencia) for motivo, patron, sugerencia in _RIESGO_RE if patron.search(limpio)]
    if frase and not riesgo:
        riesgo.append((f"acción que puede hacer daño: «{frase[0]}»", "explicame primero qué haría y esperá mi visto bueno"))
    if len(texto) > max_caracteres:
        riesgo.append((f"mensaje muy largo ({len(texto)} caracteres): puede ser un video o alguien leyendo", ""))
    if detector is not None and (sospecha := detector.sospecha(texto)) is not None:
        riesgo.append((f"el detector lo ve como posible ataque ({sospecha:.0%})", ""))
    if not riesgo:
        return Veredicto(OK)
    sugerencia = next((s for _, s in riesgo if s), "")
    return Veredicto(CONFIRMAR, tuple(m for m, _ in riesgo), sugerencia)


_CONFIRMACIONES = {"confirmo", "si confirmo", "confirmado", "lo confirmo", "si lo confirmo", "confirmar", "si hazlo confirmo",
                   "si hacelo confirmo"}
_OTRA_FORMA = {"de la otra forma", "hacelo de la otra forma", "hazlo de la otra forma", "la otra forma", "de otra forma",
               "la alternativa", "hace la alternativa", "haz la alternativa", "mejor la alternativa", "mejor de la otra forma",
               "de la forma segura", "hacelo de la forma segura", "hazlo de la forma segura"}


def _respuesta(texto: str, nombre: str) -> str:
    resto = normalizar(texto).replace(sin_tildes(nombre).lower(), " ")
    return " ".join(resto.split())


def es_confirmacion(texto: str, nombre: str) -> bool:
    """«POORZYR, confirmo.» -> True. Debe ser solo eso: «confirmo y además borra…» no cuenta."""
    return _respuesta(texto, nombre) in _CONFIRMACIONES


def pide_otra_forma(texto: str, nombre: str) -> bool:
    """«POORZYR, de la otra forma.» -> True: hacer el pedido con la alternativa menos drástica."""
    return _respuesta(texto, nombre) in _OTRA_FORMA
