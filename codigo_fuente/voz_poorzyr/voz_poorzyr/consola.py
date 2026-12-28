"""Interfaz mínima de POORZYR: el estado sale en la terminal, sin ventana ni gráficos (no necesita PySide6)."""

from __future__ import annotations

import time


def estado(app, microfono) -> str:
    if not microfono.conectado:
        return "SIN MICRÓFONO · reintentando"
    if microfono.silenciado:
        return "MICRÓFONO SILENCIADO"
    if getattr(app, "en_llamada", False):
        return f"EN LLAMADA ({app.llamada}) · no escucho"
    if getattr(app, "bloqueado", False):
        return f"BLOQUEADO · di «{app.nombre}, clave …»"
    if app.respondiendo:
        return "MODO ACTIVO · ejecutando y respondiendo"
    return f"MODO PASIVO · espero «{app.nombre}, …»" if app.exige_nombre else "ESCUCHANDO · todo se envía"


class Consola:
    def __init__(self, app, microfono, atajo: str):
        self._app, self._microfono, self._atajo = app, microfono, atajo.upper()

    def mostrar(self) -> None:
        """Bloquea hasta Ctrl+C. Solo escribe cuando cambia el estado: casi no gasta CPU."""
        print(f"Para salir: Ctrl+C. Silenciar o activar: {self._atajo}.", flush=True)
        anterior = ""
        try:
            while True:
                ahora = estado(self._app, self._microfono)
                if ahora != anterior:
                    print(f"{time.strftime('%H:%M:%S')}  [{ahora}]", flush=True)
                    anterior = ahora
                time.sleep(0.25)
        except KeyboardInterrupt:
            print("Cerrando…", flush=True)
