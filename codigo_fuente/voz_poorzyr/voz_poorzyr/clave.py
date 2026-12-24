"""Clave de administración: sin ella, el asistente no ejecuta pedidos.

En disco queda solo una huella (scrypt con sal), nunca la clave. Cinco errores seguidos obligan a esperar
un minuto. El permiso se pierde al bloquear la pantalla o tras unos minutos sin pedidos.
"""

from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

MINIMO = 6
INTENTOS = 5
CASTIGO_S = 60.0
_N, _R, _P = 2**14, 8, 1


def normalizar(clave: str) -> str:
    """Como la dice el oído: sin mayúsculas, tildes ni signos («Mate, Amargo!» = «mate amargo»)."""
    from .guardia import normalizar as limpiar

    return " ".join(re.sub(r"[^\w\s]", " ", limpiar(clave)).split())


def _huella(clave: str, sal: bytes, n: int = _N, r: int = _R, p: int = _P) -> bytes:
    return hashlib.scrypt(normalizar(clave).encode("utf-8"), salt=sal, n=n, r=r, p=p, maxmem=64 * 1024 * 1024, dklen=32)


def guardar(ruta: Path, clave: str) -> None:
    if len(normalizar(clave)) < MINIMO:
        raise ValueError(f"La clave debe tener al menos {MINIMO} caracteres.")
    sal = secrets.token_bytes(16)
    datos = {"sal": sal.hex(), "huella": _huella(clave, sal).hex(), "n": _N, "r": _R, "p": _P,
             "usuario": os.environ.get("USERNAME") or os.environ.get("USER", "")}
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos), encoding="utf-8")


def crear(ruta: Path) -> None:
    """--crear-clave: se escribe dos veces en la terminal, sin verse.

    Para desbloquear sin teclado se dice «NOMBRE, clave …»: conviene que sean palabras fáciles de oír
    (p. ej. «mate amargo siete»), no símbolos. Mayúsculas, tildes y signos no cuentan.
    """
    primera = getpass.getpass(f"Clave nueva (mínimo {MINIMO} letras; mejor palabras, se puede decir en voz): ")
    if getpass.getpass("Repetila: ") != primera:
        raise ValueError("Las dos claves no coinciden. No se guardó nada.")
    guardar(ruta, primera)
    print(f"Clave guardada (solo su huella) en {ruta}. Al arrancar se pide una vez.")


class Candado:
    """`bloqueado` es True hasta poner la clave; vuelve a True al bloquear la pantalla o tras `caduca_min`."""

    def __init__(self, ruta: Path, caduca_min: float = 10.0, reloj=time.monotonic):
        self._datos = json.loads(ruta.read_text(encoding="utf-8"))
        self._caduca_s = max(0.0, caduca_min) * 60
        self._reloj = reloj
        self._abierto_hasta: float | None = None
        self._fallos = 0
        self._espera_hasta = 0.0
        self.motivo = "falta la clave"

    @property
    def bloqueado(self) -> bool:
        if self._abierto_hasta is None:
            return True
        if self._caduca_s and self._reloj() > self._abierto_hasta:
            self.cerrar(f"pasaron {self._caduca_s / 60:.0f} minutos sin pedidos")
            return True
        return False

    def abrir(self, clave: str) -> str:
        """Devuelve un mensaje para mostrar; si es correcta, desbloquea."""
        ahora = self._reloj()
        if ahora < self._espera_hasta:
            return f"Demasiados errores: esperá {self._espera_hasta - ahora:.0f} s."
        d = self._datos
        correcta = hmac.compare_digest(_huella(clave, bytes.fromhex(d["sal"]), d["n"], d["r"], d["p"]).hex(), d["huella"])
        if not correcta:
            self._fallos += 1
            if self._fallos >= INTENTOS:
                self._fallos, self._espera_hasta = 0, ahora + CASTIGO_S
                return "Clave incorrecta. Cinco errores: esperá un minuto."
            return f"Clave incorrecta ({INTENTOS - self._fallos} intentos antes de esperar)."
        self._fallos = 0
        self._abierto_hasta = ahora + self._caduca_s
        return "Desbloqueado."

    def usar(self) -> None:
        """Cada pedido atendido renueva el plazo."""
        if self._abierto_hasta is not None:
            self._abierto_hasta = self._reloj() + self._caduca_s

    def cerrar(self, motivo: str) -> None:
        if self._abierto_hasta is not None:
            print(f"[clave] bloqueado: {motivo}", flush=True)
        self._abierto_hasta = None
        self.motivo = motivo
