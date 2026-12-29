#!/usr/bin/env bash
# Instalador de POORZYR para macOS y Linux (en Windows: instalar.ps1).
# Uso: ./instalar.sh [--destino DIR] [--bot NOMBRE] [--oido parakeet|tiny] [--consola|--ventana] [--sin-huella-voz] [--con-detector]
# Baja los modelos con su huella SHA-256 verificada, crea el entorno de Python y escribe config.toml.
set -euo pipefail

AQUI="$(cd "$(dirname "$0")" && pwd)"
FUENTE="$AQUI/codigo_fuente/voz_poorzyr"
DESTINO="$HOME/POORZYR"; BOT=""; OIDO=""; INTERFAZ=""; HUELLA=1; DETECTOR=0

while [ $# -gt 0 ]; do
  case "$1" in
    --destino) DESTINO="$2"; shift 2 ;;
    --bot) BOT="$2"; shift 2 ;;
    --oido) OIDO="$2"; shift 2 ;;
    --consola) INTERFAZ="consola"; shift ;;
    --ventana) INTERFAZ="simple"; shift ;;
    --sin-huella-voz) HUELLA=0; shift ;;
    --con-detector) DETECTOR=1; shift ;;
    -h|--help) sed -n '2,4p' "$0"; exit 0 ;;
    *) echo "Opción desconocida: $1" >&2; exit 1 ;;
  esac
done

SISTEMA="$(uname -s)"
PY="$(command -v python3.13 || command -v python3 || true)"
[ -n "$PY" ] || { echo "Falta Python 3.13 (macOS: brew install python@3.13; Linux: el paquete python3.13)." >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Hace falta Python 3.11 o más nuevo." >&2; exit 1; }

echo "=== POORZYR para $SISTEMA ==="
# transcribe-cpp no trae binarios para Mac/Linux: se compila (cmake y un compilador de C++).
if ! command -v cmake >/dev/null || ! command -v c++ >/dev/null; then
  if [ "$SISTEMA" = "Darwin" ]; then echo "Falta cmake o el compilador: xcode-select --install && brew install cmake" >&2
  else echo "Falta cmake o el compilador: sudo apt install build-essential cmake  (o el equivalente de tu distribución)" >&2; fi
  exit 1
fi
if [ "$SISTEMA" = "Linux" ]; then
  [ -e /usr/include/portaudio.h ] || ldconfig -p 2>/dev/null | grep -q libportaudio || echo "Aviso: instala PortAudio para el micrófono (sudo apt install libportaudio2)."
  command -v espeak-ng >/dev/null || command -v spd-say >/dev/null || echo "Aviso: sin voz del sistema; instala espeak-ng (sudo apt install espeak-ng)."
fi

suma() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }

# bajar CARPETA ARCHIVO URL SHA256 -> imprime la ruta
bajar() {
  local dir="$DESTINO/modelos/$1" ruta="$DESTINO/modelos/$1/$2"
  mkdir -p "$dir"
  if [ -f "$ruta" ] && [ "$(suma "$ruta")" = "$4" ]; then echo "  OK   $2 (ya estaba)" >&2; echo "$ruta"; return; fi
  echo "  Descargando $2…" >&2
  curl -fL --retry 3 -o "$ruta.partial" "$3"
  mv -f "$ruta.partial" "$ruta"
  if [ "$(suma "$ruta")" != "$4" ]; then rm -f "$ruta"; echo "La huella SHA-256 de $2 no coincide: archivo dañado o alterado." >&2; exit 1; fi
  echo "  OK   $2 (huella verificada)" >&2
  echo "$ruta"
}
HF="https://huggingface.co"

echo "Copiando el código a $DESTINO"
mkdir -p "$DESTINO"
(cd "$FUENTE" && tar --exclude .venv --exclude __pycache__ --exclude .pytest_cache --exclude registros --exclude tests --exclude ./config.toml -cf - .) | (cd "$DESTINO" && tar -xf -)

# PC justa: <7 GB en total o <2 GB libres. Sin --oido ni --consola/--ventana, se eligen según la RAM (medido):
# Parakeet ~1,15 GB o Whisper tiny ~0,14 GB; la ventanita (Qt) ~40 MB más que la consola.
if [ "$SISTEMA" = "Darwin" ]; then
  TOTAL_MB=$(( $(sysctl -n hw.memsize) / 1048576 ))
  LIBRE_MB=$(vm_stat | awk '/page size/ {t=$8} /Pages (free|inactive|speculative)/ {gsub("\\.","",$NF); p+=$NF} END {print int(p*t/1048576)}')
else
  TOTAL_MB=$(awk '/^MemTotal/ {print int($2/1024)}' /proc/meminfo)
  LIBRE_MB=$(awk '/^MemAvailable/ {print int($2/1024)}' /proc/meminfo)
fi
JUSTA=0
if [ "${TOTAL_MB:-0}" -lt 7000 ] || [ "${LIBRE_MB:-0}" -lt 2048 ]; then JUSTA=1; fi
if [ -z "$OIDO" ]; then
  if [ "$JUSTA" = 1 ]; then OIDO="tiny"; else OIDO="parakeet"; fi
  echo "RAM: ${TOTAL_MB:-?} MB en total, ${LIBRE_MB:-?} MB libres -> oído: $OIDO (cambialo con --oido parakeet|tiny)"
fi
if [ -z "$INTERFAZ" ]; then
  if [ "$JUSTA" = 1 ]; then INTERFAZ="consola"; else INTERFAZ="simple"; fi
  echo "Interfaz: $INTERFAZ (cambiala con --consola o --ventana)"
fi
if [ "$OIDO" = "tiny" ]; then
  RUTA_OIDO=$(bajar whisper-tiny whisper-tiny-Q8_0.gguf "$HF/handy-computer/whisper-tiny-gguf/resolve/6687f30c99641ee265df421e582354adbc8848fc/whisper-tiny-Q8_0.gguf" 325b9c7997cd1eff81ef709d55766565e71be696130cc3a3d444713798706834)
else
  RUTA_OIDO=$(bajar parakeet-tdt-0.6b-v3-int8 parakeet-tdt-0.6b-v3-Q8_0.gguf "$HF/handy-computer/parakeet-tdt-0.6b-v3-gguf/resolve/85ac09ea12fc4b1112fa76810059364bc6adc9de/parakeet-tdt-0.6b-v3-Q8_0.gguf" 5859f77944efcd8eafa23a6350731960b2b55b2203df51f319665c807d802cc7)
fi
RUTA_VAD=$(bajar silero-vad-v6.2 silero-vad-v6.2-F32.gguf "$HF/handy-computer/silero-vad-v6.2-gguf/resolve/97bbd75179f535e4708bccdf61e9278b8b60dfc7/silero-vad-v6.2-F32.gguf" 0d871a800c420fdd5d1b17a3aea4296d1c39608f0ff4a9295eb76457eb1c88e6)

RUTA_HUELLA=""; RUTA_MI_VOZ=""
if [ "$HUELLA" = 1 ]; then
  RUTA_HUELLA=$(bajar huella-voz campplus_zh_en_advanced.onnx "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx" 53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b)
  RUTA_MI_VOZ="$DESTINO/registros/mi_voz.json"
fi
RUTA_DETECTOR=""
if [ "$DETECTOR" = 1 ]; then
  PG="$HF/gravitee-io/Llama-Prompt-Guard-2-86M-onnx/resolve/45a05fbd5337a864edc608f994911f009c37ca57"
  bajar prompt-guard-2-86m model.onnx "$PG/model.onnx" fbe0be6a471873b6c52f7d6631c16fbddb88ba8c7ab2ba34ca48e8e77ffd9999 >/dev/null
  bajar prompt-guard-2-86m tokenizer.json "$PG/tokenizer.json" 870798f0e3bb05c636bf62be904b2d8f48ace4785e9c1d71a8a67bd0586c941d >/dev/null
  bajar prompt-guard-2-86m config.json "$PG/config.json" a39ae60b9b718b72bbe3f359ad07ddf6909dcb09ccff936c00a488ceb4e983a6 >/dev/null
  bajar prompt-guard-2-86m LICENSE "$PG/LICENSE" 90ae4807183070953bd8da5d7be81c4494920fb54c74359383c8a4536bf003c3 >/dev/null
  bajar prompt-guard-2-86m NOTICE "$PG/NOTICE" 6d70b1303958ace2c652d10ffcb63cdd8436d49bc0e81c97373df4e329fad0c9 >/dev/null
  RUTA_DETECTOR="$DESTINO/modelos/prompt-guard-2-86m"
fi

# Cerebro: Orca si está instalada (se enlaza al bot), si no Ollama.
ORCA="$(command -v orca || true)"
for c in /Applications/Orca.app/Contents/Resources/bin/orca "$HOME/.local/bin/orca" /opt/Orca/resources/bin/orca; do
  [ -z "$ORCA" ] && [ -x "$c" ] && ORCA="$c"
done
if [ -n "$ORCA" ]; then
  CEREBRO="orca"
  [ -n "$BOT" ] || read -rp "Nombre del chat del bot en Orca (p. ej. Rayita): " BOT
else
  CEREBRO="ollama"; echo "No encontré Orca: uso Ollama (instálalo desde https://ollama.com y ejecuta: ollama pull qwen3:4b)."
fi
NOMBRE_VISIBLE="${BOT:-POORZYR}"
ALIAS=""
case "$(echo "$NOMBRE_VISIBLE" | tr '[:upper:]' '[:lower:]')" in
  beetlejuice) ALIAS='"Vital Use", "Vital Yues", "V Telchus", "V Telius", "Bitelchus", "Bitelyus", "Bitlejuice", "Betelgeuse", "Beat I just", "Brittel Juice", "Britel Juice", "Brittle Juice", "Vita", "Retal Yuce", "Meet Dios", "Beta Juice"' ;;
  rayita) ALIAS='"Rejita", "Reyita", "Rallita", "Dryita", "Charaita", "Chara Yita", "Cherrayita"' ;;
  poorzyr) ALIAS='"Poorcir", "Poor Sir", "Porcir", "Poorsir", "Purcir", "Porsir"' ;;
esac

export FUENTE DESTINO RUTA_OIDO RUTA_VAD RUTA_DETECTOR RUTA_HUELLA RUTA_MI_VOZ NOMBRE_VISIBLE ALIAS CEREBRO INTERFAZ BOT
[ -f "$DESTINO/config.toml" ] && cp -f "$DESTINO/config.toml" "$DESTINO/config.toml.anterior"
"$PY" - <<'FIN'
import os, pathlib, sys
e = os.environ
orca = e["CEREBRO"] == "orca"
valores = {
    "{{MODELO_OIDO}}": e["RUTA_OIDO"], "{{MODELO_VAD}}": e["RUTA_VAD"],
    "{{NOMBRE}}": "" if orca else e["NOMBRE_VISIBLE"], "{{NOMBRE_VISIBLE}}": e["NOMBRE_VISIBLE"],
    "{{TITULO_ORCA}}": e["BOT"] if orca else "", "{{ALIAS}}": e["ALIAS"], "{{CEREBRO}}": e["CEREBRO"],
    "{{MODELO_LLM}}": "" if orca else "qwen3:4b", "{{SESION_ORCA}}": "", "{{VOZ}}": "sistema",
    "{{INTERFAZ}}": e["INTERFAZ"], "{{DETECTOR}}": e["RUTA_DETECTOR"],
    "{{ANTIINYECCION}}": "modelo" if e["RUTA_DETECTOR"] else "programatico",
    "{{HUELLA_VOZ}}": e["RUTA_MI_VOZ"], "{{HUELLA_MODELO}}": e["RUTA_HUELLA"],
}
destino = pathlib.Path(e["DESTINO"])
texto = (pathlib.Path(e["FUENTE"]) / "config.toml").read_text(encoding="utf-8")
for clave, valor in valores.items():
    texto = texto.replace(clave, valor)
texto = texto.replace('nombre = "Raul"', 'nombre = ""')  # la voz de Windows no existe aquí: la del sistema en español
def nucleos_fisicos():
    """Mac: sysctl. Linux: pares (physical id, core id) distintos de /proc/cpuinfo. Si no se sabe, todos los hilos."""
    import subprocess
    try:
        if sys.platform == "darwin":
            return int(subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True, text=True).stdout)
        pares, fisico = set(), "0"
        for linea in open("/proc/cpuinfo", encoding="utf-8"):
            clave, _, valor = linea.partition(":")
            if clave.strip() == "physical id":
                fisico = valor.strip()
            elif clave.strip() == "core id":
                pares.add((fisico, valor.strip()))
        return len(pares) or None
    except (OSError, ValueError):
        return None


# Núcleos físicos (hasta 8), dejando al menos 2 hilos libres: usar todos los hilos hace el oído 3 veces más lento.
logicos = os.cpu_count() or 4
hilos = max(1, min(8, nucleos_fisicos() or logicos, logicos - 2))
texto = texto.replace("hilos = 8 ", f"hilos = {hilos} ")
(destino / "config.toml").write_text(texto, encoding="utf-8")
FIN
echo "  OK   config.toml"

echo "Creando el entorno de Python (.venv); transcribe-cpp se compila, puede tardar unos minutos…"
REQ="requirements_poorzyr.txt"; [ "$INTERFAZ" = "simple" ] && REQ="requirements_poorzyr_ventana.txt"
[ -x "$DESTINO/.venv/bin/python" ] || "$PY" -m venv "$DESTINO/.venv"
"$DESTINO/.venv/bin/python" -m pip install --disable-pip-version-check -q -r "$DESTINO/$REQ"
[ "$DETECTOR" = 1 ] && "$DESTINO/.venv/bin/python" -m pip install --disable-pip-version-check -q -r "$DESTINO/requirements_detector.txt"
cp -f "$DESTINO/$REQ" "$DESTINO/.venv/instalado.txt"
echo "  OK   dependencias ($REQ)"

cat > "$DESTINO/poorzyr.sh" <<'FIN'
#!/usr/bin/env bash
# POORZYR: --enviar, --comprobar, --registrar-voz, --texto "frase", --archivo audio.wav
cd "$(dirname "$0")" && PYTHONPATH="$PWD" exec .venv/bin/python -m voz_poorzyr "$@"
FIN
chmod +x "$DESTINO/poorzyr.sh"

echo
echo "Listo. Comprobar sin enviar nada:  $DESTINO/poorzyr.sh --comprobar"
echo "  Usarlo de verdad:                $DESTINO/poorzyr.sh --enviar"
[ -n "$RUTA_HUELLA" ] && echo "  Que solo te atienda a ti:        $DESTINO/poorzyr.sh --registrar-voz  (una vez, unos 40 s)"
[ "$SISTEMA" = "Darwin" ] && echo "macOS pedirá permiso de micrófono para la Terminal la primera vez."
exit 0
