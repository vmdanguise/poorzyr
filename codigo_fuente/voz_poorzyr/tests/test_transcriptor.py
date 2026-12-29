"""Mejora 14: el oído se prepara al cargar, así la primera frase no tarda más que las otras."""

from dataclasses import replace

from voz_poorzyr import transcriptor as tr

from test_poorzyr import cargar_plantilla


class _Resultado:
    text = " hola "


class _Sesion:
    def __init__(self, pasadas):
        self.pasadas = pasadas

    def run(self, audio, language, prompt):
        self.pasadas.append(len(audio))
        return _Resultado()


class _Modelo:
    def __init__(self, pasadas):
        self.pasadas = pasadas

    def session(self, n_threads):
        return _Sesion(self.pasadas)

    def vad_session(self):
        return None

    def supports(self, _que):
        return False


class _Dispositivo:
    kind = "cpu"
    description = "CPU"


def test_al_cargar_hace_una_pasada_de_prueba(tmp_path, monkeypatch):
    pasadas = []
    modelo, vad = tmp_path / "oido.gguf", tmp_path / "vad.gguf"
    modelo.write_bytes(b"x")
    vad.write_bytes(b"x")
    monkeypatch.setattr(tr.motor, "backends", lambda: [_Dispositivo()])
    monkeypatch.setattr(tr.motor, "Model", lambda *a, **k: _Modelo(pasadas))
    oido = tr.Transcriptor(replace(cargar_plantilla(), modelo=modelo, modelo_vad=vad))
    assert pasadas == [tr.FRECUENCIA]  # 1 s antes de oír nada
    assert oido.transcribir(tr.np.zeros(100, tr.np.float32)) == "hola" and len(pasadas) == 2
