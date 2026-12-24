"""Respuesta del bot: síntesis hablada y detalle escrito."""

from voz_poorzyr.entrega import EntregaOrca
from voz_poorzyr.respuesta import FORMATO, MAXIMO_VOZ, separar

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


def test_dice_los_cinco_renglones_enteros():
    renglones = [f"Este es el renglón número {n} de la síntesis hablada." for n in range(1, 6)]
    r = separar("VOZ: " + "\n".join(renglones))
    assert r.voz == " ".join(renglones) and r.escrito == ""


def test_si_se_pasa_de_largo_dice_frases_enteras_y_deja_todo_escrito():
    largo = "Esto es la síntesis. " + "Detalle innecesariamente largo. " * 30
    r = separar(largo)
    assert r.voz.startswith("Esto es la síntesis. Detalle") and r.voz.endswith("largo.")
    assert len(r.voz) <= MAXIMO_VOZ and r.escrito == largo.strip()
    assert len(separar("x" * 1000).voz) <= MAXIMO_VOZ + 1


def test_dice_la_sintesis_y_muestra_el_detalle(tmp_path):
    cerebro = CerebroFalso(respuesta="VOZ: Te lo dejo escrito.\nTEXTO:\nPaso 1.\nPaso 2.")
    app, voz = app_con(tmp_path, cerebro)
    app._terminar_frase("POORZYR, ¿cómo exporto a FBX?")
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
