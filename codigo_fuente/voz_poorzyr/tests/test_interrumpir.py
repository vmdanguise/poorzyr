"""Mientras habla sigue escuchando: «NOMBRE» o «para» la hacen callar."""

import sys
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from voz_poorzyr import voz_salida
from voz_poorzyr.estados import vista_actual
from voz_poorzyr.texto import pide_callar

from test_poorzyr import CONFIG, CerebroFalso, app_con


class VozLenta:
    """Habla hasta que la callan (o 2 s); anota lo que llegó a decir."""

    def __init__(self):
        self.dichos, self.callada = [], threading.Event()
        self.empezo = threading.Event()

    def decir(self, texto):
        self.dichos.append(texto)
        self.empezo.set()
        self.callada.wait(2)

    def callar(self):
        self.callada.set()


class VozQueHabla:
    """Como `Interrumpible`, pero sin hilo: `hablando` se fija a mano."""

    def __init__(self, diciendo="Hoy hace calor en Buenos Aires y va a llover a la noche."):
        self.hablando, self.diciendo = True, diciendo
        self.dichos, self.calladas = [], 0

    def decir(self, texto):
        self.dichos.append(texto)

    def callar(self):
        self.calladas += 1
        self.hablando = False


def _esperar(condicion, segundos=2.0):
    fin = time.monotonic() + segundos
    while not condicion() and time.monotonic() < fin:
        time.sleep(0.01)
    return condicion()


@pytest.mark.parametrize("texto", ["Para.", "¡Basta!", "Callate ya.", "POORZYR, para.", "Rayita, callate por favor.",
                                   "Silencio.", "Stop", "Pará, pará."])
def test_ordenes_de_callar(texto):
    assert pide_callar(texto, "POORZYR", ("Rayita",))


@pytest.mark.parametrize("texto", ["Para mañana necesito el render.", "Basta de texturas feas, cambialas.",
                                   "POORZYR, abrí Blender.", "", "Ya está."])
def test_no_son_ordenes_de_callar(texto):
    assert not pide_callar(texto, "POORZYR", ("Rayita",))


def test_interrumpible_corta_y_descarta_lo_que_esperaba():
    lenta = VozLenta()
    voz = voz_salida.Interrumpible(lenta)
    voz.decir("Primera frase larga.")
    voz.decir("Segunda frase que ya no se dice.")
    assert lenta.empezo.wait(1) and voz.hablando
    voz.callar()
    assert _esperar(lambda: not voz.hablando)
    assert lenta.dichos == ["Primera frase larga."]
    voz.decir("Después de callar, vuelve a hablar.")
    assert _esperar(lambda: len(lenta.dichos) == 2)


def test_interrumpible_no_bloquea_al_que_habla():
    voz = voz_salida.Interrumpible(VozLenta())
    inicio = time.monotonic()
    voz.decir("Algo largo.")
    assert time.monotonic() - inicio < 0.5
    voz.callar()


def test_si_la_voz_falla_deja_de_estar_hablando():
    class Rota:
        def decir(self, _texto):
            raise RuntimeError("sin parlantes")

    voz = voz_salida.Interrumpible(Rota())
    voz.decir("Hola.")
    assert _esperar(lambda: not voz.hablando)


def _app_hablando(tmp_path, voz=None, config=CONFIG):
    cerebro = CerebroFalso("Listo.")
    app, _ = app_con(tmp_path, cerebro, config)
    app._voz = voz or VozQueHabla()
    return app, app._voz, cerebro


def test_para_la_calla_sin_mandar_nada(tmp_path):
    app, voz, cerebro = _app_hablando(tmp_path)
    app._terminar_frase("Para.")
    assert voz.calladas == 1 and cerebro.recibidos == [] and app.ultimo.tipo == "callado"


def test_el_nombre_la_calla_y_atiende_el_pedido_nuevo(tmp_path):
    app, voz, cerebro = _app_hablando(tmp_path)
    app._terminar_frase("POORZYR, mejor abrí Blender.")
    assert voz.calladas == 1 and cerebro.recibidos == ["POORZYR, mejor abrí Blender."]


def test_el_nombre_en_medio_de_la_frase_tambien_la_calla(tmp_path):
    app, voz, cerebro = _app_hablando(tmp_path)
    app._terminar_frase("Esperá, esperá POORZYR.")
    assert voz.calladas == 1
    assert cerebro.recibidos == [], "no empieza por el nombre: se calla pero no hay pedido"


def test_lo_demas_mientras_habla_se_ignora(tmp_path):
    app, voz, cerebro = _app_hablando(tmp_path, config=replace(CONFIG, exigir_nombre=False))
    app._terminar_frase("Che, ¿comemos algo?")
    assert voz.calladas == 0 and cerebro.recibidos == []


def test_su_propio_eco_no_la_interrumpe(tmp_path):
    voz = VozQueHabla("Eso es delicado. Para hacerlo igual, di POORZYR, confirmo.")
    app, voz, cerebro = _app_hablando(tmp_path, voz)
    app._terminar_frase("Para hacerlo igual di POORZYR confirmo.")
    assert voz.calladas == 0 and cerebro.recibidos == []


def test_sin_hablar_para_es_una_frase_normal(tmp_path):
    app, voz, cerebro = _app_hablando(tmp_path, config=replace(CONFIG, exigir_nombre=False))
    voz.hablando = False
    app._terminar_frase("Para.")
    assert voz.calladas == 0 and cerebro.recibidos == ["Para."]


def test_la_vista_muestra_que_habla(tmp_path):
    app, _, _ = _app_hablando(tmp_path)
    microfono = SimpleNamespace(conectado=True, silenciado=False, pausado=False)
    assert vista_actual(app, microfono, 0).titulo == "RESPONDIENDO EN VOZ ALTA"


@pytest.mark.skipif(sys.platform != "win32", reason="voz de Windows")
def test_voz_windows_se_puede_callar(monkeypatch):
    lanzados = []

    class PopenFalso:
        def __init__(self, orden, **_):
            self.matado = threading.Event()
            lanzados.append(self)

        def communicate(self, _datos, timeout):
            self.matado.wait(timeout=2)

        def poll(self):
            return 0 if self.matado.is_set() else None

        def kill(self):
            self.matado.set()

        def wait(self):
            pass

    monkeypatch.setattr(voz_salida.subprocess, "Popen", PopenFalso)
    voz = voz_salida.VozWindows()
    hilo = threading.Thread(target=voz.decir, args=("Hola, esto es largo.",))
    hilo.start()
    assert _esperar(lambda: lanzados)
    inicio = time.monotonic()
    voz.callar()
    hilo.join(2)
    assert not hilo.is_alive() and time.monotonic() - inicio < 1
