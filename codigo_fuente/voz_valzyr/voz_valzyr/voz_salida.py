"""Dice en voz alta las respuestas del cerebro local y los avisos de seguridad.

- `windows`: la voz que ya trae Windows (SAPI). No ocupa disco ni RAM extra: la opción de POORZYR.
- `supertonic`: la voz neuronal de VALZYR (tts_natural), más natural y más pesada.
- `ninguna`: no habla (con el cerebro de Orca es el propio bot quien habla, según su SOUL.md).
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

MAXIMO_CARACTERES = 500
_SIN_VENTANA = getattr(subprocess, "CREATE_NO_WINDOW", 0)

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


def para_decir(texto: str) -> str:
    texto = " ".join(re.sub(r"[*_#`>|]+", " ", texto).split())
    if len(texto) <= MAXIMO_CARACTERES:
        return texto
    corte = texto.rfind(". ", 0, MAXIMO_CARACTERES)
    return texto[: corte + 1 if corte > 0 else MAXIMO_CARACTERES]


class SinVoz:
    def decir(self, texto: str) -> None:
        pass


class VozWindows:
    def __init__(self, nombre: str = "", velocidad: int = 0):
        self._entorno = os.environ | {"VOZ_NOMBRE": nombre, "VOZ_VELOCIDAD": str(max(-10, min(10, velocidad)))}

    def decir(self, texto: str) -> None:
        texto = para_decir(texto)
        if texto:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SAPI],
                input=texto.encode("utf-8"), env=self._entorno, capture_output=True,
                timeout=180, creationflags=_SIN_VENTANA,
            )


class VozSupertonic:
    def __init__(self, carpeta: Path):
        self._python = carpeta / "venv" / "Scripts" / "python.exe"
        self._guion = carpeta / "hablar.py"
        if not self._python.is_file():
            raise FileNotFoundError(f"No encuentro la voz Supertonic en {carpeta} (falta venv). Revisa [voz] carpeta.")

    def decir(self, texto: str) -> None:
        texto = para_decir(texto)
        if texto:
            subprocess.run(
                [str(self._python), str(self._guion), texto],
                capture_output=True, timeout=180, creationflags=_SIN_VENTANA,
            )


def crear(config):
    if config.voz == "windows":
        return VozWindows(config.voz_nombre, config.voz_velocidad)
    if config.voz == "supertonic":
        return VozSupertonic(config.voz_carpeta)
    return SinVoz()


class ConMicrofonoPausado:
    """Mientras habla, el micrófono no escucha: así no se oye a sí mismo."""

    def __init__(self, voz, microfono):
        self._voz, self._microfono = voz, microfono

    def decir(self, texto: str) -> None:
        self._microfono.pausado = True
        try:
            self._voz.decir(texto)
        finally:
            self._microfono.pausado = False
