"""Abre Voz VALZYR (modo envío) cada vez que se abre Orca.

Arranca con Windows desde un acceso directo en la carpeta Inicio
("Voz VALZYR con Orca"). Para desactivarlo, borra ese acceso directo.
Si cierras el holograma, no se vuelve a abrir hasta que cierres y abras Orca.
"""

import ctypes
import os
import subprocess
import time
from ctypes import wintypes

PROYECTO = os.path.dirname(os.path.abspath(__file__))
ORCA = os.path.normcase(os.path.expandvars(r"%LOCALAPPDATA%\Programs\orca\Orca.exe"))

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
k32.OpenProcess.restype = wintypes.HANDLE
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
k32.CreateMutexW.restype = wintypes.HANDLE


def orca_abierto():
    ids = (wintypes.DWORD * 8192)()
    usado = wintypes.DWORD()
    psapi.EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(usado))
    for pid in ids[: usado.value // ctypes.sizeof(wintypes.DWORD)]:
        proceso = k32.OpenProcess(0x1000, False, pid)  # consulta limitada
        if not proceso:
            continue
        ruta = ctypes.create_unicode_buffer(1024)
        largo = wintypes.DWORD(1024)
        ok = k32.QueryFullProcessImageNameW(proceso, 0, ruta, ctypes.byref(largo))
        k32.CloseHandle(proceso)
        if ok and os.path.normcase(ruta.value) == ORCA:
            return True
    return False


def voz_abierta():
    consulta = (
        "@(Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | "
        "Where-Object CommandLine -match '-m\\s+voz_valzyr').Count"
    )
    salida = subprocess.run(
        ["powershell", "-NoProfile", "-Command", consulta],
        capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return salida.stdout.strip() not in ("", "0")


def abrir_voz():
    info = subprocess.STARTUPINFO()
    info.dwFlags = subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = 7  # minimizada y sin quitar el foco
    subprocess.Popen(
        ["cmd", "/c", os.path.join(PROYECTO, "voz.cmd"), "--enviar"],
        cwd=PROYECTO, startupinfo=info, creationflags=subprocess.CREATE_NEW_CONSOLE,
    )


def main():
    k32.CreateMutexW(None, False, "VozValzyrVigilante")
    if ctypes.get_last_error() == 183:  # ya hay un vigilante
        return
    antes = False
    while True:
        ahora = orca_abierto()
        if ahora and not antes:
            time.sleep(10)  # deja que Orca termine de arrancar
            if not voz_abierta():
                abrir_voz()
        antes = ahora
        time.sleep(5)


if __name__ == "__main__":
    main()
