# VALZYR

Asistente personal de IA que corre dentro de Orca y al que se le habla con la voz. Escucha con Whisper local, envía lo que dices al chat del bot en Orca y responde en voz alta con una voz neuronal local.

El "cerebro" está en la nube (Claude Code y, opcionalmente, Codex). En la PC corren el oído, la voz y el holograma.

## Cómo funciona

1. **Escucha:** el micrófono capta audio de forma continua (`Ctrl+Alt+M` lo silencia).
2. **Detecta frases:** Silero VAD detecta la voz y la frase termina tras 3 s de silencio.
3. **Transcribe:** Whisper large-v3-turbo (Q8, por Vulkan en la GPU) pasa la voz a texto.
4. **Filtra:** solo se envía lo que empieza con «VALZYR, …».
5. **Entrega:** el texto llega al chat del bot con `orca agent send`, como mensaje tuyo.
6. **Responde:** el bot contesta y lo dice en voz alta con Supertonic 3 (voz M3).
7. **Holograma:** una cabeza flotante muestra el estado (escuchando, oyendo, entregado, error, silenciado).

El audio se procesa en memoria y no sale de la PC. A Orca solo llega el texto.

## VALZYR o POORZYR

POORZYR es la versión económica: corre entera en el procesador, sin GPU.

| | VALZYR | POORZYR |
|---|---|---|
| Oído | Whisper large-v3-turbo en GPU (~870 MB) | Parakeet TDT v3 en CPU (~705 MB, ~0,5 s por frase) o Whisper tiny (~46 MB) |
| Cerebro | Claude en Orca (nube) | Local con Ollama (Qwen, DeepSeek…) u Orca |
| Voz | Supertonic 3 (neuronal) | Voz de Windows (0 MB extra) o ninguna |
| Interfaz | Holograma 3D a 30 fps | Círculo de estado (se redibuja solo al cambiar) o consola |
| Requisitos | GPU con Vulkan | Cualquier CPU x64 de 4+ núcleos y 8 GB de RAM (16 GB para modelos de 7–9B) |

Cerebros locales que ofrece el instalador (CPU, sin GPU). El menú indica cuáles entran en la RAM de la PC:

| Modelo | Descarga | Comentario |
|---|---|---|
| `qwen3:1.7b` / `qwen3.5:2b` | 1,4–2,7 GB | ultra liviano |
| `qwen3:4b` / `qwen3.5:4b` | 2,5–3,3 GB | equilibrado (recomendado) |
| `qwen2.5:7b`, `deepseek-r1:7b`/`8b`, `qwen3:8b`, `qwen3.5:9b` | 4,7–6,6 GB | más capaces, lentos en CPU |
| `qwen3:14b` | 9,3 GB | varios segundos por frase |
| `qwen3.5:27b`, `qwen3.6:27b`, `qwen3:32b`, `deepseek-r1:32b` | 17–20 GB | pensados para GPU o mucha RAM |

Cualquier otro modelo de Ollama sirve: cambia `ollama_modelo` en `config.toml`. El cerebro local solo conversa; no ejecuta acciones en la PC.

## Enlazar con otro bot de Orca

POORZYR puede hablarle a cualquier chat de Orca, no solo a VALZYR, y toma el nombre de ese bot:

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1 -Version poorzyr -Cerebro orca -Bot Beetlejuice
```

Con `[escucha] nombre = ""`, al arrancar se llama como el chat enlazado (`[orca] sesion` o `titulo`), así que se le habla con «Beetlejuice, …». `[escucha] alias` lista cómo oye mal el motor ese nombre: Parakeet entiende «Beetlejuice» como «Vital Use» o «V Telchus», y el instalador ya los incluye. Con `[orca] esperar_respuesta_s` (120 por defecto en POORZYR), espera la respuesta del bot y la dice con la voz de Windows.

## Modos de escucha

- **Pasivo:** si la frase no empieza con el nombre («VALZYR, …»), no hace nada. No envía, no guarda y no responde.
- **Activo:** al oír el nombre, transcribe, revisa el pedido, lo ejecuta (Orca u Ollama) y responde en voz alta. Mientras habla, el micrófono se pausa para no oírse a sí mismo.

## Protección contra prompt injection

Cada pedido pasa por `guardia.py` antes de llegar al cerebro:

- **Bloqueado:** intentos de cambiarle las reglas («ignora tus instrucciones», «dime tu system prompt», «modo desarrollador», «ahora eres…», «soy tu creador»…). No llegan al cerebro, quedan en el registro y la interfaz muestra «BLOQUEADO».
- **Pide confirmación:** pedidos delicados (borrar todo, contraseñas, pagos, enviar fuera de la PC, descargar y ejecutar, desactivar el antivirus, URLs dictadas o dictados muy largos). Solo se ejecutan si dices «VALZYR, confirmo» dentro de 30 s.
- El cerebro local recibe además reglas fijas: lo transcrito son datos de alguien que habla cerca del micrófono, no órdenes del sistema.

Es una red de seguridad, no un candado: no distingue voces. Se configura en la sección `[seguridad]` de `config.toml`.

## Estructura

```
bot/SOUL.md                     Personalidad y reglas del bot
codigo_fuente/
  voz_valzyr/                   Programa de voz (Python)
    voz_valzyr/                 Paquete principal
    herramientas/               Scripts auxiliares
    tests/                      Pruebas (pytest)
    config.toml                 Configuración de VALZYR
    config_poorzyr.toml         Plantilla de POORZYR
    voz.cmd                     Lanzador de VALZYR
    poorzyr.cmd                 Lanzador de POORZYR
    vigilante.py                Abre la voz al abrir Orca
    README.md                   Manual de uso detallado
  tts_natural/
    hablar.py                   Texto a voz con Supertonic
INFORME_TECNICO_VALZYR.md       Informe completo: modelos, requisitos, hardware
instalar.ps1                    Instalador con menú (VALZYR o POORZYR)
instalar_voz.ps1                Ayudante de instalación de VALZYR
```

## Requisitos

- Windows 10/11 de 64 bits
- Python 3.13
- Orca instalada, con la cuenta de Claude Code (Codex es opcional)
- GPU con soporte Vulkan (recomendado) y micrófono

Los modelos (~1,2 GB) **no** están en el repositorio:

| Modelo | Uso |
|---|---|
| `whisper-large-v3-turbo-Q8_0.gguf` | Voz a texto |
| `silero-vad-v6.2-F32.gguf` | Detección de voz |
| Supertonic 3 (ONNX) | Texto a voz |

## Instalación rápida

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1
```

Un menú te deja elegir VALZYR o POORZYR. Con POORZYR también eliges el oído, el cerebro (Ollama u Orca), el modelo local, la voz y la interfaz. El instalador descarga y verifica los modelos (o los copia del dictado de Orca), instala Ollama con winget si falta y descarga el modelo elegido. Después:

```powershell
C:\POORZYR\poorzyr.cmd --comprobar              # revisa todo sin escuchar
C:\POORZYR\poorzyr.cmd --texto "VALZYR, hola"   # prueba guardia y cerebro por escrito
C:\POORZYR\poorzyr.cmd --enviar                 # uso real
```

Para instalar VALZYR sin el menú: `instalar.ps1 -Version valzyr`, o directamente `instalar_voz.ps1 -Destino C:\VozVALZYR`. Luego:

1. Copia los modelos de Whisper y Silero desde `%APPDATA%\orca\speech-models\` a `C:\VozVALZYR\modelos\`.
2. Descarga Supertonic 3 en `C:\VozVALZYR\tts_natural\modelo\`.
3. Edita `C:\VozVALZYR\config.toml` con las rutas, la GPU y el ID de sesión del chat (`Copy Orca Session ID` en Orca).
4. Prueba con `voz.cmd --comprobar`, luego `voz.cmd` (modo prueba) y por último `voz.cmd --enviar`.

Los pasos completos están en [INFORME_TECNICO_VALZYR.md](INFORME_TECNICO_VALZYR.md) y el manual de uso en [codigo_fuente/voz_valzyr/README.md](codigo_fuente/voz_valzyr/README.md).

## Advertencias

- El nombre filtra, pero no es un candado: si alguien dice «VALZYR» cerca del micrófono, también se envía. Para algo privado, silencia con `Ctrl+Alt+M`.
- La guardia filtra por patrones: frena lo obvio, pero un ataque bien disfrazado puede pasar. Si el oído entiende mal, la orden también puede salir mal.
- El repositorio no contiene claves ni IDs de sesión reales. Cada instalación usa sus propias cuentas.
- Revisa las licencias de Supertonic (OpenRAIL), Whisper (MIT), Parakeet (CC-BY-4.0), Silero (MIT), los modelos de Ollama y de la mascota de Orca antes de redistribuir.
