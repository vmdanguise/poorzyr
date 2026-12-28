"""Interfaz liviana de POORZYR: el estado y una línea de texto, con un círculo de color o un robot animado.

Con círculo se redibuja solo cuando cambia algo (4 revisiones por segundo). Con robot (`robot = true`)
dibuja ~12 cuadros por segundo con QPainter: sin imágenes ni GPU.
"""

from __future__ import annotations

import sys
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from . import robot as dibujo_robot
from .estados import S_TEXTO, vista_actual

_ALTO = 64
_ANCHO = 300
_ALTO_ROBOT = 104
_ANCHO_ROBOT = 340


class VentanaSimple(QWidget):
    def __init__(self, app, microfono, atajo: str, escala: float = 1.0, robot: bool = False):
        self._qt = QApplication.instance() or QApplication(sys.argv[:1])
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.Tool,  # sin botón en la barra de tareas
        )
        self._app, self._microfono, self._atajo = app, microfono, atajo.upper()
        self._agarre: QPoint | None = None
        self._dibujado: tuple = ()
        self._robot, self._inicio = robot, time.monotonic()
        self._ancho, self._alto = (_ANCHO_ROBOT, _ALTO_ROBOT) if robot else (_ANCHO, _ALTO)
        self._izquierda = 96 if robot else 50
        self.setWindowTitle(f"Voz {app.nombre}")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(self._ancho, self._alto)
        pantalla = self._qt.primaryScreen().availableGeometry()
        self.move(pantalla.right() - self.width() - 16, pantalla.top() + 16)
        if self._hay_boton_salida():
            self.setToolTip(_AYUDA_SALIDA[bool(app.auriculares)])
        self._temporizador = QTimer(self, timeout=self._revisar)
        self._temporizador.start(80 if robot else 250)

    def mostrar(self) -> None:
        """Bloquea hasta que se cierra la ventana."""
        self.show()
        self._qt.exec()

    def _contenido(self) -> tuple[str, str, str, str]:
        vista = vista_actual(self._app, self._microfono, time.monotonic())
        ultimo = self._app.ultimo
        if self._microfono.silenciado:
            texto = f"{self._atajo} para volver a escuchar"
        elif ultimo and time.monotonic() - ultimo.momento < S_TEXTO:
            texto = ultimo.detalle if ultimo.tipo in ("error", "bloqueado", "confirmar", "respondido", "candado", "callado", "pasivo") else ultimo.texto
        else:
            texto = f"Di «{self._app.nombre}, …»" if self._app.exige_nombre else "Habla cuando quieras"
        return vista.titulo, vista.color, _recortar(texto, 80), vista.ojos if not vista.trabajando else "trabajando"

    def _revisar(self) -> None:
        contenido = self._contenido()
        if self._robot and self.isVisible():
            self._dibujado = contenido
            self.update()  # el robot se mueve siempre
        elif contenido != self._dibujado:
            self._dibujado = contenido
            self.update()

    def paintEvent(self, _evento) -> None:
        titulo, color, texto, ojos = self._dibujado or self._contenido()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        fondo = QPainterPath()
        fondo.addRoundedRect(QRectF(0, 0, self._ancho, self._alto), 14, 14)
        p.fillPath(fondo, QColor(3, 12, 22, 225))
        if self._robot:
            hablando = bool(getattr(self._microfono, "pausado", False) or getattr(self._app, "hablando", False))
            dibujo_robot.dibujar(p, QRectF(4, 4, 88, self._alto - 8), time.monotonic() - self._inicio,
                                 "abiertos" if ojos == "trabajando" else ojos, color, hablando, ojos == "trabajando")
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QRectF(14, 20, 24, 24))
        p.setPen(QColor(color))
        letra = QFont("Segoe UI")
        letra.setPixelSize(13)
        letra.setBold(True)
        p.setFont(letra)
        arriba = 8 if not self._robot else 18
        p.drawText(QRectF(self._izquierda, arriba, self._ancho - self._izquierda - 26, 20), Qt.AlignmentFlag.AlignVCenter, titulo)
        letra.setBold(False)
        letra.setPixelSize(12)
        p.setFont(letra)
        p.setPen(QColor(200, 215, 225))
        p.drawText(QRectF(self._izquierda, arriba + 22, self._ancho - self._izquierda - 26, self._alto - arriba - 26),
                   Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, texto)
        p.setPen(QColor(190, 215, 230, 150))
        p.drawText(self._boton_cerrar(), Qt.AlignmentFlag.AlignCenter, "×")
        if self._hay_boton_salida():
            _dibujar_salida(p, self._boton_salida(), bool(getattr(self._app, "auriculares", False)))
        p.end()

    def _boton_cerrar(self) -> QRectF:
        return QRectF(self._ancho - 24, 4, 20, 20)

    def _boton_salida(self) -> QRectF:
        """Debajo de la ×: auriculares o parlantes (solo si hay voz que habla)."""
        return QRectF(self._ancho - 24, self._alto - 26, 20, 20)

    def _hay_boton_salida(self) -> bool:
        return bool(getattr(self._app, "con_voz", False))

    def mousePressEvent(self, evento) -> None:
        if evento.button() != Qt.MouseButton.LeftButton:
            return
        if self._boton_cerrar().contains(evento.position()):
            self.close()
        elif self._hay_boton_salida() and self._boton_salida().adjusted(-4, -4, 4, 4).contains(evento.position()):
            self._app.alternar_auriculares()  # auriculares: «para» la corta; parlantes: no escucha mientras habla
            self.setToolTip(_AYUDA_SALIDA[self._app.auriculares])
            self.update()
        elif evento.position().x() < self._izquierda - 6:
            self._microfono.alternar_silencio()  # clic en el círculo: silenciar o activar
            self._revisar()
        else:
            self._agarre = evento.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, evento) -> None:
        if self._agarre is not None:
            self.move(evento.globalPosition().toPoint() - self._agarre)

    def mouseReleaseEvent(self, _evento) -> None:
        self._agarre = None

    def closeEvent(self, evento) -> None:
        self._temporizador.stop()
        evento.accept()
        self._qt.quit()


_AYUDA_SALIDA = {
    True: "Auriculares: te escucho mientras hablo; «para» o mi nombre me cortan. Clic: parlantes.",
    False: "Parlantes: no te escucho mientras hablo (si no, me oigo a mí misma). Clic: auriculares.",
}


def _dibujar_salida(p: QPainter, caja: QRectF, auriculares: bool) -> None:
    """Dibujo de unos auriculares (cian, se puede interrumpir) o de un parlante (gris)."""
    from PySide6.QtGui import QPen

    color = QColor("#35dcff") if auriculares else QColor(190, 215, 230, 150)
    lapiz = QPen(color, 1.8)
    lapiz.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(lapiz)
    p.setBrush(Qt.BrushStyle.NoBrush)
    x, y, w, h = caja.x(), caja.y(), caja.width(), caja.height()
    if auriculares:
        p.drawArc(QRectF(x + 3, y + 3, w - 6, h - 4), 0, 180 * 16)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(x + 2, y + h / 2, 4, 7), 1.5, 1.5)
        p.drawRoundedRect(QRectF(x + w - 6, y + h / 2, 4, 7), 1.5, 1.5)
    else:
        cuerpo = QPainterPath()
        cuerpo.moveTo(x + 3, y + h / 2 - 3)
        cuerpo.lineTo(x + 7, y + h / 2 - 3)
        cuerpo.lineTo(x + 12, y + 4)
        cuerpo.lineTo(x + 12, y + h - 4)
        cuerpo.lineTo(x + 7, y + h / 2 + 3)
        cuerpo.lineTo(x + 3, y + h / 2 + 3)
        cuerpo.closeSubpath()
        p.setBrush(color)
        p.drawPath(cuerpo)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(x + 9, y + 6, 7, h - 12), -50 * 16, 100 * 16)


def _recortar(texto: str, maximo: int) -> str:
    return texto if len(texto) <= maximo else "…" + texto[-maximo:].lstrip()
