"""Rayita animado: el gremlin de piel verde con escamas, orejas enormes, cresta blanca y sonrisa de dientes filosos.

Se dibuja con QPainter (0 MB de imágenes). Se mueve según el estado: respira, parpadea, mira a los lados,
mueve la boca al hablar, agita las orejas y la cresta al pensar y ladea la cabeza al escuchar.
Los ojos brillan con el color del estado.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient

PIEL, PIEL_OSCURA, ESCAMA = QColor(96, 140, 62), QColor(58, 92, 38), QColor(74, 112, 48)
VIENTRE = QColor(176, 170, 104)
OREJA_DENTRO = QColor(190, 120, 110)
CRESTA, CRESTA_SOMBRA = QColor(240, 240, 232), QColor(180, 180, 172)
NEGRO, BOCA, DIENTE = QColor(16, 18, 14), QColor(70, 16, 22), QColor(238, 232, 200)


def dibujar(p: QPainter, caja: QRectF, t: float, ojos: str, color: str, hablando: bool, trabajando: bool) -> None:
    """`t`: segundos (para la animación). `ojos`: abiertos, atentos, felices, apartados o cerrados."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    lado = min(caja.width(), caja.height())
    p.translate(caja.center())
    p.scale(lado / 100, lado / 100)  # se dibuja en una caja de 100 x 100 centrada en 0
    acento = QColor(color)

    respira = math.sin(t * 2.2) * 1.2
    inclina = 8 * math.sin(t * 1.3) if ojos == "atentos" else 2 * math.sin(t * 0.7)
    if trabajando:
        inclina = 4 * math.sin(t * 5)

    _cuerpo(p, respira)
    p.save()
    p.translate(0, -4 + respira * 0.6)
    p.rotate(inclina)
    _orejas(p, t, trabajando)
    _cabeza(p)
    _cresta(p, t, trabajando)
    _ojos(p, t, ojos, acento)
    _nariz(p)
    _boca(p, t, hablando, ojos == "felices")
    p.restore()
    p.restore()


def _cuerpo(p: QPainter, respira: float) -> None:
    p.setPen(QPen(PIEL_OSCURA, 1.2))
    p.setBrush(PIEL)
    p.drawRect(QRectF(-9, 14, 18, 24 + respira))  # cuello
    hombros = QPainterPath()
    hombros.moveTo(-36, 50)
    hombros.cubicTo(-34, 18 + respira, 34, 18 + respira, 36, 50)
    hombros.closeSubpath()
    p.setPen(QPen(PIEL_OSCURA, 1.2))
    p.setBrush(PIEL)
    p.drawPath(hombros)
    pecho = QPainterPath()
    pecho.moveTo(-14, 50)
    pecho.cubicTo(-12, 28 + respira, 12, 28 + respira, 14, 50)
    p.fillPath(pecho, VIENTRE)
    p.setPen(QPen(PIEL_OSCURA, 0.8))
    for y in (38, 43, 48):  # pliegues del vientre
        p.drawLine(QPointF(-9, y + respira * 0.5), QPointF(9, y + respira * 0.5))


def _orejas(p: QPainter, t: float, trabajando: bool) -> None:
    """Orejas de murciélago, largas y caídas hacia los lados; se agitan al pensar."""
    for lado in (-1, 1):
        aleteo = (6 * math.sin(t * 11 + lado)) if trabajando else 2.5 * math.sin(t * 1.9 + lado)
        oreja = QPainterPath()
        oreja.moveTo(lado * 18, -14)
        oreja.cubicTo(lado * 34, -26, lado * 46, -20 + aleteo, lado * 50, -14 + aleteo)  # punta
        oreja.cubicTo(lado * 42, -8 + aleteo * 0.6, lado * 34, 0, lado * 19, 2)
        oreja.closeSubpath()
        p.setPen(QPen(PIEL_OSCURA, 1.2))
        p.setBrush(PIEL)
        p.drawPath(oreja)
        dentro = QPainterPath()
        dentro.moveTo(lado * 21, -10)
        dentro.cubicTo(lado * 33, -19, lado * 41, -15 + aleteo * 0.8, lado * 45, -13 + aleteo)
        dentro.cubicTo(lado * 38, -8 + aleteo * 0.5, lado * 31, -3, lado * 21, -2)
        dentro.closeSubpath()
        p.fillPath(dentro, OREJA_DENTRO)
        p.setPen(QPen(PIEL_OSCURA, 0.7))  # nervaduras
        for k in (0.35, 0.65):
            p.drawLine(QPointF(lado * 22, -6), QPointF(lado * (22 + 22 * k), -14 + aleteo * k))


def _cabeza(p: QPainter) -> None:
    """Cabeza ancha y achatada, con frente arrugada y escamas."""
    cabeza = QPainterPath()
    cabeza.moveTo(0, -27)
    cabeza.cubicTo(18, -27, 25, -16, 24, -2)
    cabeza.cubicTo(23, 12, 14, 24, 0, 25)
    cabeza.cubicTo(-14, 24, -23, 12, -24, -2)
    cabeza.cubicTo(-25, -16, -18, -27, 0, -27)
    p.setPen(QPen(PIEL_OSCURA, 1.4))
    p.setBrush(PIEL)
    p.drawPath(cabeza)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(ESCAMA)
    for x, y, r in ((-16, -14, 2.2), (14, -17, 1.8), (-19, 4, 1.6), (18, 6, 2.0), (-10, -21, 1.4),
                    (9, -22, 1.5), (-15, 13, 1.3), (16, 14, 1.2), (0, -19, 1.2)):
        p.drawEllipse(QPointF(x, y), r, r * 0.8)
    p.setPen(QPen(PIEL_OSCURA, 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for y in (-20, -17):  # arrugas de la frente
        p.drawArc(QRectF(-8, y, 16, 5), 20 * 16, 140 * 16)


def _cresta(p: QPainter, t: float, trabajando: bool) -> None:
    """La raya blanca de pelo que le da el nombre: mechones en punta del centro de la frente a la nuca."""
    for i, x in enumerate(range(-8, 9, 4)):
        alto = 18 - abs(x) * 0.9
        vaiven = (4 if trabajando else 2) * math.sin(t * (6 if trabajando else 1.6) + i)
        mecha = QPainterPath()
        mecha.moveTo(x - 3.2, -24)
        mecha.quadTo(x + vaiven * 0.5, -32 - alto * 0.4, x + vaiven, -26 - alto)
        mecha.quadTo(x + 1 + vaiven * 0.3, -32 - alto * 0.3, x + 3.2, -24)
        mecha.closeSubpath()
        p.fillPath(mecha, CRESTA if i % 2 == 0 else CRESTA_SOMBRA)


def _ojos(p: QPainter, t: float, ojos: str, acento: QColor) -> None:
    parpadeo = (t % 4.6) < 0.12 or ojos == "cerrados"
    mirada = {"apartados": -3.5, "atentos": 0.0}.get(ojos, 2.5 * math.sin(t * 0.5) if (t % 9) > 6 else 0.0)
    for lado in (-1, 1):
        centro = QPointF(lado * 10, -6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(PIEL_OSCURA)
        p.drawEllipse(centro, 8.5, 7)  # cuenca hundida
        p.setPen(QPen(NEGRO, 2.2))  # ceño: cejas en V, de gremlin travieso
        p.drawLine(centro + QPointF(-lado * 8, -9), centro + QPointF(lado * 6, -5 if ojos != "atentos" else -7))
        if parpadeo:
            p.setPen(QPen(NEGRO, 2))
            p.drawLine(centro + QPointF(-5, 0), centro + QPointF(5, 0))
            continue
        if ojos == "felices":
            p.setPen(QPen(acento, 2.4))
            p.drawArc(QRectF(centro.x() - 5, centro.y() - 2, 10, 8), 0, 180 * 16)
            continue
        brillo = QRadialGradient(centro, 8)
        halo = QColor(acento)
        halo.setAlphaF(0.55)
        brillo.setColorAt(0, halo)
        brillo.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(brillo)
        p.drawEllipse(centro, 8, 8)
        p.setBrush(QColor(200, 40, 30))  # ojo rojo
        p.drawEllipse(centro, 5.5, 5 if ojos != "atentos" else 6)
        p.setBrush(acento)
        p.drawEllipse(centro + QPointF(mirada, 0.3), 3, 3)
        p.setBrush(NEGRO)
        p.drawEllipse(centro + QPointF(mirada, 0.3), 0.9, 2.6)  # pupila de reptil
        p.setBrush(QColor(255, 255, 255, 200))
        p.drawEllipse(centro + QPointF(mirada - 1.6, -1.6), 0.9, 0.9)


def _nariz(p: QPainter) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(PIEL_OSCURA)
    p.drawEllipse(QPointF(-2.4, 4), 1.3, 1)
    p.drawEllipse(QPointF(2.4, 4), 1.3, 1)


def _boca(p: QPainter, t: float, hablando: bool, feliz: bool) -> None:
    """Sonrisa ancha de oreja a oreja con dientes filosos arriba y abajo."""
    abre = (2.5 + 5 * abs(math.sin(t * 13)) * abs(math.sin(t * 3.1))) if hablando else (2.2 if feliz else 1.2)
    ancho = 17 if feliz else 15
    arriba = 10.0
    boca = QPainterPath()
    boca.moveTo(-ancho, arriba - 2)
    boca.quadTo(0, arriba + 3, ancho, arriba - 2)
    boca.quadTo(0, arriba + 5 + abre * 1.6, -ancho, arriba - 2)
    boca.closeSubpath()
    p.setPen(QPen(NEGRO, 1.2))
    p.setBrush(BOCA)
    p.drawPath(boca)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(DIENTE)
    p.save()
    p.setClipPath(boca)
    for i, x in enumerate(range(-ancho + 3, ancho - 1, 4)):
        curva = 3 * (1 - (x / ancho) ** 2)
        largo = 2.6 if i % 2 else 3.4  # colmillos alternados
        p.drawPolygon([QPointF(x - 1.8, arriba - 3 + curva), QPointF(x + 1.8, arriba - 3 + curva),
                       QPointF(x, arriba - 3 + curva + largo)])
        if abre > 1.5:
            abajo = arriba + 3 + abre * 1.6 * (1 - (x / ancho) ** 2)
            p.drawPolygon([QPointF(x - 1.5, abajo + 1), QPointF(x + 1.5, abajo + 1), QPointF(x, abajo - 2)])
    p.restore()
