from __future__ import annotations

import argparse
import os
import sys
import threading
import wave
from collections.abc import Iterator
from pathlib import Path

import numpy as np

from . import atajo
from .aplicacion import Aplicacion
from .config import Config, cargar
from .entrega import EntregaOrca, ErrorEntrega
from .segmentador import FRECUENCIA, MUESTRAS_CUADRO


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        salida.reconfigure(encoding="utf-8", errors="replace")
    opciones = _leer_opciones()
    try:
        config = cargar()
        if opciones.comprobar:
            return _comprobar(config)
        if opciones.archivo:
            return _transcribir_archivo(config, opciones.archivo)
        return _escuchar(config, opciones.enviar)
    except (ErrorEntrega, RuntimeError, ValueError, OSError) as error:
        print(f"\nNo se puede continuar: {error}", file=sys.stderr)
        return 1


def _leer_opciones() -> argparse.Namespace:
    lector = argparse.ArgumentParser(
        prog="voz.cmd",
        description="Escucha el micrófono sin parar, transcribe en local y se lo pasa a VALZYR en Orca. "
        "Sin opciones arranca en modo prueba: muestra y registra el texto, pero no envía nada.",
    )
    grupo = lector.add_mutually_exclusive_group()
    grupo.add_argument("--enviar", action="store_true", help="entrega cada frase en el chat de VALZYR")
    grupo.add_argument("--archivo", type=Path, metavar="WAV", help="transcribe un WAV de 16 kHz mono (nunca envía)")
    grupo.add_argument("--comprobar", action="store_true", help="revisa modelo, micrófono y chat, sin escuchar ni enviar")
    return lector.parse_args()


def _escuchar(config: Config, enviar: bool) -> int:
    from .microfono import Microfono
    from .ventana import Ventana

    microfono = Microfono(config.dispositivo, config.empezar_silenciado)

    def alternar() -> None:
        microfono.alternar_silencio()
        print("— micrófono " + ("SILENCIADO" if microfono.silenciado else "ACTIVO"), flush=True)

    atajo.registrar(config.atajo_silencio, alternar)  # también impide abrir la aplicación dos veces
    entrega = None
    if enviar:
        entrega = EntregaOrca(config.sesion, config.titulo, config.ejecutable)
        print(f"Destino comprobado: {entrega.comprobar()}")
    transcriptor = _cargar_whisper(config)
    app = Aplicacion(config, transcriptor, entrega)

    microfono.iniciar()
    parar = threading.Event()
    trabajo = threading.Thread(target=app.ejecutar, args=(_cuadros_de(microfono, parar),), name="escucha")
    trabajo.start()
    if config.exigir_nombre:
        print(f"Solo cuenta lo que empiece por «{config.titulo}»; lo demás se ignora y no se guarda.")
    print(
        f"{'ENVÍA A VALZYR' if enviar else 'MODO PRUEBA: no se envía nada'}. "
        f"Silenciar o activar: {config.atajo_silencio}. Para salir, pulsa la ✕ del holograma.\n",
        flush=True,
    )
    try:
        os.environ["QT_SCALE_FACTOR"] = str(config.escala)  # agranda holograma y panel
        Ventana(app, microfono, config.atajo_silencio, config.tamano_ventana, config.cabeza).mostrar()
    except KeyboardInterrupt:
        pass
    app.cerrar()
    parar.set()
    microfono.detener()
    trabajo.join()
    return 0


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
    Aplicacion(config, _cargar_whisper(config)).ejecutar(audio.reshape(-1, MUESTRAS_CUADRO))
    return 0


def _cargar_whisper(config: Config):
    from .transcriptor import Transcriptor

    print("Cargando Whisper (unos segundos)…", flush=True)
    transcriptor = Transcriptor(config)
    print(f"Whisper listo: {config.modelo.name} en {transcriptor.gpu.description}")
    return transcriptor


def _comprobar(config: Config) -> int:
    import sounddevice as sd

    from .microfono import elegir_dispositivo

    indice = elegir_dispositivo(config.dispositivo)
    sd.check_input_settings(device=indice, samplerate=FRECUENCIA, channels=1, dtype="float32")
    print(f"Micrófono: {sd.query_devices(indice, 'input')['name']}")
    _cargar_whisper(config)
    print(f"Orca: {EntregaOrca(config.sesion, config.titulo, config.ejecutable).comprobar()}")
    print("Todo listo. No se ha escuchado ni enviado nada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
