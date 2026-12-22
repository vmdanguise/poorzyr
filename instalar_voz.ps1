# Ayudante de instalacion de la voz de VALZYR. Ejecutar desde la carpeta del paquete: powershell -ExecutionPolicy Bypass -File instalar_voz.ps1 -Destino C:\VozVALZYR
param([string]$Destino = 'C:\VozVALZYR')
$ErrorActionPreference = 'Stop'
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Falta Python 3.13 en el PATH.' }
New-Item -ItemType Directory -Force $Destino, "$Destino\modelos", "$Destino\tts_natural" | Out-Null
robocopy "$aqui\codigo_fuente\voz_valzyr" $Destino /E /NFL /NDL /NJH /NP | Out-Null
robocopy "$aqui\codigo_fuente\tts_natural" "$Destino\tts_natural" /E /NFL /NDL /NJH /NP | Out-Null
Write-Host 'Creando el entorno de la voz de habla (tts_natural\venv)...'
python -m venv "$Destino\tts_natural\venv"
& "$Destino\tts_natural\venv\Scripts\pip.exe" install -r "$Destino\tts_natural\requirements_tts.txt"
Write-Host ''
Write-Host 'Comprobando archivos de modelos:'
$modelos = @("$Destino\modelos\whisper-large-v3-turbo\whisper-large-v3-turbo-Q8_0.gguf",
             "$Destino\modelos\silero-vad-v6.2\silero-vad-v6.2-F32.gguf",
             "$Destino\tts_natural\modelo\onnx\vocoder.onnx")
foreach ($m in $modelos) { '{0}  {1}' -f $(if (Test-Path $m) {'OK   '} else {'FALTA'}), $m }
Write-Host ''
Write-Host "Siguiente: edita $Destino\config.toml (rutas, gpu, sesion) y ejecuta voz.cmd --comprobar"
