@echo off
rem POORZYR: version economica de VALZYR (solo CPU). Opciones: --enviar, --comprobar, --texto "frase", --archivo audio.wav
setlocal
chcp 65001 >nul
set "PYTHONPATH=%~dp0"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
set "REQ=%~dp0requirements_poorzyr.txt"
if exist "%~dp0.venv\con_ventana.txt" set "REQ=%~dp0requirements_poorzyr_ventana.txt"
fc /b "%REQ%" "%~dp0.venv\instalado.txt" >nul 2>&1 && goto arrancar
echo Preparando el entorno en .venv ^(solo la primera vez o tras una actualizacion^) ...
python -m venv "%~dp0.venv" || goto fallo
"%PYTHON%" -m pip install --disable-pip-version-check -q -r "%REQ%" || goto fallo
copy /y "%REQ%" "%~dp0.venv\instalado.txt" >nul
:arrancar
"%PYTHON%" -m voz_valzyr %*
if errorlevel 1 goto fallo
exit /b 0
:fallo
pause
exit /b 1
