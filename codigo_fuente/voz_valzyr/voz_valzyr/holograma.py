"""Dibuja el holograma: cabeza de partículas, anillos de interfaz y reacción a la voz."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

from . import figuras
from .cabezas import cabeza

BARRAS = 72
_VECINOS = np.arange(-3, 5, dtype=np.int32)  # píxeles a cada lado que ilumina una partícula
_FOCO = np.array([-0.42, 0.62, 0.66])  # de dónde viene la luz que modela la cabeza con relieve
_RUMBOS = np.linspace(0, 2 * np.pi, 120, endpoint=False)
_RUMBOS = np.vstack([np.cos(_RUMBOS), np.sin(_RUMBOS)])


@dataclass(frozen=True)
class Vista:
    """Lo que debe mostrar el holograma en este instante."""

    titulo: str
    color: str
    icono: str = ""  # vacío = cabeza
    ojos: str = "abiertos"  # abiertos, atentos, felices, apartados, cerrados
    cuenta_atras: float | None = None  # 1 = acaba de callar, 0 = frase cerrada
    trabajando: bool = False


class Holograma:
    def __init__(self, nombre: str = "mascota") -> None:
        self._cabeza = cabeza(nombre)
        cuantos = len(self._cabeza.puntos)
        self._t = 0.0
        self._puntos = np.random.default_rng(3).normal(0, 1.2, (cuantos, 3)).astype(np.float32)
        self._rapidez = np.random.default_rng(5).uniform(3.5, 9, cuantos).astype(np.float32)
        self._brillo = np.random.default_rng(9).uniform(0.6, 1, cuantos).astype(np.float32)
        self._color = np.array([60.0, 220.0, 255.0])
        self._robot = 0.0  # 0 = icono, 1 = cabeza: funde visor, ojos y boca
        self._giro = np.zeros(2)
        self._nivel = 0.0
        self._barras = np.zeros(BARRAS)
        self._onda = np.zeros(48)
        self._silueta = QPolygonF()  # del casco, en el cuadro que se está dibujando

    # --- Animación ---

    def avanzar(self, dt: float, vista: Vista, cuadro: np.ndarray, mirada: tuple[float, float]) -> None:
        """`cuadro` es el último audio del micrófono; `mirada`, hacia dónde está el cursor (-1 a 1)."""
        self._t += dt
        suave = lambda ritmo: 1 - math.exp(-dt * ritmo)  # noqa: E731

        destino = figuras.icono(vista.icono, len(self._puntos)) if vista.icono else self._cabeza.puntos
        self._puntos += (destino - self._puntos) * (1 - np.exp(-dt * self._rapidez))[:, None]
        self._robot += ((0.0 if vista.icono else 1.0) - self._robot) * suave(6)
        objetivo = QColor(vista.color)
        self._color += (np.array(objetivo.getRgb()[:3]) - self._color) * suave(7)

        guinada = 0.32 * mirada[0] + 0.10 * math.sin(self._t * 0.7)
        cabeceo = -0.22 * mirada[1] + 0.05 * math.sin(self._t * 1.1)
        if vista.icono:
            guinada, cabeceo = 0.45 * math.sin(self._t * 1.3), 0.08 * math.sin(self._t)
        elif vista.ojos == "apartados":
            guinada, cabeceo = 0.6, -0.12
        elif vista.ojos == "cerrados":
            guinada, cabeceo = 0.0, -0.18
        self._giro += (np.array([guinada, cabeceo]) - self._giro) * suave(4)

        volumen = float(np.sqrt(np.mean(cuadro**2)))
        nivel = min(1.0, max(0.0, (20 * math.log10(volumen + 1e-6) + 55) / 40))
        self._nivel += (nivel - self._nivel) * suave(18 if nivel > self._nivel else 6)
        espectro = np.abs(np.fft.rfft(cuadro * np.hanning(len(cuadro))))[2 : 2 + BARRAS // 2]
        mitad = (np.log10(espectro + 1e-3) + 1.2).clip(0, 2.4) / 2.4
        barras = np.r_[mitad, mitad[::-1]] * (0.25 + 0.75 * nivel)
        self._barras += (barras - self._barras) * np.where(barras > self._barras, suave(25), suave(8))
        onda = cuadro[: 48 * 10].reshape(48, 10).mean(axis=1) / max(0.02, float(np.abs(cuadro).max()))
        self._onda += (onda * self._nivel - self._onda) * suave(25)

    # --- Dibujo ---

    def pintar(self, p: QPainter, lado: float, vista: Vista) -> None:
        """Dibuja en un cuadrado de `lado` píxeles con origen en (0, 0)."""
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        centro = QPointF(lado / 2, lado * 0.47)
        radio = lado * 0.40
        self._fondo(p, centro, lado)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        self._proyector(p, centro, lado)
        self._anillos(p, centro, radio, vista)
        if self._cabeza.relieve and self._robot > 0.05:
            self._silueta = self._contorno(self._cabeza.relieve.casco, centro, radio * 0.66)
            self._volumen(p, centro, radio * 0.66, self._robot**2)
        self._particulas(p, centro, radio * 0.66, math.ceil(lado))
        if self._robot > 0.05:
            self._cara(p, centro, radio * 0.66, vista)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        self._lineas_de_barrido(p, centro, radio)

    def _tinta(self, alfa: float, blanco: float = 0.0) -> QColor:
        # Se llama más de cien veces por cuadro: con números sueltos va mucho más rápido que con numpy.
        r, g, b = (int(min(255.0, max(0.0, c + (255 - c) * blanco))) for c in self._color.tolist())
        return QColor(r, g, b, int(255 * min(1.0, max(0.0, alfa))))

    def _fondo(self, p: QPainter, centro: QPointF, lado: float) -> None:
        # Sombra oscura: la luz aditiva no se vería sobre una ventana blanca.
        sombra = QRadialGradient(centro, lado * 0.5)
        sombra.setColorAt(0, QColor(3, 12, 22, 238))
        sombra.setColorAt(0.80, QColor(3, 12, 22, 225))
        sombra.setColorAt(1, QColor(3, 12, 22, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sombra)
        p.drawEllipse(centro, lado * 0.5, lado * 0.5)

    def _proyector(self, p: QPainter, centro: QPointF, lado: float) -> None:
        base = QPointF(centro.x(), centro.y() + lado * 0.345)
        luz = QRadialGradient(base, lado * 0.42)
        luz.setColorAt(0, self._tinta(0.30 + 0.25 * self._nivel))
        luz.setColorAt(1, self._tinta(0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(luz)
        p.drawPolygon(QPolygonF([
            QPointF(base.x() - lado * 0.10, base.y()), QPointF(base.x() + lado * 0.10, base.y()),
            QPointF(base.x() + lado * 0.27, base.y() - lado * 0.42),
            QPointF(base.x() - lado * 0.27, base.y() - lado * 0.42),
        ]))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(3):
            fase = (self._t * 0.45 + i / 3) % 1
            p.setPen(QPen(self._tinta(0.75 * (1 - fase)), 1.5))
            p.drawEllipse(base, lado * (0.07 + 0.13 * fase), lado * (0.016 + 0.03 * fase))

    def _anillos(self, p: QPainter, centro: QPointF, radio: float, vista: Vista) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        ritmo = 5.0 if vista.trabajando else 1.0

        def arco(r: float, inicio: float, largo: float, alfa: float, grosor: float) -> None:
            p.setPen(QPen(self._tinta(alfa), grosor, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawArc(QRectF(centro.x() - r, centro.y() - r, 2 * r, 2 * r), int(inicio * 16), int(largo * 16))

        giro = self._t * 22 * ritmo
        for k in range(3):
            arco(radio * 1.13, giro + k * 120, 62, 0.55, 2)
            arco(radio * 1.17, -giro * 0.6 + k * 120 + 40, 24, 0.35, 4)
        arco(radio * 1.08, 0, 360, 0.14, 1)
        if vista.cuenta_atras is not None:  # se vacía: cuando se agota, la frase se cierra
            arco(radio * 1.08, 90, 360 * vista.cuenta_atras, 1.0, 4)

        # Espectro de la voz alrededor de la cabeza.
        angulos = np.linspace(0, 2 * np.pi, BARRAS, endpoint=False) - np.pi / 2
        for angulo, alto in zip(angulos.tolist(), self._barras.tolist()):
            c, s = math.cos(angulo), math.sin(angulo)
            r0, r1 = radio * 0.97, radio * (0.985 + 0.17 * alto)
            p.setPen(QPen(self._tinta(0.25 + 0.75 * alto, 0.3 * alto), 2.2))
            p.drawLine(
                QPointF(centro.x() + c * r0, centro.y() + s * r0),
                QPointF(centro.x() + c * r1, centro.y() + s * r1),
            )

    def _girar(self, vectores: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        (guinada, cabeceo) = self._giro
        cg, sg, cc, sc = math.cos(guinada), math.sin(guinada), math.cos(cabeceo), math.sin(cabeceo)
        x, y, z = vectores.T
        x, z = x * cg + z * sg, z * cg - x * sg
        y, z = y * cc - z * sc, z * cc + y * sc
        return x, y, z

    def _proyectar(self, puntos: np.ndarray, centro: QPointF, escala: float) -> np.ndarray:
        """Gira y pasa a píxeles; la tercera columna es la profundidad (positiva = delante)."""
        x, y, z = self._girar(puntos)
        escala = escala * (1 + 0.035 * self._nivel)
        perspectiva = escala * self._cabeza.distancia / (self._cabeza.distancia - z)
        flotar = 0.02 * math.sin(self._t * 1.6) * escala
        return np.column_stack([centro.x() + x * perspectiva, centro.y() - y * perspectiva + flotar, z])

    def _particulas(self, p: QPainter, centro: QPointF, escala: float, lado: int) -> None:
        vibracion = 0.006 + 0.02 * self._nivel
        ruido = np.sin(self._t * self._rapidez * 1.7 + np.arange(len(self._puntos)))[:, None] * vibracion
        proyectados = self._proyectar(self._puntos * (1 + ruido), centro, escala)
        profundidad = (proyectados[:, 2] + 1) / 2
        barrido = np.exp(-(((proyectados[:, 1] - centro.y()) / escala - 3.2 * ((self._t * 0.22) % 1) + 1.6) ** 2) * 40)
        sigma = max(0.75, escala / 130)
        if self._cabeza.relieve is None:
            luz = self._brillo * (0.30 + 0.75 * profundidad.clip(0, 1) ** 1.6 * self._robot + 0.6 * (1 - self._robot))
            luz = (luz + 0.5 * barrido * profundidad.clip(0, 1)).clip(0, 1)
        else:
            modelado, delante = self._modelado()
            icono = 0.9 * figuras.PUNTOS / len(self._puntos)  # hay más partículas: cada una brilla menos
            luz = self._brillo * (modelado * self._robot + icono * (1 - self._robot))
            luz = (luz + 0.35 * barrido * (delante * self._robot + icono * (1 - self._robot))).clip(0, 1)
            con_luz = luz > 0.02  # las de la nuca no se ven: ni se calculan
            proyectados, luz = proyectados[con_luz], luz[con_luz]
        p.drawImage(0, 0, self._capa_de_luz(proyectados[:, :2], luz, lado, sigma))

    def _modelado(self) -> tuple[np.ndarray, np.ndarray]:
        """Luz de cada partícula según hacia dónde mira su trozo de superficie, y cuánto se ve (0 a 1)."""
        relieve = self._cabeza.relieve
        x, y, z = self._girar(relieve.normales)
        delante = (z / 0.25 + 0.2).clip(0, 1) * relieve.vista.en(*self._giro.tolist())
        foco = (x * _FOCO[0] + y * _FOCO[1] + z * _FOCO[2]).clip(0, 1)
        canto = (1 - z.clip(0, 1)) ** 2.5  # como en un holograma, el borde brilla más que el centro
        return delante * (0.10 + 0.34 * foco**1.5 + 0.40 * canto + 0.22 * relieve.marca), delante

    def _capa_de_luz(self, xy: np.ndarray, luz: np.ndarray, lado: int, sigma: float) -> QImage:
        """Suma un punto con resplandor por partícula; mucho más barato que dibujarlas una a una."""
        pixel = np.floor(xy).astype(np.int32)
        resto = (xy - pixel).astype(np.float32)
        # La gaussiana se separa en X e Y: 8 + 8 exponenciales por partícula en vez de 64.
        cerca_x, cerca_y = (_gauss(_VECINOS - resto[:, e : e + 1], sigma) for e in (0, 1))
        lejos_x, lejos_y = (_gauss(_VECINOS - resto[:, e : e + 1], sigma * 2.6) for e in (0, 1))
        aporte = cerca_y[:, :, None] * cerca_x[:, None, :] + 0.10 * lejos_y[:, :, None] * lejos_x[:, None, :]
        aporte *= luz.astype(np.float32)[:, None, None]
        columnas, filas = pixel[:, :1] + _VECINOS, pixel[:, 1:] + _VECINOS
        dentro_x, dentro_y = (columnas >= 0) & (columnas < lado), (filas >= 0) & (filas < lado)
        aporte *= dentro_y[:, :, None] & dentro_x[:, None, :]  # las que vuelan fuera no iluminan
        indices = filas.clip(0, lado - 1)[:, :, None] * lado + columnas.clip(0, lado - 1)[:, None, :]
        intensidad = np.bincount(indices.ravel(), aporte.ravel(), minlength=lado * lado).astype(np.float32)

        imagen = np.zeros((lado * lado, 4), np.uint8)
        con_luz = np.flatnonzero(intensidad > 0.004)
        intensidad = intensidad[con_luz]
        blanco = 0.35 * (intensidad - 0.75).clip(0)
        canales = [(intensidad * c + blanco).clip(0, 1) * 255 for c in (self._color[::-1] / 255).tolist()]
        imagen[con_luz] = np.column_stack([*canales, np.maximum.reduce(canales)])  # B, G, R, A
        return QImage(imagen.tobytes(), lado, lado, lado * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()

    def _linea(self, p: QPainter, puntos: np.ndarray, centro, escala, alfa: float, grosor: float, cerrada=False) -> None:
        self._trazo(p, self._poligono(puntos, centro, escala), alfa, grosor, cerrada)

    def _poligono(self, puntos: np.ndarray, centro: QPointF, escala: float) -> QPolygonF:
        return QPolygonF([QPointF(x, y) for x, y in self._proyectar(puntos, centro, escala)[:, :2].tolist()])

    def _trazo(self, p: QPainter, poligono: QPolygonF, alfa: float, grosor: float, cerrado: bool = False) -> None:
        """Línea con resplandor, ya en píxeles."""
        dibujar = p.drawPolygon if cerrado else p.drawPolyline
        for ancho, luz, blanco in ((grosor * 3.5, 0.18, 0), (grosor, 1.0, 0.35)):
            p.setPen(QPen(self._tinta(alfa * luz, blanco), ancho, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            dibujar(poligono)

    def _cara(self, p: QPainter, centro: QPointF, escala: float, vista: Vista) -> None:
        visible = self._robot**2
        fino = max(1.2, escala / 90)

        ojos, boca, en_cara = self._cabeza.ojos, self._cabeza.boca, self._cabeza.en_cara

        for trazo in self._cabeza.armazon:
            delante = float(self._proyectar(trazo, centro, escala)[:, 2].mean())
            self._linea(p, trazo, centro, escala, (0.45 + 0.35 * delante) * visible, fino)
        if self._cabeza.relieve:
            self._lineas_del_relieve(p, centro, escala, visible, fino)

        # Visor translúcido.
        visor = self._poligono(self._cabeza.visor, centro, escala)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._tinta((0.05 if self._cabeza.relieve else 0.10) * visible))
        p.drawPolygon(visor)
        p.setBrush(Qt.BrushStyle.NoBrush)
        self._trazo(p, visor, 0.7 * visible, fino, cerrado=True)
        p.save()
        if self._cabeza.relieve:  # muy girada, el ojo del fondo asomaría por fuera del visor
            p.setClipPath(_camino(visor))
            p.setClipPath(_camino(self._silueta), Qt.ClipOperation.IntersectClip)

        # Ojos.
        parpadeo = 1.0
        if vista.ojos in ("abiertos", "atentos", "apartados"):
            fase = self._t % 4.3
            parpadeo = abs(1 - fase / 0.09) if fase < 0.18 else 1.0
        t = np.linspace(0, 2 * np.pi, 26, endpoint=False)
        coseno, seno = (np.sign(v) * np.abs(v) ** ojos.redondez for v in (np.cos(t), np.sin(t)))
        desvio = {"apartados": 0.09}.get(vista.ojos, 0.0)
        for lado in (-1, 1):
            x0, y0 = lado * ojos.x + desvio, ojos.y
            if self._cabeza.relieve:
                self._cuenca(p, x0, lado * ojos.x, centro, escala, visible, fino, vista.ojos)
            medio = ojos.ancho * 13 / 11.5  # la sonrisa y el ojo cerrado son algo más anchos que el ojo
            if vista.ojos == "felices":
                x = np.linspace(-medio, medio, 14)
                sonrisa = en_cara(x0 + x, y0 + medio * (0.07 - 7 * (0.13 * x / medio) ** 2) / 0.13)
                self._linea(p, sonrisa, centro, escala, visible, fino * 3.2 * ojos.grosor)
            elif vista.ojos == "cerrados":
                x = np.linspace(-medio, medio, 8)
                self._linea(p, en_cara(x0 + x, np.full(8, y0)), centro, escala, 0.8 * visible, fino * 2 * ojos.grosor)
            else:
                atento = vista.ojos == "atentos"
                alto = (ojos.alto_atento if atento else ojos.alto) * parpadeo + 0.008
                ancho = ojos.ancho_atento if atento else ojos.ancho
                contorno = en_cara(x0 + ancho * coseno, y0 + alto * seno)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(self._tinta(0.85 * visible, 0.55))
                p.drawPolygon(self._poligono(contorno, centro, escala))
                p.setBrush(Qt.BrushStyle.NoBrush)
                self._linea(p, contorno, centro, escala, 0.6 * visible, fino * 1.5, cerrada=True)

        # Boca: la onda de la voz.
        x = np.linspace(-boca.medio_ancho, boca.medio_ancho, 48)
        bordes = np.sin(np.linspace(0, np.pi, 48))
        onda = en_cara(x, boca.y + boca.amplitud * self._onda * bordes)
        self._linea(p, onda, centro, escala, 0.9 * visible, fino * 1.4)
        p.restore()

    # --- Solo en cabezas sacadas de una malla ---

    def _volumen(self, p: QPainter, centro: QPointF, escala: float, visible: float) -> None:
        """El casco es macizo: tapa el haz del proyector y recoge luz; el visor queda oscuro."""
        visor = self._poligono(self._cabeza.visor, centro, escala)
        p.setPen(Qt.PenStyle.NoPen)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setBrush(QColor(3, 12, 22, int(215 * visible)))
        p.drawPolygon(self._silueta)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        casco = QPainterPath()
        casco.setFillRule(Qt.FillRule.OddEvenFill)
        casco.addPolygon(self._silueta)
        casco.addPolygon(visor)
        luz = QRadialGradient(QPointF(centro.x() - 0.35 * escala, centro.y() - 0.65 * escala), 1.9 * escala)
        luz.setColorAt(0, self._tinta(0.34 * visible, 0.1))
        luz.setColorAt(0.5, self._tinta(0.17 * visible))
        luz.setColorAt(1, self._tinta(0.05 * visible))
        p.setBrush(luz)
        p.drawPath(casco)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _lineas_del_relieve(self, p: QPainter, centro: QPointF, escala: float, visible: float, fino: float) -> None:
        """Aristas de la malla que miran hacia delante, silueta del casco y cuernos."""
        relieve = self._cabeza.relieve
        xy = self._proyectar(relieve.lineas, centro, escala)[:, :2]
        _, _, frente = self._girar(relieve.lineas_normales)
        fuerza = (frente / 0.35 + 0.3).clip(0, 1) * relieve.lineas_fuerza * relieve.lineas_vista.en(*self._giro.tolist())
        # Todo lo que tiene parecida intensidad va en un solo trazo: son pocas pasadas en vez de cientos de líneas.
        nivel = np.ceil(np.minimum(fuerza[1:], fuerza[:-1]) * 4).clip(0, 4).astype(int)
        nivel[relieve.cortes - 1] = 0
        tramos = [QPainterPath() for _ in range(5)]
        anterior, puntos = 0, xy.tolist()
        for i, actual in enumerate(nivel.tolist()):
            if actual:
                if actual != anterior:
                    tramos[actual].moveTo(*puntos[i])
                tramos[actual].lineTo(*puntos[i + 1])
            anterior = actual
        p.setBrush(Qt.BrushStyle.NoBrush)
        for i, tramo in enumerate(tramos[1:], 1):
            p.setPen(QPen(self._tinta(0.17 * i * visible, 0.15), fino, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(tramo)

        self._trazo(p, self._silueta, 0.55 * visible, fino, cerrado=True)
        self._salientes(p, centro, escala, visible, fino)

    def _salientes(self, p: QPainter, centro: QPointF, escala: float, visible: float, fino: float) -> None:
        """Cuernos, discos y pernos: nacen por detrás del borde, así que solo asoma lo que sobresale del casco."""
        contornos = [self._contorno(pieza, centro, escala) for pieza in self._cabeza.relieve.piezas]
        for base, punta, r_base, r_punta in self._cabeza.relieve.cuernos:
            (bx, by, _), (px, py, _) = self._proyectar(np.array([base, punta]), centro, escala).tolist()
            rumbo = math.atan2(py - by, px - bx)
            borde = [QPointF(bx + r_base * escala * math.sin(rumbo), by - r_base * escala * math.cos(rumbo))]
            for k in range(9):
                angulo = rumbo - math.pi / 2 + k * math.pi / 8
                borde.append(QPointF(px + r_punta * escala * math.cos(angulo), py + r_punta * escala * math.sin(angulo)))
            borde.append(QPointF(bx - r_base * escala * math.sin(rumbo), by + r_base * escala * math.cos(rumbo)))
            contornos.append(QPolygonF(borde))

        fuera = QPainterPath()
        fuera.setFillRule(Qt.FillRule.OddEvenFill)
        fuera.addRect(centro.x() - 2 * escala, centro.y() - 2 * escala, 4 * escala, 4 * escala)
        fuera.addPolygon(self._silueta)
        p.save()
        p.setClipPath(fuera)
        for contorno in contornos:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._tinta(0.17 * visible))
            p.drawPolygon(contorno)
            p.setBrush(Qt.BrushStyle.NoBrush)
            self._trazo(p, contorno, 0.6 * visible, fino, cerrado=True)
        p.restore()

    def _contorno(self, envolvente: np.ndarray, centro: QPointF, escala: float) -> QPolygonF:
        """Silueta de una pieza convexa tal como se ve con el giro actual."""
        xy = self._proyectar(envolvente, centro, escala)[:, :2]
        extremos = (xy @ _RUMBOS).argmax(axis=0)  # el punto más alejado en cada rumbo
        contorno = xy[extremos[extremos != np.roll(extremos, 1)]]
        return QPolygonF([QPointF(x, y) for x, y in contorno.tolist()])

    def _cuenca(self, p: QPainter, x: float, x_cuenca: float, centro, escala: float, visible: float, fino: float, gesto: str) -> None:
        """Aro que rodea el ojo en el cristal y el resplandor que deja alrededor."""
        ojos = self._cabeza.ojos
        t = np.linspace(0, 2 * np.pi, 36, endpoint=False)
        aro = self._cabeza.en_cara(x_cuenca + 0.262 * np.cos(t), ojos.y + 0.285 * np.sin(t))
        self._trazo(p, self._poligono(aro, centro, escala), 0.22 * visible, fino, cerrado=True)
        ((cx, cy, _),) = self._proyectar(self._cabeza.en_cara(x, ojos.y), centro, escala).tolist()
        fuerza = 0.12 if gesto == "cerrados" else 0.34 + 0.2 * self._nivel
        halo = QRadialGradient(QPointF(cx, cy), 0.46 * escala)
        halo.setColorAt(0, self._tinta(fuerza * visible))
        halo.setColorAt(0.5, self._tinta(0.4 * fuerza * visible))
        halo.setColorAt(1, self._tinta(0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), 0.46 * escala, 0.46 * escala)
        p.setBrush(Qt.BrushStyle.NoBrush)

    def _lineas_de_barrido(self, p: QPainter, centro: QPointF, radio: float) -> None:
        p.setPen(QPen(QColor(0, 8, 16, 46), 1))
        y = centro.y() - radio * 0.95 + (self._t * 9) % 4
        while y < centro.y() + radio * 0.95:
            medio = math.sqrt(max(0.0, (radio * 0.95) ** 2 - (y - centro.y()) ** 2))
            p.drawLine(QPointF(centro.x() - medio, y), QPointF(centro.x() + medio, y))
            y += 4


def _camino(poligono: QPolygonF) -> QPainterPath:
    camino = QPainterPath()
    camino.setFillRule(Qt.FillRule.WindingFill)
    camino.addPolygon(poligono)
    camino.closeSubpath()
    return camino


def _gauss(distancia: np.ndarray, sigma: float) -> np.ndarray:
    return np.exp(-(distancia**2) / np.float32(2 * sigma**2))


def fuente(pixeles: float, gruesa: bool = False) -> QFont:
    letra = QFont("Segoe UI")
    letra.setPixelSize(max(9, round(pixeles)))
    letra.setWeight(QFont.Weight.DemiBold if gruesa else QFont.Weight.Normal)
    return letra
