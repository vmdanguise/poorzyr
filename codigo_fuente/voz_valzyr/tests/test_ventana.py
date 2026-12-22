import os
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from voz_valzyr import cabezas, dibujos, figuras  # noqa: E402
from voz_valzyr.aplicacion import Resultado  # noqa: E402
from voz_valzyr.config import RAIZ, cargar  # noqa: E402
from voz_valzyr.holograma import Holograma, Vista  # noqa: E402
from voz_valzyr.ventana import vista_actual  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def qt():
    yield QGuiApplication.instance() or QApplication([])


def vista(ahora=100.0, conectado=True, silenciado=False, **app):
    base = dict(en_frase=False, segundos_para_cerrar=3.0, segundos_silencio_fin=3.0, ocupado=False, ultimo=None)
    return vista_actual(
        SimpleNamespace(**(base | app)), SimpleNamespace(conectado=conectado, silenciado=silenciado), ahora
    )


def test_el_estado_del_microfono_manda_sobre_todo_lo_demas():
    assert "SIN MICRÓFONO" in vista(conectado=False, silenciado=True, en_frase=True).titulo
    silenciado = vista(silenciado=True, en_frase=True)
    assert silenciado.titulo == "MICRÓFONO SILENCIADO" and silenciado.icono == dibujos.SILENCIADO


def test_al_hablar_escucha_y_al_callar_cuenta_atras():
    assert vista(en_frase=True).titulo == "TE ESCUCHO"
    assert vista(en_frase=True).cuenta_atras is None
    pausa = vista(en_frase=True, segundos_para_cerrar=1.5)
    assert pausa.cuenta_atras == 0.5 and pausa.titulo == "PAUSA · CIERRO EN 2 S"


def test_tras_entregar_dibuja_el_tema_luego_sonrie_y_vuelve():
    ultimo = Resultado("entregado", "VALZYR, abre la carpeta.", "", momento=100.0)
    assert vista(101, ultimo=ultimo).icono == dibujos.icono_para("carpeta")
    assert vista(103.5, ultimo=ultimo).ojos == "felices"
    assert vista(110, ultimo=ultimo).titulo == "ESCUCHANDO"


def test_un_fallo_de_entrega_se_ve_y_lo_ignorado_no_parece_entregado():
    assert vista(101, ultimo=Resultado("error", "x", "Orca cerrado", 100.0)).icono == dibujos.AVISO
    ignorado = vista(101, ultimo=Resultado("ignorado", "abre la carpeta", "", 100.0))
    assert ignorado.titulo == "NO ERA PARA VALZYR" and not ignorado.icono


@pytest.mark.parametrize("texto, palabra", [
    ("VALZYR, créame un proyecto nuevo en el disco H.", "carpeta"),
    ("VALZYR, abre Houdini.", "houdini"),
    ("VALZYR, haz una animación.", "animacion"),
    ("VALZYR, ¿qué hora es?", "hora"),
])
def test_icono_segun_el_pedido(texto, palabra):
    assert dibujos.icono_para(texto) == dibujos.icono_para(palabra) != dibujos.ENVIADO


def test_sin_tema_conocido_o_con_raiz_corta_a_medias_dibuja_el_avion():
    assert dibujos.icono_para("VALZYR, continúa con el botón.") == dibujos.ENVIADO


@pytest.mark.parametrize("nombre", cabezas.NOMBRES)
def test_todas_las_figuras_tienen_las_mismas_particulas_y_caben(nombre):
    iconos = {i for _, i in dibujos._ICONOS} | {dibujos.ENVIADO, dibujos.SILENCIADO, dibujos.AVISO}
    cabeza = cabezas.cabeza(nombre).puntos
    for puntos in [cabeza, *(figuras.icono(i, len(cabeza)) for i in iconos)]:
        assert puntos.shape == (len(cabeza), 3)
        assert np.abs(puntos).max() < 1.4 and np.ptp(puntos[:, 0]) > 0.3


@pytest.mark.parametrize("nombre", cabezas.NOMBRES)
@pytest.mark.parametrize("ojos", ["abiertos", "atentos", "felices", "apartados", "cerrados"])
def test_el_holograma_dibuja_con_silencio_y_con_voz_fuerte(ojos, nombre):
    holograma = Holograma(nombre)
    for cuadro in (np.zeros(512, np.float32), np.ones(512, np.float32)):
        holograma.avanzar(0.03, Vista("x", "#35dcff", ojos=ojos, cuenta_atras=0.5), cuadro, (1, -1))
    imagen = QImage(200, 200, QImage.Format.Format_ARGB32_Premultiplied)
    imagen.fill(0)
    pintor = QPainter(imagen)
    holograma.pintar(pintor, 200, Vista("x", "#35dcff", ojos=ojos))
    pintor.end()
    assert imagen.pixelColor(100, 94).alpha() > 200 and imagen.pixelColor(0, 0).alpha() == 0


def pintada(holograma, **estado):
    imagen = QImage(380, 380, QImage.Format.Format_ARGB32_Premultiplied)
    imagen.fill(0)
    pintor = QPainter(imagen)
    holograma.pintar(pintor, 380, Vista("x", "#35dcff", **estado))
    pintor.end()
    return np.frombuffer(imagen.constBits(), np.uint8).reshape(380, 380, 4)[:, :, 1].astype(float)


def test_la_mascota_tiene_ojos_luminosos_visor_oscuro_y_cuernos():
    holograma = Holograma("mascota")
    holograma._puntos, holograma._robot, holograma._t = holograma._cabeza.puntos.copy(), 1.0, 1.0
    verde = pintada(holograma)  # de frente: centro (190, 178.6) y 100 píxeles por unidad
    zona = lambda x, y, r=3: verde[round(178.6 - 100 * y) - r :, round(190 + 100 * x) - r :][: 2 * r, : 2 * r].mean()  # noqa: E731
    for lado in (-1, 1):
        assert zona(lado * 0.43, -0.23) > 180  # ojo
        assert zona(lado * 0.75, 1.0) > zona(lado * 1.0, 1.0) + 15  # cuerno, y al lado nada
        assert zona(lado * 1.15, 0.08) > 40  # disco
    assert zona(0, -0.25) < 40 < zona(0, 0.75)  # visor oscuro, casco iluminado


def test_lo_que_tapa_el_casco_deja_de_verse_al_girar_sin_saltos():
    vista = cabezas.cabeza("mascota").relieve.vista
    x = cabezas.cabeza("mascota").puntos[:, 0]
    disco_derecho = x > 1.05
    assert vista.en(-0.6, 0)[disco_derecho].mean() > 0.7 > 0.2 > vista.en(0.6, 0)[disco_derecho].mean()
    pasos = np.array([vista.en(g, 0.05) for g in np.linspace(-0.9, 0.9, 181)])  # fuera de la tabla no falla
    assert pasos.min() > -1e-6 and pasos.max() < 1 + 1e-5 and np.abs(np.diff(pasos, axis=0)).max() < 0.1


def test_la_cabeza_se_elige_en_config_y_la_de_fabrica_es_la_mascota(tmp_path):
    texto = (RAIZ / "config.toml").read_text(encoding="utf-8")
    lineas = [linea for linea in texto.splitlines() if not linea.startswith("cabeza")]

    def con(linea):
        ruta = tmp_path / "config.toml"
        ruta.write_text("\n".join([*lineas, linea]), encoding="utf-8")
        return cargar(ruta)

    assert con("").cabeza == "mascota"  # un config.toml de antes de que existiera la opción
    assert con('cabeza = "robot"').cabeza == "robot"
    with pytest.raises(ValueError, match="mascota o robot"):
        con('cabeza = "gato"')
