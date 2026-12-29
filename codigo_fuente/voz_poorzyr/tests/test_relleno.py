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
    """El dueño no quiere frases ni palabras: solo grabaciones cortitas («aah», «mmh»); la voz de Windows las deletrea."""
    import wave

    from voz_poorzyr.voz_salida import sonido

    for ruido in FRASES + TARDANDO:
        ruta = sonido(ruido)
        assert ruta is not None, ruido
        with wave.open(str(ruta)) as archivo:
            assert archivo.getnframes() / archivo.getframerate() < 0.8  # cortitos


def test_el_texto_del_bot_nunca_pide_un_sonido():
    from voz_poorzyr.voz_salida import SONIDO, sonido

    assert sonido("aah") is None and sonido("sonido:aah") is None
    assert sonido(SONIDO + "..\\..\\algo") is None and sonido(SONIDO + "no_existe") is None


def test_voz_windows_toca_el_sonido_sin_powershell(monkeypatch):
    from voz_poorzyr import voz_salida

    tocados, leidos = [], []
    voz = voz_salida.VozWindows()
    monkeypatch.setattr(voz, "_tocar", tocados.append)
    monkeypatch.setattr(voz, "_correr", lambda *a, **k: leidos.append(a))
    voz.decir(FRASES[0])
    voz.decir(voz_salida.SONIDO + "no_existe")
    assert [r.name for r in tocados] == ["aah.wav"] and leidos == []


def test_voz_windows_abierta_dice_varias_frases_con_un_solo_proceso(monkeypatch):
    """Mejora 13: la voz de Windows queda abierta; cada frase va por una línea y no abre PowerShell de nuevo."""
    import io

    from voz_poorzyr import voz_salida

    lanzados = []

    class MotorFalso:
        def __init__(self, orden, **_):
            lanzados.append(orden)
            self.dichas, self._respuestas = [], io.BytesIO(b"listo\n")
            self.stdin = self
            self.stdout = self

        def write(self, datos):
            self.dichas.append(datos.decode().strip())
            self._respuestas = io.BytesIO(b"fin\n")

        def flush(self):
            pass

        def readline(self):
            return self._respuestas.readline()

        def poll(self):
            return None

        def kill(self):
            pass

    monkeypatch.setattr(voz_salida.subprocess, "Popen", MotorFalso)
    voz = voz_salida.VozWindows()
    voz._usar_abierto = True
    voz.decir("Hola.")
    voz.decir("Un byte son **ocho** bits.")
    assert len(lanzados) == 1 and voz._abierto.dichas == ["Hola.", "Un byte son ocho bits."]


def test_si_la_voz_abierta_no_arranca_usa_la_de_siempre(monkeypatch):
    from voz_poorzyr import voz_salida

    def falla(*_a, **_k):
        raise OSError("sin PowerShell")

    leidos = []
    monkeypatch.setattr(voz_salida.subprocess, "Popen", falla)
    voz = voz_salida.VozWindows()
    voz._usar_abierto = True
    monkeypatch.setattr(voz, "_correr", lambda orden, texto, **_: leidos.append(texto))
    voz.decir("Hola.")
    assert leidos == ["Hola."]


def test_config_con_nombre_de_sonido(tmp_path):
    app, _, _ = _app(tmp_path, CerebroLento(0), relleno_frases=("mmh", "Pensando."))
    from voz_poorzyr.voz_salida import SONIDO

    assert app._relleno._frases == (SONIDO + "mmh", "Pensando.")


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
