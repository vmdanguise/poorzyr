@echo off
rem Voz VALZYR. Opciones: --enviar, --archivo audio.wav, --comprobar (ver README.md)
setlocal
chcp 65001 >nul
set "PYTHONPATH=%~dp0"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
fc /b "%~dp0requirements.txt" "%~dp0.venv\instalado.txt" >nul 2>&1 && goto arrancar
echo Preparando el entorno en .venv ^(solo la primera vez o tras una actualizacion^) ...
python -m venv "%~dp0.venv" || goto fallo
"%PYTHON%" -m pip install --disable-pip-version-check -q -r "%~dp0requirements.txt" || goto fallo
copy /y "%~dp0requirements.txt" "%~dp0.venv\instalado.txt" >nul
:arrancar
"%PYTHON%" -m voz_valzyr %*
if errorlevel 1 goto fallo
exit /b 0
:fallo
pause
exit /b 1
