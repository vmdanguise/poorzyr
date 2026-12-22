"""Holograma flotante, siempre visible, con el estado del micrófono y lo último que se oyó."""

from __future__ import annotations

import sys
import time

from PySide6.QtCore import QElapsedTimer, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QApplication, QWidget

from . import dibujos
from .aplicacion import Aplicacion
from .holograma import Holograma, Vista, fuente
from .microfono import Microfono

_CIAN, _VIOLETA, _VERDE = "#35dcff", "#7c8cff", "#3dffb0"
_ROJO, _NARANJA, _GRIS = "#ff4a55", "#ffa02e", "#7d95a8"
_S_IMAGEN, _S_RESULTADO, _S_IGNORADO, _S_TEXTO = 2.8, 4.4, 2.0, 12.0
_ALTO_PIE = 104


def vista_actual(app: Aplicacion, microfono: Microfono, ahora: float) -> Vista:
    """Traduce el estado de la aplicación a lo que enseña el holograma."""
    if not microfono.conectado:
        return Vista("SIN MICRÓFONO · REINTENTANDO", _GRIS, ojos="cerrados")
    if microfono.silenciado:
        return Vista("MICRÓFONO SILENCIADO", _ROJO, icono=dibujos.SILENCIADO)
    if app.en_frase:
        restante = app.segundos_para_cerrar / app.segundos_silencio_fin
        callado = restante < 1 - 0.4 / app.segundos_silencio_fin
        titulo = f"PAUSA · CIERRO EN {app.segundos_para_cerrar:.0f} S" if callado else "TE ESCUCHO"
        return Vista(titulo, _VIOLETA, ojos="atentos", cuenta_atras=restante if callado else None)
    if app.ocupado:
        return Vista("PROCESANDO", _VIOLETA, trabajando=True)

    ultimo = app.ultimo
    edad = ahora - ultimo.momento if ultimo else float("inf")
    if ultimo and ultimo.tipo in ("entregado", "prueba") and edad < _S_RESULTADO:
        titulo = "ENTREGADO A VALZYR" if ultimo.tipo == "entregado" else "PRUEBA · NO ENVIADO"
        if edad < _S_IMAGEN:
            return Vista(titulo, _VERDE, icono=dibujos.icono_para(ultimo.texto))
        return Vista(titulo, _VERDE, ojos="felices")
    if ultimo and ultimo.tipo == "error" and edad < _S_TEXTO:
        return Vista("NO SE PUDO ENTREGAR", _NARANJA, icono=dibujos.AVISO)
    if ultimo and ultimo.tipo == "ignorado" and edad < _S_IGNORADO:
        return Vista("NO ERA PARA VALZYR", _GRIS, ojos="apartados")
    return Vista("ESCUCHANDO", _CIAN)


class Ventana(QWidget):
    def __init__(self, app: Aplicacion, microfono: Microfono, atajo: str, lado: int, cabeza: str):
        self._qt = QApplication.instance() or QApplication(sys.argv[:1])
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,  # nunca le quita el teclado a otro programa
        )
        self._app, self._microfono, self._atajo, self._lado = app, microfono, atajo.upper(), lado
        self._holograma = Holograma(cabeza)
        self._vista = vista_actual(app, microfono, time.monotonic())
        self._agarre: QPoint | None = None

        self.setWindowTitle("Voz VALZYR")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setFixedSize(lado, lado + _ALTO_PIE)
        pantalla = self._qt.primaryScreen().availableGeometry()
        self.move(pantalla.right() - self.width() - 16, pantalla.top() + 16)

        self._reloj = QElapsedTimer()
        self._reloj.start()
        self._temporizador = QTimer(self, timeout=self._animar)
        self._temporizador.start(33)

    def mostrar(self) -> None:
        """Bloquea hasta que se cierra la ventana."""
        self.show()
        self._qt.exec()

    def _animar(self) -> None:
        dt = min(0.1, self._reloj.restart() / 1000)
        self._vista = vista_actual(self._app, self._microfono, time.monotonic())
        centro, cursor = self.geometry().center(), QCursor.pos()
        mirada = tuple(
            max(-1.0, min(1.0, distancia / 700))
            for distancia in (cursor.x() - centro.x(), centro.y() - cursor.y())
        )
        self._holograma.avanzar(dt, self._vista, self._app.cuadro, mirada)
        self.update()

    # --- Dibujo ---

    def paintEvent(self, _evento) -> None:
        p = QPainter(self)
        self._holograma.pintar(p, self._lado, self._vista)
        self._pie(p)
        p.end()

    def _pie(self, p: QPainter) -> None:
        marco = QRectF(6, self._lado - 8, self._lado - 12, _ALTO_PIE)
        fondo = QPainterPath()
        fondo.addRoundedRect(marco, 16, 16)
        p.fillPath(fondo, QColor(3, 12, 22, 225))
        color = QColor(self._vista.color)
        p.setPen(QColor(color.red(), color.green(), color.blue(), 90))
        p.drawPath(fondo)

        titulo = marco.adjusted(44, 8, -44, 0)
        titulo.setHeight(24)
        p.setPen(color)
        p.setFont(fuente(15, gruesa=True))
        p.drawText(titulo, Qt.AlignmentFlag.AlignCenter, self._vista.titulo)

        texto, tinta = self._texto_del_pie()
        p.setPen(tinta)
        p.setFont(fuente(13))
        p.drawText(
            marco.adjusted(14, 36, -14, -6),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            texto,
        )
        for caja, icono in ((self._boton_micro(), self._icono_micro()), (self._boton_cerrar(), "\ue711")):
            encima = caja.contains(self.mapFromGlobal(QCursor.pos()).toPointF())
            letra = QFont("Segoe Fluent Icons")
            letra.setFamilies(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
            letra.setPixelSize(16)
            p.setFont(letra)
            p.setPen(QColor("white") if encima else QColor(190, 215, 230, 150))
            p.drawText(caja, Qt.AlignmentFlag.AlignCenter, icono)

    def _texto_del_pie(self) -> tuple[str, QColor]:
        ultimo = self._app.ultimo
        if self._microfono.silenciado:
            return f"{self._atajo} para volver a escuchar", QColor(170, 195, 210)
        if ultimo and time.monotonic() - ultimo.momento < _S_TEXTO:
            texto = ultimo.texto if ultimo.tipo != "error" else ultimo.detalle
            atenuado = ultimo.tipo == "ignorado"
            return _recortar(texto, 130), QColor(140, 160, 175) if atenuado else QColor("white")
        ayuda = "Di «VALZYR, …» y lo que necesites" if self._app.exige_nombre else "Habla cuando quieras"
        if not self._app.envia:
            ayuda = f"Modo prueba: no envía nada\n{ayuda}"
        return f"{ayuda}\n{self._atajo} para silenciar", QColor(140, 165, 182)

    def _icono_micro(self) -> str:
        return dibujos.SILENCIADO if self._microfono.silenciado else "\ue720"

    def _boton_micro(self) -> QRectF:
        return QRectF(14, self._lado - 2, 32, 28)

    def _boton_cerrar(self) -> QRectF:
        return QRectF(self._lado - 46, self._lado - 2, 32, 28)

    # --- Ratón: arrastrar para mover, y los dos botones ---

    def mousePressEvent(self, evento) -> None:
        if evento.button() != Qt.MouseButton.LeftButton:
            return
        if self._boton_micro().contains(evento.position()):
            self._microfono.alternar_silencio()
        elif self._boton_cerrar().contains(evento.position()):
            self.close()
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
