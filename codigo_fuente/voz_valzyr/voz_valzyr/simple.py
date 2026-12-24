"""Interfaz liviana de POORZYR: el estado y una línea de texto, con un círculo de color o un robot animado.

Con círculo se redibuja solo cuando cambia algo (4 revisiones por segundo). Con robot (`robot = true`)
dibuja ~12 cuadros por segundo con QPainter: sin imágenes ni GPU (el holograma dibuja 30).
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
            texto = ultimo.detalle if ultimo.tipo in ("error", "bloqueado", "confirmar", "respondido") else ultimo.texto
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
            hablando = bool(getattr(self._microfono, "pausado", False))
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
        p.end()

    def _boton_cerrar(self) -> QRectF:
        return QRectF(self._ancho - 24, 4, 20, 20)

    def mousePressEvent(self, evento) -> None:
        if evento.button() != Qt.MouseButton.LeftButton:
            return
        if self._boton_cerrar().contains(evento.position()):
            self.close()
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


def _recortar(texto: str, maximo: int) -> str:
    return texto if len(texto) <= maximo else "…" + texto[-maximo:].lstrip()
