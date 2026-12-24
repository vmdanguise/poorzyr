"""Atiende solo la voz del dueño: compara la «huella» de cada frase con la registrada.

Modelo CAM++ (27 MB, ONNX, sherpa-onnx), ~25 ms por frase en CPU. Funciona en Windows y Mac.
Frena a otras personas y a la tele; no distingue una grabación de la voz del dueño.
Registro: `poorzyr.cmd --registrar-voz` (graba unas frases y guarda la huella, no el audio).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

from .segmentador import FRECUENCIA

MINIMO_S = 0.8  # con menos audio la huella no es fiable
FRASES_REGISTRO = [
    "{nombre}, abre el proyecto de Blender.",
    "Hoy quiero terminar las texturas de la casa.",
    "{nombre}, ¿qué hora es?",
    "Necesito exportar el modelo y revisar los correos.",
    "Pon música tranquila mientras trabajo, por favor.",
    "{nombre}, confirmo.",
]


class Extractor:
    def __init__(self, modelo: Path, hilos: int = 2):
        import sherpa_onnx

        if not modelo.exists():
            raise RuntimeError(f"No está el modelo de huella de voz: {modelo}. Vuelve a ejecutar el instalador.")
        configuracion = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(modelo), num_threads=hilos)
        self._motor = sherpa_onnx.SpeakerEmbeddingExtractor(configuracion)

    def huella(self, audio: np.ndarray) -> np.ndarray:
        flujo = self._motor.create_stream()
        flujo.accept_waveform(FRECUENCIA, np.ascontiguousarray(audio, np.float32))
        flujo.input_finished()
        vector = np.array(self._motor.compute(flujo), np.float32)
        return vector / (np.linalg.norm(vector) or 1)


class Verificador:
    def __init__(self, extractor: Extractor, registrada: np.ndarray, umbral: float):
        self._extractor = extractor
        self._registrada = registrada / (np.linalg.norm(registrada) or 1)
        self.umbral = umbral
        self.ultimo_parecido = 0.0

    @classmethod
    def desde_archivo(cls, archivo: Path, modelo: Path, umbral: float) -> Verificador:
        if not archivo.exists():
            raise RuntimeError(f"No hay voz registrada en {archivo}. Regístrala con: poorzyr.cmd --registrar-voz")
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        return cls(Extractor(modelo), np.array(datos["huella"], np.float32), umbral)

    def parecido(self, audio: np.ndarray) -> float:
        return float(self._extractor.huella(audio) @ self._registrada)

    def es_el_dueno(self, audio: np.ndarray) -> bool:
        """Con muy poco audio no se puede saber: se deja pasar y deciden el nombre y la guardia."""
        if len(audio) < MINIMO_S * FRECUENCIA:
            return True
        self.ultimo_parecido = self.parecido(audio)
        return self.ultimo_parecido >= self.umbral


def registrar(archivo: Path, modelo: Path, nombre: str, dispositivo: str, segundos: float = 4.0) -> None:
    """Graba las frases de FRASES_REGISTRO con el micrófono que se usará y guarda la huella media."""
    import sounddevice as sd

    from .microfono import candidatos

    extractor = Extractor(modelo)
    indice = next(i for i in candidatos(dispositivo) if _abre(sd, i))
    print(f"Micrófono: {sd.query_devices(indice, 'input')['name']}. Lee cada frase en voz normal, cuando aparezca.\n")
    huellas = []
    for n, frase in enumerate(FRASES_REGISTRO, 1):
        print(f"  {n}/{len(FRASES_REGISTRO)}  «{frase.format(nombre=nombre)}»  (prepárate…)", flush=True)
        time.sleep(1.2)
        print("        hablá ahora…", flush=True)
        audio = sd.rec(int(segundos * FRECUENCIA), FRECUENCIA, channels=1, dtype="float32", device=indice)
        sd.wait()
        audio = audio[:, 0]
        if np.abs(audio).max() < 0.01:
            print("        no se oyó nada: esa frase no cuenta.")
            continue
        huellas.append(extractor.huella(audio))
    if len(huellas) < 3:
        raise RuntimeError("Hacen falta al menos 3 frases con voz. Revisa el micrófono y vuelve a intentarlo.")
    media = np.mean(huellas, axis=0)
    media /= np.linalg.norm(media)
    parecidos = [float(h @ media) for h in huellas]
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(json.dumps({"huella": media.round(6).tolist(), "frases": len(huellas),
                                   "parecido_minimo": round(min(parecidos), 3)}), encoding="utf-8")
    print(f"\nVoz registrada en {archivo} ({len(huellas)} frases; parecido entre ellas ≥ {min(parecidos):.2f}).")
    print("Solo se guardó la huella (una lista de números), no el audio.")


def _abre(sd, indice) -> bool:
    try:
        sd.check_input_settings(device=indice, samplerate=FRECUENCIA, channels=1, dtype="float32")
        sd.InputStream(device=indice, samplerate=FRECUENCIA, channels=1, dtype="float32").close()
        return True
    except sd.PortAudioError:
        return False
