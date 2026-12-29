"""Mejora 21: frases de relleno mientras el bot piensa, sin pisar la respuesta real."""

import random
import threading
import time
from dataclasses import replace

from voz_poorzyr.aplicacion import Aplicacion
from voz_poorzyr.relleno import FRASES, TARDANDO, Relleno
from voz_poorzyr.voz_salida import Interrumpible

from test_poorzyr import CONFIG, SinOido, VozFalsa


def _esperar(condicion, segundos=2.0):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return condicion()


def test_solo_onomatopeyas_nunca_frases():
    """El dueño no quiere frases ni palabras: solo ruidos estirados («eeeee», «aaaah», «mmmmm»)."""
    import re

    for ruido in FRASES + TARDANDO:
        palabras = re.findall(r"\w+", ruido.lower())
        assert palabras and all(re.fullmatch(r"(?:e+|a+h?|m+)", p) for p in palabras), ruido


def test_si_tarda_dice_una_y_despues_otra_de_ya_casi():
    dichas = []
    relleno = Relleno(dichas.append, primero_s=0.05, segundo_s=0.15)
    relleno.empezar()
    assert _esperar(lambda: len(dichas) == 2)
    assert dichas[0] in FRASES and dichas[1] in TARDANDO
    time.sleep(0.2)
    assert len(dichas) == 2  # nunca más de dos por pedido


def test_si_la_respuesta_llega_antes_no_dice_nada():
    dichas = []
    relleno = Relleno(dichas.append, primero_s=0.1, segundo_s=0.3)
    relleno.empezar()
    relleno.parar()
    time.sleep(0.2)
    assert dichas == []


def test_no_repite_las_ultimas():
    dichas = []
    relleno = Relleno(dichas.append, frases=("a", "b", "c", "d"), tardando=(), azar=random.Random(1))
    for _ in range(4):
        dichas.append(relleno._elegir(relleno._frases))
    assert dichas[0] != dichas[1] and dichas[1] != dichas[2] and dichas[2] != dichas[3]


class CerebroLento:
    """Como Orca: tarda en escribir y avisa con `al_avanzar` cuando tiene frases."""

    def __init__(self, espera):
        self.espera, self.recibidos = espera, []

    def entregar(self, texto, al_avanzar=None):
        self.recibidos.append(texto)
        time.sleep(self.espera)
        if al_avanzar:
            al_avanzar("VOZ: Un byte son ocho bits.\nTEXTO: detalle")
        return "VOZ: Un byte son ocho bits.\nTEXTO: detalle"


def _app(tmp_path, cerebro, **cambios):
    voz_falsa = VozFalsa()
    voz = Interrumpible(voz_falsa)
    config = replace(CONFIG, relleno_s=0.05, relleno_tarde_s=5.0, **cambios)
    return Aplicacion(config, SinOido(), cerebro, tmp_path / "registro.jsonl", voz=voz), voz_falsa, voz


def test_la_app_rellena_antes_de_la_respuesta(tmp_path):
    app, dichos, voz = _app(tmp_path, CerebroLento(0.3))
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    assert _esperar(lambda: not voz.hablando and len(dichos.dichos) == 2)
    assert dichos.dichos[0] in FRASES and dichos.dichos[1] == "Un byte son ocho bits."


def test_si_contesta_rapido_no_hay_relleno(tmp_path):
    app, dichos, voz = _app(tmp_path, CerebroLento(0.0))
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    time.sleep(0.15)
    assert _esperar(lambda: not voz.hablando)
    assert dichos.dichos == ["Un byte son ocho bits."]


def test_lo_instantaneo_no_se_rellena(tmp_path):
    app, dichos, voz = _app(tmp_path, CerebroLento(0.3), rapidas=True)
    app._terminar_frase("POORZYR, ¿qué hora es?")
    time.sleep(0.15)
    assert _esperar(lambda: not voz.hablando)
    assert len(dichos.dichos) == 1 and dichos.dichos[0].startswith("Son las")


def test_desactivado_no_dice_nada(tmp_path):
    app, dichos, voz = _app(tmp_path, CerebroLento(0.2), relleno=False)
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    assert _esperar(lambda: not voz.hablando and dichos.dichos)
    assert dichos.dichos == ["Un byte son ocho bits."]


def test_con_voz_que_bloquea_no_hay_relleno(tmp_path):
    """Sin Interrumpible el relleno demoraría la respuesta: no se usa."""
    app = Aplicacion(replace(CONFIG, relleno_s=0.01), SinOido(), CerebroLento(0.1), tmp_path / "r.jsonl", voz=VozFalsa())
    assert app._relleno is None


def test_frases_propias_de_la_config(tmp_path):
    app, dichos, voz = _app(tmp_path, CerebroLento(0.3), relleno_frases=("Pensando, pensando.",))
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    assert _esperar(lambda: not voz.hablando and len(dichos.dichos) == 2)
    assert dichos.dichos[0] == "Pensando, pensando."


def test_los_tiempos_separan_relleno_de_respuesta(tmp_path):
    import json

    app, dichos, voz = _app(tmp_path, CerebroLento(0.3))
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    ruta = tmp_path / "tiempos.jsonl"
    assert _esperar(lambda: ruta.exists())
    medida = json.loads(ruta.read_text(encoding="utf-8").splitlines()[-1])
    assert medida["relleno"] < medida["primera_voz"]
