"""Dice en voz alta las respuestas del cerebro local y los avisos de seguridad.

- `sistema` (o `windows`): la voz que ya trae el sistema (SAPI en Windows, `say` en Mac, espeak-ng en Linux).
  No ocupa disco ni RAM extra.
- `ninguna`: no habla (con el cerebro de Orca es el propio bot quien habla, según su SOUL.md).
"""

from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

MAXIMO_CARACTERES = 700
_SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# `decir(SONIDO + "aah")` toca sonidos/aah.wav en vez de leerlo (el relleno: la voz de Windows deletrea «aaah»).
# Empieza con un carácter que no se escribe: el texto del bot nunca puede pedir un sonido.
SONIDO = "\x00sonido:"
SONIDOS = Path(__file__).with_name("sonidos")


def sonido(texto: str) -> Path | None:
    """La grabación que pide `texto`, o None si es texto para leer (o el sonido no existe)."""
    if not texto.startswith(SONIDO):
        return None
    nombre = texto[len(SONIDO):]
    ruta = SONIDOS / f"{nombre}.wav"
    return ruta if re.fullmatch(r"\w+", nombre) and ruta.is_file() else None

# El texto entra por la entrada estándar, nunca dentro de la orden: así no puede inyectar código de PowerShell.
_SAPI = (
    "[Console]::InputEncoding = [Text.Encoding]::UTF8;"
    "Add-Type -AssemblyName System.Speech;"
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "$voces = $s.GetInstalledVoices() | Where-Object { $_.Enabled };"
    "$v = $voces | Where-Object { $env:VOZ_NOMBRE -and $_.VoiceInfo.Name -like ('*' + $env:VOZ_NOMBRE + '*') } | Select-Object -First 1;"
    "if (-not $v) { $v = $voces | Where-Object { $_.VoiceInfo.Culture.Name -like 'es*' } | Select-Object -First 1 };"
    "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) };"
    "$s.Rate = [int]$env:VOZ_VELOCIDAD;"
    "$s.Speak([Console]::In.ReadToEnd())"
)
# Mejora 13: el mismo motor, abierto siempre. Una frase por línea; responde «fin» al terminar de decirla.
_SAPI_ABIERTO = (
    _SAPI.removesuffix("$s.Speak([Console]::In.ReadToEnd())")
    + "[Console]::Out.WriteLine('listo'); [Console]::Out.Flush();"
    "while ($null -ne ($l = [Console]::In.ReadLine())) {"
    " try { $s.Speak($l) } catch { }; [Console]::Out.WriteLine('fin'); [Console]::Out.Flush() }"
)
_ESPERA_MAXIMA = 180  # segundos: si la voz se cuelga, se la cierra
ESPERA_A_QUE_TERMINES_S = 30  # tope: un ruido continuo no la deja muda


def _esperar_que_termines(te_oigo, seguir=lambda: True) -> None:
    """No empieza a hablar en medio de una frase tuya: con parlantes el micrófono se pausa y se perdería."""
    fin = time.monotonic() + ESPERA_A_QUE_TERMINES_S
    while te_oigo is not None and te_oigo() and seguir() and time.monotonic() < fin:
        time.sleep(0.05)


def para_decir(texto: str) -> str:
    texto = " ".join(re.sub(r"[*_#`>|]+", " ", texto).split())
    if len(texto) <= MAXIMO_CARACTERES:
        return texto
    corte = texto.rfind(". ", 0, MAXIMO_CARACTERES)
    return texto[: corte + 1 if corte > 0 else MAXIMO_CARACTERES]


class SinVoz:
    def decir(self, texto: str) -> None:
        pass


class _Proceso:
    """Dice el texto con un programa externo y permite cortarlo a mitad (`callar`)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._proceso: subprocess.Popen | None = None

    def _correr(self, orden: list[str], texto: str, **opciones) -> None:
        with self._lock:
            proceso = self._proceso = subprocess.Popen(
                orden, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **opciones
            )
        try:
            proceso.communicate(texto.encode("utf-8"), timeout=180)
        except subprocess.TimeoutExpired:
            proceso.kill()
            proceso.wait()
        finally:
            with self._lock:
                self._proceso = None

    def callar(self) -> None:
        with self._lock:
            if self._proceso is not None and self._proceso.poll() is None:
                self._proceso.kill()

    def _tocar_comando(self, ruta: Path) -> None:
        """Mac y Linux: el reproductor que traiga el sistema. Sin ninguno, el ruido no suena (no es grave)."""
        for programa in ("afplay", "paplay", "aplay"):
            if shutil.which(programa):
                self._correr([programa, str(ruta)], "")
                return


class VozWindows(_Proceso):
    def __init__(self, nombre: str = "", velocidad: int = 0):
        super().__init__()
        self._entorno = os.environ | {"VOZ_NOMBRE": nombre, "VOZ_VELOCIDAD": str(max(-10, min(10, velocidad)))}
        self._cortar = threading.Event()
        # Mejora 13: motor abierto (sin `abrir()`, cada frase abre PowerShell: ~0,5 s más por frase).
        self._usar_abierto = False
        self._abierto: subprocess.Popen | None = None
        self._abriendo = threading.Lock()
        self._diciendo_abierto = False
        self._callados = 0

    def abrir(self) -> None:
        """Deja la voz de Windows cargada, en segundo plano: la primera frase ya no espera a PowerShell."""
        self._usar_abierto = True
        threading.Thread(target=self._motor, name="voz-abrir", daemon=True).start()

    def _motor(self) -> subprocess.Popen | None:
        with self._abriendo:
            motor = self._abierto
            if motor is not None and motor.poll() is None:
                return motor
            try:
                motor = subprocess.Popen(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SAPI_ABIERTO], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self._entorno, creationflags=_SIN_VENTANA,
                )
                if motor.stdout.readline().strip() != b"listo":
                    motor.kill()
                    motor = None
            except OSError:
                motor = None
            self._abierto = motor
            return motor

    def _decir_abierto(self, texto: str) -> bool:
        """True si lo dijo (o lo callaron); False si el motor abierto no anda: entonces se usa el de siempre."""
        motor = self._motor()
        if motor is None:
            return False
        callados = self._callados
        vigia = threading.Timer(_ESPERA_MAXIMA, motor.kill)
        vigia.daemon = True
        vigia.start()
        try:
            self._diciendo_abierto = True
            motor.stdin.write(texto.encode("utf-8") + b"\n")  # para_decir ya quitó los saltos de línea
            motor.stdin.flush()
            respuesta = motor.stdout.readline()
        except (OSError, ValueError):
            respuesta = b""
        finally:
            self._diciendo_abierto = False
            vigia.cancel()
        if respuesta.strip() == b"fin":
            return True
        threading.Thread(target=self._motor, name="voz-abrir", daemon=True).start()  # murió: otro, para la próxima
        return self._callados != callados

    def callar(self) -> None:
        super().callar()
        self._cortar.set()
        motor = self._abierto
        if self._diciendo_abierto and motor is not None and motor.poll() is None:
            self._callados += 1
            motor.kill()  # Speak no se puede cortar desde afuera: se cierra y _decir_abierto abre otro

    def _tocar(self, ruta: Path) -> None:
        """Sin PowerShell: suena al instante. En segundo plano y esperando, para que «para» lo corte."""
        import winsound

        with wave.open(str(ruta)) as archivo:
            segundos = archivo.getnframes() / archivo.getframerate()
        self._cortar.clear()
        winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        if self._cortar.wait(segundos + 0.05):
            winsound.PlaySound(None, 0)

    def decir(self, texto: str) -> None:
        if (ruta := sonido(texto)) is not None:
            self._tocar(ruta)
            return
        if texto.startswith(SONIDO):
            return
        texto = para_decir(texto)
        if not texto or (self._usar_abierto and self._decir_abierto(texto)):
            return
        self._correr(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SAPI], texto,
                     env=self._entorno, creationflags=_SIN_VENTANA)

    def cerrar(self) -> None:
        self._usar_abierto = False
        motor = self._abierto
        if motor is not None and motor.poll() is None:
            try:
                motor.stdin.close()  # el bucle de PowerShell termina solo
                motor.wait(2)
            except (OSError, subprocess.TimeoutExpired):
                motor.kill()


class VozComando(_Proceso):
    """Mac (`say`) y Linux (`espeak-ng` o `spd-say`): la voz que ya trae el sistema. El texto va por stdin."""

    def __init__(self, nombre: str = "", velocidad: int = 0):
        super().__init__()
        palabras = 175 + 15 * max(-10, min(10, velocidad))
        if sys.platform == "darwin":
            self._orden = ["say", "-r", str(palabras), *(["-v", nombre] if nombre else []), "-f", "-"]
        elif shutil.which("espeak-ng"):
            self._orden = ["espeak-ng", "-v", nombre or "es", "-s", str(palabras), "--stdin"]
        elif shutil.which("spd-say"):
            self._orden = ["spd-say", "-w", "-l", "es", "-e"]
        else:
            raise RuntimeError("No hay voz del sistema: instala espeak-ng (sudo apt install espeak-ng) o usa [voz] motor = \"ninguna\".")

    def decir(self, texto: str) -> None:
        if (ruta := sonido(texto)) is not None:
            self._tocar_comando(ruta)
            return
        if texto.startswith(SONIDO):
            return
        texto = para_decir(texto)
        if texto:
            self._correr(self._orden, texto)


def crear(config):
    if config.voz in ("windows", "sistema"):
        if sys.platform == "win32":
            voz = VozWindows(config.voz_nombre, config.voz_velocidad)
            voz.abrir()
            return voz
        return VozComando(config.voz_nombre, config.voz_velocidad)
    return SinVoz()


class Interrumpible:
    """Con [voz] interrumpir = true: habla en otro hilo, frase por frase, sin frenar la escucha.

    - Con auriculares: el micrófono sigue escuchando mientras habla, para poder cortarla («NOMBRE» o «para»).
    - Con parlantes: el micrófono se pausa mientras habla (si no, se oiría a sí misma y se cortaría sola).
    El botón de la ventanita (o [voz] auriculares en config.toml) elige uno u otro.
    `callar()` corta lo que está diciendo y descarta lo que esperaba turno.
    """

    def __init__(self, voz, microfono=None, auriculares: bool = False, preferencias: Path | None = None):
        self._voz, self._microfono, self._preferencias = voz, microfono, preferencias
        self._lock = threading.Lock()
        self._cola: queue.SimpleQueue[tuple[int, str, object]] = queue.SimpleQueue()
        self._turno = 0
        self._pendientes = 0
        self.diciendo = ""  # lo que suena ahora: si se oye el nombre ahí, es su propio eco
        self.callo_en = 0.0  # time.monotonic() del final de la última frase dicha
        self.te_oigo = None  # lo pone la aplicación: ¿hay una frase tuya a medias?
        self.auriculares = _leer_auriculares(preferencias, auriculares)
        threading.Thread(target=self._hablar, name="voz", daemon=True).start()

    @property
    def hablando(self) -> bool:
        return self._pendientes > 0

    @property
    def escucha_mientras_habla(self) -> bool:
        return self.auriculares

    def alternar_auriculares(self) -> None:
        self.auriculares = not self.auriculares
        if self._preferencias is not None:
            try:
                self._preferencias.parent.mkdir(parents=True, exist_ok=True)
                self._preferencias.write_text(json.dumps({"auriculares": self.auriculares}), encoding="utf-8")
            except OSError as error:
                print(f"[voz] no pude guardar la preferencia de auriculares: {error}", flush=True)

    def decir(self, texto: str, al_empezar=None) -> None:
        """`al_empezar(sono)`: se llama cuando le toca sonar, o con False si la callaron antes (tiempos.py)."""
        with self._lock:
            self._pendientes += 1
            self._cola.put((self._turno, texto, al_empezar))

    def callar(self) -> None:
        with self._lock:
            self._turno += 1
        if hasattr(self._voz, "callar"):
            self._voz.callar()

    def _hablar(self) -> None:
        while True:
            turno, texto, al_empezar = self._cola.get()
            pausa = self._microfono is not None and not self.auriculares
            try:
                _esperar_que_termines(self.te_oigo, lambda: turno == self._turno)
                if turno == self._turno:
                    self.diciendo = texto
                    if pausa:
                        self._microfono.pausado = True
                    if al_empezar is not None:
                        al_empezar(True)
                    self._voz.decir(texto)
                elif al_empezar is not None:
                    al_empezar(False)  # la callaron antes de que le tocara: no sonó
            except Exception as error:  # sin voz se sigue escuchando
                print(f"[voz] no pude hablar: {error}", flush=True)
            finally:
                self.diciendo = ""
                self.callo_en = time.monotonic()
                with self._lock:
                    self._pendientes -= 1
                    if pausa and self._microfono is not None:
                        self._microfono.pausado = False


def _leer_auriculares(preferencias: Path | None, defecto: bool) -> bool:
    """La última elección del botón (registros/preferencias.json) gana sobre config.toml."""
    if preferencias is None or not preferencias.is_file():
        return defecto
    try:
        return bool(json.loads(preferencias.read_text(encoding="utf-8")).get("auriculares", defecto))
    except (ValueError, OSError, AttributeError):
        return defecto


class ConMicrofonoPausado:
    """Con [voz] interrumpir = false: mientras habla, el micrófono no escucha; así no se oye a sí mismo."""

    def __init__(self, voz, microfono):
        self._voz, self._microfono = voz, microfono
        self.te_oigo = None

    def decir(self, texto: str) -> None:
        _esperar_que_termines(self.te_oigo)
        self._microfono.pausado = True
        try:
            self._voz.decir(texto)
        finally:
            self._microfono.pausado = False
