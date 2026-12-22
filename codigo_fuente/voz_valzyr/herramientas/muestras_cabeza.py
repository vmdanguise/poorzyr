"""Guarda una imagen de cada estado del holograma, sin abrir la ventana ni el micrófono.

    .\\.venv\\Scripts\\python herramientas\\muestras_cabeza.py [mascota|robot] [carpeta]
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import numpy as np  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from voz_valzyr import dibujos  # noqa: E402
from voz_valzyr.holograma import Holograma, Vista  # noqa: E402

LADO, AUMENTO = 380, 2  # tamaño real de la ventana y nitidez de la muestra
CIAN, VIOLETA, VERDE, ROJO, NARANJA, GRIS = "#35dcff", "#7c8cff", "#3dffb0", "#ff4a55", "#ffa02e", "#7d95a8"
QUIETO = (0.0, 0.0)
# archivo: (vista, con voz, mirada, segundos de animación)
ESTADOS = {
    "01_espera": (Vista("", CIAN), False, QUIETO, 2.5),
    "02_mira_izquierda": (Vista("", CIAN), False, (-1.0, 0.3), 2.5),
    "03_mira_derecha_abajo": (Vista("", CIAN), False, (1.0, -1.0), 2.5),
    "04_mira_arriba": (Vista("", CIAN), False, (0.0, 1.0), 2.5),
    "05_parpadeo": (Vista("", CIAN), False, QUIETO, 4.36),
    "06_atento_con_voz": (Vista("", VIOLETA, ojos="atentos"), True, QUIETO, 2.5),
    "07_cuenta_atras": (Vista("", VIOLETA, ojos="atentos", cuenta_atras=0.6), False, QUIETO, 2.5),
    "08_procesando": (Vista("", VIOLETA, trabajando=True), False, QUIETO, 2.5),
    "09_feliz": (Vista("", VERDE, ojos="felices"), False, QUIETO, 2.5),
    "10_apartado": (Vista("", GRIS, ojos="apartados"), False, QUIETO, 2.5),
    "11_cerrado": (Vista("", GRIS, ojos="cerrados"), False, QUIETO, 2.5),
    "12_icono_entregado": (Vista("", VERDE, icono=dibujos.icono_para("carpeta")), False, QUIETO, 2.5),
    "13_icono_silenciado": (Vista("", ROJO, icono=dibujos.SILENCIADO), False, QUIETO, 2.5),
    "14_icono_error": (Vista("", NARANJA, icono=dibujos.AVISO), False, QUIETO, 2.5),
}


def voz(t: float, azar: np.random.Generator) -> np.ndarray:
    tiempo = np.arange(1600) / 16000 + t
    return (0.12 * (np.sin(2 * np.pi * 180 * tiempo) + 0.5 * azar.standard_normal(1600))).astype(np.float32)


def imagen(holograma: Holograma, vista: Vista) -> QImage:
    lienzo = QImage(LADO * AUMENTO, LADO * AUMENTO, QImage.Format.Format_ARGB32_Premultiplied)
    lienzo.fill(QColor(58, 62, 70))
    pintor = QPainter(lienzo)
    holograma.pintar(pintor, LADO * AUMENTO, vista)
    pintor.end()
    return lienzo


def animar(holograma: Holograma, vista: Vista, con_voz: bool, mirada, segundos: float) -> None:
    azar = np.random.default_rng(1)
    for i in range(round(segundos * 30)):
        holograma.avanzar(1 / 30, vista, voz(i / 30, azar) if con_voz else np.zeros(1600, np.float32), mirada)


def main(nombre: str = "mascota", carpeta: str = "") -> None:
    _app = QApplication.instance() or QApplication([])
    destino = Path(carpeta) if carpeta else RAIZ / f"muestras_{nombre}"
    destino.mkdir(exist_ok=True)
    for archivo, (vista, con_voz, mirada, segundos) in ESTADOS.items():
        holograma = Holograma(nombre)
        animar(holograma, vista, con_voz, mirada, segundos)
        imagen(holograma, vista).save(str(destino / f"{archivo}.png"))
    # La transformación de dibujo a cabeza, a medio camino.
    holograma = Holograma(nombre)
    animar(holograma, ESTADOS["12_icono_entregado"][0], False, QUIETO, 2.5)
    animar(holograma, ESTADOS["09_feliz"][0], False, QUIETO, 0.2)
    imagen(holograma, ESTADOS["09_feliz"][0]).save(str(destino / "15_de_icono_a_cabeza.png"))
    print(f"{len(ESTADOS) + 1} imágenes en {destino}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
