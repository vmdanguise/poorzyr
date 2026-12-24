"""Robot animado inspirado en Beetlejuice: traje a rayas, pelo verde de cables, ojeras y sonrisa de dientes.

Se dibuja con QPainter (0 MB de imágenes). Se mueve según el estado: respira, parpadea, mira a los lados,
mueve la boca al hablar, la antena late al pensar y se inclina al escuchar.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

PIEL, PIEL_SOMBRA = QColor(196, 208, 186), QColor(150, 166, 142)
PELO, PELO_OSCURO = QColor(120, 170, 60), QColor(70, 110, 35)
OJERA, NEGRO, BLANCO = QColor(60, 40, 70), QColor(18, 18, 22), QColor(235, 235, 225)


def dibujar(p: QPainter, caja: QRectF, t: float, ojos: str, color: str, hablando: bool, trabajando: bool) -> None:
    """`t`: segundos (para la animación). `ojos`: abiertos, atentos, felices, apartados o cerrados."""
    p.save()
    lado = min(caja.width(), caja.height())
    p.translate(caja.center())
    p.scale(lado / 100, lado / 100)  # se dibuja en una caja de 100 x 100 centrada en 0
    acento = QColor(color)

    respira = math.sin(t * 2.2) * 1.2
    inclina = 7 * math.sin(t * 1.3) if ojos == "atentos" else 2 * math.sin(t * 0.7)
    if trabajando:
        inclina = 4 * math.sin(t * 5)

    _traje(p, respira)
    p.save()
    p.translate(0, -8 + respira * 0.6)
    p.rotate(inclina)
    _antena(p, t, acento, trabajando)
    _cabeza(p)
    _pelo(p, t)
    _ojos(p, t, ojos, acento)
    _boca(p, t, hablando, ojos == "felices")
    p.restore()
    p.restore()


def _traje(p: QPainter, respira: float) -> None:
    hombros = QPainterPath()
    hombros.moveTo(-40, 50)
    hombros.cubicTo(-38, 26 + respira, 38, 26 + respira, 40, 50)
    hombros.closeSubpath()
    p.save()
    p.setClipPath(hombros)
    p.fillPath(hombros, BLANCO)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(NEGRO)
    for x in range(-40, 41, 10):
        p.drawRect(QRectF(x, 20, 5, 32))
    p.restore()
    p.setPen(QPen(NEGRO, 1.5))
    p.drawLine(QPointF(0, 30 + respira), QPointF(-9, 50))  # solapas
    p.drawLine(QPointF(0, 30 + respira), QPointF(9, 50))
    p.setBrush(QColor(40, 70, 30))
    p.drawPolygon([QPointF(-5, 30 + respira), QPointF(5, 30 + respira), QPointF(0, 40 + respira)])  # corbata


def _antena(p: QPainter, t: float, acento: QColor, trabajando: bool) -> None:
    p.setPen(QPen(PIEL_SOMBRA, 2))
    vaiven = 3 * math.sin(t * 3)
    p.drawLine(QPointF(0, -30), QPointF(vaiven, -44))
    luz = QColor(acento)
    luz.setAlphaF(0.55 + 0.45 * (math.sin(t * 9) if trabajando else math.sin(t * 2)) ** 2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(luz)
    p.drawEllipse(QPointF(vaiven, -45), 4, 4)


def _cabeza(p: QPainter) -> None:
    p.setPen(QPen(PIEL_SOMBRA, 1.5))
    p.setBrush(PIEL)
    p.drawRoundedRect(QRectF(-24, -30, 48, 54), 14, 14)
    p.setBrush(PIEL_SOMBRA)
    p.setPen(Qt.PenStyle.NoPen)
    for x, y in ((-19, 17), (19, 17), (-19, -24), (19, -24)):
        p.drawEllipse(QPointF(x, y), 1.4, 1.4)  # remaches
    p.drawRoundedRect(QRectF(-29, -6, 6, 14), 2, 2)  # orejas de tuerca
    p.drawRoundedRect(QRectF(23, -6, 6, 14), 2, 2)


def _pelo(p: QPainter, t: float) -> None:
    for i, x in enumerate(range(-26, 27, 6)):
        mecha = QPainterPath()
        punta = 5 * math.sin(t * 1.7 + i)  # los cables se mueven un poco
        mecha.moveTo(x - 4, -22)
        mecha.quadTo(x + punta, -46 - (i % 3) * 4, x + 4 + punta * 0.4, -22)
        p.fillPath(mecha, PELO if i % 2 else PELO_OSCURO)


def _ojos(p: QPainter, t: float, ojos: str, acento: QColor) -> None:
    parpadeo = (t % 4.2) < 0.12 or ojos == "cerrados"
    mirada = {"apartados": -4.0, "atentos": 0.0}.get(ojos, 3 * math.sin(t * 0.5) if (t % 9) > 6 else 0.0)
    for lado in (-1, 1):
        centro = QPointF(lado * 10, -6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(OJERA)
        p.drawEllipse(centro, 9, 8)  # ojeras
        if parpadeo:
            p.setPen(QPen(NEGRO, 2))
            p.drawLine(centro + QPointF(-5, 0), centro + QPointF(5, 0))
            continue
        if ojos == "felices":
            p.setPen(QPen(acento, 2.2))
            p.drawArc(QRectF(centro.x() - 5, centro.y() - 2, 10, 8), 0, 180 * 16)
            continue
        p.setBrush(BLANCO)
        p.drawEllipse(centro, 6, 6 if ojos != "atentos" else 7)
        p.setBrush(acento)
        p.drawEllipse(centro + QPointF(mirada, 0.5), 3.2, 3.2)
        p.setBrush(NEGRO)
        p.drawEllipse(centro + QPointF(mirada, 0.5), 1.4, 1.4)


def _boca(p: QPainter, t: float, hablando: bool, feliz: bool) -> None:
    abre = (2 + 4 * abs(math.sin(t * 13)) * abs(math.sin(t * 3.1))) if hablando else (1.5 if feliz else 0.8)
    boca = QRectF(-12, 9, 24, 3 + abre)
    p.setPen(QPen(NEGRO, 1.2))
    p.setBrush(QColor(40, 20, 25))
    p.drawRoundedRect(boca, 3, 3)
    p.setPen(QPen(BLANCO, 1.2))
    for x in range(-10, 11, 4):  # dientes de rejilla
        p.drawLine(QPointF(x, boca.top() + 0.8), QPointF(x, boca.top() + min(2.5, abre)))
