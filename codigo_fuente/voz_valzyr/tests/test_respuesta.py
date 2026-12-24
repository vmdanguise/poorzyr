"""Respuesta del bot: síntesis hablada y detalle escrito."""

from voz_valzyr.entrega import EntregaOrca
from voz_valzyr.respuesta import FORMATO, MAXIMO_VOZ, separar

from test_poorzyr import CerebroFalso, app_con


def test_voz_y_texto():
    r = separar("VOZ: Son tres pasos, te los dejo escritos.\nTEXTO:\n1. Abrí Blender.\n2. Exportá en FBX.")
    assert r.voz == "Son tres pasos, te los dejo escritos."
    assert r.escrito == "1. Abrí Blender.\n2. Exportá en FBX."


def test_solo_voz():
    assert separar("VOZ: Listo.") == separar("Listo.")
    assert separar("**VOZ:** Listo.").voz == "Listo." and separar("Listo.").escrito == ""


def test_texto_en_minusculas_no_parte():
    assert separar("Copiá el texto: hola.").voz == "Copiá el texto: hola."


def test_si_no_respeta_el_formato_dice_solo_la_primera_frase():
    largo = "Esto es la síntesis. " + "Detalle innecesariamente largo. " * 20
    r = separar(largo)
    assert r.voz == "Esto es la síntesis." and "Detalle" in r.escrito
    assert len(separar("x" * 500).voz) <= MAXIMO_VOZ + 1


def test_dice_la_sintesis_y_muestra_el_detalle(tmp_path):
    cerebro = CerebroFalso(respuesta="VOZ: Te lo dejo escrito.\nTEXTO:\nPaso 1.\nPaso 2.")
    app, voz = app_con(tmp_path, cerebro)
    app._terminar_frase("VALZYR, ¿cómo exporto a FBX?")
    assert voz.dichos == ["Te lo dejo escrito."]
    assert app.ultimo.detalle == "Te lo dejo escrito." and app.ultimo.escrito == "Paso 1.\nPaso 2."


def test_orca_pide_el_formato_solo_si_espera_respuesta(tmp_path, monkeypatch):
    ejecutable = tmp_path / "orca.exe"
    ejecutable.touch()
    llamadas = []
    monkeypatch.setattr(EntregaOrca, "_llamar", lambda self, *a, **k: llamadas.append(a) or {"ok": True, "result": {"status": "accepted"}})
    EntregaOrca("orca_session_id:a", "B", str(ejecutable)).entregar("hola")
    assert llamadas[-1][-1] == "--text=hola"
    con_espera = EntregaOrca("orca_session_id:a", "B", str(ejecutable), esperar_respuesta_s=5)
    monkeypatch.setattr(con_espera, "_esperar_respuesta", lambda p: None)
    con_espera.entregar("hola")
    assert FORMATO in llamadas[-1][-1]
