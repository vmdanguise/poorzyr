"""Mejora 12: preguntas repetidas al instante, sin volver a gastar el modelo."""

from dataclasses import replace

import pytest

from voz_poorzyr import cache

from test_poorzyr import CONFIG, CerebroFalso, app_con


@pytest.mark.parametrize("texto", [
    "Rayita, ¿qué es un byte?",
    "Rayita, explicame la fotosíntesis.",
    "Rayita, a ver, ¿cómo se dice perro en inglés?",
])
def test_se_guardan_las_preguntas(texto):
    assert cache.clave(texto, "Rayita") is not None


@pytest.mark.parametrize("texto", [
    "Rayita, abrí Blender.",                     # orden: tiene efectos
    "Rayita, borrá la carpeta temporal.",
    "Rayita, ¿qué noticias hay hoy?",            # del momento
    "Rayita, ¿cómo está el clima?",
    "Rayita, ¿cuál es el precio del dólar?",
    "Rayita, ¿qué es un byte? De nuevo.",        # pide repreguntar
    "Rayita, ¿qué hay en esta pantalla?",
])
def test_no_se_guardan(texto):
    assert cache.clave(texto, "Rayita") is None


def test_misma_pregunta_dicha_distinto_es_la_misma():
    assert cache.clave("Rayita, ¿qué es un byte?", "Rayita") == cache.clave("rayita que es un byte por favor", "Rayita")


def test_vence(monkeypatch):
    reloj = [100.0]
    monkeypatch.setattr(cache.time, "monotonic", lambda: reloj[0])
    guardadas = cache.Cache(minutos=1)
    guardadas.guardar("a|", "VOZ: sí")
    assert guardadas.buscar("a|") == "VOZ: sí"
    reloj[0] += 61
    assert guardadas.buscar("a|") is None


def test_la_app_no_vuelve_a_preguntar(tmp_path):
    cerebro = CerebroFalso("VOZ: Un byte son ocho bits.")
    app, voz = app_con(tmp_path, cerebro)
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    assert len(cerebro.recibidos) == 1
    assert voz.dichos == ["Un byte son ocho bits.", "Un byte son ocho bits."]


def test_de_nuevo_vuelve_a_preguntar(tmp_path):
    cerebro = CerebroFalso("VOZ: Ocho bits.")
    app, _ = app_con(tmp_path, cerebro)
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    app._terminar_frase("POORZYR, ¿qué es un byte? Preguntale de nuevo.")
    assert len(cerebro.recibidos) == 2


def test_las_ordenes_siempre_van_al_bot(tmp_path):
    cerebro = CerebroFalso("VOZ: Listo.")
    app, _ = app_con(tmp_path, cerebro)
    app._terminar_frase("POORZYR, creá una carpeta Render.")
    app._terminar_frase("POORZYR, creá una carpeta Render.")
    assert len(cerebro.recibidos) == 2


def test_desactivada(tmp_path):
    cerebro = CerebroFalso("VOZ: Ocho bits.")
    app, _ = app_con(tmp_path, cerebro, replace(CONFIG, cache_min=0))
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    app._terminar_frase("POORZYR, ¿qué es un byte?")
    assert len(cerebro.recibidos) == 2
