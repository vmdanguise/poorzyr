"""Mejora 20: cuánto tarda cada etapa de un pedido (tiempos.py, `--tiempos`)."""

import json
import threading
import time
from dataclasses import replace

from voz_poorzyr import tiempos
from voz_poorzyr.aplicacion import Aplicacion, _cronometro
from voz_poorzyr.segmentador import FinFrase
from voz_poorzyr.voz_salida import Interrumpible

from test_poorzyr import CONFIG, CerebroFalso, SinOido, VozFalsa, app_con


def medidas(tmp_path):
    ruta = tmp_path / "tiempos.jsonl"
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines()] if ruta.exists() else []


def test_un_pedido_al_cerebro_queda_medido(tmp_path):
    app, voz = app_con(tmp_path, CerebroFalso("Listo."))
    app._terminar_frase("POORZYR, contame algo.")
    [medida] = medidas(tmp_path)
    assert medida["tipo"] == "respondido" and medida["silencio"] == CONFIG.silencio_fin_s
    assert {"guardia", "privacidad", "cerebro", "primer_texto", "primera_voz", "fin", "total"} <= medida.keys()
    assert medida["total"] >= medida["silencio"]
    assert "contame" not in json.dumps(medida)  # nunca el texto dicho


def test_lo_ignorado_en_modo_pasivo_no_se_mide(tmp_path):
    app, _ = app_con(tmp_path, CerebroFalso())
    app._terminar_frase("hola, ¿cómo andás?")
    assert medidas(tmp_path) == []


def test_al_instante_se_mide_sin_cerebro(tmp_path):
    app, _ = app_con(tmp_path, CerebroFalso(), replace(CONFIG, rapidas=True))
    app._terminar_frase("POORZYR, ¿qué hora es?")
    [medida] = medidas(tmp_path)
    assert "local" in medida and "cerebro" not in medida


def test_el_oido_de_antes_no_cuenta_como_espera():
    inicio = 100.0
    crono = _cronometro(inicio, [("oido", 98.0, 99.0), ("oido", 99.5, 100.4)])
    assert round(crono.etapas["antes"], 2) == 1.5 and round(crono.etapas["oido"], 2) == 0.4


def test_el_fin_de_frase_lleva_su_momento(tmp_path):
    """Por el camino real (cola de eventos): el reloj arranca en el FinFrase, no al terminar de transcribir.

    El último trozo se transcribe después de que callaste: eso sí te hace esperar («oído tras callar»).
    """

    class OidoLento(SinOido):
        def transcribir(self, audio, previo=""):
            time.sleep(0.05)
            return "POORZYR, contame algo."

    from voz_poorzyr.segmentador import Trozo
    import numpy as np

    app = Aplicacion(CONFIG, OidoLento(), CerebroFalso(), tmp_path / "registro.jsonl", voz=VozFalsa())
    app._eventos.put(Trozo(1, np.zeros(512, np.float32)))
    app._eventos.put(FinFrase(1, momento=time.monotonic()))
    app._eventos.put(None)
    app._transcribir()
    [medida] = medidas(tmp_path)
    assert medida["oido"] >= 0.04 and "antes" not in medida
    assert medida["fin"] >= medida["oido"]


def test_con_voz_en_otro_hilo_espera_a_que_suene(tmp_path):
    """Interrumpible dice en otro hilo: la medida se guarda cuando suena la primera frase."""
    sonando = threading.Event()

    class VozLenta(VozFalsa):
        def decir(self, texto):
            sonando.wait(2)
            super().decir(texto)

    voz = Interrumpible(VozLenta())
    app = Aplicacion(CONFIG, SinOido(), CerebroFalso("Listo."), tmp_path / "registro.jsonl", voz=voz)
    app._terminar_frase("POORZYR, contame algo.")
    sonando.set()
    for _ in range(100):
        if medidas(tmp_path):
            break
        time.sleep(0.02)
    [medida] = medidas(tmp_path)
    assert "primera_voz" in medida and "hasta_oirla" in medida


def test_si_la_callan_antes_igual_se_guarda():
    crono = tiempos.Cronometro()
    avisos = []
    aviso = crono.esperar_voz()
    crono.al_terminar(avisos.append)
    assert avisos == []
    aviso(False)
    assert avisos == [crono] and "primera_voz" not in crono.hitos


def test_resumen_separa_cerebro_de_lo_instantaneo():
    lista = [{"tipo": "respondido", "silencio": 0.9, "cerebro": c, "fin": c + 0.1, "total": c + 1.0} for c in (2, 4, 9)]
    lista.append({"tipo": "respondido", "silencio": 0.9, "local": 0.01, "fin": 0.02, "total": 0.92})
    texto = tiempos.resumen(lista)
    assert "cerebro (3 pedidos)" in texto and "al instante y avisos (1 pedidos)" in texto
    assert "4.00" in texto and "9.00" in texto  # mediana y peor del cerebro
    assert "Todavía no hay" in tiempos.resumen([])


def test_linea_para_la_consola():
    medida = tiempos.medir(tiempos.Cronometro(0.0), "respondido", 0.9)
    assert "silencio 0.90" in tiempos.linea(medida)
