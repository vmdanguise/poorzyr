from __future__ import annotations

import argparse
import os
import sys
import threading
import wave
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import atajo, tiempos
from .aplicacion import REGISTRO, Aplicacion
from .config import Config, cargar
from .entrega import EntregaOrca, ErrorEntrega
from .segmentador import FRECUENCIA, MUESTRAS_CUADRO

ARCHIVO_TIEMPOS = REGISTRO.parent / "tiempos.jsonl"


def _tiempos(config: Config) -> tiempos.Tiempos:
    """Cada pedido deja una línea «[tiempos] …» en la consola y en registros/tiempos.jsonl."""
    return tiempos.Tiempos(ARCHIVO_TIEMPOS, config.silencio_fin_s, mostrar=True)


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        salida.reconfigure(encoding="utf-8", errors="replace")
    opciones = _leer_opciones()
    try:
        config = cargar(opciones.config) if opciones.config else cargar()
        if opciones.crear_clave:
            from .clave import crear

            crear(config.clave_archivo)
            return 0
        if opciones.tiempos:
            print(tiempos.resumen(tiempos.leer(ARCHIVO_TIEMPOS)))
            return 0
        config = _con_nombre_del_bot(config)
        if opciones.registrar_voz:
            return _registrar_voz(config)
        if opciones.comprobar:
            return _comprobar(config)
        if opciones.archivo:
            return _transcribir_archivo(config, opciones.archivo)
        if opciones.texto is not None:
            return _probar_texto(config, opciones.texto)
        return _escuchar(config, opciones.enviar)
    except (ErrorEntrega, RuntimeError, ValueError, OSError) as error:
        print(f"\nNo se puede continuar: {error}", file=sys.stderr)
        return 1


def _leer_opciones() -> argparse.Namespace:
    lector = argparse.ArgumentParser(
        prog="poorzyr.cmd",
        description="Escucha el micrófono sin parar, transcribe en local y se lo pasa al cerebro (Orca u Ollama). "
        "Sin opciones arranca en modo prueba: muestra y registra el texto, pero no envía nada.",
    )
    lector.add_argument("--config", type=Path, metavar="TOML", help="usa otro archivo de configuración")
    grupo = lector.add_mutually_exclusive_group()
    grupo.add_argument("--enviar", action="store_true", help="entrega cada pedido al cerebro y responde")
    grupo.add_argument("--archivo", type=Path, metavar="WAV", help="transcribe un WAV de 16 kHz mono (nunca envía)")
    grupo.add_argument("--comprobar", action="store_true", help="revisa modelo, micrófono y cerebro, sin escuchar ni enviar")
    grupo.add_argument("--texto", metavar="FRASE", help="prueba guardia y cerebro con una frase escrita, sin micrófono")
    grupo.add_argument("--registrar-voz", action="store_true", help="graba tu voz para que solo te atienda a ti")
    grupo.add_argument("--crear-clave", action="store_true",
                       help="crea (o cambia) la clave de administración; sin ella no ejecuta pedidos")
    grupo.add_argument("--tiempos", action="store_true",
                       help="muestra cuánto tarda cada etapa (de los últimos 200 pedidos, en registros/tiempos.jsonl)")
    return lector.parse_args()


def _con_nombre_del_bot(config: Config) -> Config:
    """Con `[escucha] nombre` vacío, el asistente se llama como el bot de Orca al que se enlaza (p. ej. «Rayita»)."""
    if config.nombre:
        return config
    if config.cerebro == "orca":
        entrega = EntregaOrca(config.sesion, config.titulo, config.ejecutable)
        print(f"Enlazado al bot de Orca «{entrega.titulo}» ({entrega.sesion}).")
        return replace(config, nombre=entrega.titulo, titulo=entrega.titulo, sesion=entrega.sesion)
    return replace(config, nombre=config.titulo or "POORZYR")


def _crear_cerebro(config: Config):
    if config.cerebro == "ollama":
        from .cerebro import CerebroOllama

        return CerebroOllama(
            config.ollama_modelo, config.ollama_url, config.alma, config.ollama_turnos,
            config.ollama_pensar, config.ollama_contexto, nombre=config.nombre,
        )
    return EntregaOrca(config.sesion, config.titulo, config.ejecutable, config.orca_espera_respuesta_s,
                       config.orca_lectura_s, config.orca_renovar_cada,
                       config.clave_archivo.parent / "chat_voz.json")


def _crear_protecciones(config: Config) -> dict:
    """Los modelos opcionales de seguridad: detector de ataques y verificación de la voz del dueño."""
    protecciones = {}
    if config.guardia and config.detector:
        from .detector import DetectorAtaques

        protecciones["detector"] = DetectorAtaques(config.detector, config.detector_umbral)
        print(f"Anti prompt injection: con modelo {config.detector.name} (umbral {config.detector_umbral:.0%})")
    elif config.guardia:
        print("Anti prompt injection: programático (reglas y lista de frases, sin IA)")
    else:
        print("Anti prompt injection: DESACTIVADO")
    if config.huella and not config.huella.exists():
        print("Tu voz no está registrada: atiende a cualquiera que diga el nombre. Regístrala con: poorzyr.cmd --registrar-voz")
    elif config.huella:
        from .huella_voz import Verificador

        if not config.huella_modelo:
            raise ValueError("config.toml: con huella_voz hace falta [seguridad] huella_modelo")
        protecciones["verificador"] = Verificador.desde_archivo(config.huella, config.huella_modelo, config.huella_umbral)
        print(f"Solo atiende la voz registrada (umbral {config.huella_umbral:.2f}).")
    return protecciones


def _crear_candado(config: Config):
    """Sin archivo de clave no hay candado: atiende como siempre."""
    if not config.clave_archivo.is_file():
        return None
    from .clave import Candado

    caduca = f"tras {config.clave_caduca_min:.0f} min sin pedidos o " if config.clave_caduca_min else ""
    print(f"Con clave: bloqueado hasta oír «{config.nombre}, clave …»; se vuelve a bloquear {caduca}al bloquear la pantalla.")
    return Candado(config.clave_archivo, config.clave_caduca_min)


def _registrar_voz(config: Config) -> int:
    from .huella_voz import registrar

    if not config.huella_modelo:
        raise ValueError("config.toml: falta [seguridad] huella_modelo (ruta al modelo de huella de voz)")
    archivo = config.huella or config.huella_modelo.parent / "mi_voz.json"
    registrar(archivo, config.huella_modelo, config.nombre, config.dispositivo)
    if not config.huella:
        print(f'Para activarlo, pon en config.toml, [seguridad]: huella_voz = "{archivo.as_posix()}"')
    else:
        print("Desde el próximo arranque solo atiende tu voz.")
    return 0


def _escuchar(config: Config, enviar: bool) -> int:
    from . import voz_salida
    from .microfono import Microfono

    microfono = Microfono(config.dispositivo, config.empezar_silenciado)

    def alternar() -> None:
        microfono.alternar_silencio()
        print("— micrófono " + ("SILENCIADO" if microfono.silenciado else "ACTIVO"), flush=True)

    if sys.platform == "win32":
        atajo.registrar(config.atajo_silencio, alternar)  # también impide abrir la aplicación dos veces
    else:
        print("Atajo global solo en Windows: silencia con clic en el círculo o cerrando la ventana.")
    entrega = None
    if enviar:
        entrega = _crear_cerebro(config)
        print(f"Cerebro comprobado: {entrega.comprobar()}")
    if config.interrumpir:
        preferencias = config.clave_archivo.parent / "preferencias.json"
        voz = voz_salida.Interrumpible(voz_salida.crear(config), microfono, config.auriculares, preferencias)
        print("Voz: con AURICULARES (podés cortarla con «para»)" if voz.auriculares else
              "Voz: con PARLANTES (no escucha mientras habla); el botón de auriculares de la ventanita lo cambia")
    else:
        voz = voz_salida.ConMicrofonoPausado(voz_salida.crear(config), microfono)
    candado = _crear_candado(config)
    transcriptor = _cargar_oido(config)
    app = Aplicacion(config, transcriptor, entrega, voz=voz, candado=candado, tiempos=_tiempos(config),
                     **_crear_protecciones(config))
    vigia = None
    if sys.platform == "win32" and (config.detectar_llamadas or candado is not None):
        from .llamada import Vigia

        vigia = Vigia(app, config.no_son_llamada, config.detectar_llamadas, candado)
        vigia.iniciar()

    microfono.iniciar()
    parar = threading.Event()
    trabajo = threading.Thread(target=app.ejecutar, args=(_cuadros_de(microfono, parar),), name="escucha")
    trabajo.start()
    if config.exigir_nombre:
        print(f"Modo pasivo hasta oír «{config.nombre}, …»; lo demás se ignora y no se guarda.")
    print(
        f"{'ENVÍA AL CEREBRO (' + config.cerebro + ')' if enviar else 'MODO PRUEBA: no se envía nada'}. "
        f"Anti prompt injection: {config.antiinyeccion}. "
        f"Silenciar o activar: {config.atajo_silencio}.\n",
        flush=True,
    )
    try:
        _interfaz(config, app, microfono).mostrar()
    except KeyboardInterrupt:
        pass
    app.cerrar()
    if vigia is not None:
        vigia.detener()
    parar.set()
    microfono.detener()
    trabajo.join()
    return 0


def _interfaz(config: Config, app, microfono):
    if config.interfaz == "consola":
        from .consola import Consola

        return Consola(app, microfono, config.atajo_silencio)
    os.environ["QT_SCALE_FACTOR"] = str(config.escala)
    from .simple import VentanaSimple

    return VentanaSimple(app, microfono, config.atajo_silencio, robot=config.robot)


def _cuadros_de(microfono, parar: threading.Event) -> Iterator[np.ndarray]:
    import queue

    while not parar.is_set():
        try:
            yield microfono.cuadros.get(timeout=0.5)
        except queue.Empty:
            continue


def _transcribir_archivo(config: Config, ruta: Path) -> int:
    with wave.open(str(ruta)) as archivo:
        formato = (archivo.getframerate(), archivo.getnchannels(), archivo.getsampwidth())
        if formato != (FRECUENCIA, 1, 2):
            raise ValueError(
                f"{ruta} debe ser WAV de 16 kHz, mono y 16 bits. Conviértelo con: "
                f'ffmpeg -i "{ruta}" -ar 16000 -ac 1 -c:a pcm_s16le salida.wav'
            )
        muestras = np.frombuffer(archivo.readframes(archivo.getnframes()), np.int16)
    audio = muestras.astype(np.float32) / 32768
    audio = np.pad(audio, (0, -len(audio) % MUESTRAS_CUADRO))
    Aplicacion(config, _cargar_oido(config)).ejecutar(audio.reshape(-1, MUESTRAS_CUADRO))
    return 0


def _probar_texto(config: Config, frase: str) -> int:
    """Como si se hubiera dicho `frase`: pasa por modo pasivo/activo, guardia, cerebro y voz."""
    from . import voz_salida

    class SinOido:
        def probabilidad_voz(self, _cuadro):
            return 0.0

    protecciones = {k: v for k, v in _crear_protecciones(config).items() if k == "detector"}
    app = Aplicacion(config, SinOido(), _crear_cerebro(config), voz=voz_salida.crear(config),
                     tiempos=_tiempos(config), **protecciones)
    app._terminar_frase(frase)
    return 0


def _cargar_oido(config: Config):
    from .transcriptor import Transcriptor

    print(f"Cargando {config.modelo.name} (unos segundos)…", flush=True)
    transcriptor = Transcriptor(config)
    print(f"Oído listo: {config.modelo.name} en {transcriptor.dispositivo.description.strip()}")
    return transcriptor


def _comprobar(config: Config) -> int:
    import sounddevice as sd

    from .microfono import candidatos, nombre_de

    fallidos = []
    for indice in candidatos(config.dispositivo):
        try:
            sd.InputStream(device=indice, samplerate=FRECUENCIA, channels=1, dtype="float32").close()
        except sd.PortAudioError:
            fallidos.append(nombre_de(indice))
            continue
        aviso = f" (no abre: {', '.join(fallidos)}; desconéctalo y vuelve a conectarlo)" if fallidos else ""
        print(f"Micrófono: {nombre_de(indice)}{aviso}")
        break
    else:
        raise RuntimeError(f"Ningún micrófono abre: {', '.join(fallidos)}")
    _cargar_oido(config)
    _crear_protecciones(config)
    print(f"Ocultar datos personales al cerebro: {'sí' if config.ofuscar else 'no'}")
    print(f"Cerebro: {_crear_cerebro(config).comprobar()}")
    print(f"Voz de respuesta: {config.voz}. Interfaz: {config.interfaz}.")
    print(f"Modo activo tras responder: {config.activo_s:.0f} s. Detectar llamadas: {'sí' if config.detectar_llamadas else 'no'}. "
          f"Memoria: {'sí' if config.memoria else 'no'}. Clave: {'sí' if config.clave_archivo.is_file() else 'no (--crear-clave)'}.")
    print("Todo listo. No se ha escuchado ni enviado nada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
