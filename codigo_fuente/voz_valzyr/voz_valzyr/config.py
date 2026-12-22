from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .cabezas import NOMBRES

RAIZ = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Config:
    dispositivo: str
    atajo_silencio: str
    empezar_silenciado: bool
    silencio_fin_s: float
    trozo_s: float
    modelo: Path
    modelo_vad: Path
    gpu: str
    idioma: str
    contexto: str
    correcciones: dict[str, str]
    sesion: str
    titulo: str
    exigir_nombre: bool
    ejecutable: str
    tamano_ventana: int
    cabeza: str
    escala: float = 1.0


def cargar(ruta: Path = RAIZ / "config.toml") -> Config:
    datos = tomllib.loads(ruta.read_text(encoding="utf-8"))
    microfono, whisper = datos["microfono"], datos["whisper"]
    segmentacion, orca = datos["segmentacion"], datos["orca"]
    if not 10 < segmentacion["trozo_s"] <= 30:
        raise ValueError("config.toml: trozo_s debe ser mayor que 10 y como máximo 30")
    cabeza = datos["ventana"].get("cabeza", "mascota")
    if cabeza not in NOMBRES:
        raise ValueError(f"config.toml: cabeza debe ser {' o '.join(NOMBRES)}, no «{cabeza}»")
    return Config(
        dispositivo=microfono["dispositivo"],
        atajo_silencio=microfono["atajo_silencio"],
        empezar_silenciado=microfono["empezar_silenciado"],
        silencio_fin_s=float(segmentacion["silencio_fin_s"]),
        trozo_s=float(segmentacion["trozo_s"]),
        modelo=Path(os.path.expandvars(whisper["modelo"])),
        modelo_vad=Path(os.path.expandvars(whisper["modelo_vad"])),
        gpu=whisper["gpu"],
        idioma=whisper["idioma"],
        contexto=whisper["contexto"],
        correcciones=datos["correcciones"],
        sesion=orca["sesion"],
        titulo=orca["titulo"],
        exigir_nombre=orca["exigir_nombre"],
        ejecutable=orca["ejecutable"],
        tamano_ventana=int(datos["ventana"]["tamano"]),
        cabeza=cabeza,
        escala=float(datos["ventana"].get("escala", 1.0)),
    )
