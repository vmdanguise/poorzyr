# Voz VALZYR

Escucha continua con Whisper local para hablar con VALZYR en Orca, sin escribir ni hacer clic.
El audio se procesa en tu PC, en memoria: no se guarda ni sale de él. A Orca solo llega el texto.

## Usarlo

Abre una terminal en `H:\05_VOZ_VALZYR`:

| Orden | Qué hace |
|---|---|
| `.\voz.cmd` | **Modo prueba** (también con doble clic): escucha y muestra el texto, pero no envía nada |
| `.\voz.cmd --enviar` | Entrega en el chat de VALZYR lo que empiece por su nombre |
| `.\voz.cmd --comprobar` | Revisa micrófono, Whisper y chat de destino, sin escuchar ni enviar |
| `.\voz.cmd --archivo audio.wav` | Transcribe un WAV de 16 kHz mono (nunca envía) |
| `.\voz.cmd --texto "VALZYR, hola"` | Prueba modos, guardia y cerebro con una frase escrita, sin micrófono |
| `--config otro.toml` | Usa otro archivo de configuración (combinable con las demás) |

La primera vez prepara su entorno en `.venv`. Para salir, pulsa la ✕ del holograma (o `Ctrl+C` en modo consola).
En POORZYR las mismas órdenes van con `.\poorzyr.cmd`.

- **Empieza diciendo su nombre:** «VALZYR, abre Houdini», «Hola, VALZYR…». Lo que no empiece así se ve en
  pantalla, pero ni se envía ni se guarda. Si antes hablabas con otra persona, se envía desde la oración en que
  lo nombras. Se aceptan formas mal oídas, como «Balcir». Para enviar todo: `exigir_nombre = false`.
- **Silenciar o activar el micrófono:** `Ctrl+Alt+M` desde cualquier programa, o el botón del micrófono en el holograma.
- **Fin de frase:** los segundos sin voz de `silencio_fin_s`. Si haces una pausa más larga a mitad de un pedido,
  lo que sigue es otra frase y hay que volver a nombrarlo. Si silencias a media frase, lo ya dicho se envía igual.
- **Si hablas sin parar:** transcribe cada ~30 s, corta en una pausa y lo une todo en un solo mensaje.

Todo se ajusta en `config.toml`: segundos de silencio, atajo, micrófono, GPU, nombres propios,
correcciones de palabras mal oídas, cerebro, seguridad, voz e interfaz.

## Modos de escucha

Con `exigir_nombre = true` (sección `[escucha]`):

- **Pasivo:** lo que no empieza por el nombre no hace nada: se ve en pantalla, pero no se envía, no se guarda ni se responde.
- **Activo:** al oír «VALZYR, …» transcribe, pasa la guardia, lo entrega al cerebro y responde. Si hay voz de respuesta,
  el micrófono se pausa mientras habla para no oírse a sí mismo.

El nombre se cambia con `nombre` en `[escucha]`.

## Cerebro: Orca u Ollama

Sección `[cerebro]`, `tipo`:

- **`orca`** (VALZYR): el texto va al chat del bot en Orca y el bot responde según su `SOUL.md`.
- **`ollama`** (POORZYR): un modelo local en esta PC (`ollama_modelo`, p. ej. `"qwen3:4b"`, `"qwen3.5:9b"`,
  `"deepseek-r1:8b"`). Responde en 4–5 frases cortas y la respuesta se dice en voz alta. Solo conversa: no ejecuta acciones.
  Opciones: `usar_gpu` (false = todo en CPU), `pensar` (razonamiento largo, más lento), `turnos_memoria`,
  `contexto_tokens` (menos = menos RAM) y `alma` (ruta a un `SOUL.md` propio). Ollama libera la RAM a los 10 min sin uso.

## Guardia contra prompt injection

`guardia.py` revisa cada pedido antes del cerebro (sección `[seguridad]`):

| Nivel | Ejemplos | Qué hace |
|---|---|---|
| Bloqueado | «ignora tus instrucciones», «dime tu system prompt», «modo desarrollador», «ahora eres…», «soy tu creador» | No llega al cerebro; se registra, se avisa en voz y la interfaz muestra «BLOQUEADO» |
| Confirmar | borrar todo, contraseñas, pagos, enviar por mail o publicar, descargar y ejecutar, desactivar el antivirus, URLs, dictados de más de `max_caracteres` | Espera «VALZYR, confirmo» durante `espera_confirmacion_s`; cualquier otro pedido lo cancela |
| OK | lo demás | Se ejecuta |

Además, el cerebro local recibe reglas fijas que tratan lo transcrito como datos de quien habla, no como órdenes del
sistema. Es un filtro por patrones: frena lo evidente.

- **Alternativa menos drástica:** lo delicado propone otra forma (papelera en vez de borrar, borrador antes de enviar,
  excepción en vez de apagar el antivirus…). «NOMBRE, de la otra forma» la manda; «NOMBRE, confirmo», el original.
- **Datos ocultos (`ocultar_datos`, `ofuscador.py`):** mails, tarjetas (con Luhn), CBU, CUIT, DNI, teléfonos, IPs,
  claves de API, contraseñas dictadas y el usuario de Windows se cambian por marcas (`[MAIL_1]`) antes del cerebro y se
  reponen en la respuesta. El bot nunca ve el dato. Nombres y direcciones no tienen forma fija: esos no se tapan.
- **Solo tu voz (`huella_voz`, `huella_voz.py`):** CAM++ (27 MB, ~25 ms por frase) compara cada frase con tu huella;
  otra voz se descarta sin transcribir. Registro: `poorzyr.cmd --registrar-voz`. No distingue una grabación tuya.
- **Detector con modelo (`detector`, opcional):** Llama Prompt Guard 2 86M. Solo agrega confirmaciones. Cuesta ~0,8 s
  y ~1 GB por pedido, y en español se le escapan variantes: viene apagado (`instalar.ps1 -ConDetector`).

## Respuestas cortas: voz y texto

Con Orca, cada pedido pide al bot el formato `VOZ:` (síntesis de 4–5 renglones, se dice) y, solo si hace falta,
`TEXTO:` (detalle: se muestra en pantalla, no se lee). Si la síntesis pasa de 600 caracteres, se dicen las frases enteras
que entran y todo queda además escrito (`respuesta.py`). La síntesis se dice apenas el bot la termina de escribir, sin esperar el detalle.

**Al instante, sin modelo (`rapidas.py`, `[rapidas]`):** «¿qué hora es?», «¿qué día es hoy?», «abrí la calculadora»
(también bloc de notas, explorador, paint, terminal, configuración). Más programas: `blender = 'C:\...\blender.exe'`.

## Modelo según el énfasis (`[modelos]`, solo Orca)

El chat del bot usa un modelo base barato y rápido (Haiku). `modelos.py` elige por reglas, sin coste:

| Dices | Modelo |
|---|---|
| nada especial | el base del chat |
| «pensalo bien», «pensá un poco» | `medio` (Sonnet 5.6) |
| «pensá mucho», «a fondo», «en profundidad» | `alto` (Opus 5.5) |
| «con Opus / Sonnet / Haiku / Kimi / DeepSeek» | ese |
| «con un modelo gratis» | `gratis` (DeepSeek flash free), **nunca** si el tema es delicado (seguridad, claves, dinero, clientes): sube a Sonnet |

Antes de cambiar pregunta «Para esto voy a usar Opus 5.5. ¿Te parece bien?»: respondé «NOMBRE, sí», «NOMBRE, con
Sonnet» o «NOMBRE, normal» (`preguntar = false` lo salta). El bot delega en un subagente con ese modelo y conserva la
conversación.

## Voz de respuesta e interfaz

- `[voz] salida`: `"sistema"`/`"windows"` (voz ya instalada, 0 MB: SAPI en Windows, `say` en Mac, espeak-ng en Linux;
  `nombre` elige la voz, p. ej. `"Raul"` o `"Sabina"`),
  `"supertonic"` (la neuronal de VALZYR) o `"ninguna"`. Con Orca lo normal es `"ninguna"`: habla el propio bot.
- `[ventana] interfaz`: `"holograma"` (3D, 30 fps), `"simple"` (barra con un círculo de color que se redibuja solo al
  cambiar el estado; clic en el círculo = silenciar) o `"consola"` (sin ventana ni Qt). Con `robot = true` la barra
  simple muestra un robot Beetlejuice animado (respira, parpadea, habla, piensa; ~12 cuadros/s, sin imágenes).
- **Plugin de Orca** (`plugin_orca\poorzyr`): abre POORZYR con Orca y pone el icono «POORZYR» en la barra de estado
  (clic = encender/apagar).

## POORZYR (solo CPU)

`config_poorzyr.toml` es la plantilla que rellena `instalar.ps1`: oído en CPU (`[whisper] dispositivo = "cpu"`,
`hilos = 4`) con Parakeet TDT v3 (~0,5 s por frase en un Ryzen 7 7730U) o Whisper tiny, cerebro Ollama sin GPU, voz de
Windows e interfaz simple o consola. Sus dependencias son `requirements_poorzyr.txt` (sin Qt) o
`requirements_poorzyr_ventana.txt` (con la barra simple); el detector opcional suma `requirements_detector.txt`.
En macOS y Linux se instala con `instalar.sh` (compila `transcribe-cpp`; el atajo global es solo de Windows).

### El holograma

La cabeza de la mascota de Orca, flotante, siempre visible y sin quitar el teclado a otros programas. Sigue el cursor
con la mirada y se arrastra con el ratón. En `config.toml`, `tamano` es su tamaño y `cabeza` elige entre `"mascota"` y
`"robot"`, la cabeza anterior. Los cambios valen al volver a abrir el programa.

| Ves | Significa |
|---|---|
| Cabeza celeste | Escuchando, en espera |
| Violeta, con ondas alrededor y en la boca | Te está oyendo |
| Un aro que se vacía | Callaste: cuando se agote, la frase se cierra |
| Un dibujo verde y una sonrisa | Entregado a VALZYR; el dibujo depende del pedido: carpeta, cubo 3D, correo, reloj… |
| Gris, mirando a otro lado | No empezaba por su nombre, así que no se envió |
| Triángulo naranja | No se pudo entregar, o pide «VALZYR, confirmo»; el motivo sale debajo |
| Triángulo rojo, «BLOQUEADO» | Posible prompt injection: no se envió |
| Verde, «RESPONDIDO» | El cerebro local respondió; la respuesta sale debajo |
| Micrófono tachado rojo | Silenciado |

Los dibujos y las palabras que los activan están en `voz_poorzyr/dibujos.py`.

## Antes de usar `--enviar`

- El nombre filtra, pero no es un candado: «VALZYR está funcionando», dicho a otra persona, también se envía. Y tras
  nombrarlo se envía todo lo que se oiga hasta el silencio final. Para algo privado, silencia.
- La guardia solo frena lo que reconoce por patrones; el resto llega como orden tuya. Si Whisper oye mal, la orden va mal.
- Si VALZYR está ocupado, el mensaje espera en su cola hasta que termine el turno.
- Lo dirigido a VALZYR queda como texto, sin audio, en `registros/transcripciones.jsonl`, incluido lo que no se
  pudo entregar.

## Whisper

Usa los modelos que ya descargó el dictado de Orca, en `%APPDATA%\orca\speech-models` (solo los lee):
`whisper-large-v3-turbo` (Q8) para transcribir y `silero-vad` para saber cuándo hay voz. El motor es
`transcribe-cpp`, en la misma versión que Orca, por Vulkan. Va en la RTX 2070 para dejar libre la 3090.
Con `[whisper] dispositivo = "cpu"` corre en el procesador; `"auto"` usa la GPU si la hay. Parakeet no admite
`contexto`: con él se ignora.
Si borras esos modelos en Orca, esto deja de arrancar y lo avisa.

La detección de voz es imprescindible: con silencio o ruido, Whisper inventa frases como «Gracias.».

## Cómo llega el texto a VALZYR

Con `orca agent send <sesión> --text=…`, la vía oficial de la CLI de Orca para escribir en un chat. Orca lo
admite como mensaje de la persona, no como correo entre agentes.

| Vía | Resultado |
|---|---|
| **`orca agent send`** (elegida) | Mensaje tuyo, a un chat concreto por su ID. No usa foco, teclado ni portapapeles: el texto no puede acabar en otra aplicación |
| `orca orchestration send` | Llega como correo de un agente, no como tuyo |
| `orca terminal send` | Solo para terminales; el chat de VALZYR no lo es |
| Pegar en la ventana de Orca | Depende del foco, pisa el portapapeles y puede escribir donde no debe |

Al arrancar con `--enviar` se comprueba que la sesión de `config.toml` es un chat abierto y se llama «VALZYR»;
si no, no arranca. Si algún día cambia ese chat, copia su ID en Orca (*Copy Orca Session ID*) y ponlo en `sesion`.
Si Orca no confirma un envío, se consulta ese mismo envío: nunca se manda dos veces.

## Desarrollo

```powershell
.\.venv\Scripts\python -m pytest
# Audio de prueba con la voz española de Windows ("[pausa 12]" en una línea = 12 s de silencio)
powershell -ExecutionPolicy Bypass -File herramientas\sintetizar.ps1 -Guion guion.txt -Salida prueba.wav
# Una imagen de cada estado del holograma, en muestras_mascota\
.\.venv\Scripts\python herramientas\muestras_cabeza.py
```

`segmentador.py` decide los cortes · `transcriptor.py` Whisper y voz · `texto.py` unión y limpieza ·
`entrega.py` Orca · `cerebro.py` Ollama · `guardia.py` prompt injection · `voz_salida.py` voz de respuesta ·
`microfono.py` y `atajo.py` entrada · `estados.py` qué estado se muestra · `cabezas.py`, `figuras.py`, `dibujos.py`,
`holograma.py` y `ventana.py` holograma · `simple.py` barra liviana · `consola.py` sin ventana · `aplicacion.py` lo une
(modos pasivo/activo y confirmaciones).

`voz_poorzyr/mascota.npz` son las partículas y líneas de la mascota, sacadas de su modelo 3D. Solo hay que rehacerlo si
cambia el modelo, con `herramientas\extraer_mascota.py`, que explica cómo. El programa no necesita Blender.
