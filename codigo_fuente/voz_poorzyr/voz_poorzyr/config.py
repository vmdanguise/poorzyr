from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

CEREBROS = ("orca", "ollama")
INTERFACES = ("simple", "consola")
VOCES = ("ninguna", "windows", "sistema")


@dataclass(frozen=True)
class Config:
    dispositivo: str
    atajo_silencio: str
    empezar_silenciado: bool
    silencio_fin_s: float
    trozo_s: float
    modelo: Path
    modelo_vad: Path
    idioma: str
    contexto: str
    correcciones: dict[str, str]
    sesion: str
    titulo: str
    exigir_nombre: bool
    ejecutable: str
    escala: float = 1.0
    # Escucha: el nombre que activa el modo activo («» = el del bot de Orca enlazado) y cómo lo oye mal el motor.
    nombre: str = "POORZYR"
    alias: tuple[str, ...] = ()
    # Orca: segundos que espera la respuesta del bot para decirla en voz alta (0 = no espera).
    orca_espera_respuesta_s: float = 0.0
    orca_lectura_s: float = 0.15  # cada cuánto se lee el chat mientras el bot escribe
    orca_renovar_cada: int = 0  # mejora 19: pedidos por chat de voz antes de pasar a uno nuevo (0 = siempre el mismo)
    # Oído, siempre en el procesador; hilos 0 = los que elija el motor.
    hilos: int = 0
    # Cerebro: Orca (Claude en la nube) u Ollama (modelo local, en CPU).
    cerebro: str = "orca"
    ollama_modelo: str = ""
    ollama_url: str = "http://127.0.0.1:11434"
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
    # Interfaz: simple (círculo o robot de estado) o consola (sin ventana).
    interfaz: str = "simple"
    # Modelos (modelos.py): base barato; «pensalo bien» -> medio, «pensá mucho» -> alto. Solo con Orca.
    elegir_modelo: bool = True
    preguntar_modelo: bool = True
    niveles_modelo: dict | None = None
    # Respuestas al instante sin modelo (rapidas.py): hora, fecha, abrir programas. [rapidas] nombre = "ruta".
    rapidas: bool = True
    robot: bool = False  # interfaz simple: robot animado en vez del círculo
    programas: dict | None = None
    # Mientras habla sigue escuchando: «NOMBRE» o «para» la hacen callar (si no, el micrófono se pausa).
    interrumpir: bool = True
    # Con parlantes la voz se oiría a sí misma: solo se la interrumpe con auriculares (botón 🎧 de la ventanita).
    auriculares: bool = False
    # Modo activo: tras responder, durante estos segundos se le habla sin repetir el nombre (0 = siempre el nombre).
    activo_s: float = 20.0
    # Llamadas: si otro programa usa el micrófono, no escucha ni habla. Los de la lista no cuentan como llamada.
    detectar_llamadas: bool = True
    no_son_llamada: tuple[str, ...] = ()
    # Memoria a pedido («acordate de que…») y registro de acciones («¿qué hiciste hoy?»).
    memoria: bool = True
    # Clave de administración (--crear-clave): sin el archivo, no se pide. Caduca al bloquear la pantalla
    # o tras estos minutos sin pedidos (0 = solo al bloquear la pantalla).
    clave_archivo: Path = RAIZ / "registros" / "clave.json"
    clave_caduca_min: float = 10.0
    # Ruiditos mientras el bot piensa («mmm…», «ajá…»): a los `relleno_s` sin respuesta, y otro más largo
    # («mmmmm…») a los `relleno_tarde_s`. Listas vacías = las de relleno.py.
    # Mejora 12: la misma pregunta dentro de estos minutos se responde sin el modelo (0 = nunca). Solo en RAM.
    cache_min: float = 10.0
    # «¿Dónde está…?» / «mirá mi pantalla»: el bot ve una captura y se señala el lugar (pantalla.py). Solo con Orca.
    pantalla: bool = True
    pantalla_senal_s: float = 8.0
    pantalla_carpeta: Path | None = None  # dónde se guarda la captura un momento (vacío = registros/pantalla)
    relleno: bool = True
    relleno_s: float = 1.0
    relleno_tarde_s: float = 8.0
    relleno_frases: tuple[str, ...] = ()
    relleno_tardando: tuple[str, ...] = ()
    # Mejora 5: tras este silencio, si la frase ya se ve completa («¿…?», «abrí Blender.») se corta sin esperar
    # `silencio_fin_s` (0 = siempre esperar).
    corte_rapido_s: float = 0.0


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
    seguridad, voz, ventana = datos.get("seguridad", {}), datos.get("voz", {}), datos.get("ventana", {})
    if not 10 < segmentacion["trozo_s"] <= 30:
        raise ValueError("config.toml: trozo_s debe ser mayor que 10 y como máximo 30")
    # Claves viejas que ya no se usan (POORZYR es solo CPU): [whisper] gpu/dispositivo, [cerebro] usar_gpu,
    # [voz] carpeta, [ventana] tamano/cabeza. Se ignoran para que las configs instaladas sigan cargando.
    alma = cerebro.get("alma", "")
    antiinyeccion = _antiinyeccion(seguridad)
    return Config(
        dispositivo=microfono["dispositivo"],
        atajo_silencio=microfono["atajo_silencio"],
        empezar_silenciado=microfono["empezar_silenciado"],
        silencio_fin_s=float(segmentacion["silencio_fin_s"]),
        trozo_s=float(segmentacion["trozo_s"]),
        corte_rapido_s=_corte_rapido(segmentacion),
        modelo=_ruta(whisper["modelo"]),
        modelo_vad=_ruta(whisper["modelo_vad"]),
        idioma=whisper["idioma"],
        contexto=whisper.get("contexto", ""),
        correcciones=datos.get("correcciones", {}),
        sesion=orca.get("sesion", ""),
        titulo=orca.get("titulo", ""),
        exigir_nombre=escucha.get("exigir_nombre", orca.get("exigir_nombre", True)),
        ejecutable=orca.get("ejecutable", ""),
        escala=float(ventana.get("escala", 1.0)),
        nombre=escucha.get("nombre", orca.get("titulo", "")),
        alias=tuple(escucha.get("alias", ())),
        orca_espera_respuesta_s=float(orca.get("esperar_respuesta_s", 0)),
        orca_lectura_s=float(orca.get("lectura_s", 0.15)),
        orca_renovar_cada=max(0, int(orca.get("renovar_chat_cada", 20))),
        hilos=int(whisper.get("hilos", 0)),
        cerebro=_una_de(cerebro.get("tipo", "orca"), CEREBROS, "[cerebro] tipo"),
        ollama_modelo=cerebro.get("ollama_modelo", ""),
        ollama_url=cerebro.get("ollama_url", "http://127.0.0.1:11434"),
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
        interfaz=_una_de(ventana.get("interfaz", "simple"), INTERFACES, "[ventana] interfaz"),
        elegir_modelo=bool(datos.get("modelos", {}).get("elegir", True)),
        preguntar_modelo=bool(datos.get("modelos", {}).get("preguntar", True)),
        niveles_modelo=_niveles(datos.get("modelos", {})),
        rapidas=bool(datos.get("rapidas", {}).get("activar", True)),
        robot=bool(ventana.get("robot", False)),
        programas={k: v for k, v in datos.get("rapidas", {}).items() if isinstance(v, str)} or None,
        interrumpir=bool(voz.get("interrumpir", True)),
        auriculares=bool(voz.get("auriculares", False)),
        activo_s=float(escucha.get("activo_s", 20)),
        detectar_llamadas=bool(microfono.get("detectar_llamadas", True)),
        no_son_llamada=tuple(n.lower() for n in microfono.get("no_son_llamada", ())),
        memoria=bool(datos.get("memoria", {}).get("activar", True)),
        clave_archivo=_ruta(seguridad["clave"]) if seguridad.get("clave") else RAIZ / "registros" / "clave.json",
        clave_caduca_min=float(seguridad.get("clave_caduca_min", 10)),
        cache_min=float(datos.get("rapidas", {}).get("repetidas_min", 10)),
        pantalla=bool(datos.get("pantalla", {}).get("activar", True)),
        pantalla_senal_s=float(datos.get("pantalla", {}).get("senal_s", 8)),
        pantalla_carpeta=_ruta(datos["pantalla"]["carpeta"]) if datos.get("pantalla", {}).get("carpeta") else None,
        relleno=bool(voz.get("relleno", True)),
        relleno_s=float(voz.get("relleno_s", 1.0)),
        relleno_tarde_s=float(voz.get("relleno_tarde_s", 8.0)),
        relleno_frases=tuple(str(f) for f in voz.get("relleno_frases", ()) if str(f).strip()),
        relleno_tardando=tuple(str(f) for f in voz.get("relleno_tardando", ()) if str(f).strip()),
    )


def _corte_rapido(segmentacion: dict) -> float:
    """Sin la clave (configs viejas), 0,5 s. Si no es menor que silencio_fin_s, no sirve: 0."""
    corte = float(segmentacion.get("corte_rapido_s", 0.5))
    return corte if 0 < corte < float(segmentacion["silencio_fin_s"]) else 0.0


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
