# Genera un WAV de prueba en español (16 kHz mono) con las voces locales de Windows. No usa internet.
param(
    [Parameter(Mandatory)][string]$Guion,   # .txt UTF-8; una línea "[pausa 12]" inserta 12 s de silencio
    [Parameter(Mandatory)][string]$Salida,
    [string]$Voz = 'Microsoft Sabina Desktop',
    [int]$Velocidad = 0
)
Add-Type -AssemblyName System.Speech
$sintetizador = New-Object System.Speech.Synthesis.SpeechSynthesizer
$sintetizador.SelectVoice($Voz)
$sintetizador.Rate = $Velocidad
$formato = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
$ruta = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Salida)
$sintetizador.SetOutputToWaveFile($ruta, $formato)
$mensaje = New-Object System.Speech.Synthesis.PromptBuilder([Globalization.CultureInfo]'es-MX')
foreach ($linea in Get-Content -Encoding UTF8 $Guion) {
    if ($linea -match '^\[pausa ([\d.]+)\]$') {
        $mensaje.AppendBreak([TimeSpan]::FromSeconds([double]::Parse($Matches[1], [Globalization.CultureInfo]::InvariantCulture)))
    } elseif ($linea.Trim()) { $mensaje.AppendText($linea + ' ') }
}
$sintetizador.Speak($mensaje)
$sintetizador.Dispose()
