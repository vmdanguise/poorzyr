"""Flujo completo sin micrófono ni Orca."""

import json
from dataclasses import replace

import numpy as np
import pytest

from voz_poorzyr import atajo
from voz_poorzyr.aplicacion import Aplicacion
from voz_poorzyr.entrega import EntregaOrca, ErrorEntrega
from voz_poorzyr.segmentador import MUESTRAS_CUADRO, a_cuadros

from test_poorzyr import cargar_plantilla

CONFIG = replace(cargar_plantilla(), exigir_nombre=False, silencio_fin_s=10.0, correcciones={"Poorsir": "POORZYR"})


class WhisperFalso:
    """La «voz» es audio a 1.0; devuelve los textos dados, en orden."""

    def __init__(self, *textos):
        self.textos = list(textos)
        self.previos = []

    def probabilidad_voz(self, cuadro):
        return float(cuadro[0])

    def transcribir(self, audio, previo):
        self.previos.append(previo)
        texto = self.textos.pop(0)
        if isinstance(texto, Exception):
            raise texto
        return texto


class EntregaFalsa:
    def __init__(self, error=None):
        self.recibidos, self.error = [], error

    def entregar(self, texto):
        if self.error:
            raise self.error
        self.recibidos.append(texto)


def audio(*tramos):
    for segundos, voz in tramos:
        for _ in range(a_cuadros(segundos)):
            yield np.full(MUESTRAS_CUADRO, float(voz), np.float32)


def ejecutar(tmp_path, whisper, entrega, *tramos, antes=lambda app: None, config=CONFIG):
    app = Aplicacion(config, whisper, entrega, tmp_path / "registro.jsonl")
    antes(app)
    app.ejecutar(audio(*tramos))
    ruta = tmp_path / "registro.jsonl"
    lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
    return app, [json.loads(linea) for linea in lineas]


def test_una_frase_larga_llega_en_un_solo_mensaje(tmp_path):
    entrega = EntregaFalsa()
    whisper = WhisperFalso("Hola Poorsir, mira", "el proyecto de Maya.")
    _, registro = ejecutar(tmp_path, whisper, entrega, (35, 1), (10.1, 0))
    assert entrega.recibidos == ["Hola POORZYR, mira el proyecto de Maya."]
    assert whisper.previos == ["", "Hola Poorsir, mira"]
    assert registro[0]["resultado"] == "entregado a POORZYR"


def test_modo_prueba_solo_registra(tmp_path):
    _, registro = ejecutar(tmp_path, WhisperFalso("Hola."), None, (2, 1), (10.1, 0))
    assert [(r["texto"], r["resultado"]) for r in registro] == [("Hola.", "prueba: no enviado")]


def test_los_inventos_no_se_entregan(tmp_path):
    entrega = EntregaFalsa()
    _, registro = ejecutar(tmp_path, WhisperFalso("¡Gracias por ver el video!"), entrega, (1, 1), (10.1, 0))
    assert entrega.recibidos == [] and registro == []


def test_si_la_entrega_falla_el_texto_se_conserva_y_la_escucha_sigue(tmp_path):
    app, registro = ejecutar(
        tmp_path, WhisperFalso("Uno.", "Dos."), EntregaFalsa(ErrorEntrega("Orca cerrado")),
        (2, 1), (10.1, 0), (2, 1), (10.1, 0),
    )
    assert [r["texto"] for r in registro] == ["Uno.", "Dos."]
    assert app.ultimo.tipo == "error" and registro[1]["resultado"] == "NO ENTREGADO: Orca cerrado"


def test_si_whisper_falla_en_un_trozo_se_nota_en_el_mensaje(tmp_path):
    entrega = EntregaFalsa()
    ejecutar(tmp_path, WhisperFalso(RuntimeError("motor"), "el final."), entrega, (35, 1), (10.1, 0))
    assert entrega.recibidos == ["[trozo no transcrito] el final."]


def test_al_cerrar_la_aplicacion_no_se_envia_lo_que_quedo_a_medias(tmp_path):
    entrega = EntregaFalsa()
    _, registro = ejecutar(tmp_path, WhisperFalso("A medias"), entrega, (2, 1), antes=Aplicacion.cerrar)
    assert entrega.recibidos == []
    assert registro[0]["resultado"].startswith("no enviado")


def test_exigiendo_el_nombre_lo_demas_ni_se_envia_ni_se_guarda(tmp_path):
    entrega = EntregaFalsa()
    whisper = WhisperFalso("Mirá, esto ya anda.", "Porcir, abre Maya.", RuntimeError("motor"))
    app, registro = ejecutar(
        tmp_path, whisper, entrega, (2, 1), (10.1, 0), (2, 1), (10.1, 0), (2, 1), (10.1, 0),
        config=replace(CONFIG, exigir_nombre=True),
    )
    assert entrega.recibidos == ["POORZYR, abre Maya."]
    assert [r["texto"] for r in registro] == ["POORZYR, abre Maya."]
    assert app.ultimo.tipo == "error", "si Whisper falla, el nombre pudo perderse: hay que avisar"


# --- Entrega en Orca: se sustituye la llamada a orca.exe ---


@pytest.fixture
def orca(monkeypatch, tmp_path):
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    entrega = EntregaOrca("orca_session_id:abc", "POORZYR", str(ejecutable))
    entrega.llamadas, entrega.respuestas = [], []

    def llamar(*argumentos, espera=60):
        entrega.llamadas.append(argumentos)
        return entrega.respuestas.pop(0)

    monkeypatch.setattr(entrega, "_llamar", llamar)
    return entrega


ACEPTADO = {"ok": True, "result": {"status": "accepted"}}


def test_envio_aceptado(orca):
    orca.respuestas = [ACEPTADO]
    orca.entregar("--now no es una opción")
    assert orca.llamadas == [("agent", "send", "orca_session_id:abc", "--text=--now no es una opción")]


def test_respuesta_perdida_se_consulta_sin_duplicar(orca):
    perdida = {"ok": False, "error": {"code": "runtime_timeout", "data": {"orchestrationRequestId": "id-1"}}}
    orca.respuestas = [perdida, ACEPTADO]
    orca.entregar("hola")
    assert orca.llamadas[1] == (*orca.llamadas[0], "--retry-request", "id-1")


def test_envio_rechazado_no_se_reintenta(orca):
    orca.respuestas = [{"ok": False, "error": {"code": "agent_unknown", "message": "No existe"}}]
    with pytest.raises(ErrorEntrega, match="agent_unknown: No existe"):
        orca.entregar("hola")
    assert len(orca.llamadas) == 1


def _lugar(tipo, *titulos):
    return {"ok": True, "result": {"kind": tipo, "places": [{"title": t} for t in titulos]}}


def test_busca_el_chat_por_el_nombre_del_bot(monkeypatch, tmp_path):
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    chats = {"ok": True, "result": {"agents": [
        {"orcaSessionId": "t1", "kind": "terminal", "title": "Beetlejuice"},
        {"orcaSessionId": "b1", "kind": "chat", "title": "Beetlejuice"},
        {"orcaSessionId": "v1", "kind": "chat", "title": "POORZYR"},
    ]}}
    monkeypatch.setattr(EntregaOrca, "_llamar", lambda self, *a, **k: chats)
    assert EntregaOrca("", "beetlejuice", str(ejecutable)).sesion == "orca_session_id:b1"
    with pytest.raises(ErrorEntrega, match="Chats abiertos: Beetlejuice, POORZYR"):
        EntregaOrca("", "Otro", str(ejecutable))


def test_sin_sesion_usa_y_abre_el_chat_home_del_bot(monkeypatch, tmp_path):
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    llamadas = []
    chats = {"ok": True, "result": {"chats": [{"id": "otro", "home": False}, {"id": "casa", "home": True}]}}
    monkeypatch.setattr(EntregaOrca, "_llamar", lambda self, *a, **k: llamadas.append(a) or chats)
    assert EntregaOrca("", "Beetlejuice", str(ejecutable)).sesion == "orca_session_id:casa"
    assert llamadas[-1] == ("bot", "chats", "open", "casa", "--bot", "Beetlejuice")


def test_toma_el_nombre_del_chat_de_la_sesion(monkeypatch, tmp_path):
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    monkeypatch.setattr(EntregaOrca, "_llamar", lambda self, *a, **k: _lugar("chat", "Beetlejuice"))
    assert EntregaOrca("orca_session_id:b1", "", str(ejecutable)).titulo == "Beetlejuice"


def test_espera_y_devuelve_la_respuesta_del_bot(orca):
    orca._espera = 60
    aceptado = {"ok": True, "result": {"status": "accepted", "requestId": "r1"}}
    leido = {"ok": True, "result": {"entries": [{"role": "user", "text": "hola"}, {"role": "assistant", "text": "¡Hola!"}]}}
    orca.respuestas = [aceptado, {"ok": True, "result": {"status": "done"}}, leido]
    assert orca.entregar("hola") == "¡Hola!"
    assert orca.llamadas[1][:3] == ("agent", "wait", "r1")


def test_comprobar_acepta_solo_el_chat_esperado(orca):
    orca.respuestas = [_lugar("chat", "POORZYR")]
    assert "POORZYR" in orca.comprobar()
    for respuestas in ([_lugar("chat", "Otro")], [_lugar("terminal", "POORZYR")], [_lugar("chat"), {"ok": False}, _lugar("chat")]):
        orca.respuestas = respuestas
        with pytest.raises(ErrorEntrega):
            orca.comprobar()


def test_comprobar_reabre_el_chat_cerrado(orca):
    orca.respuestas = [_lugar("chat"), {"ok": True}, _lugar("chat", "POORZYR")]
    assert "POORZYR" in orca.comprobar()
    assert orca.llamadas[1] == ("bot", "chats", "open", "abc", "--bot", "POORZYR")


# --- Atajo ---


def test_interpretar_atajos():
    assert atajo.interpretar("ctrl+alt+m") == (0x3, ord("M"))
    assert atajo.interpretar("F9") == (0, 0x78)
    for malo in ("m", "ctrl+ñ", "super+m"):
        with pytest.raises(ValueError):
            atajo.interpretar(malo)


def test_el_atajo_ocupado_da_error_claro():
    atajo.registrar("ctrl+alt+shift+f24", lambda: None)
    with pytest.raises(RuntimeError, match="ya está en uso"):
        atajo.registrar("ctrl+alt+shift+f24", lambda: None)
