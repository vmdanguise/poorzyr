"""«¿Dónde está el botón…?»: el bot ve la pantalla y se le señala el lugar."""

import struct
import zlib
from pathlib import Path

import numpy as np
import pytest

from voz_poorzyr import pantalla
from voz_poorzyr.aplicacion import Aplicacion

from test_poorzyr import CONFIG, SinOido, VozFalsa

CAPTURA = pantalla.Captura(Path("C:/x/pantalla.png"), 1568, 882, 2560 / 1568)


@pytest.mark.parametrize("texto", [
    "Rayita, ¿qué ves en mi pantalla?",
    "Rayita, ¿dónde está el botón de guardar?",
    "Rayita, señalame dónde hago clic para exportar.",
    "Rayita, ¿en qué botón toco?",
])
def test_pide_pantalla(texto):
    assert pantalla.pide_pantalla(texto)


@pytest.mark.parametrize("texto", ["Rayita, ¿qué es un byte?", "Rayita, abrí Blender.", "Rayita, ¿dónde queda Roma?"])
def test_no_pide_pantalla(texto):
    assert not pantalla.pide_pantalla(texto)


def test_extraer_pasa_a_pixeles_de_pantalla():
    limpio, senales = pantalla.extraer("SEÑALAR: 784,441 Guardar\nVOZ: Es el disquete de arriba.", CAPTURA)
    assert limpio == "VOZ: Es el disquete de arriba."
    assert senales == [pantalla.Senal(1280, 720, None, None, "Guardar")]


def test_extraer_zona_y_sin_senal():
    _, senales = pantalla.extraer("SEÑALAR: 0,0,100,50\nVOZ: Ahí.", CAPTURA)
    assert (senales[0].x2, senales[0].y2) == (163, 82)
    assert pantalla.extraer("VOZ: No hay nada.", CAPTURA) == ("VOZ: No hay nada.", [])


def test_a_medio_escribir_no_se_dice():
    assert pantalla.sin_senal("SEÑALAR: 78") == ""
    assert pantalla.sin_senal("SEÑALAR: 784,441 Guardar\nVOZ: Es") == "VOZ: Es"


def test_png_valido():
    rgb = np.zeros((2, 3, 3), np.uint8)
    rgb[0, 0] = (255, 0, 0)
    datos = pantalla._png(rgb)
    assert datos[:8] == b"\x89PNG\r\n\x1a\n"
    ancho, alto = struct.unpack(">II", datos[16:24])
    assert (ancho, alto) == (3, 2)
    largo = struct.unpack(">I", datos[33:37])[0]
    filas = zlib.decompress(datos[41:41 + largo])
    assert filas[:4] == b"\x00\xff\x00\x00"


def test_achicar():
    rgb = np.full((40, 60, 3), 200, np.uint8)
    assert pantalla._achicar(rgb, 30, 20).shape == (20, 30, 3)


class PantallaFalsa(pantalla.Pantalla):
    def __init__(self):
        super().__init__(Path("."))
        self.capturas, self.senaladas, self.borradas = 0, [], 0

    def capturar(self):
        self.capturas += 1
        return CAPTURA

    def borrar(self):
        self.borradas += 1

    def senalar(self, senales):
        self.senaladas.extend(senales)


class BotQueVe:
    responde = True

    def __init__(self, respuesta):
        self.recibidos, self.respuesta = [], respuesta

    def entregar(self, texto):
        self.recibidos.append(texto)
        return self.respuesta


def app_con_pantalla(tmp_path, bot):
    app = Aplicacion(CONFIG, SinOido(), bot, tmp_path / "registro.jsonl", voz=(voz := VozFalsa()))
    app._pantalla = PantallaFalsa()
    return app, voz


def test_ve_la_pantalla_y_senala(tmp_path):
    bot = BotQueVe("SEÑALAR: 784,441 Guardar\nVOZ: Es el disquete de arriba a la izquierda.")
    app, voz = app_con_pantalla(tmp_path, bot)
    app._terminar_frase("POORZYR, ¿dónde está el botón de guardar?")
    assert "pantalla.png" in bot.recibidos[0]
    assert app._pantalla.senaladas == [pantalla.Senal(1280, 720, None, None, "Guardar")]
    assert voz.dichos == ["Es el disquete de arriba a la izquierda."]
    assert app._pantalla.borradas == 1


def test_sin_mencionar_la_pantalla_no_captura(tmp_path):
    bot = BotQueVe("VOZ: Ocho bits.")
    app, _ = app_con_pantalla(tmp_path, bot)
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    assert app._pantalla.capturas == 0 and "pantalla" not in bot.recibidos[0]


def test_la_pantalla_nunca_sale_de_la_cache(tmp_path):
    bot = BotQueVe("VOZ: Veo el escritorio.")
    app, _ = app_con_pantalla(tmp_path, bot)
    app._terminar_frase("POORZYR, ¿qué ves en mi pantalla?")
    app._terminar_frase("POORZYR, ¿qué ves en mi pantalla?")
    assert len(bot.recibidos) == 2


def test_mientras_escribe_senala_y_no_dice_la_linea(tmp_path):
    app, voz = app_con_pantalla(tmp_path, BotQueVe(""))
    app._captura, dicho = CAPTURA, []
    app._decir_sintesis("SEÑALAR: 784,441 Guardar\nVOZ: Está arriba. Es un disquete", dicho)
    assert app._pantalla.senaladas and dicho == ["Está arriba."]
    assert voz.dichos == ["Está arriba."]


def test_sin_orca_no_hay_pantalla(tmp_path):
    from test_poorzyr import CerebroFalso

    app = Aplicacion(CONFIG, SinOido(), CerebroFalso(), tmp_path / "r.jsonl")
    assert app._pantalla is None
