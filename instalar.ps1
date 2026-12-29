# Instalador de POORZYR (Windows; en macOS y Linux: instalar.sh). Todo corre en el procesador, sin GPU.
#   Con menú:        powershell -ExecutionPolicy Bypass -File instalar.ps1
#   Sin preguntas:   powershell -ExecutionPolicy Bypass -File instalar.ps1 -Oido parakeet -Cerebro ollama -ModeloLLM qwen3.5:4b -Voz windows -Interfaz simple -Destino C:\POORZYR
#   Enlazado a un bot de Orca (el asistente toma su nombre):
#                    powershell -ExecutionPolicy Bypass -File instalar.ps1 -Cerebro orca -Bot Rayita
param(
    [string]$Destino = 'C:\POORZYR',
    [ValidateSet('', 'parakeet', 'tiny')][string]$Oido = '',
    [ValidateSet('', 'ollama', 'orca')][string]$Cerebro = '',
    [string]$ModeloLLM = '',
    [ValidateSet('', 'windows', 'ninguna')][string]$Voz = '',
    [ValidateSet('', 'simple', 'consola')][string]$Interfaz = '',
    [string]$Nombre = '',
    [string]$Bot = '',
    [string]$SesionOrca = '',
    [string[]]$Alias = @(),
    [switch]$SinDescargarLLM,
    [switch]$ConDetector,      # baja el detector de prompt injection (~1 GB, +0,8 s por pedido); sin él, solo reglas
    [switch]$SinHuellaVoz      # no baja el modelo para atender solo tu voz (~27 MB)
)
$ErrorActionPreference = 'Stop'
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$fuente = Join-Path $aqui 'codigo_fuente\voz_poorzyr'

# Modelos de voz a texto: los mismos archivos (y huellas) que descarga el dictado de Orca.
$modelos = @{
    parakeet = @{ Carpeta = 'parakeet-tdt-0.6b-v3-int8'; Archivo = 'parakeet-tdt-0.6b-v3-Q8_0.gguf'; Repo = 'handy-computer/parakeet-tdt-0.6b-v3-gguf'; Commit = '85ac09ea12fc4b1112fa76810059364bc6adc9de'; Sha = '5859f77944efcd8eafa23a6350731960b2b55b2203df51f319665c807d802cc7'; MB = 705 }
    tiny     = @{ Carpeta = 'whisper-tiny'; Archivo = 'whisper-tiny-Q8_0.gguf'; Repo = 'handy-computer/whisper-tiny-gguf'; Commit = '6687f30c99641ee265df421e582354adbc8848fc'; Sha = '325b9c7997cd1eff81ef709d55766565e71be696130cc3a3d444713798706834'; MB = 44 }
    vad      = @{ Carpeta = 'silero-vad-v6.2'; Archivo = 'silero-vad-v6.2-F32.gguf'; Repo = 'handy-computer/silero-vad-v6.2-gguf'; Commit = '97bbd75179f535e4708bccdf61e9278b8b60dfc7'; Sha = '0d871a800c420fdd5d1b17a3aea4296d1c39608f0ff4a9295eb76457eb1c88e6'; MB = 1 }
}

# Seguridad: detector de prompt injection (Llama Prompt Guard 2 86M, licencia Llama 4: «Built with Llama»)
# y huella de voz (CAM++ de 3D-Speaker, Apache 2.0) para atender solo al dueño.
$pg = @{ Repo = 'gravitee-io/Llama-Prompt-Guard-2-86M-onnx'; Commit = '45a05fbd5337a864edc608f994911f009c37ca57'; Carpeta = 'prompt-guard-2-86m' }
$seguridad = @(
    @{ Carpeta = $pg.Carpeta; Archivo = 'model.onnx'; Repo = $pg.Repo; Commit = $pg.Commit; Sha = 'fbe0be6a471873b6c52f7d6631c16fbddb88ba8c7ab2ba34ca48e8e77ffd9999'; MB = 1065 }
    @{ Carpeta = $pg.Carpeta; Archivo = 'tokenizer.json'; Repo = $pg.Repo; Commit = $pg.Commit; Sha = '870798f0e3bb05c636bf62be904b2d8f48ace4785e9c1d71a8a67bd0586c941d'; MB = 16 }
    @{ Carpeta = $pg.Carpeta; Archivo = 'config.json'; Repo = $pg.Repo; Commit = $pg.Commit; Sha = 'a39ae60b9b718b72bbe3f359ad07ddf6909dcb09ccff936c00a488ceb4e983a6'; MB = 1 }
    @{ Carpeta = $pg.Carpeta; Archivo = 'LICENSE'; Repo = $pg.Repo; Commit = $pg.Commit; Sha = '90ae4807183070953bd8da5d7be81c4494920fb54c74359383c8a4536bf003c3'; MB = 1 }
    @{ Carpeta = $pg.Carpeta; Archivo = 'NOTICE'; Repo = $pg.Repo; Commit = $pg.Commit; Sha = '6d70b1303958ace2c652d10ffcb63cdd8436d49bc0e81c97373df4e329fad0c9'; MB = 1 }
)
$huellaVoz = @{ Carpeta = 'huella-voz'; Archivo = 'campplus_zh_en_advanced.onnx'; Sha = '53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b'; MB = 27
    Url = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx' }

# Cerebros locales (Ollama). GB = descarga aproximada; RAM = memoria libre recomendada para que no se arrastre.
$cerebros = @(
    @{ Id = 'qwen3:1.7b';     GB = 1.4; RAM = 3;  Nota = 'ultra liviano: respuestas simples, muy rápido en CPU' }
    @{ Id = 'qwen3.5:2b';     GB = 2.7; RAM = 4;  Nota = 'liviano y multimodal' }
    @{ Id = 'qwen3:4b';       GB = 2.5; RAM = 5;  Nota = 'equilibrado (recomendado para POORZYR)' }
    @{ Id = 'qwen3.5:4b';     GB = 3.3; RAM = 6;  Nota = 'equilibrado, más nuevo' }
    @{ Id = 'qwen2.5:7b';     GB = 4.7; RAM = 8;  Nota = 'el clásico 7B, buen español' }
    @{ Id = 'deepseek-r1:7b'; GB = 4.7; RAM = 8;  Nota = 'razonador (DeepSeek destilado en Qwen 7B); más lento antes de hablar' }
    @{ Id = 'deepseek-r1:8b'; GB = 5.2; RAM = 9;  Nota = 'razonador DeepSeek R1 0528 (sobre Qwen3 8B)' }
    @{ Id = 'qwen3:8b';       GB = 5.2; RAM = 9;  Nota = 'más capaz, lento en CPU' }
    @{ Id = 'qwen3.5:9b';     GB = 6.6; RAM = 11; Nota = 'más capaz, lento en CPU' }
    @{ Id = 'qwen3:14b';      GB = 9.3; RAM = 14; Nota = 'grande: en CPU tarda varios segundos por frase' }
)

function Elegir([string]$pregunta, [object[]]$opciones, [int]$porDefecto = 1) {
    Write-Host ''
    Write-Host $pregunta -ForegroundColor Cyan
    for ($i = 0; $i -lt $opciones.Count; $i++) { Write-Host ("  {0}) {1}" -f ($i + 1), $opciones[$i]) }
    while ($true) {
        $r = Read-Host "Elige 1-$($opciones.Count) [Enter = $porDefecto]"
        if (-not $r) { return $porDefecto - 1 }
        $n = 0
        if ([int]::TryParse($r, [ref]$n) -and $n -ge 1 -and $n -le $opciones.Count) { return $n - 1 }
        Write-Host 'Opción no válida.' -ForegroundColor Yellow
    }
}

function Equipo {
    $so = Get-CimInstance Win32_OperatingSystem
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    [pscustomobject]@{
        Cpu      = $cpu.Name.Trim()
        Hilos    = [int]$cpu.NumberOfLogicalProcessors
        Nucleos  = [int]$cpu.NumberOfCores
        RamTotal = [math]::Round($so.TotalVisibleMemorySize / 1MB, 1)
        RamLibre = [math]::Round($so.FreePhysicalMemory / 1MB, 1)
    }
}

function Bajar($m, [string]$carpetaModelos) {
    $dir = Join-Path $carpetaModelos $m.Carpeta
    $ruta = Join-Path $dir $m.Archivo
    New-Item -ItemType Directory -Force $dir | Out-Null
    if (Test-Path $ruta) {
        if ((Get-FileHash $ruta -Algorithm SHA256).Hash.ToLower() -eq $m.Sha) { Write-Host "  OK   $($m.Archivo) (ya estaba)"; return $ruta }
        Remove-Item $ruta
    }
    $deOrca = Join-Path $env:APPDATA "orca\speech-models\$($m.Carpeta)\$($m.Archivo)"
    if (Test-Path $deOrca) {
        Write-Host "  Copiando $($m.Archivo) desde el dictado de Orca…"
        Copy-Item $deOrca $ruta
    } else {
        $url = if ($m.Url) { $m.Url } else { "https://huggingface.co/$($m.Repo)/resolve/$($m.Commit)/$($m.Archivo)?download=true" }
        Write-Host "  Descargando $($m.Archivo) (~$($m.MB) MB)…"
        $parcial = "$ruta.partial"
        $antes = $ProgressPreference; $ProgressPreference = 'SilentlyContinue'
        try { Invoke-WebRequest -Uri $url -OutFile $parcial -UseBasicParsing } finally { $ProgressPreference = $antes }
        Move-Item -Force $parcial $ruta
    }
    if ((Get-FileHash $ruta -Algorithm SHA256).Hash.ToLower() -ne $m.Sha) {
        Remove-Item $ruta
        throw "La huella SHA-256 de $($m.Archivo) no coincide: archivo dañado o alterado. Vuelve a ejecutar el instalador."
    }
    Write-Host "  OK   $($m.Archivo) (huella verificada)"
    return $ruta
}

function Ollama-Exe {
    $c = Get-Command ollama -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $p = Join-Path $env:LOCALAPPDATA 'Programs\Ollama\ollama.exe'
    if (Test-Path $p) { return $p }
    return $null
}

function Copiar-Codigo([string]$destino, [string[]]$excluir = @()) {
    New-Item -ItemType Directory -Force $destino | Out-Null
    # config.toml es la plantilla: nunca se copia encima de la config instalada (se escribe aparte, rellena).
    $opciones = @($fuente, $destino, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/XD', '.venv', '__pycache__', '.pytest_cache', 'registros', 'tests')
    $opciones += @('/XF', 'config.toml') + $excluir
    & robocopy @opciones | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "No se pudo copiar el código a $destino (robocopy $LASTEXITCODE)." }
}

# ------------------------------------------------------------------ inicio
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Falta Python 3.13 en el PATH (instálalo marcando "Add to PATH").' }
$pc = Equipo
Write-Host ''
Write-Host '=== Instalador de POORZYR ===' -ForegroundColor Green
Write-Host "Equipo: $($pc.Cpu) · $($pc.Hilos) hilos · RAM $($pc.RamTotal) GB (libre ahora $($pc.RamLibre) GB)"

# Cómo oye Parakeet algunos nombres en español (medido con la voz de Windows). Se pueden agregar más con -Alias.
$aliasConocidos = @{
    'beetlejuice' = @('Vital Use', 'Vital Yues', 'V Telchus', 'V Telius', 'Bitelchus', 'Bitelyus', 'Bitlejuice', 'Betelgeuse', 'Beat I just', 'Brittel Juice', 'Britel Juice', 'Brittle Juice', 'Vita', 'Retal Yuce', 'Meet Dios', 'Beta Juice')
    'rayita'      = @('Rejita', 'Reyita', 'Rallita', 'Dryita', 'Charaita', 'Chara Yita', 'Cherrayita')
    'poorzyr'     = @('Poorcir', 'Poor Sir', 'Porcir', 'Poorsir', 'Purcir', 'Porsir')
}

# PC justa: menos de 7 GB en total (7, no 8: una PC de 8 GB muestra ~7,8) o menos de 2 GB libres.
$justa = $pc.RamTotal -lt 7 -or $pc.RamLibre -lt 2
if (-not $Oido) {
    # Medido: Parakeet ocupa ~1,15 GB de RAM y Whisper tiny ~0,14 GB. En PCs justas se sugiere tiny.
    $marca = if ($justa) { @('', ' (recomendado en esta PC: poca RAM)') } else { @(' (recomendado)', '') }
    $i = Elegir 'Oído (voz a texto, en CPU):' @(
        "Parakeet TDT v3 · ~705 MB, ~1,2 GB de RAM · muy preciso en español (1,7% de error), ~0,5 s por frase$($marca[0])",
        "Whisper tiny    · ~46 MB, ~0,15 GB de RAM · menos preciso (~14% de error)$($marca[1])"
    ) $(if ($justa) { 2 } else { 1 })
    $Oido = @('parakeet', 'tiny')[$i]
}

if (-not $Cerebro) {
    $i = Elegir 'Cerebro (quién entiende y responde):' @(
        'Local con Ollama · gratis, sin internet, privado. Calidad según el modelo.',
        'Orca (Claude)    · en la nube: lo más capaz, pero necesita Orca con cuenta.'
    ) 1
    $Cerebro = @('ollama', 'orca')[$i]
}

if ($Cerebro -eq 'ollama' -and -not $ModeloLLM) {
    $etiquetas = foreach ($c in $cerebros) {
        $marca = if ($c.RAM -le $pc.RamLibre) { 'entra holgado' } elseif ($c.RAM -le $pc.RamTotal - 4) { 'entra si cierras programas' } else { 'NO recomendado en esta PC' }
        '{0,-16} ~{1,4} GB · {2} · [{3}]' -f $c.Id, $c.GB, $c.Nota, $marca
    }
    $sugerido = [array]::IndexOf(($cerebros | ForEach-Object Id), 'qwen3:4b') + 1
    $i = Elegir 'Modelo local (Ollama, en CPU). Más grande = más listo y más lento:' $etiquetas $sugerido
    $ModeloLLM = $cerebros[$i].Id
}

if (-not $Voz) {
    $i = Elegir 'Voz de respuesta:' @(
        'Voz de Windows · ya instalada, 0 MB extra (recomendado)',
        'Sin voz        · solo texto en pantalla'
    ) 1
    $Voz = @('windows', 'ninguna')[$i]
}

if (-not $Interfaz) {
    # Medido: la ventanita (Qt) ocupa ~38 MB de RAM. En PCs justas se sugiere la consola.
    $marca = if ($justa) { @('', ' (recomendado en esta PC: poca RAM)') } else { @(' (recomendado)', '') }
    $i = Elegir 'Interfaz:' @(
        "Simple  · un círculo de color con el estado, siempre visible (~40 MB de RAM más)$($marca[0])",
        "Consola · sin ventana, solo texto en la terminal (lo más liviano)$($marca[1])"
    ) $(if ($justa) { 2 } else { 1 })
    $Interfaz = @('simple', 'consola')[$i]
}

if ($Cerebro -eq 'orca' -and -not $SesionOrca) {
    $orca = Join-Path $env:LOCALAPPDATA 'Programs\orca\resources\bin\orca.exe'
    $chats = @()
    if (Test-Path $orca) {
        $lista = (& $orca agent list --json 2>$null) -join "`n" | ConvertFrom-Json
        if ($lista.ok) { $chats = @($lista.result.agents | Where-Object { $_.kind -eq 'chat' -and $_.title }) }
    }
    if (-not $Bot -and $chats.Count) {
        $i = Elegir 'Bot de Orca al que se enlaza (el asistente se llamará como él):' @($chats | ForEach-Object { $_.title }) 1
        $Bot = $chats[$i].title
    }
    if (-not $Bot) { $Bot = Read-Host 'Nombre del chat del bot en Orca (p. ej. Rayita)' }
    $elegido = @($chats | Where-Object { $_.title -eq $Bot })
    if ($elegido.Count -eq 1) {
        $SesionOrca = "orca_session_id:$($elegido[0].orcaSessionId)"
        Write-Host "  Bot «$Bot» encontrado: $SesionOrca"
    } else {
        Write-Host "  No encontré un único chat «$Bot» abierto: se buscará por nombre al arrancar." -ForegroundColor Yellow
    }
}
$nombreElegido = [bool]$Nombre
if (-not $Nombre) { $Nombre = if ($Bot) { $Bot } else { 'POORZYR' } }
$Alias = @($Alias) + @($aliasConocidos[$Nombre.ToLower()]) | Where-Object { $_ } | Select-Object -Unique

Write-Host ''
Write-Host "Instalando POORZYR en $Destino" -ForegroundColor Green
Copiar-Codigo $Destino

$carpetaModelos = Join-Path $Destino 'modelos'
$rutaOido = Bajar $modelos[$Oido] $carpetaModelos
$rutaVad = Bajar $modelos['vad'] $carpetaModelos
$rutaDetector = ''
if ($ConDetector) {
    foreach ($m in $seguridad) { $null = Bajar $m $carpetaModelos }
    $rutaDetector = Join-Path $carpetaModelos $pg.Carpeta
}
$rutaHuella = ''; $rutaMiVoz = ''
if (-not $SinHuellaVoz) {
    $rutaHuella = Bajar $huellaVoz $carpetaModelos
    $rutaMiVoz = Join-Path $Destino 'registros\mi_voz.json'
}

$plantilla = Get-Content -Raw -Encoding UTF8 (Join-Path $fuente 'config.toml')
$valores = @{
    '{{MODELO_OIDO}}' = $rutaOido; '{{MODELO_VAD}}' = $rutaVad
    # Enlazado a Orca, el nombre queda vacío: se toma del bot al arrancar, así sigue al chat si cambia de nombre.
    '{{NOMBRE}}' = $(if ($Cerebro -eq 'orca' -and -not $nombreElegido) { '' } else { $Nombre })
    '{{NOMBRE_VISIBLE}}' = $Nombre
    '{{TITULO_ORCA}}' = $(if ($Cerebro -eq 'orca') { $Bot } else { '' })
    '{{ALIAS}}' = (($Alias | ForEach-Object { '"' + $_.Replace('"', '') + '"' }) -join ', ')
    '{{CEREBRO}}' = $Cerebro; '{{MODELO_LLM}}' = $(if ($Cerebro -eq 'ollama') { $ModeloLLM } else { '' })
    '{{SESION_ORCA}}' = $(if ($SesionOrca) { $SesionOrca } else { '' }); '{{VOZ}}' = $Voz; '{{INTERFAZ}}' = $Interfaz
    '{{DETECTOR}}' = $rutaDetector; '{{ANTIINYECCION}}' = $(if ($rutaDetector) { 'modelo' } else { 'programatico' }); '{{HUELLA_VOZ}}' = $rutaMiVoz; '{{HUELLA_MODELO}}' = $rutaHuella
}
foreach ($k in $valores.Keys) { $plantilla = $plantilla.Replace($k, $valores[$k]) }
# Hilos del oído = núcleos físicos (hasta 8), dejando al menos 2 hilos libres para el resto de la PC.
# Medido en un Ryzen 7 de 8 núcleos y 16 hilos: 2 → 1,19 s, 4 → 0,86, 8 → 0,69, 16 → 2,39 s por frase.
# Pasar de los núcleos físicos no acelera; usar todos los hilos lo hace 3 veces más lento.
$hilos = [math]::Max(1, [math]::Min([math]::Min(8, [math]::Max(1, $pc.Nucleos)), $pc.Hilos - 2))
$plantilla = $plantilla -replace '(?m)^hilos = 8 ', "hilos = $hilos "
$configuracion = Join-Path $Destino 'config.toml'
if (Test-Path $configuracion) { Copy-Item $configuracion "$configuracion.anterior" -Force }
[IO.File]::WriteAllText($configuracion, $plantilla, (New-Object Text.UTF8Encoding $false))
Write-Host "  OK   config.toml"

Write-Host '  Creando el entorno de Python (.venv)…'
$venv = Join-Path $Destino '.venv'
if (-not (Test-Path "$venv\Scripts\python.exe")) { python -m venv $venv }
$req = if ($Interfaz -eq 'simple') { 'requirements_poorzyr_ventana.txt' } else { 'requirements_poorzyr.txt' }
if ($Interfaz -eq 'simple') { Set-Content "$venv\con_ventana.txt" 'si' } else { Remove-Item "$venv\con_ventana.txt" -ErrorAction SilentlyContinue }
& "$venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r (Join-Path $Destino $req)
if ($LASTEXITCODE) { throw 'Falló la instalación de dependencias de Python.' }
if ($ConDetector) {
    & "$venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r (Join-Path $Destino 'requirements_detector.txt')
    if ($LASTEXITCODE) { throw 'Falló la instalación del detector (onnxruntime, tokenizers).' }
}
Copy-Item (Join-Path $Destino $req) "$venv\instalado.txt" -Force
Write-Host "  OK   dependencias ($req)"

if ($Cerebro -eq 'ollama') {
    $ollama = Ollama-Exe
    if (-not $ollama) {
        Write-Host ''
        Write-Host 'Ollama no está instalado.' -ForegroundColor Yellow
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            $r = Read-Host '¿Instalarlo ahora con winget (Ollama.Ollama)? [S/n]'
            if ($r -notmatch '^[nN]') {
                winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
                $ollama = Ollama-Exe
            }
        }
        if (-not $ollama) { Write-Host 'Instálalo desde https://ollama.com/download y luego ejecuta:' "ollama pull $ModeloLLM" -ForegroundColor Yellow }
    }
    if ($ollama -and -not $SinDescargarLLM) {
        Write-Host "  Descargando el cerebro $ModeloLLM con Ollama (puede tardar)…"
        & $ollama pull $ModeloLLM
        if ($LASTEXITCODE) { Write-Host "  No se pudo descargar $ModeloLLM. Reintenta con: ollama pull $ModeloLLM" -ForegroundColor Yellow }
    }
}

Write-Host ''
Write-Host 'Listo.' -ForegroundColor Green
Write-Host "  Probar sin enviar nada:  $Destino\poorzyr.cmd"
Write-Host "  Revisar todo:            $Destino\poorzyr.cmd --comprobar"
Write-Host "  Probar por escrito:      $Destino\poorzyr.cmd --texto `"$Nombre, hola`""
Write-Host "  Usarlo de verdad:        $Destino\poorzyr.cmd --enviar"
if ($rutaHuella) { Write-Host "  Que solo te atienda a ti: $Destino\poorzyr.cmd --registrar-voz  (una vez, unos 40 s)" }
Write-Host "Modo pasivo hasta que digas «$Nombre, …». Silenciar: Ctrl+Alt+M."
