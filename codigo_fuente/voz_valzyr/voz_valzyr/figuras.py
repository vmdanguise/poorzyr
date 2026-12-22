"""Nubes de puntos que forma el holograma. Coordenadas de -1 a 1, con la Y hacia arriba."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from PySide6.QtGui import QFont, QPainterPath

PUNTOS = 1700  # de la cabeza robótica; la mascota trae los suyos
VISOR = (0.64, 0.02, 0.50)  # medio ancho, borde inferior y borde superior


def _casco(x_dir: np.ndarray, y: np.ndarray, z_dir: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Ancho y fondo del casco a cada altura: cráneo redondo y mandíbula más estrecha."""
    radio = (1 - np.abs(y) ** 3.2).clip(0) ** (1 / 3.2)
    mandibula = np.where(y < 0, 1 - 0.34 * np.abs(y) ** 1.4, 1.0)
    return 0.84 * radio * mandibula * x_dir, 0.86 * radio * mandibula * z_dir


def contorno_visor(n: int, margen: float = 0.0) -> np.ndarray:
    """Rectángulo muy redondeado sobre la curva frontal del casco."""
    ancho, abajo, arriba = VISOR
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    superelipse = lambda v: np.sign(v) * np.abs(v) ** 0.5  # noqa: E731
    x = (ancho - margen) * superelipse(np.cos(t))
    y = (arriba + abajo) / 2 + ((arriba - abajo) / 2 - margen) * superelipse(np.sin(t))
    return en_cara(x, y)


def en_cara(x, y) -> np.ndarray:
    """Coloca puntos planos (x, y) sobre el frente curvo de la cara."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    z = 0.90 * np.sqrt((1 - (x / 1.05) ** 2).clip(0.05)) - 0.06 * y**2
    return np.column_stack([x.ravel(), y.ravel(), z.ravel()])


def _aro(centro, radio: float, n: int, eje: str = "x") -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s, cero = radio * np.cos(t), radio * np.sin(t), np.zeros(n)
    columnas = {"x": (cero, c, s), "y": (c, cero, s)}[eje]
    return np.column_stack(columnas) + np.asarray(centro, float)


@lru_cache(maxsize=1)
def armazon() -> list[np.ndarray]:
    """Trazos continuos que dan estructura a la cabeza: orejeras, antenas, cresta y mandíbula."""
    trazos = []
    for lado in (-1, 1):
        for x, radio in ((0.86, 0.26), (0.98, 0.17)):
            aro = _aro((lado * x, 0.2, 0), radio, 26)
            trazos.append(np.vstack([aro, aro[:1]]))
        trazos.append(np.array([[lado * 0.98, 0.37, 0], [lado * 0.98, 1.12, 0]]))
        aro = _aro((lado * 0.98, 1.17, 0), 0.05, 10, "x")
        trazos.append(np.vstack([aro, aro[:1]]))
        y = np.linspace(-0.02, -0.88, 14)  # borde de la mandíbula
        x, z = _casco(np.full(14, lado * 0.80), y, np.full(14, 0.60))
        trazos.append(np.column_stack([x, y, z]))
    y = np.linspace(0.60, 0.97, 12)  # cresta frontal
    _, z = _casco(np.zeros(12), y, np.ones(12))
    trazos.append(np.column_stack([np.zeros(12), y, z]))
    x = np.linspace(-0.42, 0.42, 16)  # barbilla
    _, z = _casco(np.zeros(16), np.full(16, -0.70), np.sqrt(1 - x**2))
    trazos.append(np.column_stack([x, np.full(16, -0.70), z]))
    return trazos


@lru_cache(maxsize=1)
def robot() -> np.ndarray:
    piezas = []
    # Malla del casco: paralelos y meridianos.
    for y in np.linspace(-0.92, 0.95, 13):
        t = np.linspace(0, 2 * np.pi, 64, endpoint=False)
        x, z = _casco(np.cos(t), np.full(64, y), np.sin(t))
        piezas.append(np.column_stack([x, np.full(64, y), z]))
    for angulo in np.linspace(0, 2 * np.pi, 14, endpoint=False) + np.pi / 14:
        y = np.linspace(-0.95, 0.97, 34)
        x, z = _casco(np.full(34, np.cos(angulo)), y, np.full(34, np.sin(angulo)))
        piezas.append(np.column_stack([x, y, z]))
    malla = np.concatenate(piezas)
    ancho, abajo, arriba = VISOR
    en_visor = (
        (malla[:, 2] > 0) & (np.abs(malla[:, 0]) < ancho + 0.04)
        & (malla[:, 1] > abajo - 0.04) & (malla[:, 1] < arriba + 0.04)
    )
    en_boca = (malla[:, 2] > 0) & (np.abs(malla[:, 0]) < 0.36) & (np.abs(malla[:, 1] + 0.42) < 0.15)
    piezas = [malla[~en_visor & ~en_boca], contorno_visor(110), contorno_visor(90, 0.045)]
    for lado in (-1, 1):  # orejeras con antena
        piezas += [_aro((lado * 0.88, 0.2, 0), 0.25, 40), _aro((lado * 0.97, 0.2, 0), 0.16, 28)]
        altura = np.linspace(0.36, 1.12, 16)
        piezas.append(np.column_stack([np.full(16, lado * 0.97), altura, np.zeros(16)]))
        piezas.append(_aro((lado * 0.97, 1.16, 0), 0.045, 10, "y"))
    for y, radio in ((-1.04, 0.42), (-1.13, 0.46), (-1.22, 0.56)):  # cuello
        piezas.append(_aro((0, y, 0), radio, 44, "y"))
    return _exactamente(np.concatenate(piezas))


@lru_cache(maxsize=64)
def icono(caracter: str, cuantos: int = PUNTOS) -> np.ndarray:
    """Puntos repartidos sobre el trazo de un icono de Windows."""
    fuente = QFont("Segoe Fluent Icons")
    fuente.setFamilies(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
    fuente.setPixelSize(200)
    trazo = QPainterPath()
    trazo.addText(0, 0, fuente, caracter)
    caja = trazo.boundingRect()
    poligonos = [
        np.array([(p.x(), p.y()) for p in poligono]) for poligono in trazo.toSubpathPolygons()
    ]
    largos = [np.hypot(*np.diff(p, axis=0).T).sum() for p in poligonos]
    puntos = []
    for poligono, largo in zip(poligonos, largos):
        recorrido = np.r_[0, np.hypot(*np.diff(poligono, axis=0).T).cumsum()]
        paso = np.linspace(0, recorrido[-1], max(4, round(cuantos * largo / sum(largos))), endpoint=False)
        puntos.append(np.column_stack([np.interp(paso, recorrido, poligono[:, e]) for e in (0, 1)]))
    plano = np.concatenate(puntos)
    escala = 1.7 / max(caja.width(), caja.height())
    centro = caja.center()
    x, y = (plano[:, 0] - centro.x()) * escala, (centro.y() - plano[:, 1]) * escala
    fondo = np.random.default_rng(1).choice([-0.07, 0.07], len(x))  # dos capas: da grosor al girar
    return _exactamente(np.column_stack([x, y, fondo]), cuantos)


def _exactamente(puntos: np.ndarray, cuantos: int = PUNTOS) -> np.ndarray:
    """Ajusta el número de puntos y baraja, para que al cambiar de figura las partículas se crucen."""
    azar = np.random.default_rng(7)
    if len(puntos) >= cuantos:
        elegidos = azar.choice(len(puntos), cuantos, replace=False)
    else:
        elegidos = np.r_[np.arange(len(puntos)), azar.choice(len(puntos), cuantos - len(puntos))]
        azar.shuffle(elegidos)
    return puntos[elegidos].astype(np.float32)
