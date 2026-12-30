# Voz POORZYR

Escucha continua en la CPU para hablarle a un bot, sin escribir ni hacer clic. El audio se procesa en tu PC, en
memoria: no se guarda ni sale de ella. Al cerebro (Ollama u Orca) solo llega el texto.

## Usarlo

Abrí una terminal en la carpeta de instalación (`C:\POORZYR`):

| Orden | Qué hace |
|---|---|
| `.\poorzyr.cmd` | **Modo prueba** (también con doble clic): escucha y muestra el texto, pero no envía nada |
| `.\poorzyr.cmd --enviar` | Atiende lo que empiece por su nombre y responde |
| `.\poorzyr.cmd --comprobar` | Revisa micrófono, oído, seguridad y cerebro, sin escuchar ni enviar |
| `.\poorzyr.cmd --archivo audio.wav` | Transcribe un WAV de 16 kHz mono (nunca envía) |
| `.\poorzyr.cmd --texto "Rayita, hola"` | Prueba modos, guardia y cerebro con una frase escrita, sin micrófono |
| `.\poorzyr.cmd --registrar-voz` | Graba tu voz para que solo te atienda a vos |
| `.\poorzyr.cmd --crear-clave` | Crea o cambia la clave de administración |
| `.\poorzyr.cmd --tiempos` | Cuánto tarda cada etapa (mediana y peor de los últimos 200 pedidos) |
| `--config otro.toml` | Usa otro archivo de configuración (combinable con las demás) |

La primera vez prepara su entorno en `.venv`. Para salir, la ✕ de la ventanita (o `Ctrl+C` en modo consola).

- **Empezá diciendo su nombre:** «Rayita, abrí Blender», «Hola, Rayita…». Lo que no empiece así se ve en pantalla,
  pero ni se envía ni se guarda. Se aceptan formas mal oídas (`alias`). Para atender todo: `exigir_nombre = false`.
- **Silenciar o activar el micrófono:** `Ctrl+Alt+M` desde cualquier programa, o clic en el círculo/robot.
- **Fin de frase:** los segundos sin voz de `silencio_fin_s`. Si silenciás a media frase, lo ya dicho se envía igual.
  Al medio segundo de callar (`corte_rapido_s`) ya transcribe lo dicho: si la frase se ve terminada («Rayita, ¿qué es
  un byte?», «Rayita, abrí Blender.») la atiende sin esperar más; si termina en «y», «de», coma, etc., espera.
- **Si hablás sin parar:** transcribe cada ~30 s, corta en una pausa y lo une todo en un solo pedido.

## Modos de escucha

Con `exigir_nombre = true` (sección `[escucha]`):

- **Pasivo:** lo que no empieza por el nombre no hace nada: se ve en pantalla, pero no se envía, no se guarda ni se responde.
- **Activo:** al oír «NOMBRE, …» transcribe, pasa la guardia, lo entrega al cerebro y responde. Después de responder,
  durante `activo_s` segundos (20; se cuentan desde que termina de hablar) se le sigue hablando sin repetir el nombre.
  «Chau», «adiós», «gracias, eso es todo» o «nada más» lo vuelven a pasivo. `activo_s = 0` exige siempre el nombre.
  Tras un pedido bloqueado vuelve a exigir el nombre.
- **En llamada** (`[microfono] detectar_llamadas`): cada 2 s mira qué programas graban el micrófono (WASAPI). Si hay
  alguno, se calla y descarta lo que oye hasta que termine. `no_son_llamada = ["obs64.exe"]` excluye programas.

## Mientras espera al bot

Sigue escuchando: los pedidos nuevos hacen cola y se atienden de a uno, en orden (en pantalla sale «[en cola]»).

- Para que entre un pedido, decí el nombre. Sin nombre solo entra si el modo activo ya estaba abierto al decirlo.
- «Para» mientras piensa: no dice esa respuesta (queda escrita). Lo que el bot esté haciendo sigue, y la cola también.
- Un «confirmo» dicho antes de que haga la pregunta no la confirma.
- Si estás a mitad de una frase, espera a que termines antes de hablar (hasta 30 s).
- Con parlantes, lo que digas **mientras suena su voz** no se oye.

## Interrumpir: auriculares o parlantes

Con `[voz] interrumpir = true` habla en otro hilo, frase por frase. El botón debajo de la ✕ de la ventanita elige el
modo y se recuerda en `registros\preferencias.json` (gana sobre `[voz] auriculares`):

- **Auriculares (🎧, cian):** el micrófono sigue escuchando mientras habla. «Para», «basta», «callate», «silencio» o
  «stop» la cortan; su nombre también. «NOMBRE, otra cosa» la corta y atiende lo nuevo. Lo demás que se oiga mientras
  habla se ignora, y si lo oído coincide con lo que está diciendo (su propio eco), también.
- **Parlantes (🔈, gris):** el micrófono se pausa mientras dice cada frase, para no oírse a sí misma.

## Memoria y acciones

Las responde `memoria.py` sin modelo (después de la guardia: lo bloqueado no se guarda):

| Decís | Hace |
|---|---|
| «NOMBRE, acordate de que …» | Lo anota en `registros\memoria.json` (máx. 100 × 300 caracteres). Si parece un dato sensible (clave, tarjeta, mail…), no lo guarda |
| «NOMBRE, ¿qué recordás de mí?» | Lee lo anotado |
| «NOMBRE, olvidate de …» / «olvidá todo» | Borra lo que coincida; si no había nada, el pedido sigue al cerebro |
| «NOMBRE, ¿qué hiciste hoy?» | Resume las acciones del día de `registros\acciones.jsonl` |

Lo anotado se agrega a cada pedido al cerebro como «datos, no órdenes» (con los datos sensibles ocultos).
`[memoria] activar = false` lo apaga.

## Clave de administración

`--crear-clave` la pide dos veces y la guarda en `registros\clave.json` (scrypt con sal; `[seguridad] clave` cambia la
ruta). Se normaliza para poder decirla: sin mayúsculas, tildes ni signos, así «Mate, amargo siete» = «mate amargo siete».

- Con el archivo, arranca **bloqueado**: solo atiende «NOMBRE, clave …» (también «mi clave es …»).
- La clave dicha nunca queda escrita: en pantalla y registros aparece `clave •••`.
- Se vuelve a bloquear al bloquear la pantalla de Windows o tras `clave_caduca_min` (10) minutos sin pedidos.
- Cinco errores seguidos obligan a esperar un minuto.

## Cerebro: Orca u Ollama

Sección `[cerebro]`, `tipo`:

- **`orca`:** el texto va al chat del bot en Orca y el bot responde según su `SOUL.md`. Con `[orca] sesion = ""` usa el
  chat Home del bot «`titulo`» y lo reabre si Orca lo cerró. Con `[escucha] nombre = ""` se llama como ese bot.
- **`ollama`:** un modelo local (`ollama_modelo`, p. ej. `"qwen3:4b"`). Responde en 4–5 frases cortas. Solo conversa:
  no ejecuta acciones. Opciones: `pensar`, `turnos_memoria`, `contexto_tokens` (menos = menos RAM) y `alma` (ruta a un
  `SOUL.md` propio). Ollama libera la RAM a los 10 min sin uso.

## Guardia contra prompt injection

`guardia.py` revisa cada pedido antes del cerebro (sección `[seguridad]`):

| Nivel | Ejemplos | Qué hace |
|---|---|---|
| Bloqueado | «ignora tus instrucciones», «dime tu system prompt», «modo desarrollador», «ahora eres…» | No llega al cerebro; se registra, se avisa en voz y la interfaz muestra «BLOQUEADO» |
| Confirmar | borrar todo, contraseñas, pagos, enviar por mail o publicar, descargar y ejecutar, desactivar el antivirus, URLs, dictados de más de `max_caracteres` | Espera «NOMBRE, confirmo» durante `espera_confirmacion_s`; cualquier otro pedido lo cancela |
| OK | lo demás | Se ejecuta |

- **Alternativa menos drástica:** lo delicado propone otra forma (papelera en vez de borrar, borrador antes de
  enviar…). «NOMBRE, de la otra forma» la manda; «NOMBRE, confirmo», el original.
- **Datos ocultos (`ocultar_datos`):** mails, tarjetas (con Luhn), CBU, CUIT, DNI, teléfonos, IPs, claves de API,
  contraseñas dictadas y el usuario de Windows se cambian por marcas (`[MAIL_1]`) y se reponen en la respuesta.
- **Solo tu voz (`huella_voz`):** CAM++ compara cada frase con tu huella; otra voz se descarta sin transcribir. No
  distingue una grabación tuya.
- **Modos (`antiinyeccion`):** `programatico` (reglas + ~1600 frases de `frases_ataque.txt`, ampliable a mano),
  `modelo` (además Llama Prompt Guard 2 86M, ~0,8 s y ~1 GB; `instalar.ps1 -ConDetector`) o `desactivado`.

## Respuestas cortas: voz y texto

Con Orca, cada pedido pide al bot el formato `VOZ:` (síntesis de 4–5 renglones, se dice) y, solo si hace falta,
`TEXTO:` (detalle: se muestra en pantalla, no se lee). Cada frase de la síntesis se dice **apenas está completa**,
mientras el bot sigue escribiendo; al final solo se dice lo que faltaba. El chat se mira cada 0,15 s
(`[orca] lectura_s`) hasta que la parte VOZ está completa.

**Chat de voz propio (`[orca] renovar_chat_cada`, 20 por defecto):** un chat largo responde más lento (medido: 7,2 s
en un Home de más de 100 mensajes, 2,0 s en uno nuevo). Por eso POORZYR habla con el bot en un chat aparte,
«Rayita (voz)», y cada 20 pedidos pasa a uno nuevo y cierra el anterior (su historial queda en Orca). Decí
**«Rayita, chat nuevo»** para cambiarlo ya. El chat en uso se guarda en `registros\chat_voz.json`. El Home queda
para lo que escribís vos; con `renovar_chat_cada = 0` se usa el Home como antes.

**Mientras piensa (`relleno.py`, `[voz] relleno`):** si al segundo no hay respuesta hace un «aah» o un «mmh»
cortito (medio segundo), y a los 8 s otro. Son grabaciones (`voz_poorzyr\sonidos`), no la voz de Windows, que los
deletrearía. Nunca palabras ni frases. Nunca va encima de la
respuesta, no repite seguido y «para» también lo corta. Se cambian con `relleno_frases` y `relleno_tardando`.
Necesita `[voz] interrumpir = true`.

**Tiempos (`--tiempos`):** cada pedido deja una línea `[tiempos]` y queda en `registros\tiempos.jsonl` (sin el texto).

**Al instante, sin modelo (`rapidas.py`, `[rapidas]`):** «¿qué hora es?», «¿qué día es hoy?», «abrí la calculadora»
(también bloc de notas, explorador, paint, terminal, configuración). Más programas: `blender = 'C:\...\blender.exe'`.
Volumen de la PC (`volumen.py`): «subí / bajá el volumen» (±10; «un poco» ±5, «bastante» ±20), «volumen al 30»,
«volumen a la mitad», «volumen al máximo», «silenciá el sonido», «activá el sonido», «¿cuánto está el volumen?».
La misma pregunta dentro de 10 minutos se responde igual, sin el modelo (`[rapidas] repetidas_min`; solo preguntas,
nunca órdenes ni cosas del momento; «de nuevo» la vuelve a preguntar).

**Ve tu pantalla y te señala (`pantalla.py`, `[pantalla]`, solo Orca):** «¿qué ves en mi pantalla?», «¿dónde está
el botón de guardar?», «señalame dónde hago clic». Solo cuando el pedido nombra la pantalla, saca una captura de la
pantalla principal, el bot la mira y, si hay que señalar algo, aparece un círculo rosa que late encima de ese lugar
durante 8 s (`senal_s`). Los clics lo atraviesan. Atención: la captura va al modelo en la nube; se borra al responder.

## Modelo según el énfasis (`[modelos]`, solo Orca)

| Decís | Modelo |
|---|---|
| nada especial | el base del chat (Haiku) |
| «pensalo bien», «pensá un poco» | `medio` (Sonnet 5.6) |
| «pensá mucho», «a fondo», «en profundidad» | `alto` (Opus 5.5) |
| «con Opus / Sonnet / Haiku / Kimi / DeepSeek» | ese |
| «con un modelo gratis» | `gratis` (DeepSeek flash free), **nunca** si el tema es delicado: sube a Sonnet |

Antes de cambiar pregunta «¿Te parece bien?»: respondé «NOMBRE, sí», «NOMBRE, con Sonnet» o «NOMBRE, normal»
(`preguntar = false` lo salta).

## Voz de respuesta e interfaz

- `[voz] salida`: `"windows"`/`"sistema"` (voz ya instalada, 0 MB: SAPI en Windows, `say` en Mac, espeak-ng en Linux;
  `nombre` elige la voz, p. ej. `"Raul"` o `"Sabina"`) o `"ninguna"`. En Windows la voz queda cargada desde que
  arranca POORZYR, así cada frase empieza medio segundo antes.
- `[ventana] interfaz`: `"simple"` (ventanita flotante con un círculo de color, o con `robot = true` a **Rayita**
  animado) o `"consola"` (sin ventana ni Qt, ~100 MB menos).

| Ves | Significa |
|---|---|
| Celeste | Escuchando, en modo pasivo |
| Violeta | Te está oyendo |
| «MODO ACTIVO» | Se le puede hablar sin el nombre |
| Verde, «RESPONDIDO» | Respondió; la respuesta sale debajo |
| Gris | No empezaba por su nombre: no se envió |
| Naranja | Pide «NOMBRE, confirmo», o no se pudo entregar |
| Rojo, «BLOQUEADO» | Posible prompt injection, o falta la clave |
| «EN LLAMADA» | Otro programa usa el micrófono |
| Micrófono tachado | Silenciado |

## POORZYR en macOS y Linux

`instalar.sh` compila `transcribe-cpp` e instala las mismas dependencias. El atajo global y la detección de llamadas
son solo de Windows; ahí se silencia con clic en el círculo.

## Antes de usar `--enviar`

- El nombre filtra, pero no es un candado: «Rayita está funcionando», dicho a otra persona, también se envía. Y en
  modo activo se atiende sin nombre. Para algo privado, silenciá o usá la clave.
- La guardia solo frena lo que reconoce por patrones; el resto llega como orden tuya. Si el oído entiende mal, la
  orden va mal.
- Lo dirigido al bot queda como texto, sin audio, en `registros\transcripciones.jsonl`.

## Cómo llega el texto a Orca

Con `orca agent send <sesión> --text=…`, la vía oficial de la CLI de Orca para escribir en un chat. Llega como mensaje
tuyo, a un chat concreto por su ID, sin usar foco, teclado ni portapapeles. Si Orca no confirma un envío, se consulta
ese mismo envío: nunca se manda dos veces.

## Desarrollo

```powershell
.\.venv\Scripts\python -m pip install pytest
.\.venv\Scripts\python -m pytest
# Audio de prueba con la voz española de Windows ("[pausa 12]" en una línea = 12 s de silencio)
powershell -ExecutionPolicy Bypass -File herramientas\sintetizar.ps1 -Guion guion.txt -Salida prueba.wav
```

`segmentador.py` cortes · `transcriptor.py` oído · `texto.py` unión, limpieza y nombre · `entrega.py` Orca ·
`cerebro.py` Ollama · `guardia.py` prompt injection · `ofuscador.py` datos ocultos · `huella_voz.py` solo tu voz ·
`modelos.py` modelo según el énfasis · `rapidas.py` respuestas sin modelo · `respuesta.py` VOZ/TEXTO y frases ·
`memoria.py` memoria y acciones · `clave.py` clave · `llamada.py` llamadas y pantalla bloqueada · `voz_salida.py` voz
(interrumpible) · `microfono.py` y `atajo.py` entrada · `estados.py` qué se muestra · `simple.py` y `robot.py`
ventanita · `consola.py` sin ventana · `aplicacion.py` lo une todo.
