"""Volumen de la salida de audio del sistema, sin librerías extra.

Windows: IAudioEndpointVolume del dispositivo de salida por defecto (ctypes). macOS: osascript. Linux: pactl.
`leer()` da (nivel 0-100, silenciado) o None; `poner()` devuelve False si no se pudo.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys


def leer() -> tuple[int, bool] | None:
    try:
        if sys.platform == "win32":
            return _windows(None, None)
        if sys.platform == "darwin":
            nivel = _correr(["osascript", "-e", "output volume of (get volume settings)"])
            mudo = _correr(["osascript", "-e", "output muted of (get volume settings)"])
            return (int(nivel), mudo.strip() == "true") if nivel and nivel.strip().isdigit() else None
        if shutil.which("pactl"):
            nivel = re.search(r"(\d+)%", _correr(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]) or "")
            mudo = "yes" in (_correr(["pactl", "get-sink-mute", "@DEFAULT_SINK@"]) or "")
            return (int(nivel.group(1)), mudo) if nivel else None
    except (OSError, ValueError):
        pass
    return None


def poner(nivel: int | None = None, mudo: bool | None = None) -> bool:
    if nivel is not None:
        nivel = max(0, min(100, int(nivel)))
    try:
        if sys.platform == "win32":
            return _windows(nivel, mudo) is not None
        if sys.platform == "darwin":
            ordenes = ([f"set volume output volume {nivel}"] if nivel is not None else []) + \
                      ([f"set volume output muted {'true' if mudo else 'false'}"] if mudo is not None else [])
            return all(_correr(["osascript", "-e", o]) is not None for o in ordenes)
        if shutil.which("pactl"):
            ordenes = ([["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{nivel}%"]] if nivel is not None else []) + \
                      ([["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if mudo else "0"]] if mudo is not None else [])
            return all(_correr(o) is not None for o in ordenes)
    except (OSError, ValueError):
        pass
    return False


def _correr(orden: list[str]) -> str | None:
    hecho = subprocess.run(orden, capture_output=True, text=True, timeout=5)
    return hecho.stdout if hecho.returncode == 0 else None


def _windows(nivel: int | None, mudo: bool | None) -> tuple[int, bool]:
    """Cambia lo pedido (si algo) y devuelve el estado final."""
    import ctypes
    from ctypes import POINTER, byref, c_float, c_uint, c_void_p, wintypes

    ole32 = ctypes.OleDLL("ole32")

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

        def __init__(self, texto):
            super().__init__()
            ole32.CLSIDFromString(ctypes.c_wchar_p("{" + texto + "}"), byref(self))

    def metodo(objeto, indice, *tipos):
        tabla = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *tipos)(tabla[indice])

    def soltar(objeto):
        if objeto:
            tabla = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
            ctypes.WINFUNCTYPE(c_uint, c_void_p)(tabla[2])(objeto)

    try:
        ole32.CoInitializeEx(None, 0)
    except OSError:
        pass  # ya iniciado en este hilo
    abiertos: list[c_void_p] = []
    try:
        enumerador, dispositivo, control = c_void_p(), c_void_p(), c_void_p()
        ole32.CoCreateInstance(byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                               byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), byref(enumerador))
        abiertos.append(enumerador)
        metodo(enumerador, 4, c_uint, c_uint, POINTER(c_void_p))(enumerador, 0, 1, byref(dispositivo))  # eRender, eMultimedia
        abiertos.append(dispositivo)
        metodo(dispositivo, 3, POINTER(GUID), wintypes.DWORD, c_void_p, POINTER(c_void_p))(
            dispositivo, byref(GUID("5CDF2C82-841E-4546-9722-0CF74078229A")), 23, None, byref(control))
        abiertos.append(control)
        if nivel is not None:
            metodo(control, 7, c_float, c_void_p)(control, nivel / 100, None)  # SetMasterVolumeLevelScalar
        if mudo is not None:
            metodo(control, 14, wintypes.BOOL, c_void_p)(control, mudo, None)  # SetMute
        actual, silenciado = c_float(), wintypes.BOOL()
        metodo(control, 9, POINTER(c_float))(control, byref(actual))  # GetMasterVolumeLevelScalar
        metodo(control, 15, POINTER(wintypes.BOOL))(control, byref(silenciado))  # GetMute
        return round(actual.value * 100), bool(silenciado.value)
    finally:
        for objeto in reversed(abiertos):
            soltar(objeto)
