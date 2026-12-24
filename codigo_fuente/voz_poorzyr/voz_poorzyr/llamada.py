"""Detecta llamadas y el bloqueo de pantalla en Windows, sin librerías extra (solo ctypes).

- Llamada: otro programa está grabando del micrófono ahora mismo (Meet en el navegador, Teams, Zoom,
  Discord…). Se pregunta a Windows qué sesiones de captura están activas y de qué programa son.
- Pantalla bloqueada: Windows no deja cambiar al escritorio de entrada mientras está bloqueada.
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

_ACTIVA = 1  # AudioSessionStateActive


def programas_grabando(excluir: tuple[str, ...] = ()) -> list[str]:
    """Nombres (p. ej. «chrome.exe») de los programas que graban del micrófono ahora; nunca este mismo."""
    if sys.platform != "win32":
        return []
    try:
        return [p for p in _sesiones_activas() if p and p not in excluir]
    except OSError:
        return []


def pantalla_bloqueada() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    escritorio = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP
    if not escritorio:
        return True
    try:
        return not user32.SwitchDesktop(ctypes.c_void_p(escritorio))
    finally:
        user32.CloseDesktop(ctypes.c_void_p(escritorio))


def _sesiones_activas() -> list[str]:
    """IMMDeviceEnumerator -> micrófonos activos -> IAudioSessionManager2 -> sesiones -> PID -> programa."""
    import ctypes
    from ctypes import POINTER, byref, c_int, c_uint, c_void_p, wintypes

    ole32 = ctypes.OleDLL("ole32")
    kernel32 = ctypes.WinDLL("kernel32")

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

        def __init__(self, texto):
            super().__init__()
            ole32.CLSIDFromString(ctypes.c_wchar_p("{" + texto + "}"), byref(self))

    def metodo(objeto, indice, *tipos):
        tabla = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *tipos)(tabla[indice])

    def soltar(objeto):
        if objeto:
            tabla = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
            ctypes.WINFUNCTYPE(c_uint, c_void_p)(tabla[2])(objeto)

    propio = os.getpid()
    encontrados: list[str] = []
    abiertos: list[c_void_p] = []
    try:
        ole32.CoInitializeEx(None, 0)
    except OSError:
        pass  # ya iniciado en este hilo
    try:
        enumerador = c_void_p()
        ole32.CoCreateInstance(byref(GUID("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                               byref(GUID("A95664D2-9614-4F35-A746-DE8DB63617E6")), byref(enumerador))
        abiertos.append(enumerador)
        coleccion = c_void_p()
        metodo(enumerador, 3, c_uint, wintypes.DWORD, POINTER(c_void_p))(enumerador, 1, 1, byref(coleccion))  # eCapture, activos
        abiertos.append(coleccion)
        cuantos = c_uint()
        metodo(coleccion, 3, POINTER(c_uint))(coleccion, byref(cuantos))
        for i in range(cuantos.value):
            dispositivo, gestor, sesiones = c_void_p(), c_void_p(), c_void_p()
            metodo(coleccion, 4, c_uint, POINTER(c_void_p))(coleccion, i, byref(dispositivo))
            abiertos.append(dispositivo)
            metodo(dispositivo, 3, POINTER(GUID), wintypes.DWORD, c_void_p, POINTER(c_void_p))(
                dispositivo, byref(GUID("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")), 23, None, byref(gestor))
            abiertos.append(gestor)
            metodo(gestor, 5, POINTER(c_void_p))(gestor, byref(sesiones))
            abiertos.append(sesiones)
            total = c_int()
            metodo(sesiones, 3, POINTER(c_int))(sesiones, byref(total))
            for j in range(total.value):
                control, control2 = c_void_p(), c_void_p()
                metodo(sesiones, 4, c_int, POINTER(c_void_p))(sesiones, j, byref(control))
                abiertos.append(control)
                metodo(control, 0, POINTER(GUID), POINTER(c_void_p))(
                    control, byref(GUID("bfb7ff88-7239-4fc9-8fa2-07c950be9c6d")), byref(control2))
                abiertos.append(control2)
                estado, pid = c_int(), wintypes.DWORD()
                metodo(control2, 3, POINTER(c_int))(control2, byref(estado))
                metodo(control2, 14, POINTER(wintypes.DWORD))(control2, byref(pid))
                if estado.value != _ACTIVA or pid.value in (0, propio):
                    continue
                proceso = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
                if not proceso:
                    continue
                nombre = ctypes.create_unicode_buffer(520)
                largo = wintypes.DWORD(520)
                if kernel32.QueryFullProcessImageNameW(proceso, 0, nombre, byref(largo)):
                    encontrados.append(Path(nombre.value).name.lower())
                kernel32.CloseHandle(proceso)
    finally:
        for objeto in reversed(abiertos):
            soltar(objeto)
    return encontrados


class Vigia:
    """Cada 2 s: avisa a la aplicación si hay una llamada y cierra la clave si se bloquea la pantalla."""

    def __init__(self, app, no_son_llamada: tuple[str, ...] = (), llamadas: bool = True, candado=None,
                 grabando=programas_grabando, bloqueada=pantalla_bloqueada):
        self._app, self._no_son, self._llamadas, self._candado = app, no_son_llamada, llamadas, candado
        self._grabando, self._bloqueada = grabando, bloqueada
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._vigilar, name="vigia", daemon=True)

    def iniciar(self) -> None:
        self._hilo.start()

    def detener(self) -> None:
        self._parar.set()

    def revisar(self) -> None:
        if self._llamadas:
            quienes = self._grabando(self._no_son)
            self._app.poner_llamada(", ".join(sorted(set(quienes))))
        if self._candado is not None and not self._candado.bloqueado and self._bloqueada():
            self._candado.cerrar("se bloqueó la pantalla")

    def _vigilar(self) -> None:
        while not self._parar.wait(2):
            try:
                self.revisar()
            except Exception as error:  # la vigilancia nunca debe tirar la escucha
                print(f"[vigía] {error}", flush=True)
