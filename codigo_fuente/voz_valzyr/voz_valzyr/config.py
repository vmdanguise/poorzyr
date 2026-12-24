from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

NOMBRES = ("mascota", "robot")  # las cabezas de cabezas.py; aquí sin importarlo, porque arrastra Qt

CEREBROS = ("orca", "ollama")
INTERFACES = ("holograma", "simple", "consola")
VOCES = ("ninguna", "windows", "sistema", "supertonic")
DISPOSITIVOS = ("gpu", "cpu", "auto")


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
    # Escucha: el nombre que activa el modo activo («» = el del bot de Orca enlazado) y cómo lo oye mal el motor.
    nombre: str = "VALZYR"
    alias: tuple[str, ...] = ()
    # Orca: segundos que espera la respuesta del bot para decirla en voz alta (0 = no espera).
    orca_espera_respuesta_s: float = 0.0
    # Oído: «gpu» (VALZYR), «cpu» (POORZYR) o «auto»; hilos 0 = los que elija el motor.
    dispositivo_voz: str = "gpu"
    hilos: int = 0
    # Cerebro: Orca (Claude en la nube) u Ollama (modelo local).
    cerebro: str = "orca"
    ollama_modelo: str = ""
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_gpu: bool = False
    ollama_pensar: bool = False
    ollama_turnos: int = 6
    ollama_contexto: int = 2048
    alma: Path | None = None
    # Seguridad ante prompt injection: «programatico» (reglas y lista de frases), «modelo» (además el detector)
    # o «desactivado». guardia = False equivale a «desactivado».
    antiinyeccion: str = "programatico"
    guardia: bool = True
    confirmar_riesgo: bool = True
    espera_confirmacion_s: float = 30.0
    max_caracteres: int = 600
    ofuscar: bool = True  # tapa mails, tarjetas, claves… antes del cerebro y los repone en la respuesta
    detector: Path | None = None  # carpeta del modelo contra prompt injection (vacío = solo reglas)
    detector_umbral: float = 0.5
    # Solo atiende la voz registrada (huella_voz.py); vacío = cualquiera.
    huella: Path | None = None
    huella_modelo: Path | None = None
    huella_umbral: float = 0.5
    # Voz que responde.
    voz: str = "ninguna"
    voz_nombre: str = ""
    voz_velocidad: int = 0
    voz_carpeta: Path = field(default_factory=Path)
    # Interfaz: holograma (VALZYR), simple (círculo de estado) o consola (sin ventana).
    interfaz: str = "holograma"
    # Modelos (modelos.py): base barato; «pensalo bien» -> medio, «pensá mucho» -> alto. Solo con Orca.
    elegir_modelo: bool = True
    preguntar_modelo: bool = True
    niveles_modelo: dict | None = None
    # Respuestas al instante sin modelo (rapidas.py): hora, fecha, abrir programas. [rapidas] nombre = "ruta".
    rapidas: bool = True
    robot: bool = False  # interfaz simple: robot animado en vez del círculo
    programas: dict | None = None


def _ruta(texto: str) -> Path:
    return Path(os.path.expandvars(texto))


def _una_de(valor: str, opciones: tuple[str, ...], clave: str) -> str:
    if valor not in opciones:
        raise ValueError(f"config.toml: {clave} debe ser {', '.join(opciones)}; no «{valor}»")
    return valor


def cargar(ruta: Path = RAIZ / "config.toml") -> Config:
    datos = tomllib.loads(ruta.read_text(encoding="utf-8-sig"))  # -sig: tolera el BOM del Bloc de notas
    microfono, whisper = datos["microfono"], datos["whisper"]
    segmentacion, orca = datos["segmentacion"], datos["orca"]
    escucha, cerebro = datos.get("escucha", {}), datos.get("cerebro", {})
    seguridad, voz, ventana = datos.get("seguridad", {}), datos.get("voz", {}), datos["ventana"]
    if not 10 < segmentacion["trozo_s"] <= 30:
        raise ValueError("config.toml: trozo_s debe ser mayor que 10 y como máximo 30")
    cabeza = ventana.get("cabeza", "mascota")
    if cabeza not in NOMBRES:
        raise ValueError(f"config.toml: cabeza debe ser {' o '.join(NOMBRES)}, no «{cabeza}»")
    alma = cerebro.get("alma", "")
    antiinyeccion = _antiinyeccion(seguridad)
    return Config(
        dispositivo=microfono["dispositivo"],
        atajo_silencio=microfono["atajo_silencio"],
        empezar_silenciado=microfono["empezar_silenciado"],
        silencio_fin_s=float(segmentacion["silencio_fin_s"]),
        trozo_s=float(segmentacion["trozo_s"]),
        modelo=_ruta(whisper["modelo"]),
        modelo_vad=_ruta(whisper["modelo_vad"]),
        gpu=whisper.get("gpu", ""),
        idioma=whisper["idioma"],
        contexto=whisper.get("contexto", ""),
        correcciones=datos.get("correcciones", {}),
        sesion=orca.get("sesion", ""),
        titulo=orca.get("titulo", ""),
        exigir_nombre=escucha.get("exigir_nombre", orca.get("exigir_nombre", True)),
        ejecutable=orca.get("ejecutable", ""),
        tamano_ventana=int(ventana["tamano"]),
        cabeza=cabeza,
        escala=float(ventana.get("escala", 1.0)),
        nombre=escucha.get("nombre", orca.get("titulo", "")),
        alias=tuple(escucha.get("alias", ())),
        orca_espera_respuesta_s=float(orca.get("esperar_respuesta_s", 0)),
        dispositivo_voz=_una_de(whisper.get("dispositivo", "gpu"), DISPOSITIVOS, "[whisper] dispositivo"),
        hilos=int(whisper.get("hilos", 0)),
        cerebro=_una_de(cerebro.get("tipo", "orca"), CEREBROS, "[cerebro] tipo"),
        ollama_modelo=cerebro.get("ollama_modelo", ""),
        ollama_url=cerebro.get("ollama_url", "http://127.0.0.1:11434"),
        ollama_gpu=bool(cerebro.get("usar_gpu", False)),
        ollama_pensar=bool(cerebro.get("pensar", False)),
        ollama_turnos=int(cerebro.get("turnos_memoria", 6)),
        ollama_contexto=int(cerebro.get("contexto_tokens", 2048)),
        alma=_ruta(alma) if alma else None,
        antiinyeccion=antiinyeccion,
        guardia=antiinyeccion != "desactivado",
        confirmar_riesgo=bool(seguridad.get("confirmar_riesgo", True)),
        espera_confirmacion_s=float(seguridad.get("espera_confirmacion_s", 30)),
        max_caracteres=int(seguridad.get("max_caracteres", 600)),
        ofuscar=bool(seguridad.get("ocultar_datos", True)),
        detector=_ruta(seguridad["detector"]) if antiinyeccion == "modelo" else None,
        detector_umbral=float(seguridad.get("detector_umbral", 0.5)),
        huella=_ruta(seguridad["huella_voz"]) if seguridad.get("huella_voz") else None,
        huella_modelo=_ruta(seguridad["huella_modelo"]) if seguridad.get("huella_modelo") else None,
        huella_umbral=float(seguridad.get("huella_umbral", 0.5)),
        voz=_una_de(voz.get("salida", "ninguna"), VOCES, "[voz] salida"),
        voz_nombre=voz.get("nombre", ""),
        voz_velocidad=int(voz.get("velocidad", 0)),
        voz_carpeta=_ruta(voz.get("carpeta", "")),
        interfaz=_una_de(ventana.get("interfaz", "holograma"), INTERFACES, "[ventana] interfaz"),
        elegir_modelo=bool(datos.get("modelos", {}).get("elegir", True)),
        preguntar_modelo=bool(datos.get("modelos", {}).get("preguntar", True)),
        niveles_modelo=_niveles(datos.get("modelos", {})),
        rapidas=bool(datos.get("rapidas", {}).get("activar", True)),
        robot=bool(ventana.get("robot", False)),
        programas={k: v for k, v in datos.get("rapidas", {}).items() if isinstance(v, str)} or None,
    )


def _antiinyeccion(seguridad: dict) -> str:
    """Sin la clave (configs viejas): desactivado si guardia = false, modelo si hay detector, si no programático."""
    if not seguridad.get("guardia", True):
        return "desactivado"
    modo = seguridad.get("antiinyeccion") or ("modelo" if seguridad.get("detector") else "programatico")
    modo = _una_de(modo, ("programatico", "modelo", "desactivado"), "[seguridad] antiinyeccion")
    if modo == "modelo" and not seguridad.get("detector"):
        raise ValueError("config.toml: antiinyeccion = \"modelo\" necesita [seguridad] detector (instalar.ps1 -ConDetector)")
    return modo


def _niveles(modelos: dict) -> dict | None:
    """[modelos] medio / alto / gratis = "id de Orca"; el nombre para decir es la última parte del id."""
    from .modelos import NIVELES, NOMBRADOS

    if not any(modelos.get(n) for n in NIVELES):
        return None
    conocidos = {i: nombre for i, nombre, _ in NOMBRADOS.values()} | {i: nombre for i, nombre in NIVELES.values()}

    def nivel(n):
        i = modelos.get(n)
        return (i, conocidos.get(i) or i.split("/")[-1].replace("-", " ")) if i else NIVELES[n]

    return {n: nivel(n) for n in NIVELES}
