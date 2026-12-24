"""Elegir el modelo según el énfasis del pedido y preguntar antes de usarlo."""

from dataclasses import replace

import pytest

from voz_poorzyr import modelos
from voz_poorzyr.modelos import Eleccion, cambiar_eleccion, elegir

from test_poorzyr import CONFIG, CerebroFalso, app_con

ORCA = replace(CONFIG, cerebro="orca")


@pytest.mark.parametrize("texto, esperado", [
    ("Abre Blender.", ""),
    ("¿Qué hora es?", ""),
    ("Pensalo bien: ¿cómo organizo las texturas?", "Sonnet 5.6"),
    ("Pensá un poco cómo nombrar las capas.", "Sonnet 5.6"),
    ("Quiero que pienses mucho en esto: la arquitectura del proyecto.", "Opus 5.5"),
    ("Analizá a fondo el plano de Revit.", "Opus 5.5"),
    ("Pensalo en profundidad.", "Opus 5.5"),
    ("Con Opus, revisá el script.", "Opus 5.5"),
    ("Usá Kimi para esto.", "Kimi K3"),
    ("Con Haiku decime un sinónimo.", "Haiku 4.5"),
    ("Hacelo con un modelo gratis: un nombre para el perro.", "DeepSeek 4.1 flash, gratis"),
])
def test_elige_segun_el_enfasis(texto, esperado):
    assert elegir(texto).nombre == esperado


@pytest.mark.parametrize("texto", [
    "Con un modelo gratis, pensá en la seguridad del servidor.",
    "Con DeepSeek revisá las contraseñas del equipo.",
    "Usá un modelo gratuito para el contrato del cliente.",
])
def test_lo_delicado_nunca_va_a_un_modelo_gratis(texto):
    eleccion = elegir(texto)
    assert "free" not in eleccion.modelo and eleccion.nombre == "Sonnet 5.6" and "delicado" in eleccion.motivo


def test_respuestas_a_la_pregunta():
    opus = Eleccion("x/opus", "Opus 5.5", "")
    assert cambiar_eleccion("Beetlejuice, sí.", "Beetlejuice", opus) == opus
    assert cambiar_eleccion("Beetlejuice, normal.", "Beetlejuice", opus).modelo == ""
    assert cambiar_eleccion("Beetlejuice, con Sonnet.", "Beetlejuice", opus).nombre == "Sonnet 5.6"
    assert cambiar_eleccion("Beetlejuice, abre Maya.", "Beetlejuice", opus) is None


def test_sin_enfasis_va_directo_al_base(tmp_path):
    cerebro = CerebroFalso()
    app, voz = app_con(tmp_path, cerebro, ORCA)
    app._terminar_frase("POORZYR, abre Maya.")
    assert cerebro.recibidos == ["POORZYR, abre Maya."] and voz.dichos == ["Listo."]


def test_pregunta_antes_de_usar_opus_y_respeta_el_si(tmp_path):
    cerebro = CerebroFalso()
    app, voz = app_con(tmp_path, cerebro, ORCA)
    app._terminar_frase("POORZYR, pensá mucho en cómo organizar el proyecto.")
    assert cerebro.recibidos == [] and voz.dichos == ["Para esto voy a usar Opus 5.5. ¿Te parece bien?"]
    app._terminar_frase("POORZYR, sí.")
    assert len(cerebro.recibidos) == 1 and "claude-opus-5-5" in cerebro.recibidos[0]
    assert cerebro.recibidos[0].startswith("POORZYR, pensá mucho en cómo organizar el proyecto.")


def test_se_puede_cambiar_o_volver_al_base(tmp_path):
    cerebro = CerebroFalso()
    app, _ = app_con(tmp_path, cerebro, ORCA)
    app._terminar_frase("POORZYR, pensá mucho en esto.")
    app._terminar_frase("POORZYR, con Sonnet.")
    assert "claude-sonnet-5-6" in cerebro.recibidos[0]
    app._terminar_frase("POORZYR, pensá mucho en esto.")
    app._terminar_frase("POORZYR, normal.")
    assert cerebro.recibidos[1] == "POORZYR, pensá mucho en esto."


def test_otro_pedido_cancela_la_pregunta(tmp_path):
    cerebro = CerebroFalso()
    app, _ = app_con(tmp_path, cerebro, ORCA)
    app._terminar_frase("POORZYR, pensá mucho en esto.")
    app._terminar_frase("POORZYR, abre Maya.")
    assert cerebro.recibidos == ["POORZYR, abre Maya."]


def test_sin_preguntar_usa_el_modelo_directo(tmp_path):
    cerebro = CerebroFalso()
    app, voz = app_con(tmp_path, cerebro, replace(ORCA, preguntar_modelo=False))
    app._terminar_frase("POORZYR, pensalo bien.")
    assert "claude-sonnet-5-6" in cerebro.recibidos[0] and voz.dichos == ["Listo."]


def test_con_ollama_no_elige_modelo(tmp_path):
    cerebro = CerebroFalso()
    app, _ = app_con(tmp_path, cerebro, replace(CONFIG, cerebro="ollama"))
    app._terminar_frase("POORZYR, pensá mucho en esto.")
    assert cerebro.recibidos == ["POORZYR, pensá mucho en esto."]


def test_niveles_desde_config():
    from voz_poorzyr.config import _niveles

    niveles = _niveles({"alto": "litellm-gateway/claude-opus-5", "medio": "litellm-gateway/kimi-k3"})
    assert niveles["alto"] == ("litellm-gateway/claude-opus-5", "claude opus 5")
    assert niveles["medio"] == ("litellm-gateway/kimi-k3", "Kimi K3")
    assert niveles["gratis"] == modelos.NIVELES["gratis"]
