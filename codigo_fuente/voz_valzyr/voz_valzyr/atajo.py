"""Atajo de teclado global con RegisterHotKey: Windows solo nos avisa de esa combinación."""

from __future__ import annotations

import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes

_MODIFICADORES = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}
_SIN_REPETICION = 0x4000
_WM_HOTKEY = 0x0312
_TECLAS = {"pausa": 0x13, "espacio": 0x20, "insert": 0x2D} | {f"f{n}": 0x6F + n for n in range(1, 25)}


def interpretar(atajo: str) -> tuple[int, int]:
    """«ctrl+alt+m» -> (modificadores, código de tecla)."""
    *modificadores, tecla = (parte.strip().lower() for parte in atajo.split("+"))
    if len(tecla) == 1 and tecla.isascii() and tecla.isalnum():
        codigo = ord(tecla.upper())
        if not modificadores:
            raise ValueError(f"El atajo «{atajo}» necesita ctrl, alt, shift o win.")
    elif tecla in _TECLAS:
        codigo = _TECLAS[tecla]
    else:
        raise ValueError(f"Tecla no reconocida en el atajo «{atajo}».")
    try:
        mascara = sum(_MODIFICADORES[m] for m in set(modificadores))
    except KeyError as error:
        raise ValueError(f"Modificador no reconocido en el atajo «{atajo}»: {error}") from None
    return mascara, codigo


def registrar(atajo: str, accion: Callable[[], None]) -> None:
    """Registra el atajo y llama a `accion` en cada pulsación. Falla si ya está ocupado."""
    modificadores, tecla = interpretar(atajo)
    listo = threading.Event()
    registrado = False

    def bucle() -> None:
        nonlocal registrado
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        registrado = bool(user32.RegisterHotKey(None, 1, modificadores | _SIN_REPETICION, tecla))
        listo.set()
        mensaje = wintypes.MSG()
        while registrado and user32.GetMessageW(ctypes.byref(mensaje), None, 0, 0) > 0:
            if mensaje.message == _WM_HOTKEY:
                accion()

    threading.Thread(target=bucle, name="atajo", daemon=True).start()
    listo.wait()
    if not registrado:
        raise RuntimeError(
            f"El atajo {atajo} ya está en uso. O Voz VALZYR ya está abierto, o lo usa otro "
            "programa: en ese caso cambia atajo_silencio en config.toml."
        )
