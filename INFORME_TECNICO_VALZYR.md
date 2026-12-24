# Informe técnico: VALZYR

Fecha: 22/12/2026 (POORZYR actualizado el 23/12/2026). Documento para replicar a VALZYR en otra PC.

## 1. Qué es VALZYR y qué se puede replicar

VALZYR es un bot personal que corre dentro de **Orca**. Su "cerebro" no es un modelo local: lo ponen servicios en la nube. Lo que sí se replica en otra PC es todo lo demás: la configuración del bot, la voz (escucha y habla) y el holograma.

| Capa | Qué usa | ¿Local? |
|---|---|---|
| Cerebro principal | Claude (Anthropic), con Claude Code dentro de Orca | No. Nube, con cuenta propia |
| Tareas difíciles o visuales | ChatGPT, con Codex (CLI de OpenAI) | No. Nube, con cuenta propia |
| Tareas repetitivas | FreeBuff y OpenCode | Según su configuración |
| Oído (voz a texto) | Whisper large-v3-turbo (cuantizado Q8) + Silero VAD | **Sí** |
| Voz (texto a voz) | Supertonic 3, voz M3 (hombre) | **Sí** |
| Interfaz de voz | Holograma con la mascota de Orca, micrófono, atajo global | **Sí** |
| Personalidad y reglas | Archivo `SOUL.md` del bot | Sí (texto) |
| Herramientas externas | MCP de Maya, Blender, 3ds Max, Houdini, Substance Painter, Unreal | Según cada programa |

**Importante:** sin acceso a Claude (y, opcionalmente, a ChatGPT) no hay "inteligencia". Un modelo de lenguaje local (por ejemplo con Ollama) podría sustituirlo, pero con otro comportamiento y calidad. Eso no está probado aquí.

## 2. Modelos locales

### 2.1 Voz a texto (oído)

| Modelo | Archivo | Tamaño | Uso |
|---|---|---|---|
| Whisper large-v3-turbo, cuantizado Q8_0 (GGUF) | `whisper-large-v3-turbo-Q8_0.gguf` | ~846 MB | Transcribe lo que se habla, en español |
| Silero VAD v6.2 (F32, GGUF) | `silero-vad-v6.2-F32.gguf` | ~1,2 MB | Detecta cuándo hay voz. Imprescindible: sin él, con silencio o ruido Whisper inventa frases como "Gracias." |

- Motor: paquete `transcribe-cpp` 0.6.0, la misma versión que usa Orca. Corre por **Vulkan** en la GPU elegida en `config.toml` (`gpu`). El VAD corre en CPU.
- Origen de los archivos: los descarga el **dictado de Orca** y quedan en `%APPDATA%\orca\speech-models\`. En este equipo se copiaron a la carpeta `modelos\` del proyecto. Si en la otra PC hay que descargarlos de otra forma, hay que conseguir esos mismos dos archivos en formato GGUF.
- En la misma carpeta de Orca hay otro modelo, `parakeet-tdt-0.6b-v3-int8`, que VALZYR **no** usa.

### 2.2 Texto a voz (habla)

| Modelo | Carpeta | Tamaño | Uso |
|---|---|---|---|
| Supertonic 3 (ONNX) | `tts_natural\modelo\` (`onnx\`, `voice_styles\`) | ~385 MB | Voz sintética local, 31 idiomas |

- Voz usada: **M3** (hombre). Existen F1 a F5 (mujer) y M1 a M5 (hombre).
- Parámetros en `tts_natural\hablar.py`: velocidad 1,05, 16 pasos de síntesis, idioma `es`.
- Se ejecuta con ONNX Runtime (`onnxruntime` 1.32.0) y el paquete `supertonic` 1.3.1, sin llamadas a la nube.
- Licencia del modelo: **OpenRAIL** (ver `modelo\LICENSE` y `modelo\README.md`). Tiene restricciones de uso. Léela antes de usarlo en un producto.
- Fuente: ver la ficha del modelo en Hugging Face (Supertone, "Supertonic 3") y el paquete `supertonic` en PyPI. Verifica la dirección exacta antes de descargar.

### 2.3 Voz descartada
Se probó una voz Piper `es_MX-ald-medium` (carpeta `tts_jarvis`). No se usa y **no** está en este paquete.

## 3. Código fuente incluido (`codigo_fuente\`)

```
codigo_fuente\
  voz_valzyr\               Programa de voz (Python)
    voz_valzyr\             Paquete: aplicacion, microfono, segmentador, transcriptor,
                            texto, entrega, atajo, holograma, ventana, cabezas, figuras,
                            dibujos, config, mascota.npz
    herramientas\           Scripts auxiliares
    tests\                  Pruebas (pytest)
    vigilante.py            Abre la voz cada vez que se abre Orca
    voz.cmd                 Lanzador (crea el entorno .venv la primera vez)
    config.toml             Configuración (rutas y sesión de ejemplo, hay que ajustarlas)
    requirements.txt        Dependencias
    README.md               Manual de uso original
  tts_natural\
    hablar.py               Dice un texto en voz alta con Supertonic
    requirements_tts.txt    Dependencias de la voz
bot\
  SOUL.md                   Personalidad y reglas del bot
instalar_voz.ps1            Ayudante de instalación (ver sección 5)
```

No se incluyen: los modelos, los entornos virtuales (`.venv`, `venv`), los registros de transcripciones, las muestras de audio y de imagen, ni la memoria personal del bot (`MEMORY.md`).

### Cómo funciona (resumen)
1. `microfono.py` captura el audio; `atajo.py` da el atajo global `Ctrl+Alt+M` para silenciar.
2. `segmentador.py` corta frases por silencio (`silencio_fin_s`, 3 s por defecto) y `transcriptor.py` usa Whisper y VAD.
3. `texto.py` limpia y une el texto y corrige palabras mal oídas (sección `[correcciones]` de `config.toml`).
4. Solo se envía lo que empieza con el nombre del bot ("VALZYR, ..."), si `exigir_nombre = true`.
5. `entrega.py` envía el texto al chat de Orca con `orca agent send <sesión> --text=...`, como mensaje de la persona. Antes comprueba que la sesión existe y se llama como indica `titulo`.
6. La respuesta se dice en voz alta con `tts_natural\hablar.py`, que el bot ejecuta después de cada respuesta (regla escrita en `SOUL.md`).
7. `holograma.py` y `ventana.py` muestran la cabeza flotante con estados (escuchando, oyendo, entregado, error, silenciado).

El audio se procesa en memoria: no se guarda ni sale de la PC. A Orca solo llega el texto. Lo dirigido al bot queda como texto en `registros\transcripciones.jsonl`.

## 4. Requisitos de software

| Componente | Versión usada aquí |
|---|---|
| Windows | 11 Pro (compilación 10.0.26300). 10 de 64 bits debería servir (no probado) |
| Python | 3.13.17 |
| Orca | Instalada y con sesión iniciada. Incluye la CLI `orca` |
| Claude Code | Con cuenta de Anthropic (necesaria para el cerebro del bot) |
| Codex | Opcional, con cuenta de ChatGPT |
| Dependencias de voz | `numpy 2.5.5`, `PySide6-Essentials 6.12.1`, `sounddevice 0.5.6`, `transcribe-cpp 0.6.0`, `pytest 9.2.0` (solo pruebas) |
| Dependencias de habla | `supertonic 1.3.1`, `onnxruntime 1.32.0`, `numpy 2.5.5`, `soundfile 0.14.0`, `huggingface_hub 2.8.0` (y las que arrastran) |
| Controladores | Drivers de GPU al día con soporte **Vulkan** |

## 5. Instalación paso a paso

1. **Instalar Orca** y entrar en Orca con la cuenta de Claude Code (y Codex si se quiere).
2. **Crear el bot** en Orca con el nombre VALZYR y copiar `bot\SOUL.md` a la carpeta del bot, o pegar su contenido en la personalidad. Ajustar rutas del archivo a la nueva PC.
3. **Instalar Python 3.13** (marcar "Add to PATH").
4. **Copiar** `codigo_fuente\voz_valzyr\` a una carpeta de la nueva PC (por ejemplo `C:\VozVALZYR`) y `codigo_fuente\tts_natural\` a otra (por ejemplo `C:\VozVALZYR\tts_natural`).
5. **Modelos de oído:** abrir el dictado de Orca para que descargue Whisper y Silero, y copiarlos de `%APPDATA%\orca\speech-models\` a `C:\VozVALZYR\modelos\` (conservando las subcarpetas `whisper-large-v3-turbo` y `silero-vad-v6.2`).
6. **Modelo de habla:** descargar Supertonic 3 a `C:\VozVALZYR\tts_natural\modelo\` (debe contener `onnx\` y `voice_styles\`).
7. **Configurar** `C:\VozVALZYR\config.toml`:
   - `modelo` y `modelo_vad`: rutas completas a los dos `.gguf`.
   - `gpu`: parte del nombre de la GPU a usar. Vacío (`""`) = la primera que encuentre.
   - `sesion`: ID del chat del bot. En Orca, clic derecho en el chat > *Copy Orca Session ID*, y pegarlo así: `orca_session_id:xxxxxxxx-...`.
   - `titulo`: el nombre exacto del chat (por defecto `VALZYR`).
8. **Probar el oído:** `voz.cmd --comprobar` (revisa micrófono, Whisper y chat sin enviar nada). Luego `voz.cmd` para el modo prueba, que muestra el texto sin enviarlo.
9. **Probar el habla:** en `tts_natural`, crear el entorno (`python -m venv venv`, `venv\Scripts\pip install -r requirements_tts.txt`) y ejecutar `venv\Scripts\python.exe hablar.py "Hola, esto es una prueba."`
10. **Usarlo de verdad:** `voz.cmd --enviar`.
11. **Arranque automático (opcional):** `vigilante.py` abre la voz cada vez que se abre Orca. Crear un acceso directo a `pythonw.exe vigilante.py` en `shell:startup`.

`instalar_voz.ps1` automatiza los pasos 9 (creación de entorno) y comprueba las rutas del paso 7. No descarga modelos ni cuentas.

## 6. Hardware

Las cifras de "mínimo" y "recomendado" son **estimaciones** hechas a partir del tamaño de los modelos y de cómo corre en el equipo de referencia. No se hicieron pruebas de rendimiento en otras máquinas.

### Equipo de referencia (donde se desarrolló)
- CPU AMD Ryzen 9 5950X (16 núcleos, 32 hilos)
- 32 GB de RAM
- GPU NVIDIA GeForce RTX 3090 (24 GB) y RTX 2070 (8 GB)
- Windows 11 Pro
- Whisper se ejecuta en la **RTX 2070**, para dejar libre la 3090 para otros trabajos.

### Mínimo (estimado, para que funcione)
- Windows 10/11 de 64 bits
- CPU de 4 núcleos modernos
- 8 GB de RAM
- GPU con soporte Vulkan y 4 GB de VRAM, o ninguna (en CPU la transcripción será bastante más lenta)
- Unos 3 GB de disco para los modelos, los entornos de Python y el código (los modelos suman ~1,2 GB)
- Micrófono y salida de audio
- Conexión a internet estable (el cerebro del bot está en la nube)

### Recomendado (estimado)
- CPU de 6 a 8 núcleos
- 16 GB de RAM
- GPU NVIDIA con 6 a 8 GB de VRAM (por ejemplo, serie RTX 20 en adelante) con drivers actuales
- SSD
- Micrófono con cancelación de ruido

### Optimizado (el equipo de referencia)
- Una GPU dedicada a Whisper (aquí la 2070) y otra libre para el trabajo pesado (aquí la 3090).
- 32 GB de RAM si además se usan programas pesados (Maya, Unreal, Blender, ComfyUI) a la vez.
- Modelos en disco SSD/NVMe.

## 7. Ajustes finos (`config.toml`)

- `silencio_fin_s`: segundos de silencio que cierran la frase (3 por defecto; 1,2 en POORZYR).
- `trozo_s`: si se habla sin parar, transcribe cada ~30 s (máximo 30, límite de Whisper).
- `exigir_nombre`: `true` solo envía lo que empieza con el nombre del bot.
- `contexto`: frase con nombres propios que orienta a Whisper (programas, términos).
- `[correcciones]`: pares "palabra mal oída = palabra correcta".
- `[ventana]`: tamaño y escala del holograma, y tipo de cabeza.

## 8. POORZYR: seguridad, respuestas y modelos (23/12/2026)

POORZYR es la versión solo CPU (oído Parakeet TDT v3 Q8, voz del sistema, círculo de estado). Se instala con `instalar.ps1` (Windows) o `instalar.sh` (macOS/Linux; compila `transcribe-cpp`, pide macOS 14+ para la ventana). Cada pedido pasa por estas capas, en orden:

| Capa | Módulo | Coste | Qué hace |
|---|---|---|---|
| Solo tu voz | `huella_voz.py` (CAM++ 27 MB, `sherpa-onnx`) | ~25 ms | Compara el primer trozo con `registros\mi_voz.json` (umbral 0,5; misma voz 0,76–0,92, otra 0,30–0,37). Otra voz se descarta sin transcribir |
| Guardia | `guardia.py` (reglas) | ~0 ms | Bloquea inyecciones; lo delicado pide «NOMBRE, confirmo» y propone otra forma («NOMBRE, de la otra forma») |
| Detector (opcional) | `detector.py` (Llama Prompt Guard 2 86M, ONNX) | ~0,8 s, ~1 GB | Solo agrega confirmaciones. Apagado por defecto (`-ConDetector`). Built with Llama, licencia Llama 4 |
| Datos ocultos | `ofuscador.py` (reglas) | ~0 ms | Mail, tarjeta (Luhn), CBU, CUIT, DNI, teléfono, IP, claves, contraseñas y usuario de Windows -> `[MAIL_1]`…; se reponen en la respuesta. Probado con Beetlejuice |
| Modelo | `modelos.py` (reglas) | ~0 ms | Base barato (Haiku); «pensalo bien» -> Sonnet 5.6; «pensá mucho / a fondo» -> Opus 5.5; nombrado -> ese; gratis nunca si el tema es delicado. Pregunta antes; el bot delega en un subagente |
| Respuesta | `respuesta.py` | ~0 ms | Pide `VOZ:` (1–2 frases, se dice) y `TEXTO:` (detalle, solo por escrito) |

Las descargas se fijan a un commit y se verifica su SHA-256. Secciones nuevas de `config.toml`: `[seguridad]` (`ocultar_datos`, `detector`, `detector_umbral`, `huella_voz`, `huella_modelo`, `huella_umbral`) y `[modelos]` (`elegir`, `preguntar`, `medio`, `alto`, `gratis`).

### 8.1 Velocidad, robot y plugin de Orca

- **Respuestas al instante** (`rapidas.py`, reglas): hora, fecha y «abrí la calculadora / el bloc de notas / …» sin modelo (~3 s en total, contra ~14 s pasando por el bot). Más programas en `[rapidas]` (`blender = 'C:\...\blender.exe'`); `activar = false` lo apaga.
- **Habla antes:** `entrega.py` lee el chat mientras el bot escribe (`agent read`, pausa de 0,3 a 1 s) y dice la parte `VOZ:` apenas está completa; el `TEXTO:` llega después, solo por escrito.
- **Fin de frase:** `silencio_fin_s = 1.2` en POORZYR.
- **Robot** (`robot.py`, `[ventana] robot = true`): Beetlejuice robot dibujado con QPainter (traje a rayas, pelo verde de cables, ojeras, rejilla de dientes, antena). Respira, parpadea, mira a los lados, mueve la boca al hablar, la antena late al pensar y se inclina al escuchar. ~12 cuadros/s, sin imágenes.
- **Plugin de Orca** (`plugin_orca\poorzyr`): enciende POORZYR al abrir Orca (con `pythonw`, sin consola), lo apaga al cerrarla y pone el icono «POORZYR» en la barra de estado (clic: encender/apagar). Ajustes: carpeta y «Encender al abrir Orca». Se instala con `orca plugin install <carpeta> --approve <huella>`; Orca pide aprobarlo porque ejecuta código.

### 8.2 Las 20 mejoras de velocidad y recursos

De mayor a menor impacto. ✅ hecha · 🟡 en parte · ⬜ pendiente.

| # | Mejora | Estado |
|---|---|---|
| 1 | Haiku como modelo base del chat | 🟡 configurado en `[modelos]`; falta crear de nuevo el chat de Beetlejuice con Haiku 4.5 |
| 2 | Opus solo cuando se pide | ✅ |
| 3 | Detector apagado por defecto (~0,8 s y ~1 GB por pedido) | ✅ |
| 4 | `silencio_fin_s` de 2,0 a 1,2 s (~0,8 s por frase) | ✅ |
| 5 | Cortar antes si la frase ya terminó («?», verbo de orden) | ⬜ |
| 6 | Transcribir mientras se habla, por partes | ⬜ |
| 7 | Hablar apenas llega `VOZ:` | ✅ |
| 8 | Esperar a Orca de forma más ágil (consultas más seguidas al principio) | 🟡 la lectura en curso ya va de 0,3 a 1 s; falta escuchar eventos |
| 9 | Acortar las instrucciones agregadas a cada pedido | ✅ |
| 10 | `SOUL.md` más corto para Beetlejuice | ⬜ |
| 11 | Respuestas sin IA: hora, fecha, abrir programas | 🟡 falta el volumen |
| 12 | Caché de respuestas repetidas (~10 min) | ⬜ |
| 13 | Dejar abierto el motor de voz de Windows | ⬜ |
| 14 | Cargar el oído al arrancar con una transcripción de prueba | ⬜ |
| 15 | `hilos` según la CPU (6 en un Ryzen 7 7730U) | ⬜ |
| 16 | Whisper tiny o Parakeet más chico en PCs débiles, según la RAM | ⬜ |
| 17 | Huella de voz solo al inicio de la conversación (~25 ms por frase) | ⬜ |
| 18 | Interfaz `consola` en PCs justas (~100 MB menos) | ⬜ ya existe; falta elegirla sola |
| 19 | Reiniciar el chat cuando el historial crece mucho | ⬜ |
| 20 | Medir cada etapa y mostrarla con `--tiempos` | ⬜ |

## 9. Advertencias

- **El nombre filtra, pero no es un candado:** si alguien dice "VALZYR" cerca del micrófono, también se envía. Para algo privado, silenciar con `Ctrl+Alt+M`.
- El texto llega al bot como orden de la persona y sin revisión previa. Si Whisper oye mal, la orden puede ir mal.
- **Regla de seguridad del bot:** en `SOUL.md` figura que no cambia nada fuera del chat sin permiso del dueño. Conviene conservar esa regla.
- **Credenciales:** este paquete no incluye contraseñas, claves ni IDs de sesión reales. Cada instalación debe usar sus propias cuentas.
- **Licencias:** revisar la licencia de Supertonic (OpenRAIL), de Whisper (MIT), de Silero (MIT) y de la mascota de Orca antes de redistribuir.
