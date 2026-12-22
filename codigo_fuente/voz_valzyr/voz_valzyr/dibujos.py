"""Qué imagen dibuja el holograma según lo que se pide."""

from __future__ import annotations

import re

from .texto import sin_tildes

# Iconos de la fuente de Windows «Segoe Fluent Icons».
ENVIADO, SILENCIADO, AVISO = "\ue724", "\uf781", "\ue7ba"

# Principio de palabra (sin tildes) -> icono. Gana lo primero que se menciona.
_TEMAS = {
    "\ue715": "correo mail email gmail",
    "\ue8b7": "carpeta proyecto archivo disco directorio",
    "\uf158": "houdini maya blender zbrush unreal modelo modela malla geometria topologia 3d escena render",
    "\ue771": "textura pinta substance pincel material",
    "\ue790": "color paleta disen holograma",
    "\ueb9f": "imagen foto comfyui dibuj ilustra captura gif",
    "\ue714": "video pelicula animacion anima graba",
    "\ue8d6": "musica cancion audio sonido",
    "\ue721": "busca encuentra investiga revisa",
    "\ue774": "internet web pagina navegador google",
    "\ue787": "calendario agenda reunion evento semana",
    "\ue917": "hora tiempo recuerd recordatorio alarma espera minuto segundo",
    "\ue943": "codigo programa script plugin python github commit error bug",
    "\ue713": "configura ajust instala arregla cambia",
    "\ue8a5": "documento texto escrib nota resum informe pdf word",
    "\uf0e3": "lista tarea pendiente plan",
    "\ue7fc": "juego jugar",
    "\ue753": "nube clima sube",
    "\ue896": "descarga baja",
    "\ue74d": "borra elimina",
    "\ue717": "llama telefono whatsapp",
    "\ue950": "computadora pc placa gpu memoria",
    "\ue99a": "robot bot agente orca claude",
    "\ue76e": "hola gracias escuchas buenas",
}
_ICONOS = [(raiz, icono) for icono, raices in _TEMAS.items() for raiz in raices.split()]


def icono_para(texto: str) -> str:
    """«VALZYR, abre la carpeta…» -> icono de carpeta; sin tema conocido, el avión de enviado."""
    for palabra in re.findall(r"\w+", sin_tildes(texto)):
        for raiz, icono in _ICONOS:
            # Las raíces cortas deben ser la palabra entera: «pc», «bot», «web».
            if palabra == raiz or (len(raiz) > 4 and palabra.startswith(raiz)):
                return icono
    return ENVIADO
