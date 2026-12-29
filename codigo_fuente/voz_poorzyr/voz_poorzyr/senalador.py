"""Dibuja un círculo (o un recuadro) que late encima de la pantalla unos segundos. Los clics lo atraviesan.

python -m voz_poorzyr.senalador X Y [X2 Y2] [--segundos 8] [--texto "Guardar"]   (píxeles reales de la pantalla)
Va en su propio proceso: así funciona igual con la ventanita, con la consola o sin interfaz.
"""

from __future__ import annotations

import argparse
import math
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

_COLOR = QColor("#ff3d7f")


class Senalador(QWidget):
    def __init__(self, zona: QRectF, segundos: float, texto: str):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._pantalla = QApplication.primaryScreen().geometry()
        self.setGeometry(self._pantalla)
        self._zona, self._texto, self._inicio, self._segundos = zona, texto, time.monotonic(), segundos
        QTimer(self, timeout=self.update).start(33)
        QTimer.singleShot(int(segundos * 1000), QApplication.quit)

    def paintEvent(self, _evento) -> None:
        t = time.monotonic() - self._inicio
        latido = (math.sin(t * 6) + 1) / 2
        apagado = min(1.0, max(0.0, self._segundos - t))  # se desvanece el último segundo
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(_COLOR)
        color.setAlphaF(0.9 * apagado)
        p.setPen(QPen(color, 4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        zona = self._zona.translated(-self._pantalla.x(), -self._pantalla.y())
        if zona.width() < 2 and zona.height() < 2:
            radio = 26 + 10 * latido
            p.drawEllipse(zona.center(), radio, radio)
            color.setAlphaF(0.35 * apagado)
            p.setPen(QPen(color, 2))
            p.drawEllipse(zona.center(), radio + 14, radio + 14)
            caja = QRectF(zona.center() - QPointF(radio, radio), zona.center() + QPointF(radio, radio))
        else:
            caja = zona.adjusted(-6 - 4 * latido, -6 - 4 * latido, 6 + 4 * latido, 6 + 4 * latido)
            p.drawRoundedRect(caja, 10, 10)
        if self._texto:
            letra = QFont("Segoe UI")
            letra.setPixelSize(16)
            letra.setBold(True)
            p.setFont(letra)
            ancho = p.fontMetrics().horizontalAdvance(self._texto) + 20
            arriba = caja.top() - 36 if caja.top() > 40 else caja.bottom() + 8
            izquierda = min(max(4.0, caja.center().x() - ancho / 2), self.width() - ancho - 4)
            etiqueta = QRectF(izquierda, arriba, ancho, 28)
            fondo = QColor(3, 12, 22)
            fondo.setAlphaF(0.85 * apagado)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fondo)
            p.drawRoundedRect(etiqueta, 8, 8)
            color.setAlphaF(apagado)
            p.setPen(color)
            p.drawText(etiqueta, Qt.AlignmentFlag.AlignCenter, self._texto)
        p.end()


def main(argumentos: list[str] | None = None) -> None:
    lector = argparse.ArgumentParser(prog="senalador")
    lector.add_argument("coordenadas", type=int, nargs="+")
    lector.add_argument("--segundos", type=float, default=8.0)
    lector.add_argument("--texto", default="")
    args = lector.parse_args(argumentos)
    if len(args.coordenadas) not in (2, 4):
        lector.error("hacen falta X Y o X1 Y1 X2 Y2")
    qt = QApplication(sys.argv[:1])
    escala = qt.primaryScreen().devicePixelRatio()  # Qt trabaja en píxeles lógicos; el bot dio píxeles reales
    c = [v / escala for v in args.coordenadas]
    zona = QRectF(QPointF(c[0], c[1]), QPointF(c[0], c[1])) if len(c) == 2 else QRectF(QPointF(c[0], c[1]), QPointF(c[2], c[3])).normalized()
    ventana = Senalador(zona, args.segundos, args.texto)
    ventana.show()
    qt.exec()


if __name__ == "__main__":
    main()
