"""Mejora 19: un chat de voz propio que se cambia por uno nuevo cada tantos pedidos, o al decir «chat nuevo»."""

import json

import pytest

from voz_poorzyr import entrega as modulo
from voz_poorzyr.aplicacion import _CHAT_NUEVO
from voz_poorzyr.entrega import EntregaOrca
from voz_poorzyr.memoria import limpiar_pedido


class OrcaFalsa:
    """Lo mínimo de la CLI de Orca: chats del bot, envíos y la apertura de un chat nuevo al pedírselo al bot."""

    def __init__(self):
        self.chats = [{"id": "home", "home": True}]
        self.enviados, self.cerrados = [], []
        self.abre = True

    def __call__(self, _self, *a, **_k):
        if a[:2] == ("bot", "chats") and len(a) == 4:
            return {"ok": True, "result": {"chats": list(self.chats)}}
        if a[:3] == ("bot", "chats", "close"):
            ids = [x for x in a[3:] if x not in ("--bot", "Rayita")]
            self.cerrados += ids
            self.chats = [c for c in self.chats if c["id"] not in ids]
            return {"ok": True}
        if a[:3] == ("bot", "chats", "open"):
            return {"ok": True}
        if a[:2] == ("agent", "send"):
            texto = a[3].removeprefix("--text=")
            self.enviados.append((a[2], texto))
            if "--chat new" in texto and self.abre:
                self.chats.append({"id": f"voz{len(self.chats)}", "title": "Rayita (voz)",
                                   "lastTurn": {"state": "settled"}})
            return {"ok": True, "result": {"status": "accepted", "requestId": "r"}}
        return {"ok": True, "result": {"status": "done"}}


@pytest.fixture
def orca(monkeypatch, tmp_path):
    falsa = OrcaFalsa()
    monkeypatch.setattr(EntregaOrca, "_llamar", lambda self, *a, **k: falsa(self, *a, **k))
    monkeypatch.setattr(modulo.time, "sleep", lambda _s: None)
    ejecutable = tmp_path / "orca.exe"
    ejecutable.write_text("")
    return falsa, str(ejecutable), tmp_path / "chat_voz.json"


def test_sin_renovar_usa_el_home_como_siempre(orca):
    falsa, ejecutable, archivo = orca
    e = EntregaOrca("", "Rayita", ejecutable, renovar_cada=0, archivo_chat=archivo)
    e.entregar("hola")
    assert e.sesion == "orca_session_id:home" and not archivo.exists()


def test_abre_su_chat_de_voz_y_lo_recuerda(orca):
    falsa, ejecutable, archivo = orca
    e = EntregaOrca("", "Rayita", ejecutable, renovar_cada=20, archivo_chat=archivo)
    e._renovando.acquire()  # espera a que termine el chat nuevo de arranque
    e._renovando.release()
    assert e.sesion == "orca_session_id:voz1"
    assert falsa.enviados[0][0] == "orca_session_id:home" and "Rayita (voz)" in falsa.enviados[0][1]
    assert falsa.cerrados == []  # el Home nunca se cierra
    e.entregar("hola")
    assert json.loads(archivo.read_text()) == {"sesion": "orca_session_id:voz1", "pedidos": 1}
    otra = EntregaOrca("", "Rayita", ejecutable, renovar_cada=20, archivo_chat=archivo)
    assert (otra.sesion, otra.pedidos) == ("orca_session_id:voz1", 1)  # al volver a arrancar sigue en el mismo


def test_cada_tantos_pedidos_pasa_a_uno_nuevo_y_cierra_el_viejo(orca):
    falsa, ejecutable, archivo = orca
    e = EntregaOrca("", "Rayita", ejecutable, renovar_cada=2, archivo_chat=archivo)
    e.renovar(esperar=False)  # ya renovando: no abre dos
    with e._renovando:
        pass
    e.entregar("uno")
    e.entregar("dos")
    with e._renovando:
        pass
    assert e.sesion == "orca_session_id:voz2" and falsa.cerrados == ["voz1"] and e.pedidos == 0


def test_si_el_bot_no_abre_el_chat_sigue_en_el_de_antes(orca):
    falsa, ejecutable, archivo = orca
    falsa.abre = False
    e = EntregaOrca("", "Rayita", ejecutable, renovar_cada=20, archivo_chat=archivo)
    with e._renovando:
        pass
    assert e.sesion == "orca_session_id:home"
    e.entregar("hola")
    assert falsa.enviados[-1][0] == "orca_session_id:home"


@pytest.mark.parametrize("frase", ["Rayita, chat nuevo.", "Rayita, abrí un chat nuevo", "Rayita, empecemos una conversación nueva",
                                   "Rayita, otro chat nuevo"])
def test_frases_de_chat_nuevo(frase):
    assert _CHAT_NUEVO.match(limpiar_pedido(frase, "Rayita"))


@pytest.mark.parametrize("frase", ["Rayita, ¿qué es un chat nuevo de Slack?", "Rayita, abrí el chat de Teams"])
def test_no_son_chat_nuevo(frase):
    assert not _CHAT_NUEVO.match(limpiar_pedido(frase, "Rayita"))
