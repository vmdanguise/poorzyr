"""Entrega del texto en el chat de VALZYR con `orca agent send`.

Orca admite ese envío como mensaje de la persona (igual que si lo escribiera en el chat),
no como correo entre agentes. Va a una sesión concreta por su ID: no usa el foco, el
portapapeles ni el teclado, así que el texto no puede acabar en otra aplicación.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .texto import partir

# Windows admite 32.767 caracteres por línea de comandos, contando los que se escapan.
MAXIMO_CARACTERES = 15_000


class ErrorEntrega(Exception):
    """El mensaje no se entregó, o no se puede saber si llegó."""


def buscar_orca(configurado: str) -> str:
    candidatos = [
        configurado,
        os.environ.get("ORCA_CLI_COMMAND", ""),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe"),
        shutil.which("orca.exe") or "",
    ]
    for candidato in candidatos:
        if candidato and Path(candidato).is_file():
            return candidato
    raise ErrorEntrega("No encuentro orca.exe; pon su ruta en config.toml, [orca] ejecutable.")


class EntregaOrca:
    def __init__(self, sesion: str, titulo: str, ejecutable: str):
        self.sesion = sesion
        self.titulo = titulo
        self._orca = buscar_orca(ejecutable)

    def comprobar(self) -> str:
        """Verifica, sin enviar nada, que la sesión existe, es un chat y se llama como debe."""
        datos = self._llamar("agent", "show", self.sesion)
        if not datos.get("ok"):
            raise ErrorEntrega(_mensaje(datos))
        resultado = datos["result"]
        titulos = {lugar.get("title") for lugar in resultado["places"]}
        if resultado["kind"] != "chat" or titulos != {self.titulo}:
            raise ErrorEntrega(
                f"La sesión {self.sesion} no es el chat «{self.titulo}» abierto en Orca "
                f"(tipo {resultado['kind']}, títulos {sorted(map(str, titulos)) or 'ninguno'})."
            )
        return f"chat «{self.titulo}» ({self.sesion})"

    def entregar(self, texto: str) -> None:
        for parte in partir(texto, MAXIMO_CARACTERES):
            self._enviar(parte)

    def _enviar(self, texto: str) -> None:
        # `--text=` y no `--text `: así un texto que empiece por guiones no se lee como opción.
        orden = ["agent", "send", self.sesion, f"--text={texto}"]
        datos = self._llamar(*orden)
        if not datos.get("ok"):
            peticion = _id_para_reintentar(datos)
            if peticion:
                # Respuesta perdida: este reintento solo consulta el envío anterior, nunca duplica.
                datos = self._llamar(*orden, "--retry-request", peticion)
        if not datos.get("ok"):
            raise ErrorEntrega(_mensaje(datos))
        if datos["result"].get("status") != "accepted":
            raise ErrorEntrega(f"Orca no aceptó el mensaje: {datos['result']}")

    def _llamar(self, *argumentos: str) -> dict:
        try:
            proceso = subprocess.run(
                [self._orca, *argumentos, "--json"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            raise ErrorEntrega("Orca no respondió en 60 s; puede que el mensaje sí llegara.") from error
        except OSError as error:
            raise ErrorEntrega(f"No pude ejecutar orca.exe: {error}") from error
        try:
            return json.loads(proceso.stdout)
        except json.JSONDecodeError as error:
            detalle = (proceso.stderr or proceso.stdout).strip()[:300]
            raise ErrorEntrega(f"Respuesta inesperada de Orca: {detalle or 'vacía'}") from error


def _mensaje(datos: dict) -> str:
    error = datos.get("error") or {}
    return f"{error.get('code', 'error')}: {error.get('message', 'sin detalle')}"


def _id_para_reintentar(datos: dict) -> str | None:
    error = datos.get("error") or {}
    if error.get("code") not in ("runtime_timeout", "runtime_unavailable", "operation_unknown"):
        return None
    detalle = error.get("data")
    return detalle.get("orchestrationRequestId") if isinstance(detalle, dict) else None
