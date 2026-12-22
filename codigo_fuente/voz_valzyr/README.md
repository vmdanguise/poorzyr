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

La primera vez prepara su entorno en `.venv`. Para salir, pulsa la ✕ del holograma.

- **Empieza diciendo su nombre:** «VALZYR, abre Houdini», «Hola, VALZYR…». Lo que no empiece así se ve en
  pantalla, pero ni se envía ni se guarda. Si antes hablabas con otra persona, se envía desde la oración en que
  lo nombras. Se aceptan formas mal oídas, como «Balcir». Para enviar todo: `exigir_nombre = false`.
- **Silenciar o activar el micrófono:** `Ctrl+Alt+M` desde cualquier programa, o el botón del micrófono en el holograma.
- **Fin de frase:** los segundos sin voz de `silencio_fin_s`. Si haces una pausa más larga a mitad de un pedido,
  lo que sigue es otra frase y hay que volver a nombrarlo. Si silencias a media frase, lo ya dicho se envía igual.
- **Si hablas sin parar:** transcribe cada ~30 s, corta en una pausa y lo une todo en un solo mensaje.

Todo se ajusta en `config.toml`: segundos de silencio, atajo, micrófono, GPU, nombres propios y
correcciones de palabras mal oídas.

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
| Triángulo naranja | No se pudo entregar; el motivo sale debajo |
| Micrófono tachado rojo | Silenciado |

Los dibujos y las palabras que los activan están en `voz_valzyr/dibujos.py`.

## Antes de usar `--enviar`

- El nombre filtra, pero no es un candado: «VALZYR está funcionando», dicho a otra persona, también se envía. Y tras
  nombrarlo se envía todo lo que se oiga hasta el silencio final. Para algo privado, silencia.
- VALZYR lo recibe como orden tuya y sin revisión previa. Si Whisper oye mal, la orden va mal.
- Si VALZYR está ocupado, el mensaje espera en su cola hasta que termine el turno.
- Lo dirigido a VALZYR queda como texto, sin audio, en `registros/transcripciones.jsonl`, incluido lo que no se
  pudo entregar.

## Whisper

Usa los modelos que ya descargó el dictado de Orca, en `%APPDATA%\orca\speech-models` (solo los lee):
`whisper-large-v3-turbo` (Q8) para transcribir y `silero-vad` para saber cuándo hay voz. El motor es
`transcribe-cpp`, en la misma versión que Orca, por Vulkan. Va en la RTX 2070 para dejar libre la 3090.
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
`entrega.py` Orca · `microfono.py` y `atajo.py` entrada · `cabezas.py`, `figuras.py`, `dibujos.py`, `holograma.py` y
`ventana.py` interfaz · `aplicacion.py` lo une.

`voz_valzyr/mascota.npz` son las partículas y líneas de la mascota, sacadas de su modelo 3D. Solo hay que rehacerlo si
cambia el modelo, con `herramientas\extraer_mascota.py`, que explica cómo. El programa no necesita Blender.
