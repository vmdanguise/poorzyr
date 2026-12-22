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

## Estructura

```
bot/SOUL.md                     Personalidad y reglas del bot
codigo_fuente/
  voz_valzyr/                   Programa de voz (Python)
    voz_valzyr/                 Paquete principal
    herramientas/               Scripts auxiliares
    tests/                      Pruebas (pytest)
    config.toml                 Configuración
    voz.cmd                     Lanzador
    vigilante.py                Abre la voz al abrir Orca
    README.md                   Manual de uso detallado
  tts_natural/
    hablar.py                   Texto a voz con Supertonic
INFORME_TECNICO_VALZYR.md       Informe completo: modelos, requisitos, hardware
instalar_voz.ps1                Ayudante de instalación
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
powershell -ExecutionPolicy Bypass -File instalar_voz.ps1 -Destino C:\VozVALZYR
```

Luego:

1. Copia los modelos de Whisper y Silero desde `%APPDATA%\orca\speech-models\` a `C:\VozVALZYR\modelos\`.
2. Descarga Supertonic 3 en `C:\VozVALZYR\tts_natural\modelo\`.
3. Edita `C:\VozVALZYR\config.toml` con las rutas, la GPU y el ID de sesión del chat (`Copy Orca Session ID` en Orca).
4. Prueba con `voz.cmd --comprobar`, luego `voz.cmd` (modo prueba) y por último `voz.cmd --enviar`.

Los pasos completos están en [INFORME_TECNICO_VALZYR.md](INFORME_TECNICO_VALZYR.md) y el manual de uso en [codigo_fuente/voz_valzyr/README.md](codigo_fuente/voz_valzyr/README.md).

## Advertencias

- El nombre filtra, pero no es un candado: si alguien dice «VALZYR» cerca del micrófono, también se envía. Para algo privado, silencia con `Ctrl+Alt+M`.
- El texto llega al bot como orden tuya y sin revisión previa. Si Whisper oye mal, la orden puede salir mal.
- El repositorio no contiene claves ni IDs de sesión reales. Cada instalación usa sus propias cuentas.
- Revisa las licencias de Supertonic (OpenRAIL), Whisper (MIT), Silero (MIT) y de la mascota de Orca antes de redistribuir.
