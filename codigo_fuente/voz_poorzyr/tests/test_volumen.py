"""Subir, bajar, fijar, silenciar y consultar el volumen al instante, sin modelo."""

import sys
from dataclasses import replace

import pytest

from voz_poorzyr import rapidas, volumen

from test_poorzyr import CONFIG, CerebroFalso, app_con


class VolumenFalso:
    def __init__(self, nivel=40, mudo=False, anda=True):
        self.nivel, self.mudo, self.anda = nivel, mudo, anda

    def leer(self):
        return (self.nivel, self.mudo) if self.anda else None

    def poner(self, nivel=None, mudo=None):
        if nivel is not None:
            self.nivel = nivel
        if mudo is not None:
            self.mudo = mudo
        return True


@pytest.mark.parametrize("texto, nivel, dicho", [
    ("Subí el volumen.", 50, "Volumen al 50."),
    ("Rayita, subile un poco al volumen", 45, "Volumen al 45."),
    ("Subí el volumen bastante", 60, "Volumen al 60."),
    ("Bajá el volumen, por favor.", 30, "Volumen al 30."),
    ("Bajale un poquito al sonido", 35, "Volumen al 35."),
    ("Más fuerte", 50, "Volumen al 50."),
    ("Más bajo", 30, "Volumen al 30."),
    ("Poné el volumen en 70.", 70, "Volumen al 70."),
    ("Volumen al 25%", 25, "Volumen al 25."),
    ("Volumen al treinta y cinco por ciento", 35, "Volumen al 35."),
    ("Poné el volumen a la mitad", 50, "Volumen al 50."),
    ("Volumen al máximo", 100, "Volumen al 100."),
])
def test_cambia_el_volumen(texto, nivel, dicho):
    sistema = VolumenFalso(40)
    assert rapidas.responder(texto, "Rayita", volumen=sistema) == dicho
    assert sistema.nivel == nivel


def test_no_pasa_de_los_limites():
    sistema = VolumenFalso(95)
    assert rapidas.responder("subí mucho el volumen", volumen=sistema) == "Volumen al 100."
    sistema.nivel = 3
    assert rapidas.responder("bajá el volumen", volumen=sistema) == "Volumen al 0."


def test_silenciar_activar_y_consultar():
    sistema = VolumenFalso(40)
    assert rapidas.responder("Silenciá el sonido", volumen=sistema) == "Sonido silenciado." and sistema.mudo
    assert rapidas.responder("¿Cuánto está el volumen?", volumen=sistema) == "El volumen está en 40, silenciado."
    assert rapidas.responder("Activá el sonido", volumen=sistema) == "Sonido activado, al 40." and not sistema.mudo


def test_cambiar_el_nivel_quita_el_silencio():
    sistema = VolumenFalso(40, mudo=True)
    rapidas.responder("subí el volumen", volumen=sistema)
    assert (sistema.nivel, sistema.mudo) == (50, False)


@pytest.mark.parametrize("texto", [
    "Subí el video a YouTube.",
    "Bajá el archivo de la web.",
    "¿Qué volumen tiene un cubo de 2 metros?",
    "Poné el volumen al 300",
    "Subí el volumen de la tele del living",
])
def test_lo_demas_va_al_cerebro(texto):
    sistema = VolumenFalso(40)
    assert rapidas.responder(texto, volumen=sistema) is None and sistema.nivel == 40


def test_sin_acceso_al_volumen_lo_dice():
    assert rapidas.responder("subí el volumen", volumen=VolumenFalso(anda=False)) == "No puedo leer el volumen de esta PC."


def test_la_app_lo_responde_sin_modelo(tmp_path, monkeypatch):
    sistema = VolumenFalso(40)
    monkeypatch.setattr(rapidas, "_volumen_del_sistema", lambda: sistema)
    cerebro = CerebroFalso()
    app, voz = app_con(tmp_path, cerebro, replace(CONFIG, rapidas=True))
    app._terminar_frase("POORZYR, bajá el volumen.")
    assert cerebro.recibidos == [] and voz.dichos == ["Volumen al 30."] and sistema.nivel == 30


@pytest.mark.skipif(sys.platform != "win32", reason="IAudioEndpointVolume es de Windows")
def test_lee_el_volumen_real_de_windows():
    """Solo lee: no cambia el volumen de la PC donde corren los tests."""
    nivel, mudo = volumen.leer()
    assert 0 <= nivel <= 100 and isinstance(mudo, bool)
