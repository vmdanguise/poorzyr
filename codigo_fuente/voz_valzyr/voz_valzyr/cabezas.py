"""Las cabezas que puede tener el holograma: sus partículas, sus líneas y dónde van los ojos y la boca."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import figuras


@dataclass(frozen=True)
class Ojos:
    x: float  # separación del centro
    y: float
    ancho: float  # medio ancho y medio alto del ojo abierto
    alto: float
    ancho_atento: float
    alto_atento: float
    redondez: float  # 1 = elipse; menos, más cuadrado
    grosor: float = 1.0  # de la sonrisa y del ojo cerrado


@dataclass(frozen=True)
class Boca:
    y: float
    medio_ancho: float
    amplitud: float


@dataclass(frozen=True, eq=False)
class Visibilidad:
    """Qué puntos se ven y cuáles tapa otra parte de la cabeza, calculado de antemano para unos cuantos giros."""

    guinadas: np.ndarray
    cabeceos: np.ndarray
    tabla: np.ndarray  # (guiñadas, cabeceos, puntos), 0 o 1

    def en(self, guinada: float, cabeceo: float) -> np.ndarray:
        """Interpola entre los giros vecinos, para que nada aparezca de golpe."""
        total = np.float32(0)
        for i, a in self._vecinos(self.guinadas, guinada):
            for j, b in self._vecinos(self.cabeceos, cabeceo):
                total = total + self.tabla[i, j] * np.float32(a * b)
        return total

    @staticmethod
    def _vecinos(valores: np.ndarray, valor: float) -> tuple[tuple[int, float], tuple[int, float]]:
        sitio = float(np.interp(valor, valores, np.arange(len(valores))))
        i = min(int(sitio), len(valores) - 2)
        return (i, 1 - (sitio - i)), (i + 1, sitio - i)


@dataclass(frozen=True, eq=False)
class Relieve:
    """Lo que solo tiene una cabeza sacada de una malla: sabe qué parte mira hacia delante y qué parte no se ve."""

    normales: np.ndarray  # de cada partícula
    marca: np.ndarray  # 0 = superficie lisa, 1 = arista
    vista: Visibilidad
    lineas: np.ndarray  # puntos de todas las líneas, seguidos
    lineas_normales: np.ndarray
    lineas_fuerza: np.ndarray
    lineas_vista: Visibilidad
    cortes: np.ndarray  # índices donde una línea acaba y empieza la siguiente
    casco: np.ndarray  # envolvente convexa: su silueta se calcula según el giro
    piezas: tuple[np.ndarray, ...]  # ídem de los discos y pernos de los lados
    cuernos: tuple  # (base, punta, radio de la base, radio de la punta)


@dataclass(frozen=True, eq=False)
class Cabeza:
    puntos: np.ndarray
    visor: np.ndarray
    en_cara: Callable  # (x, y) -> puntos sobre la superficie donde van los ojos y la boca
    ojos: Ojos
    boca: Boca
    armazon: list[np.ndarray]
    distancia: float = 4.2  # desde dónde se mira: más cerca, más perspectiva
    relieve: Relieve | None = None


def _robot() -> Cabeza:
    return Cabeza(
        puntos=figuras.robot(),
        visor=figuras.contorno_visor(60),
        en_cara=figuras.en_cara,
        ojos=Ojos(0.28, 0.26, 0.115, 0.115, 0.125, 0.155, redondez=0.7),
        boca=Boca(-0.42, 0.32, 0.17),
        armazon=figuras.armazon(),
    )


# Fuerza de cada línea de la mascota; las que no están aquí, 1. «cristal» es el visor y se dibuja aparte.
_FUERZA = {"emblema": 0.55, "radio": 0.45, "circulo": 0.7, "llanta": 0.8, "mejilla": 0.7, "sien": 0.5, "nuca": 0.5, "espalda": 0.5}


def _mascota() -> Cabeza:
    """La mascota de Orca, sacada de su malla con herramientas/extraer_mascota.py."""
    with np.load(Path(__file__).with_name("mascota.npz")) as datos:
        d = {nombre: datos[nombre] for nombre in datos}
    nombres, cortes = d["nombres"].tolist(), np.r_[0, d["largos"].cumsum()]
    trazo = {n: slice(a, b) for n, a, b in zip(nombres, cortes, cortes[1:])}

    c0, cxx, cy, cyy, cxxy, cx4 = d["curva_cristal"].astype(float).tolist()

    def en_cara(x, y) -> np.ndarray:
        x, y = (v.ravel() for v in np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float)))
        xx = x * x
        return np.column_stack([x, y, c0 + cxx * xx + cy * y + cyy * y * y + cxxy * xx * y + cx4 * xx * xx + 0.02])

    def a_la_vista(campo: str, cuantos: int, elegidos=slice(None)) -> Visibilidad:
        tabla = np.unpackbits(d[campo], axis=1, count=cuantos)[:, elegidos].astype(np.float32)
        return Visibilidad(d["guinadas"], d["cabeceos"], tabla.reshape(len(d["guinadas"]), len(d["cabeceos"]), -1))

    lineas = [n for n in nombres if n != "cristal"]
    indices = np.concatenate([np.arange(len(d["trazos"]))[trazo[n]] for n in lineas])
    fuerza = [_FUERZA.get(n.removesuffix("_reflejo").rstrip("0123456789"), 1.0) for n in lineas]
    largos = [trazo[n].stop - trazo[n].start for n in lineas]
    return Cabeza(
        puntos=d["puntos"],
        visor=d["trazos"][trazo["cristal"]],
        en_cara=en_cara,
        ojos=Ojos(0.428, -0.232, 0.183, 0.203, 0.205, 0.245, redondez=1.0, grosor=1.35),
        boca=Boca(-0.60, 0.30, 0.15),
        armazon=[],
        distancia=8.0,
        relieve=Relieve(
            normales=d["normales"] / np.float32(127),
            marca=d["relieve"] / np.float32(255),
            vista=a_la_vista("puntos_a_la_vista", len(d["puntos"])),
            lineas=d["trazos"][indices],
            lineas_normales=d["trazos_normales"][indices] / np.float32(127),
            lineas_fuerza=np.repeat(fuerza, largos).astype(np.float32),
            lineas_vista=a_la_vista("trazos_a_la_vista", len(d["trazos"]), indices),
            cortes=np.cumsum(largos)[:-1],
            casco=d["casco"],
            piezas=tuple(d[pieza] * np.float32([s, 1, 1]) for pieza in ("disco", "perno") for s in (-1, 1)),
            # Algo más largos y adelantados que en la malla: en pequeño, y al girar, el casco los taparía.
            cuernos=tuple(
                (np.array([s * 0.66, 0.68, -0.35]), np.array([s * 0.81, 1.17, -0.38]), 0.085, 0.055) for s in (-1, 1)
            ),
        ),
    )


_FABRICAS = {"mascota": _mascota, "robot": _robot}
NOMBRES = tuple(_FABRICAS)


@lru_cache(maxsize=None)
def cabeza(nombre: str) -> Cabeza:
    return _FABRICAS[nombre]()
