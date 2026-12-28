"""Velocidad: respuestas al instante, síntesis dicha mientras el bot escribe y lectura del chat."""

import threading
from dataclasses import replace
from datetime import datetime

import pytest

from voz_poorzyr import rapidas
from voz_poorzyr.entrega import EntregaOrca, _respuesta_a

from test_poorzyr import CONFIG, CerebroFalso, app_con

LUNES = datetime(2026, 12, 21, 9, 5)


@pytest.mark.parametrize("texto, esperado", [
    ("¿Qué hora es?", "Son las 09:05."),
    ("Beetlejuice, qué hora es por favor", "Son las 09:05."),
    ("¿Qué día es hoy?", "Hoy es lunes 21 de diciembre."),
    ("Abrí la calculadora.", "Abro calculadora."),
    ("¿Qué hora es en Tokio?", None),
    ("Abrí el proyecto de Maya y renderizá.", None),
    ("Abrí blender.", None),
])
def test_respuestas_al_instante(texto, esperado):
    assert rapidas.responder(texto, "Beetlejuice", ahora=LUNES, abrir=lambda d: True) == esperado


def test_programas_de_config():
    abiertos = []
    dicho = rapidas.responder("Abrí Blender", programas={"blender": "C:/b.exe"}, abrir=abiertos.append)
    assert abiertos == ["C:/b.exe"] and dicho is None  # append devuelve None: si no abre, no dice que abrió


def test_la_app_no_molesta_al_cerebro(tmp_path):
    cerebro = CerebroFalso()
    app, voz = app_con(tmp_path, cerebro, replace(CONFIG, rapidas=True))
    app._terminar_frase("POORZYR, ¿qué hora es?")
    assert cerebro.recibidos == [] and voz.dichos[0].startswith("Son las ")
    app2, _ = app_con(tmp_path, cerebro, CONFIG)
    app2._terminar_frase("POORZYR, ¿qué hora es?")
    assert cerebro.recibidos == ["POORZYR, ¿qué hora es?"]


class OrcaQueEscribe:
    """Entrega con `al_avanzar`: dice lo parcial antes de terminar."""

    def __init__(self, partes):
        self.partes, self.recibidos = partes, []

    def entregar(self, texto, al_avanzar=None):
        self.recibidos.append(texto)
        for parte in self.partes:
            al_avanzar(parte)
        return self.partes[-1]


def test_dice_la_sintesis_apenas_llega_y_no_la_repite(tmp_path):
    orca = OrcaQueEscribe(["VOZ: Son tres pasos.", "VOZ: Son tres pasos.\nTEXTO: 1.", "VOZ: Son tres pasos.\nTEXTO: 1. Abrí.\n2. Guardá."])
    app, voz = app_con(tmp_path, orca)
    app._terminar_frase("POORZYR, ¿cómo exporto?")
    assert voz.dichos == ["Son tres pasos."]
    assert app.ultimo.detalle == "Son tres pasos." and app.ultimo.escrito == "1. Abrí.\n2. Guardá."


def test_sin_texto_dice_al_final(tmp_path):
    orca = OrcaQueEscribe(["VOZ: List", "VOZ: Listo."])
    app, voz = app_con(tmp_path, orca)
    app._terminar_frase("POORZYR, abre Maya.")
    assert voz.dichos == ["Listo."]


def test_respuesta_solo_despues_de_mi_mensaje():
    entradas = [{"role": "user", "text": "viejo"}, {"role": "assistant", "text": "respuesta vieja"},
                {"role": "user", "text": "nuevo pedido\n\n(formato)"}]
    assert _respuesta_a(entradas, "nuevo pedido\n\n(formato)") is None
    entradas.append({"role": "assistant", "text": "VOZ: hola"})
    assert _respuesta_a(entradas, "nuevo pedido\n\n(formato)") == "VOZ: hola"


def test_orca_avisa_mientras_escribe(tmp_path, monkeypatch):
    """Mientras `agent wait` sigue abierto, las lecturas con el turno «working» se pasan a `al_avanzar`."""
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    termino = threading.Event()
    yo = {"role": "user", "text": "hola"}

    def llamar(self, *a, **k):
        if a[1] == "send":
            return {"ok": True, "result": {"status": "accepted", "requestId": "r1"}}
        if a[1] == "wait":
            termino.wait(5)
            return {"ok": True, "result": {"status": "done"}}
        if termino.is_set():
            return {"ok": True, "result": {"state": "done", "entries": [yo, {"role": "assistant", "text": "VOZ: Sí.\nTEXTO: ab"}]}}
        return {"ok": True, "result": {"state": "working", "entries": [yo, {"role": "assistant", "text": "VOZ: Sí.\nTEXTO: a"}]}}

    monkeypatch.setattr(EntregaOrca, "_llamar", llamar)
    monkeypatch.setattr("voz_poorzyr.entrega.partir", lambda t, n: ["hola"])
    orca = EntregaOrca("orca_session_id:a", "B", str(ejecutable), esperar_respuesta_s=5)
    vistos = []
    assert orca.entregar("hola", al_avanzar=lambda t: vistos.append(t) or termino.set()) == "VOZ: Sí.\nTEXTO: ab"
    assert vistos == ["VOZ: Sí.\nTEXTO: a"]


def test_deja_de_leer_cuando_la_voz_esta_completa(tmp_path, monkeypatch):
    """Mejora 8: lee seguido mientras escribe la parte VOZ; con «TEXTO:» empezado ya no hace falta leer más."""
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    termino, lecturas = threading.Event(), []
    yo = {"role": "user", "text": "hola"}
    escritos = ["VOZ: Sí", "VOZ: Sí. Claro.", "VOZ: Sí. Claro.\nTEXTO: a"]

    def llamar(self, *a, **k):
        if a[1] == "send":
            return {"ok": True, "result": {"status": "accepted", "requestId": "r1"}}
        if a[1] == "wait":
            termino.wait(5)
            return {"ok": True, "result": {"status": "done"}}
        if termino.is_set():
            return {"ok": True, "result": {"state": "done", "entries": [yo, {"role": "assistant", "text": escritos[-1] + "bc"}]}}
        lecturas.append(1)
        texto = escritos[min(len(lecturas), len(escritos)) - 1]
        return {"ok": True, "result": {"state": "working", "entries": [yo, {"role": "assistant", "text": texto}]}}

    monkeypatch.setattr(EntregaOrca, "_llamar", llamar)
    monkeypatch.setattr("voz_poorzyr.entrega.partir", lambda t, n: ["hola"])
    orca = EntregaOrca("orca_session_id:a", "B", str(ejecutable), esperar_respuesta_s=5, lectura_s=0.05)
    vistos = []
    hilo = threading.Thread(target=lambda: vistos.append(orca.entregar("hola", al_avanzar=vistos.append)))
    hilo.start()
    for _ in range(40):
        if len(vistos) >= 3:
            break
        threading.Event().wait(0.05)
    threading.Event().wait(0.3)  # tiempo de sobra para varias lecturas más, si siguiera leyendo
    assert len(lecturas) == 3 and orca.lecturas == 3
    termino.set()
    hilo.join(5)
    assert vistos[-1] == "VOZ: Sí. Claro.\nTEXTO: abc"
