"""Mejora 5: si la frase ya se ve terminada, se atiende tras `corte_rapido_s` sin esperar `silencio_fin_s`."""

import time
from dataclasses import replace

import numpy as np
import pytest

from voz_poorzyr.aplicacion import Aplicacion
from voz_poorzyr.segmentador import MUESTRAS_CUADRO, FinFrase, Pausa, Segmentador
from voz_poorzyr.texto import parece_terminada

from test_aplicacion import CONFIG, EntregaFalsa, WhisperFalso, audio, ejecutar
from test_segmentador import Simulador

RAPIDO = replace(CONFIG, silencio_fin_s=2.0, corte_rapido_s=0.5)


@pytest.mark.parametrize("texto", [
    "Rayita, ¿qué es un byte?", "Rayita, abrí Blender.", "Rayita, subí el volumen al 30%, por favor.", "Para.",
    "Rayita, basta.",
])
def test_se_ve_terminada(texto):
    assert parece_terminada(texto, "Rayita")


@pytest.mark.parametrize("texto", [
    "Rayita.", "Rayita,", "Rayita, abrí el", "Rayita, creá una carpeta y", "Rayita, abrí Blender,",
    "Rayita, mandale un mail a…", "Rayita, abrí la carpeta de.", "Rayita, ¿qué es un", "",
])
def test_no_se_ve_terminada(texto):
    assert not parece_terminada(texto, "Rayita")


def test_la_pausa_sale_al_corte_rapido_y_la_frase_sigue_abierta():
    s = Simulador(silencio_fin_s=2, corte_rapido_s=0.5).voz(1).silencio(0.6)
    pausas = [e for e in s.eventos if isinstance(e, Pausa)]
    assert len(pausas) == 1 and s.trozos == [] and s.segmentador.en_frase


def test_cortar_cierra_sin_volver_a_sacar_el_audio():
    s = Simulador(silencio_fin_s=2, corte_rapido_s=0.5).voz(1).silencio(0.6)
    pausa = s.eventos[-1]
    assert s.segmentador.cortar(pausa.frase, pausa.marca)
    s.silencio(3)
    assert not s.segmentador.en_frase and s.trozos == [] and s.fines == []


def test_si_volviste_a_hablar_no_corta():
    s = Simulador(silencio_fin_s=2, corte_rapido_s=0.5).voz(1).silencio(0.6)
    pausa = s.eventos[-1]
    s.voz(1)
    assert not s.segmentador.cortar(pausa.frase, pausa.marca)


def test_el_trozo_final_lleva_la_marca_de_la_pausa_si_no_hubo_voz_nueva():
    s = Simulador(silencio_fin_s=2, corte_rapido_s=0.5).voz(1).silencio(2.1)
    pausa = next(e for e in s.eventos if isinstance(e, Pausa))
    assert s.trozos[0].marca == pausa.marca and s.fines == [FinFrase(1)]


def test_sin_corte_rapido_no_hay_pausas():
    s = Simulador(silencio_fin_s=2).voz(1).silencio(2.1)
    assert not any(isinstance(e, Pausa) for e in s.eventos)


def test_el_corte_rapido_debe_ser_menor_que_el_silencio_final():
    with pytest.raises(ValueError):
        Segmentador(silencio_fin_s=1.0, corte_rapido_s=1.0)


def _en_tiempo_real(app, *tramos):
    """Como el micrófono: tras el audio, silencio que llega de a poco (el oído alcanza a procesar la Pausa)."""
    yield from audio(*tramos)
    for _ in range(200):
        if app.ultimo is not None or not app.en_frase:
            return
        time.sleep(0.01)
        yield np.zeros(MUESTRAS_CUADRO, np.float32)


def test_frase_terminada_se_entrega_sin_esperar_y_se_transcribe_una_vez(tmp_path):
    entrega, whisper = EntregaFalsa(), WhisperFalso("¿Qué es un byte?")
    app = Aplicacion(RAPIDO, whisper, entrega, tmp_path / "registro.jsonl")
    app.ejecutar(_en_tiempo_real(app, (2, 1), (0.6, 0)))
    assert entrega.recibidos == ["¿Qué es un byte?"] and whisper.previos == [""]
    assert app.tiempos.medidos[0]["silencio"] == 0.5  # no los 2 s de silencio_fin_s


def test_frase_a_medias_espera_y_no_transcribe_dos_veces(tmp_path):
    entrega, whisper = EntregaFalsa(), WhisperFalso("Creá una carpeta y")
    app = Aplicacion(RAPIDO, whisper, entrega, tmp_path / "registro.jsonl")
    app.ejecutar(_en_tiempo_real(app, (2, 1), (0.6, 0)))
    assert entrega.recibidos == ["Creá una carpeta y"] and len(whisper.previos) == 1
    assert app.tiempos.medidos[0]["silencio"] == 2.0  # esperó todo silencio_fin_s


def test_si_seguis_hablando_se_une_todo(tmp_path):
    # La Pausa oyó la primera parte; el trozo final trae todo el audio (y solo ese texto cuenta).
    entrega, whisper = EntregaFalsa(), WhisperFalso("Creá una carpeta", "Creá una carpeta y abrí Blender.")
    ejecutar(tmp_path, whisper, entrega, (2, 1), (0.7, 0), (1, 1), (2.1, 0), config=RAPIDO)
    assert entrega.recibidos == ["Creá una carpeta y abrí Blender."] and whisper.previos == ["", ""]


def test_en_modo_pasivo_sin_el_nombre_no_corta(tmp_path):
    config = replace(RAPIDO, exigir_nombre=True, nombre="Rayita")
    app = Aplicacion(config, WhisperFalso("Mirá, ya anda."), EntregaFalsa(), tmp_path / "registro.jsonl")
    app._cortar_si_termino = lambda *a, original=app._cortar_si_termino: setattr(app, "cortado", original(*a)) or app.cortado
    app.ejecutar(_en_tiempo_real(app, (2, 1), (0.6, 0)))
    assert app.cortado is False
