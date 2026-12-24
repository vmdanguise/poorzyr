import numpy as np
import pytest

from voz_poorzyr.segmentador import (
    MUESTRAS_CUADRO, DetectorVoz, FinFrase, Segmentador, Trozo, a_cuadros,
)

MARCA = 1e-6  # tan pequeña que no altera el volumen


class Simulador:
    """Alimenta el segmentador con tramos de voz y silencio, numerando cada cuadro."""

    def __init__(self, **opciones):
        self.segmentador = Segmentador(**opciones)
        self.eventos = []
        self.enviados = 0
        self.con_voz = set()

    def tramo(self, segundos, voz, volumen=0.0):
        for _ in range(a_cuadros(segundos)):
            self.enviados += 1
            if voz:
                self.con_voz.add(self.enviados)
            cuadro = np.full(MUESTRAS_CUADRO, volumen, np.float32)
            cuadro[0] = self.enviados * MARCA  # para saber qué cuadros llegan a Whisper
            self.eventos += self.segmentador.procesar(cuadro, voz)
        return self

    def voz(self, segundos):
        return self.tramo(segundos, True)

    def silencio(self, segundos):
        return self.tramo(segundos, False)

    @property
    def trozos(self):
        return [e for e in self.eventos if isinstance(e, Trozo)]

    @property
    def fines(self):
        return [e for e in self.eventos if isinstance(e, FinFrase)]


def marcas(trozo):
    return [round(float(m) / MARCA) for m in trozo.audio[::MUESTRAS_CUADRO]]


def segundos(trozo):
    return len(trozo.audio) / 16_000


def test_la_frase_termina_a_los_10_segundos_y_no_antes():
    s = Simulador().voz(3).silencio(9.9)
    assert s.eventos == []
    s.silencio(0.2)
    assert len(s.trozos) == 1 and s.fines == [FinFrase(1)]
    assert s.eventos[-1] == FinFrase(1)
    assert not s.segmentador.en_frase


def test_el_silencio_final_es_configurable():
    s = Simulador(silencio_fin_s=2).voz(1).silencio(2.1)
    assert s.fines == [FinFrase(1)]


def test_una_pausa_de_menos_de_10_segundos_no_parte_la_frase():
    s = Simulador().voz(2).silencio(9).voz(2).silencio(10.1)
    assert len(s.trozos) == 1 and len(s.fines) == 1


def test_dos_frases_separadas_por_silencio_largo():
    s = Simulador().voz(2).silencio(11).voz(2).silencio(11)
    assert [t.frase for t in s.trozos] == [1, 2]
    assert s.fines == [FinFrase(1), FinFrase(2)]


def test_solo_silencio_no_produce_nada():
    assert Simulador().silencio(60).eventos == []


def test_un_ruido_breve_no_produce_nada():
    assert Simulador().voz(0.06).silencio(11).eventos == []


def test_hablar_sin_parar_saca_trozos_de_30_segundos_sin_perder_audio():
    s = Simulador().voz(100).silencio(10.1)
    assert len(s.trozos) >= 4 and len(s.fines) == 1
    assert all(segundos(t) <= 30 for t in s.trozos)
    assert all(segundos(t) >= 20 for t in s.trozos[:-1])
    recibidos = [m for t in s.trozos for m in marcas(t)]
    assert recibidos == sorted(set(recibidos)), "cuadros repetidos o desordenados"
    assert s.con_voz <= set(recibidos), "se perdió voz entre trozos"


def test_los_trozos_de_una_frase_larga_salen_mientras_se_habla():
    assert len(Simulador().voz(31).trozos) == 1


def test_corta_en_la_pausa_y_no_en_mitad_de_una_palabra():
    s = Simulador().voz(24).silencio(0.3).voz(10)
    assert segundos(s.trozos[0]) == pytest.approx(24.15, abs=0.1)


def test_entre_varias_pausas_elige_la_mas_larga():
    s = Simulador().voz(22).silencio(0.5).voz(4).silencio(0.15).voz(10)
    assert segundos(s.trozos[0]) == pytest.approx(22.25, abs=0.1)


def test_sin_pausas_corta_en_el_punto_de_menos_volumen():
    s = Simulador()
    s.tramo(25, True, volumen=0.5).tramo(0.1, True, volumen=0.01).tramo(10, True, volumen=0.5)
    assert segundos(s.trozos[0]) == pytest.approx(25.05, abs=0.1)


def test_las_pausas_largas_se_recortan():
    s = Simulador().voz(2).silencio(8).voz(2).silencio(10.1)
    assert segundos(s.trozos[0]) < 2 + 2 + 2


def test_incluye_el_audio_justo_anterior_a_la_voz():
    s = Simulador().silencio(5)
    primera = s.enviados + 1
    s.voz(1).silencio(10.1)
    assert marcas(s.trozos[0])[0] == primera - a_cuadros(0.4)


def test_cerrar_termina_la_frase_en_curso():
    s = Simulador().voz(2)
    assert [type(e) for e in s.segmentador.cerrar()] == [Trozo, FinFrase]
    assert s.segmentador.cerrar() == []


def test_la_cuenta_atras_se_reinicia_al_volver_a_hablar():
    s = Simulador().voz(1).silencio(6)
    assert s.segmentador.segundos_para_cerrar == pytest.approx(4, abs=0.1)
    s.voz(0.5)
    assert s.segmentador.segundos_para_cerrar == pytest.approx(10, abs=0.1)


def test_el_detector_ignora_un_clic_y_aguanta_bajones():
    detector = DetectorVoz()
    assert not any(detector.hay_voz(p) for p in [0.9, 0.1, 0.9, 0.9, 0.1])
    assert [detector.hay_voz(p) for p in [0.9, 0.9, 0.9, 0.4, 0.36, 0.2, 0.4]] == [
        False, False, True, True, True, False, False,
    ]


def test_parametros_incoherentes():
    with pytest.raises(ValueError):
        Segmentador(silencio_fin_s=0.5)
    with pytest.raises(ValueError):
        Segmentador(trozo_s=8)
