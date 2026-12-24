"""Une las piezas: audio -> detección de voz -> trozos -> voz a texto -> guardia -> cerebro -> respuesta.

Dos modos de escucha (con `exigir_nombre = true`):
- Pasivo: lo que no empieza por el nombre se ve en pantalla y se descarta. No se envía, no se guarda y no se responde.
- Activo: al oír «NOMBRE, …» transcribe, revisa el pedido, lo ejecuta (Orca u Ollama) y responde.
"""

from __future__ import annotations

import inspect
import json
import queue
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from . import guardia, modelos, rapidas
from .config import RAIZ, Config
from .entrega import ErrorEntrega
from .segmentador import MUESTRAS_CUADRO, DetectorVoz, FinFrase, Segmentador, Trozo
from .ofuscador import Ofuscador
from .respuesta import TEXTO_EMPEZADO, Respuesta, separar
from .texto import corregir, desde_nombre, es_invento, unir_trozos

REGISTRO = RAIZ / "registros" / "transcripciones.jsonl"
TROZO_FALLIDO = "[trozo no transcrito]"
OTRA_VOZ = "[otra voz]"
AVISO_MARCAS = "(Las marcas como [MAIL_1] son datos reales ocultos: no los pidas; escribe la marca tal cual y se repone sola.)"


@dataclass(frozen=True)
class Resultado:
    """Qué pasó con la última frase."""

    tipo: str  # entregado, respondido, prueba, ignorado, bloqueado, confirmar, error o cerrado
    texto: str
    detalle: str
    momento: float = field(default_factory=time.monotonic)
    escrito: str = ""  # detalle largo del bot: se muestra, no se dice


@dataclass(frozen=True)
class _Pendiente:
    texto: str
    vence: float
    sugerencia: str = ""


@dataclass(frozen=True)
class _PreguntaModelo:
    texto: str
    eleccion: modelos.Eleccion
    confirmado: bool
    vence: float


class Aplicacion:
    """`entrega` es None en modo prueba: el texto solo se muestra y se registra.

    `entrega.entregar(texto)` puede devolver None (Orca: el bot responde en su chat) o un texto
    (cerebro local: la respuesta se dice en voz alta con `voz`).
    """

    def __init__(self, config: Config, transcriptor, entrega=None, registro: Path = REGISTRO, voz=None,
                 detector=None, verificador=None):
        self._config = config
        self._transcriptor = transcriptor
        self._entrega = entrega
        self._registro = registro
        self._voz = voz
        self._antiataque = detector  # modelo opcional contra prompt injection (detector.py)
        self._verificador = verificador  # opcional: solo atiende la voz del dueño (huella_voz.py)
        self._ofuscador = Ofuscador() if config.ofuscar else None
        self._detector = DetectorVoz()
        self._segmentador = Segmentador(config.silencio_fin_s, config.trozo_s)
        self._eventos: queue.SimpleQueue[Trozo | FinFrase | None] = queue.SimpleQueue()
        self._cerrando = threading.Event()
        self._pendiente: _Pendiente | None = None
        self._pregunta_modelo: _PreguntaModelo | None = None
        # Orca puede avisar mientras el bot escribe: así la síntesis se dice antes de que termine el detalle.
        self._habla_antes = entrega is not None and "al_avanzar" in inspect.signature(entrega.entregar).parameters
        # Estado que muestra la interfaz.
        self.segundos_silencio_fin = config.silencio_fin_s
        self.ocupado = False
        self.respondiendo = False
        self.ultimo: Resultado | None = None
        self.cuadro = np.zeros(MUESTRAS_CUADRO, np.float32)  # último audio recibido

    @property
    def nombre(self) -> str:
        return self._config.nombre

    @property
    def envia(self) -> bool:
        return self._entrega is not None

    @property
    def exige_nombre(self) -> bool:
        return self._config.exigir_nombre

    @property
    def en_frase(self) -> bool:
        return self._segmentador.en_frase

    @property
    def segundos_para_cerrar(self) -> float:
        return self._segmentador.segundos_para_cerrar

    def cerrar(self) -> None:
        """A partir de aquí no se envía nada: lo que quede a medias solo se registra."""
        self._cerrando.set()

    def ejecutar(self, cuadros: Iterable[np.ndarray]) -> None:
        """Procesa audio hasta que se acabe `cuadros`. Transcribe en otro hilo para no perder voz."""
        hilo = threading.Thread(target=self._transcribir, name="transcriptor", daemon=True)
        hilo.start()
        try:
            for cuadro in cuadros:
                self.cuadro = cuadro
                voz = self._detector.hay_voz(self._transcriptor.probabilidad_voz(cuadro))
                for evento in self._segmentador.procesar(cuadro, voz):
                    self._eventos.put(evento)
            for evento in self._segmentador.cerrar():
                self._eventos.put(evento)
        finally:
            self._eventos.put(None)
            hilo.join()

    def _transcribir(self) -> None:
        trozos: list[str] = []
        audios: list[np.ndarray] = []
        while (evento := self._eventos.get()) is not None:
            self.ocupado = True
            if isinstance(evento, Trozo):
                if self._verificador is not None and not audios and not self._es_el_dueno(evento.audio):
                    audios.append(evento.audio)  # frase de otra voz: se descarta sin transcribirla (ahorra CPU)
                    trozos.append(OTRA_VOZ)
                elif trozos[:1] != [OTRA_VOZ]:
                    audios.append(evento.audio)
                    texto = self._transcribir_trozo(evento, previo=trozos[-1] if trozos else "")
                    if not es_invento(texto):
                        trozos.append(texto)
                        _mostrar(f"… {texto}")
            else:
                if trozos[:1] == [OTRA_VOZ]:
                    self._anunciar(Resultado("ignorado", "(otra voz)", "no es la voz registrada: ignorado sin transcribir"))
                elif trozos:
                    self._terminar_frase(corregir(unir_trozos(trozos), self._config.correcciones))
                trozos, audios = [], []
            self.ocupado = False

    def _es_el_dueno(self, audio: np.ndarray) -> bool:
        try:
            return self._verificador.es_el_dueno(audio)
        except Exception as error:  # si el verificador falla, mejor no atender que atender a cualquiera
            _mostrar(f"[voz] no pude verificar quién habla: {error}")
            return False

    def _transcribir_trozo(self, trozo: Trozo, previo: str) -> str:
        try:
            return self._transcriptor.transcribir(trozo.audio, previo)
        except Exception as error:  # un fallo del motor no debe parar la escucha
            _mostrar(f"[error] La transcripción falló: {error}")
            return TROZO_FALLIDO

    # --- Modo pasivo / activo ---

    def _terminar_frase(self, texto: str) -> None:
        if self._config.exigir_nombre:
            nombrado = desde_nombre(texto, self._config.nombre, self._config.alias)
            if nombrado is None:
                self._ignorar(texto)  # modo pasivo: no hace nada
                return
            texto = nombrado
        self._modo_activo(texto)

    def _modo_activo(self, texto: str) -> None:
        pregunta, self._pregunta_modelo = self._pregunta_modelo, None
        if pregunta and time.monotonic() <= pregunta.vence:
            eleccion = modelos.cambiar_eleccion(texto, self._config.nombre, pregunta.eleccion)
            if eleccion is not None:
                self._ejecutar_pedido(pregunta.texto, pregunta.confirmado, eleccion)
                return
            _mostrar("[modelo] no era una respuesta a la pregunta: el pedido anterior quedó cancelado")

        pendiente, self._pendiente = self._pendiente, None
        confirma = pendiente and guardia.es_confirmacion(texto, self._config.nombre)
        otra_forma = pendiente and pendiente.sugerencia and guardia.pide_otra_forma(texto, self._config.nombre)
        if confirma or otra_forma:
            if time.monotonic() > pendiente.vence:
                self._anunciar(Resultado("error", texto, "la confirmación llegó tarde: repite el pedido"))
                self._decir("Pasó demasiado tiempo. Repite el pedido, por favor.")
            elif otra_forma:
                self._con_modelo(f"{pendiente.texto} Pero de forma segura: {pendiente.sugerencia}.", confirmado=True)
            else:
                self._con_modelo(pendiente.texto, confirmado=True)
            return
        if pendiente:
            _mostrar("[guardia] el pedido pendiente de confirmar quedó cancelado")

        if self._config.guardia:
            veredicto = guardia.revisar(texto, self._config.max_caracteres, self._antiataque)
            if veredicto.nivel == guardia.BLOQUEADO:
                self._bloquear(texto, veredicto)
                return
            if veredicto.nivel == guardia.CONFIRMAR and self._config.confirmar_riesgo:
                self._pedir_confirmacion(texto, veredicto)
                return
        if self._config.rapidas and self._responder_al_instante(texto):
            return
        self._con_modelo(texto)

    def _responder_al_instante(self, texto: str) -> bool:
        """Hora, fecha o abrir un programa conocido: 0 s y sin gastar el modelo."""
        dicho = rapidas.responder(texto, self._config.nombre, self._config.programas)
        if dicho is None:
            return False
        self._anunciar(Resultado("respondido", texto, dicho))
        self._registrar(texto, "respondido al instante", dicho)
        self._decir(dicho)
        return True

    def _con_modelo(self, texto: str, confirmado: bool = False) -> None:
        """Si el pedido pide pensar más (o un modelo concreto), pregunta antes de usar otro modelo."""
        elige = self._config.elegir_modelo and self._config.cerebro == "orca"  # Ollama corre un solo modelo local
        eleccion = modelos.elegir(texto, self._config.niveles_modelo) if elige else modelos.Eleccion()
        if not eleccion.modelo or not self._config.preguntar_modelo:
            self._ejecutar_pedido(texto, confirmado, eleccion)
            return
        espera = self._config.espera_confirmacion_s
        self._pregunta_modelo = _PreguntaModelo(texto, eleccion, confirmado, time.monotonic() + espera)
        nombre = self._config.nombre
        detalle = f"modelo: {eleccion.nombre} ({eleccion.motivo}). Di «{nombre}, sí», «{nombre}, con Sonnet…» o «{nombre}, normal»"
        self._anunciar(Resultado("confirmar", texto, detalle))
        aclaracion = f" Pediste otro, pero {eleccion.motivo.split('pero ', 1)[1]}." if "pero " in eleccion.motivo else ""
        self._decir(f"Para esto voy a usar {eleccion.nombre}.{aclaracion} ¿Te parece bien?")

    def _bloquear(self, texto: str, veredicto: guardia.Veredicto) -> None:
        motivo = "; ".join(veredicto.motivos)
        detalle = f"BLOQUEADO, posible prompt injection: {motivo}"
        self._anunciar(Resultado("bloqueado", texto, detalle))
        self._registrar(texto, detalle)
        self._decir("No voy a hacer eso. Parece un intento de cambiar mis reglas.")

    def _pedir_confirmacion(self, texto: str, veredicto: guardia.Veredicto) -> None:
        motivo = "; ".join(veredicto.motivos)
        espera = self._config.espera_confirmacion_s
        self._pendiente = _Pendiente(texto, time.monotonic() + espera, veredicto.sugerencia)
        nombre = self._config.nombre
        otra = f" o «{nombre}, de la otra forma» ({veredicto.sugerencia})" if veredicto.sugerencia else ""
        detalle = f"pide confirmación ({motivo}). Di «{nombre}, confirmo»{otra} en {espera:.0f} s"
        self._anunciar(Resultado("confirmar", texto, detalle))
        self._registrar(texto, f"pendiente de confirmar: {motivo}")
        aviso = f"Eso es delicado: {veredicto.motivos[0]}."
        if veredicto.sugerencia:
            aviso += f" Te sugiero algo menos drástico: {veredicto.sugerencia}. Para eso di {nombre}, de la otra forma."
        self._decir(f"{aviso} Para hacerlo igual, di {nombre}, confirmo.")

    def _ejecutar_pedido(self, texto: str, confirmado: bool = False, eleccion: modelos.Eleccion | None = None) -> None:
        marca = " (confirmado)" if confirmado else ""
        if eleccion and eleccion.modelo:
            marca += f" [{eleccion.nombre}]"
        if self._entrega is None:
            tipo, resultado, respuesta = "prueba", f"prueba: no enviado{marca}", None
        elif self._cerrando.is_set():
            tipo, resultado, respuesta = "cerrado", "no enviado: se cerró la aplicación", None
        else:
            self.respondiendo = True
            try:
                enviado = texto
                if self._ofuscador is not None:
                    enviado, tapados = self._ofuscador.ocultar(texto)
                    if tapados:
                        _mostrar(f"[privacidad] el cerebro no ve: {', '.join(sorted(set(tapados)))} -> {enviado}")
                        enviado += f" {AVISO_MARCAS}"
                if eleccion and eleccion.modelo:
                    enviado += f" {modelos.instruccion(eleccion)}"
                dicho: list[str] = []
                if self._habla_antes:
                    respuesta = self._entrega.entregar(enviado, al_avanzar=lambda p: self._decir_sintesis(p, dicho))
                else:
                    respuesta = self._entrega.entregar(enviado)
                if self._ofuscador is not None:
                    respuesta = self._ofuscador.reponer(respuesta)
                if respuesta:
                    partes = separar(respuesta)
                    if dicho and partes.voz == dicho[0]:
                        partes = Respuesta("", partes.escrito, partes.voz)  # ya se dijo mientras el bot escribía
                    tipo, resultado = "respondido", partes.mostrar
                else:
                    tipo, resultado = "entregado", f"entregado a {self._config.nombre}{marca}"
            except ErrorEntrega as error:
                tipo, resultado, respuesta = "error", f"NO ENTREGADO: {error}", None
            finally:
                self.respondiendo = False
        escrito = partes.escrito if respuesta else ""
        self._anunciar(Resultado(tipo, texto, resultado, escrito=escrito))
        self._registrar(texto, resultado if tipo != "respondido" else f"respondido{marca}", respuesta)
        if respuesta and partes.voz:
            self._decir(partes.voz)
        elif tipo == "error":
            self._decir("No pude entregar el pedido.")

    def _decir_sintesis(self, parcial: str, dicho: list[str]) -> None:
        """Mientras el bot escribe: apenas termina la parte «VOZ:» (empieza «TEXTO:»), se dice sin esperar el detalle."""
        if dicho or not TEXTO_EMPEZADO.search(parcial):
            return
        if self._ofuscador is not None:
            parcial = self._ofuscador.reponer(parcial)
        voz = separar(parcial).voz
        dicho.append(voz)
        self.ultimo = Resultado("respondido", "", voz)
        self._decir(voz)

    def _ignorar(self, texto: str) -> None:
        """Modo pasivo: no iba para el bot. Se ve en pantalla, pero no se envía, no se guarda ni se responde."""
        # Si un trozo falló, el nombre pudo perderse ahí: eso es un error, no un descarte.
        if TROZO_FALLIDO in texto:
            self._anunciar(Resultado("error", texto, f"no enviado: la transcripción falló y no sé si era para {self._config.nombre}"))
        else:
            self._anunciar(Resultado("ignorado", texto, f"modo pasivo: no empieza por {self._config.nombre}"))

    # --- Salidas ---

    def _decir(self, texto: str) -> None:
        if self._voz is None or self._cerrando.is_set():
            return
        try:
            self._voz.decir(texto)
        except Exception as error:  # sin voz se sigue escuchando
            _mostrar(f"[voz] no pude hablar: {error}")

    def _anunciar(self, resultado: Resultado) -> None:
        self.ultimo = resultado
        _mostrar(f"» {resultado.texto}\n           [{resultado.detalle}]")
        if resultado.escrito:
            sangria = "\n           "
            print(f"           ── por escrito ──{sangria}{resultado.escrito.replace(chr(10), sangria)}", flush=True)

    def _registrar(self, texto: str, resultado: str, respuesta: str | None = None) -> None:
        linea = {
            "hora": datetime.now().isoformat(timespec="seconds"),
            "resultado": resultado,
            "texto": texto,
        }
        if respuesta:
            linea["respuesta"] = respuesta
        self._registro.parent.mkdir(parents=True, exist_ok=True)
        with self._registro.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")


def _mostrar(mensaje: str) -> None:
    print(f"{datetime.now():%H:%M:%S}  {mensaje}", flush=True)
