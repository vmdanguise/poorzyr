# POORZYR

Asistente de voz que corre **entero en el procesador, sin GPU**. Escucha el micrófono, transcribe en tu PC, revisa el
pedido y se lo pasa a un "cerebro": un modelo local con **Ollama** o el chat de un bot de **Orca** (Claude en la nube).
Responde en voz alta con la voz de Windows.

El audio se procesa en memoria y no sale de la PC. Al cerebro solo llega texto, con los datos personales ocultos.

## Cómo funciona

1. **Escucha:** el micrófono capta audio sin parar (`Ctrl+Alt+M` o clic en el círculo/robot lo silencia).
2. **Detecta frases:** Silero VAD detecta la voz; la frase termina tras 0,9 s de silencio.
3. **Solo tu voz (opcional):** con huella registrada, otra voz se descarta antes de transcribir.
4. **Transcribe:** Parakeet TDT v3 (o Whisper tiny) en la CPU.
5. **Filtra:** solo atiende lo que empieza con su nombre («Rayita, …»).
6. **Revisa:** la guardia bloquea intentos de prompt injection y pide confirmación para lo delicado.
7. **Responde:** hora, fecha, volumen, memoria y abrir programas, al instante; lo demás va al cerebro. La respuesta se dice
   frase por frase, apenas el bot la escribe.

## Modos de escucha

- **Pasivo:** si la frase no empieza con el nombre, no hace nada: no envía, no guarda y no responde.
- **Activo:** al oír el nombre atiende y responde. Después, durante 20 s (`activo_s`), se le sigue hablando sin
  repetir el nombre. «Chau», «gracias, eso es todo» o «nada más» lo vuelven a pasivo antes.
- **En llamada:** si otro programa usa el micrófono (Meet, Teams, Zoom, Discord…), no escucha ni habla hasta que
  termine (`detectar_llamadas`).

## Interrumpir: auriculares o parlantes

La ventanita tiene un botón debajo de la ✕ para decirle qué estás usando (se recuerda al reiniciar):

| Botón | Mientras habla | Para cortarla |
|---|---|---|
| 🎧 Auriculares (cian) | sigue escuchando | «para», «basta», «callate» o su nombre; «Rayita, otra cosa» la corta y atiende lo nuevo |
| 🔈 Parlantes (gris) | pausa el micrófono, para no oírse a sí misma | esperar a que termine, o `Ctrl+Alt+M` |

El valor inicial es `[voz] auriculares` en `config.toml`. Con `interrumpir = false` vuelve al modo anterior.

## Memoria y registro de acciones

- «Rayita, acordate de que el render va en D:\renders», «¿qué recordás de mí?», «olvidate de lo del render»,
  «olvidá todo». Queda en `registros\memoria.json` (texto legible, máx. 100 recuerdos) y se le pasa al cerebro como
  datos, no como órdenes. No guarda claves, tarjetas, mails ni otros datos sensibles. Se apaga con `[memoria] activar = false`.
- «Rayita, ¿qué hiciste hoy?» resume lo pedido, respondido, bloqueado y confirmado en el día, desde
  `registros\acciones.jsonl`.

## Clave de administración (opcional)

```powershell
C:\POORZYR\poorzyr.cmd --crear-clave
C:\POORZYR\poorzyr.cmd --tiempos
```

Con clave, arranca bloqueado y solo atiende «Rayita, clave …». Se guarda con scrypt y sal (nunca en texto plano) y se
normaliza para poder decirla en voz alta (sin mayúsculas, tildes ni signos). Se vuelve a bloquear al bloquear la
pantalla o tras `clave_caduca_min` (10) minutos sin pedidos. Cinco errores seguidos obligan a esperar un minuto.
Borrar `registros\clave.json` la quita.

## Protección contra prompt injection

Cada pedido pasa por `guardia.py` antes del cerebro:

- **Bloqueado:** intentos de cambiarle las reglas («ignora tus instrucciones», «dime tu system prompt», «modo
  desarrollador», «ahora eres…»). No llegan al cerebro y vuelve a exigir el nombre.
- **Pide confirmación:** borrar todo, contraseñas, pagos, enviar fuera de la PC, descargar y ejecutar, desactivar el
  antivirus, URLs dictadas o dictados muy largos. Solo se ejecutan con «Rayita, confirmo» dentro de 30 s, o «Rayita, de
  la otra forma» para una alternativa más segura.
- **Datos ocultos:** mails, tarjetas, CBU, CUIT, DNI, teléfonos, IPs, claves de API y contraseñas se cambian por marcas
  (`[MAIL_1]`) antes del cerebro y se reponen en la respuesta.
- **Solo tu voz:** CAM++ (27 MB, ~25 ms por frase). Registro: `poorzyr.cmd --registrar-voz`.
- **Tres modos** (`[seguridad] antiinyeccion`): `programatico` (reglas + ~1600 frases, por defecto), `modelo` (además
  Llama Prompt Guard 2, +0,8 s y ~1 GB) o `desactivado`.

## Cerebro: Ollama u Orca

| | Ollama (local) | Orca (nube) |
|---|---|---|
| Costo | gratis | lo que gaste el chat del bot |
| Internet | no | sí |
| Qué hace | conversa | lo que pueda el bot (archivos, agentes, código…) |
| Modelo | el elegido en el instalador | Haiku de base; «pensalo bien» → Sonnet, «pensá mucho» → Opus |

Modelos locales que ofrece el instalador (el menú marca cuáles entran en la RAM):

| Modelo | Descarga | Comentario |
|---|---|---|
| `qwen3:1.7b` / `qwen3.5:2b` | 1,4–2,7 GB | ultra liviano |
| `qwen3:4b` / `qwen3.5:4b` | 2,5–3,3 GB | equilibrado (recomendado) |
| `qwen2.5:7b`, `deepseek-r1:7b`/`8b`, `qwen3:8b`, `qwen3.5:9b` | 4,7–6,6 GB | más capaces, lentos en CPU |
| `qwen3:14b` | 9,3 GB | varios segundos por frase |

Con Orca, `[escucha] nombre = ""` hace que se llame como el bot enlazado y `[orca] sesion = ""` usa su chat Home:

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1 -Cerebro orca -Bot Rayita
```

## Instalación

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1
```

El menú pide oído, cerebro, modelo local, voz e interfaz. Descarga y verifica los modelos (o los copia del dictado de
Orca), instala Ollama con winget si falta y deja todo en `C:\POORZYR`. Después:

```powershell
C:\POORZYR\poorzyr.cmd --registrar-voz           # opcional: solo te atiende a ti
C:\POORZYR\poorzyr.cmd --comprobar               # revisa micrófono, oído, seguridad y cerebro
C:\POORZYR\poorzyr.cmd --texto "Rayita, hola"    # prueba por escrito, sin micrófono
C:\POORZYR\poorzyr.cmd --enviar                  # uso real
```

En macOS o Linux (Python 3.11+, cmake y compilador de C++; en Linux también PortAudio y espeak-ng):

```bash
./instalar.sh --bot Rayita
~/POORZYR/poorzyr.sh --comprobar
```

**Plugin de Orca** (`plugin_orca\poorzyr`): abre POORZYR al abrir Orca y pone el icono «POORZYR» en la barra de estado
(clic: encender/apagar).

## Requisitos

| | Mínimo | Recomendado |
|---|---|---|
| Sistema | Windows 10/11 de 64 bits (o macOS/Linux) | — |
| CPU | x64 de 4 núcleos | 6 a 8 núcleos |
| RAM | 8 GB (con Orca o un modelo de 1,7–4B) | 16 GB (modelos de 7–9B) |
| GPU | no hace falta | no hace falta |
| Disco | ~1 GB con Orca; + 1,4–7 GB por modelo local | SSD |
| Audio | micrófono y salida | auriculares con micrófono (permite interrumpirla) |

## Privacidad

- **El audio nunca sale de la PC** ni se guarda: se procesa en memoria y se descarta.
- Con **Ollama, nada sale de la PC**. Con Orca, solo el texto del pedido (con mails, tarjetas, claves y similares ya
  ocultos) llega al chat del bot.
- Lo que queda en disco, todo en `C:\POORZYR\registros\` y en texto legible:
  - `transcripciones.jsonl`: solo lo dirigido al bot (lo del modo pasivo no se guarda).
  - `acciones.jsonl`: qué se pidió y qué pasó, para «¿qué hiciste hoy?».
  - `memoria.json`: lo que le pediste recordar.
  - `mi_voz.json`: tu huella de voz (números, no audio).
  - `clave.json`: la clave en scrypt con sal, no la clave.
  - `preferencias.json`: el botón de auriculares.
  Borrar cualquiera de esos archivos es seguro.

## Costos

- **POORZYR, el oído, la voz y la seguridad:** gratis; corren en tu PC.
- **Cerebro Ollama:** gratis; gasta luz y RAM. Ollama libera la memoria a los 10 min sin uso.
- **Cerebro Orca:** cada pedido usa tokens del modelo del chat. Para gastar poco: Haiku como modelo base, «pensalo
  bien» solo cuando haga falta, y las respuestas sin modelo (hora, fecha, memoria, abrir programas, «¿qué hiciste
  hoy?») no gastan nada. «Con un modelo gratis» usa DeepSeek gratis, salvo en temas delicados.

## Problemas frecuentes

| Pasa | Probá |
|---|---|
| No me atiende | Empezá con su nombre. Si lo oye mal, agregá cómo lo oye en `[escucha] alias`. Con huella, bajá `huella_umbral` a 0,4 |
| Me corta a mitad de frase | Subí `[segmentacion] silencio_fin_s` (p. ej. 1,5) |
| Se corta sola mientras habla | Estás con parlantes y el botón dice auriculares: tocá el botón (🔈) |
| No puedo cortarla con «para» | Con parlantes no escucha mientras habla: usá auriculares y tocá el botón (🎧) |
| No escucha nada y dice «EN LLAMADA» | Otro programa usa el micrófono. Si no es una llamada (p. ej. OBS), agregalo en `no_son_llamada` |
| Dice «BLOQUEADO · di clave» | Hay clave: «Rayita, clave …». Para quitarla, borrá `registros\clave.json` |
| Responde lento | Modelo local más chico (`qwen3:1.7b`), `interfaz = "consola"`, o Haiku en el chat de Orca |
| No arranca | `poorzyr.cmd --comprobar` dice qué falta (micrófono, modelos, Ollama u Orca) |

## Estructura

```
bot\SOUL.md                       Personalidad y reglas del bot de Orca
codigo_fuente\voz_poorzyr\
  voz_poorzyr\                    Paquete principal (Python)
  herramientas\sintetizar.ps1     Audio de prueba con la voz de Windows
  tests\                          Pruebas (pytest)
  config.toml                     Plantilla única; el instalador la rellena
  poorzyr.cmd                     Lanzador (crea .venv la primera vez)
  vigilante.py                    Abre la voz al abrir Orca (alternativa al plugin)
  README.md                       Manual de uso detallado
plugin_orca\poorzyr\              Plugin de Orca: icono y arranque con Orca
INFORME_TECNICO_POORZYR.md        Informe completo: modelos, requisitos, hardware
instalar.ps1                      Instalador de Windows
instalar.sh                       Instalador de macOS y Linux
```

## Advertencias

- El nombre filtra, pero no es un candado: si alguien dice «Rayita» cerca del micrófono y no hay huella de voz ni clave,
  también se atiende. Y en los 20 s de modo activo atiende sin nombre. Para algo privado, silenciá con `Ctrl+Alt+M`.
- La guardia filtra por patrones: frena lo obvio, pero un ataque bien disfrazado puede pasar. Si el oído entiende mal,
  la orden también puede salir mal.
- El repositorio no contiene claves ni IDs de sesión reales. Cada instalación usa sus propias cuentas.
- Revisá las licencias de Parakeet (CC-BY-4.0), Whisper (MIT), Silero (MIT), CAM++ (Apache-2.0), Llama Prompt Guard 2
  (Llama 4) y los modelos de Ollama antes de redistribuir.
