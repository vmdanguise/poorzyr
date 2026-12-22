"""Dice en voz alta el texto dado con una voz neuronal de mujer, local (Supertonic).

Uso: venv\\Scripts\\python.exe hablar.py "texto"
"""

import os
import sys
import tempfile
import winsound

CARPETA = os.path.dirname(os.path.abspath(__file__))
os.environ["SUPERTONIC_CACHE_DIR"] = os.path.join(CARPETA, "modelo")

from supertonic import TTS  # noqa: E402

VOZ = "M3"        # F1 a F5 son de mujer, M1 a M5 de hombre
VELOCIDAD = 1.05
PASOS = 16        # más pasos = más calidad, algo más lento


def main():
    texto = " ".join(sys.argv[1:]).strip()
    if not texto:
        sys.exit("Falta el texto.")
    tts = TTS(auto_download=False)
    audio, _ = tts.synthesize(
        texto, voice_style=tts.get_voice_style(voice_name=VOZ),
        lang="es", total_steps=PASOS, speed=VELOCIDAD,
    )
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = os.path.join(carpeta, "voz.wav")
        tts.save_audio(audio, ruta)
        winsound.PlaySound(ruta, winsound.SND_FILENAME)


if __name__ == "__main__":
    main()
