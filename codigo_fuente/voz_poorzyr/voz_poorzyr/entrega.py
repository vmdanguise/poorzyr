"""Entrega del texto en el chat del bot de Orca (Rayita, POORZYR…) con `orca agent send`.

Orca admite ese envío como mensaje de la persona (igual que si lo escribiera en el chat),
no como correo entre agentes. Va a una sesión concreta por su ID: no usa el foco, el
portapapeles ni el teclado, así que el texto no puede acabar en otra aplicación.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .respuesta import FORMATO, TEXTO_EMPEZADO
from .texto import partir

# Windows admite 32.767 caracteres por línea de comandos, contando los que se escapan.
MAXIMO_CARACTERES = 15_000


class ErrorEntrega(Exception):
    """El mensaje no se entregó, o no se puede saber si llegó."""


def buscar_orca(configurado: str) -> str:
    candidatos = [
        configurado,
        os.environ.get("ORCA_CLI_COMMAND", ""),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\orca\resources\bin\orca.exe"),
        shutil.which("orca.exe") or "",
        shutil.which("orca") or "",
        "/Applications/Orca.app/Contents/Resources/bin/orca",
        os.path.expanduser("~/.local/bin/orca"),
        "/opt/Orca/resources/bin/orca",
    ]
    for candidato in candidatos:
        if candidato and Path(candidato).is_file():
            return candidato
    raise ErrorEntrega("No encuentro orca.exe; pon su ruta en config.toml, [orca] ejecutable.")


class EntregaOrca:
    """Con `sesion` vacía usa el chat Home del bot `titulo` (o el chat con ese título); con `titulo` vacío toma el de `sesion`.

    Con `esperar_respuesta_s` > 0, `entregar` espera a que el bot conteste y devuelve su respuesta (para decirla en voz alta).
    """

    def __init__(self, sesion: str, titulo: str, ejecutable: str, esperar_respuesta_s: float = 0,
                 lectura_s: float = 0.15, renovar_cada: int = 0, archivo_chat: Path | None = None):
        self._orca = buscar_orca(ejecutable)
        self._espera = esperar_respuesta_s
        self.lectura_s = max(0.05, lectura_s)
        if not sesion or "REEMPLAZAR" in sesion:
            if not titulo:
                raise ErrorEntrega("Pon en config.toml, [orca], el ID del chat (sesion) o el nombre del bot (titulo).")
            sesion = self._chat_home(titulo) or self._buscar_chat(titulo)
        elif not titulo:
            titulo = self._titulo_de(sesion)
        self.sesion = sesion
        self.titulo = titulo
        self.envio_s, self.lecturas = 0.0, 0  # del último pedido (tiempos.py)
        # Mejora 19: un chat largo responde mucho más lento (medido: 7,2 s contra 2,0 s de uno nuevo).
        # Con `renovar_cada` > 0 se habla en un chat propio «<bot> (voz)», que se cambia por otro cada tantos pedidos.
        self._renovar_cada = renovar_cada
        self._archivo_chat = archivo_chat
        self.pedidos = 0
        self._renovando = threading.Lock()
        self._usando = threading.Lock()  # el cambio de chat no ocurre en medio de un pedido
        if renovar_cada > 0 and archivo_chat is not None:
            guardado = self._chat_guardado()
            if guardado:
                self.sesion, self.pedidos = guardado
            else:
                self.renovar()  # el primero se pide desde el Home, una sola vez

    @property
    def titulo_voz(self) -> str:
        return f"{self.titulo} (voz)"

    def _chat_guardado(self) -> tuple[str, int] | None:
        """El chat de voz de la última vez, si sigue abierto."""
        try:
            datos = json.loads(self._archivo_chat.read_text(encoding="utf-8"))
            sesion, pedidos = datos["sesion"], int(datos.get("pedidos", 0))
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return (sesion, pedidos) if sesion.removeprefix("orca_session_id:") in self._chats_abiertos() else None

    def _guardar_chat(self) -> None:
        if self._archivo_chat is None:
            return
        try:
            self._archivo_chat.parent.mkdir(parents=True, exist_ok=True)
            self._archivo_chat.write_text(json.dumps({"sesion": self.sesion, "pedidos": self.pedidos}), encoding="utf-8")
        except OSError:
            pass

    def _chats(self) -> list[dict]:
        try:
            datos = self._llamar("bot", "chats", "--bot", self.titulo)
        except ErrorEntrega:
            return []
        return [c for c in datos.get("result", {}).get("chats", []) if c.get("id")] if datos.get("ok") else []

    def _chats_abiertos(self) -> set[str]:
        return {c["id"] for c in self._chats()}

    def renovar(self, esperar: bool = False) -> bool:
        """Empieza un chat nuevo del bot y pasa a usarlo; cierra el anterior (su historial queda en Orca).

        Solo el bot puede abrir un chat suyo (`orca orchestration send --chat new` pide la terminal de quien lo
        manda), así que se le pide al chat actual. En segundo plano salvo con `esperar`. True si lo empezó.
        """
        if not self._renovando.acquire(blocking=False):
            return False  # ya se está renovando
        hilo = threading.Thread(target=self._renovar, name="chat-nuevo", daemon=True)
        hilo.start()
        if esperar:
            hilo.join()
        return True

    def _renovar(self) -> None:
        try:
            antes = self._chats_abiertos()
            pedido = (f"POORZYR: corré exactamente este comando y después respondé solo «listo»: "
                      f"orca orchestration send --to bot:{self.titulo} --chat new --type handoff "
                      f"--subject \"{self.titulo_voz}\" --body \"Chat para los pedidos por voz de POORZYR. "
                      f"Respondé solo listo.\"")
            peticion = self._enviar(pedido)
            if peticion:
                self._llamar("agent", "wait", peticion, "--timeout", "120", espera=150)
            nuevo = None
            for _ in range(10):  # Orca puede tardar un momento en mostrar el chat nuevo
                nuevos = self._chats_abiertos() - antes
                if nuevos:
                    nuevo = nuevos.pop()
                    break
                time.sleep(2)
            if nuevo is None:
                print("[chat] el bot no abrió un chat nuevo: sigo en el de antes", flush=True)
                return
            # Su primer turno (el «listo» de bienvenida) tiene que terminar: si no, el pedido siguiente espera (~8 s).
            for _ in range(30):
                estado = next((c.get("lastTurn", {}).get("state") for c in self._chats() if c["id"] == nuevo), None)
                if estado in (None, "settled"):
                    break
                time.sleep(1)
            with self._usando:
                self.sesion, self.pedidos = f"orca_session_id:{nuevo}", 0
                self._guardar_chat()
            print(f"[chat] ahora hablo en un chat nuevo: «{self.titulo_voz}» ({self.sesion})", flush=True)
            self._cerrar_viejos(nuevo)
        except ErrorEntrega as error:
            print(f"[chat] no pude abrir un chat nuevo: {error}", flush=True)
        finally:
            self._renovando.release()

    def _cerrar_viejos(self, actual: str) -> None:
        """Cierra los chats de voz anteriores (su historial queda en Orca). Orca deja abierto el que todavía espera
        la respuesta del pedido de chat nuevo: se cierra en el próximo cambio. El Home nunca se toca."""
        viejos = [c["id"] for c in self._chats()
                  if c["id"] != actual and not c.get("home") and c.get("title") == self.titulo_voz]
        if viejos:
            self._llamar("bot", "chats", "close", *viejos, "--bot", self.titulo)

    @property
    def responde(self) -> bool:
        """Espera la respuesta para decirla aquí (si no, el bot habla en su chat y no hay nada que decir)."""
        return self._espera > 0

    def _chat_home(self, bot: str) -> str | None:
        """El chat Home del bot, abierto. None si no hay un bot con ese nombre: entonces se busca un chat por título."""
        datos = self._llamar("bot", "chats", "--bot", bot)
        chats = datos.get("result", {}).get("chats", []) if datos.get("ok") else []
        home = next((c["id"] for c in chats if c.get("home")), None)
        if not home:
            return None
        self._llamar("bot", "chats", "open", home, "--bot", bot)  # tras reiniciar Orca puede no tener pestaña
        return f"orca_session_id:{home}"

    def _buscar_chat(self, titulo: str) -> str:
        datos = self._llamar("agent", "list")
        if not datos.get("ok"):
            raise ErrorEntrega(_mensaje(datos))
        chats = [a for a in datos["result"].get("agents", []) if a.get("kind") == "chat"]
        iguales = [a for a in chats if (a.get("title") or "").strip().lower() == titulo.strip().lower()]
        if len(iguales) != 1:
            nombres = sorted({a.get("title") or "(sin título)" for a in chats})
            problema = "Hay varios chats" if iguales else "No hay ningún chat"
            raise ErrorEntrega(
                f"{problema} llamado «{titulo}» en Orca. Chats abiertos: {', '.join(nombres) or 'ninguno'}. "
                "Pon su ID en [orca] sesion."
            )
        return f"orca_session_id:{iguales[0]['orcaSessionId']}"

    def _titulo_de(self, sesion: str) -> str:
        datos = self._llamar("agent", "show", sesion)
        if not datos.get("ok"):
            raise ErrorEntrega(_mensaje(datos))
        titulos = {lugar.get("title") for lugar in datos["result"]["places"]} - {None, ""}
        if len(titulos) != 1:
            raise ErrorEntrega(f"No sé cómo se llama el bot de {sesion}: pon su nombre en [orca] titulo.")
        return titulos.pop()

    def comprobar(self) -> str:
        """Verifica, sin enviar nada, que la sesión existe, es un chat y se llama como debe."""
        datos = self._llamar("agent", "show", self.sesion)
        if not datos.get("ok"):
            raise ErrorEntrega(_mensaje(datos))
        resultado = datos["result"]
        if resultado["kind"] == "chat" and not resultado["places"]:
            # Al reiniciar, Orca puede dejar el chat del bot sin pestaña: se vuelve a abrir.
            self._llamar("bot", "chats", "open", self.sesion.removeprefix("orca_session_id:"), "--bot", self.titulo)
            datos = self._llamar("agent", "show", self.sesion)
            if not datos.get("ok"):
                raise ErrorEntrega(_mensaje(datos))
            resultado = datos["result"]
        titulos = {lugar.get("title") for lugar in resultado["places"]}
        if resultado["kind"] != "chat" or titulos not in ({self.titulo}, {self.titulo_voz}):
            raise ErrorEntrega(
                f"La sesión {self.sesion} no es el chat «{self.titulo}» abierto en Orca "
                f"(tipo {resultado['kind']}, títulos {sorted(map(str, titulos)) or 'ninguno'})."
            )
        return f"chat «{self.titulo}» ({self.sesion})"

    def entregar(self, texto: str, al_avanzar=None) -> str | None:
        """`al_avanzar(parcial)`: se llama mientras el bot escribe, para decir la síntesis sin esperar el detalle."""
        with self._usando:
            respuesta = self._entregar(texto, al_avanzar)
            self.pedidos += 1
            if self._renovar_cada > 0:
                self._guardar_chat()
        if 0 < self._renovar_cada <= self.pedidos:
            self.renovar()  # en segundo plano: este pedido ya se respondió
        return respuesta

    def _entregar(self, texto: str, al_avanzar=None) -> str | None:
        peticion = parte = None
        self.envio_s, self.lecturas = 0.0, 0  # para tiempos.py
        if self._espera > 0:  # la respuesta se dirá en voz alta: se pide síntesis hablada + detalle escrito
            texto = f"{texto}\n\n{FORMATO}"
        empieza = time.monotonic()
        for parte in partir(texto, MAXIMO_CARACTERES):
            peticion = self._enviar(parte)
        self.envio_s = time.monotonic() - empieza
        if self._espera <= 0 or not peticion:
            return None
        self._peticion = peticion
        return self._esperar_respuesta(parte, al_avanzar)

    def _esperar_respuesta(self, enviado: str, al_avanzar=None) -> str | None:
        """Espera el turno del bot y devuelve su respuesta. Si tarda o falla, el mensaje ya llegó: no es error.

        Con `al_avanzar`, mientras el turno sigue abierto lee el chat y le pasa lo escrito. Orca no avisa cuando
        el bot escribe, así que se lee cada `lectura_s` (cada lectura tarda ~0,11 s); en cuanto la parte «VOZ:»
        está completa (empezó «TEXTO:») deja de leer: lo que falta es solo para mostrar y llega con `agent wait`.
        """
        segundos = int(min(600, self._espera))
        fin: dict = {}
        espera = threading.Thread(target=self._esperar_turno, args=(enviado, segundos, fin), daemon=True)
        espera.start()
        visto = ""
        while al_avanzar and espera.is_alive() and not TEXTO_EMPEZADO.search(visto):
            espera.join(self.lectura_s)
            if not espera.is_alive():
                break
            self.lecturas += 1
            try:
                datos = self._llamar("agent", "read", self.sesion, "--limit", "6")
            except ErrorEntrega:
                continue
            resultado = datos.get("result", {}) if datos.get("ok") else {}
            if resultado.get("state") != "working":
                continue  # todavía se ve el turno anterior: su texto no es la respuesta
            texto = _respuesta_a(resultado.get("entries", []), enviado)
            if texto and texto != visto:
                visto = texto
                al_avanzar(texto)
        espera.join()
        return fin.get("texto")

    def _esperar_turno(self, enviado: str, segundos: int, fin: dict) -> None:
        try:
            datos = self._llamar("agent", "wait", self._peticion, "--timeout", str(segundos), espera=segundos + 30)
            if not datos.get("ok") or datos["result"].get("status", "done") != "done":
                return
            datos = self._llamar("agent", "read", self.sesion, "--limit", "6")
        except ErrorEntrega:
            return
        entradas = datos.get("result", {}).get("entries", []) if datos.get("ok") else []
        fin["texto"] = _respuesta_a(entradas, enviado) or (
            entradas[-1].get("text") if entradas and entradas[-1].get("role") == "assistant" else None)

    def _enviar(self, texto: str) -> str | None:
        """Devuelve el ID de la petición, para poder esperar la respuesta."""
        # `--text=` y no `--text `: así un texto que empiece por guiones no se lee como opción.
        orden = ["agent", "send", self.sesion, f"--text={texto}"]
        datos = self._llamar(*orden)
        if not datos.get("ok"):
            peticion = _id_para_reintentar(datos)
            if peticion:
                # Respuesta perdida: este reintento solo consulta el envío anterior, nunca duplica.
                datos = self._llamar(*orden, "--retry-request", peticion)
        if not datos.get("ok"):
            raise ErrorEntrega(_mensaje(datos))
        if datos["result"].get("status") != "accepted":
            raise ErrorEntrega(f"Orca no aceptó el mensaje: {datos['result']}")
        return _buscar_clave(datos["result"], ("requestId", "orchestrationRequestId"))

    def _llamar(self, *argumentos: str, espera: float = 60) -> dict:
        try:
            proceso = subprocess.run(
                [self._orca, *argumentos, "--json"],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=espera,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as error:
            raise ErrorEntrega("Orca no respondió en 60 s; puede que el mensaje sí llegara.") from error
        except OSError as error:
            raise ErrorEntrega(f"No pude ejecutar orca.exe: {error}") from error
        try:
            return json.loads(proceso.stdout)
        except json.JSONDecodeError as error:
            detalle = (proceso.stderr or proceso.stdout).strip()[:300]
            raise ErrorEntrega(f"Respuesta inesperada de Orca: {detalle or 'vacía'}") from error


def _respuesta_a(entradas: list, enviado: str) -> str | None:
    """Lo último que escribió el bot después de nuestro mensaje (None si no se ve el mensaje o aún no escribió)."""
    inicio = enviado.strip()[:60]
    for i in range(len(entradas) - 1, -1, -1):
        if entradas[i].get("role") == "user" and (entradas[i].get("text") or "").strip()[:60] == inicio:
            textos = [e.get("text") for e in entradas[i + 1:] if e.get("role") == "assistant" and e.get("text")]
            return textos[-1] if textos else None
    return None


def _mensaje(datos: dict) -> str:
    error = datos.get("error") or {}
    return f"{error.get('code', 'error')}: {error.get('message', 'sin detalle')}"


def _buscar_clave(datos, claves: tuple[str, ...]) -> str | None:
    """Busca la primera de `claves` en un JSON anidado (el ID de petición cambia de sitio entre versiones de Orca)."""
    if isinstance(datos, dict):
        for clave in claves:
            if isinstance(datos.get(clave), str):
                return datos[clave]
        datos = list(datos.values())
    if isinstance(datos, list):
        for valor in datos:
            if (encontrado := _buscar_clave(valor, claves)) is not None:
                return encontrado
    return None


def _id_para_reintentar(datos: dict) -> str | None:
    error = datos.get("error") or {}
    if error.get("code") not in ("runtime_timeout", "runtime_unavailable", "operation_unknown"):
        return None
    detalle = error.get("data")
    return detalle.get("orchestrationRequestId") if isinstance(detalle, dict) else None
