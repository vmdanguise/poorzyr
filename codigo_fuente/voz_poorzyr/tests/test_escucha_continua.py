"""Sigue escuchando mientras espera al bot: lo nuevo hace cola, no se mezcla y su propia voz no es un pedido."""

import queue
import threading
import time
from dataclasses import replace

import numpy as np
import pytest

from voz_poorzyr import voz_salida
from voz_poorzyr.aplicacion import Aplicacion
from voz_poorzyr.segmentador import MUESTRAS_CUADRO, a_cuadros

from test_poorzyr import CONFIG

BASE = replace(CONFIG, silencio_fin_s=1.0, corte_rapido_s=0.0, activo_s=20, relleno=False)


def _esperar(condicion, segundos=3.0):
    fin = time.monotonic() + segundos
    while not condicion() and time.monotonic() < fin:
        time.sleep(0.005)
    return condicion()


class Oido:
    def __init__(self, *textos):
        self.textos, self.transcritos = list(textos), 0

    def probabilidad_voz(self, cuadro):
        return float(cuadro[0])

    def transcribir(self, _audio, _previo=""):
        self.transcritos += 1
        return self.textos.pop(0)


class Bot:
    """Cada pedido queda esperando hasta que la prueba lo suelta."""

    def __init__(self):
        self.recibidos, self.sueltas = [], queue.Queue()
        self.a_la_vez = self._dentro = 0

    def entregar(self, texto):
        self._dentro += 1
        self.a_la_vez = max(self.a_la_vez, self._dentro)
        self.recibidos.append(texto)
        try:
            return self.sueltas.get(timeout=5)
        finally:
            self._dentro -= 1


class Voz:
    """Como la de Windows: tarda en decir cada frase hasta que la prueba la deja terminar o la callan."""

    def __init__(self, frena=False):
        self.dichos, self.fin, self.frena, self.calladas = [], threading.Event(), frena, 0

    def decir(self, texto):
        self.dichos.append(texto)
        if self.frena:
            self.fin.wait(5)

    def callar(self):
        self.calladas += 1
        self.fin.set()


class Charla:
    """La aplicación corriendo como en la PC: el audio entra por una cola mientras la prueba mira qué pasa."""

    def __init__(self, tmp_path, oido, bot, voz, config=BASE):
        self.oido, self.cuadros = oido, queue.Queue()
        self.app = Aplicacion(config, oido, bot, tmp_path / "registro.jsonl", voz=voz)
        self.hilo = threading.Thread(target=self.app.ejecutar, args=(self._cuadros(),), daemon=True)
        self.hilo.start()

    def _cuadros(self):
        while (cuadro := self.cuadros.get()) is not None:
            yield cuadro

    def _audio(self, segundos, voz):
        for _ in range(a_cuadros(segundos)):
            self.cuadros.put(np.full(MUESTRAS_CUADRO, float(voz), np.float32))

    def empezar_a_hablar(self):
        self._audio(1, 1)
        assert _esperar(lambda: self.cuadros.empty() and self.app.en_frase)

    def callar(self):
        antes = self.oido.transcritos
        self._audio(1.1, 0)
        assert _esperar(lambda: self.oido.transcritos > antes and not self.app._oyendo)

    def decir(self):
        self.empezar_a_hablar()
        self.callar()

    def cerrar(self):
        self.cuadros.put(None)
        self.hilo.join(5)
        assert not self.hilo.is_alive()


def test_mientras_el_bot_piensa_sigue_oyendo_y_los_pedidos_van_de_a_uno_en_orden(tmp_path):
    bot, voz = Bot(), Voz()
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "POORZYR, dos.", "POORZYR, tres."), bot, voz)
    charla.decir()
    assert _esperar(lambda: len(bot.recibidos) == 1)
    charla.decir()
    charla.decir()  # los dos se transcriben aunque el primero todavía no contestó
    assert bot.recibidos == ["POORZYR, uno."] and charla.app.ocupado
    for i, respuesta in enumerate(("Respuesta uno.", "Respuesta dos.", "Respuesta tres."), 1):
        assert _esperar(lambda: len(bot.recibidos) == i)
        bot.sueltas.put(respuesta)
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno.", "POORZYR, dos.", "POORZYR, tres."] and bot.a_la_vez == 1
    assert voz.dichos == ["Respuesta uno.", "Respuesta dos.", "Respuesta tres."]
    assert "cola" not in charla.app.tiempos.medidos[0] and charla.app.tiempos.medidos[1]["cola"] > 0
    assert not charla.app.ocupado


def test_su_voz_no_es_un_pedido_aunque_se_atienda_cuando_ya_termino(tmp_path):
    bot, voz = Bot(), Voz(frena=True)
    habla = voz_salida.Interrumpible(voz, auriculares=True)
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "va a llover toda la tarde."), bot, habla)
    charla.decir()
    bot.sueltas.put("Hoy va a llover toda la tarde.")
    assert _esperar(lambda: voz.dichos and habla.diciendo)
    charla.empezar_a_hablar()  # el eco empieza mientras suena…
    voz.fin.set()
    assert _esperar(lambda: not habla.hablando)
    charla.callar()  # …y la frase se cierra cuando ya calló (en modo activo, sin exigir el nombre)
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno."]


@pytest.mark.parametrize("auriculares", [True, False])
def test_para_mientras_piensa_no_dice_esa_respuesta_y_atiende_la_siguiente(tmp_path, auriculares):
    bot, voz = Bot(), Voz()
    habla = voz_salida.Interrumpible(voz, auriculares=auriculares)
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "Para.", "POORZYR, dos."), bot, habla)
    charla.decir()
    assert _esperar(lambda: len(bot.recibidos) == 1)
    charla.decir()
    assert charla.app.ultimo.tipo == "callado"  # al instante, sin esperar al bot
    charla.decir()
    bot.sueltas.put("Respuesta uno.")
    assert _esperar(lambda: len(bot.recibidos) == 2)
    bot.sueltas.put("Respuesta dos.")
    charla.cerrar()
    assert _esperar(lambda: not habla.hablando)
    assert bot.recibidos == ["POORZYR, uno.", "POORZYR, dos."] and voz.dichos == ["Respuesta dos."]


def test_no_empieza_a_hablar_encima_de_lo_que_estas_diciendo(tmp_path):
    bot, voz = Bot(), Voz()
    habla = voz_salida.Interrumpible(voz)  # parlantes: al hablar pausaría el micrófono
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "POORZYR, dos."), bot, habla)
    charla.decir()
    charla.empezar_a_hablar()
    bot.sueltas.put("Respuesta uno.")
    time.sleep(0.3)
    assert voz.dichos == [], "espera a que termines la frase"
    charla.callar()
    assert _esperar(lambda: voz.dichos == ["Respuesta uno."])
    bot.sueltas.put("Respuesta dos.")
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno.", "POORZYR, dos."]


def test_un_ruido_continuo_no_la_deja_muda(monkeypatch):
    monkeypatch.setattr(voz_salida, "ESPERA_A_QUE_TERMINES_S", 0.1)
    voz = Voz()
    habla = voz_salida.Interrumpible(voz)
    habla.te_oigo = lambda: True
    habla.decir("Hola.")
    assert _esperar(lambda: voz.dichos == ["Hola."])


def test_lo_dicho_antes_de_una_pregunta_no_la_confirma(tmp_path):
    bot = Bot()
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "POORZYR, borra todos los proyectos.", "POORZYR, confirmo."),
                    bot, Voz())
    charla.decir()
    assert _esperar(lambda: len(bot.recibidos) == 1)
    charla.decir()
    charla.decir()  # «confirmo» antes de haber oído ninguna pregunta
    bot.sueltas.put("Respuesta uno.")
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno."]
    assert charla.app.ultimo.tipo == "confirmar" and charla.app._pendiente is not None


def test_una_charla_sin_el_nombre_mientras_piensa_no_se_vuelve_pedido(tmp_path):
    bot, voz = Bot(), Voz()
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "che, pasame el mate."), bot, voz)
    charla.decir()
    assert _esperar(lambda: len(bot.recibidos) == 1)
    charla.decir()  # oída en modo pasivo: ni se encola, aunque al responder se abra el modo activo
    bot.sueltas.put("Respuesta uno.")
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno."]


def test_un_seguimiento_en_modo_activo_entra_sin_el_nombre_y_un_chau_en_cola_lo_cierra(tmp_path):
    bot, voz = Bot(), Voz()
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "POORZYR, dos.", "chau.", "y ahora tres."), bot, voz)
    charla.decir()
    bot.sueltas.put("Respuesta uno.")
    assert _esperar(lambda: not charla.app.ocupado)
    for _ in range(3):  # en modo activo, mientras piensa «dos»
        charla.decir()
    bot.sueltas.put("Respuesta dos.")
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno.", "POORZYR, dos."] and not charla.app.en_modo_activo


def test_el_nombre_corta_lo_que_suena_sin_perder_la_respuesta_que_esta_pensando(tmp_path):
    bot, voz = Bot(), Voz(frena=True)
    habla = voz_salida.Interrumpible(voz, auriculares=True)
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "POORZYR, dos.", "POORZYR, tres."), bot, habla)
    charla.decir()
    bot.sueltas.put("Respuesta uno muy larga.")
    assert _esperar(lambda: habla.diciendo)
    charla.decir()  # corta la respuesta uno y pide «dos»
    assert voz.calladas == 1
    assert _esperar(lambda: len(bot.recibidos) == 2)
    voz.fin.clear()
    voz.frena = False
    charla.decir()
    bot.sueltas.put("Respuesta dos.")
    bot.sueltas.put("Respuesta tres.")
    charla.cerrar()
    assert _esperar(lambda: not habla.hablando)
    assert voz.dichos == ["Respuesta uno muy larga.", "Respuesta dos.", "Respuesta tres."]


def test_si_un_pedido_falla_los_siguientes_se_atienden(tmp_path):
    class Roto(Bot):
        def entregar(self, texto):
            respuesta = super().entregar(texto)
            if isinstance(respuesta, Exception):
                raise respuesta
            return respuesta

    bot, voz = Roto(), Voz()
    charla = Charla(tmp_path, Oido("POORZYR, uno.", "POORZYR, dos."), bot, voz)
    charla.decir()
    charla.decir()
    bot.sueltas.put(RuntimeError("falla inesperada"))
    bot.sueltas.put("Respuesta dos.")
    charla.cerrar()
    assert bot.recibidos == ["POORZYR, uno.", "POORZYR, dos."] and voz.dichos == ["Respuesta dos."]
