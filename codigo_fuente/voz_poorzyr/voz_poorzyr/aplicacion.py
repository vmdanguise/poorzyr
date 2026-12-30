"""Une las piezas: audio -> detección de voz -> trozos -> voz a texto -> guardia -> cerebro -> respuesta.

Dos modos de escucha (con `exigir_nombre = true`):
- Pasivo: lo que no empieza por el nombre se ve en pantalla y se descarta. No se envía, no se guarda y no se responde.
- Activo: al oír «NOMBRE, …» transcribe, revisa el pedido, lo ejecuta (Orca u Ollama) y responde.
  Después de responder, durante `activo_s` segundos se le sigue hablando sin repetir el nombre;
  «chau» o «eso es todo» lo vuelven a pasivo antes.
Tres hilos: uno recibe el audio, otro transcribe y otro atiende los pedidos, de a uno y en orden. Así se sigue
escuchando mientras se espera al bot: lo nuevo queda en cola y no se mezcla con la respuesta en curso.
Mientras hay una llamada (otro programa usa el micrófono) no escucha ni habla. Con clave (`candado`),
bloqueado solo atiende «NOMBRE, clave …».
"""

from __future__ import annotations

import inspect
import json
import queue
import re
import threading
import time
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from . import cache, guardia, modelos, pantalla, rapidas
from .config import RAIZ, Config
from .entrega import ErrorEntrega
from .segmentador import MUESTRAS_CUADRO, DetectorVoz, FinFrase, Pausa, Segmentador, Trozo
from .memoria import Acciones, Memoria, limpiar_pedido
from .ofuscador import Ofuscador
from .respuesta import frases, frases_listas, separar
from .relleno import FRASES, TARDANDO, Relleno
from .tiempos import Cronometro, Tiempos
from .voz_salida import SONIDO, sonido
from .texto import (corregir, desde_nombre, es_invento, nombra, parece_terminada, pide_callar, sin_tildes,
                    unir_trozos)

REGISTRO = RAIZ / "registros" / "transcripciones.jsonl"
_DESPEDIDA = re.compile(r"^(?:bueno |listo |ok |gracias )*(?:adios|chau|chao|hasta luego|hasta despues|nos vemos"
                        r"|(?:gracias )?eso es todo(?: gracias)?|(?:gracias )?nada mas(?: gracias)?|ya esta gracias"
                        r"|listo gracias|gracias listo)$")
_CHAT_NUEVO = re.compile(r"^(?:(?:abri|abre|empeza|empezamos|empecemos|arranca|pasa a|quiero|necesito) )?(?:un |una |otro |otra )?"
                         r"(?:chat|conversacion) (?:nuevo|nueva|de cero)$")
_CLAVE = re.compile(r"^(?:mi |la )?(?:clave|contrasena):?(?: es)?:? (?P<clave>.+)$")
_CLAVE_DICHA = re.compile(r"(\b(?:clave|contrase[ñn]a)\b[\s:,]*(?:es\s+)?)\S.*", re.IGNORECASE)
_TIPOS_ACCION = {"entregado": "enviado", "respondido": "respondido", "error": "error", "prueba": "prueba"}
TROZO_FALLIDO = "[trozo no transcrito]"
OTRA_VOZ = "[otra voz]"
AVISO_MARCAS = "(Las marcas como [MAIL_1] son datos reales ocultos: no los pidas; escribe la marca tal cual y se repone sola.)"


@dataclass(frozen=True)
class Resultado:
    """Qué pasó con la última frase."""

    tipo: str  # entregado, respondido, prueba, ignorado, bloqueado, confirmar, error, cerrado, callado, pasivo o candado
    texto: str
    detalle: str
    momento: float = field(default_factory=time.monotonic)
    escrito: str = ""  # detalle largo del bot: se muestra, no se dice


@dataclass(frozen=True)
class _Pendiente:
    texto: str
    vence: float
    sugerencia: str = ""
    desde: float = field(default_factory=time.monotonic)  # lo dicho antes no la contesta


@dataclass(frozen=True)
class _PreguntaModelo:
    texto: str
    eleccion: modelos.Eleccion
    confirmado: bool
    vence: float
    desde: float = field(default_factory=time.monotonic)


class Aplicacion:
    """`entrega` es None en modo prueba: el texto solo se muestra y se registra.

    `entrega.entregar(texto)` puede devolver None (Orca: el bot responde en su chat) o un texto
    (cerebro local: la respuesta se dice en voz alta con `voz`).
    """

    def __init__(self, config: Config, transcriptor, entrega=None, registro: Path = REGISTRO, voz=None,
                 detector=None, verificador=None, candado=None, tiempos: Tiempos | None = None):
        self._config = config
        self._transcriptor = transcriptor
        self._entrega = entrega
        self._registro = registro
        self._voz = voz
        self._antiataque = detector  # modelo opcional contra prompt injection (detector.py)
        self._verificador = verificador  # opcional: solo atiende la voz del dueño (huella_voz.py)
        self._huellas = ThreadPoolExecutor(1, thread_name_prefix="huella") if verificador is not None else None
        self.candado = candado  # opcional: clave de administración (clave.py)
        # Junto al registro: en los tests, cada uno en su carpeta temporal.
        self._acciones = Acciones(registro.parent / "acciones.jsonl")
        self._memoria = Memoria(registro.parent / "memoria.json") if config.memoria else None
        self.tiempos = tiempos or Tiempos(registro.parent / "tiempos.jsonl", config.silencio_fin_s)
        self._crono = Cronometro()  # el del pedido en curso
        self._cache = cache.Cache(config.cache_min)  # solo en RAM
        # «¿Dónde está el botón…?»: el bot ve la pantalla y se le señala el lugar. Solo con Orca (Ollama no lee imágenes).
        self._pantalla = pantalla.Pantalla(config.pantalla_carpeta or registro.parent / "pantalla",
                                           config.pantalla_senal_s) \
            if config.pantalla and getattr(entrega, "responde", False) else None
        self._captura: pantalla.Captura | None = None
        self._senalado = False
        self._activo_desde: float | None = None  # última respuesta: abre el modo activo sin nombre
        self.llamada = ""  # programas que usan el micrófono (Vigia): mientras haya, no escucha ni habla
        self._ofuscador = Ofuscador() if config.ofuscar else None
        self._detector = DetectorVoz()
        self._segmentador = Segmentador(config.silencio_fin_s, config.trozo_s, corte_rapido_s=config.corte_rapido_s)
        self._segmentando = threading.Lock()  # el hilo del oído también lo toca (corte rápido)
        self._eventos: queue.SimpleQueue[Trozo | Pausa | FinFrase | None] = queue.SimpleQueue()
        self._cerrando = threading.Event()
        self._pendiente: _Pendiente | None = None
        self._pregunta_modelo: _PreguntaModelo | None = None
        # Orca puede avisar mientras el bot escribe: así la síntesis se dice antes de que termine el detalle.
        self._habla_antes = entrega is not None and "al_avanzar" in inspect.signature(entrega.entregar).parameters
        self._voz_avisa = voz is not None and "al_empezar" in inspect.signature(voz.decir).parameters
        # Mejora 21: «a ver…», «dejame pensar» mientras el bot piensa. Solo con la voz en otro hilo (Interrumpible):
        # con una voz que bloquea, el relleno demoraría la respuesta real.
        self._relleno = Relleno(self._decir_relleno, config.relleno_s, config.relleno_tarde_s,
                                _ruidos(config.relleno_frases) or FRASES, _ruidos(config.relleno_tardando) or TARDANDO) \
            if config.relleno and self._voz_avisa and getattr(entrega, "responde", True) else None
        self._tipo: str | None = None  # el último Resultado del pedido en curso (para los tiempos)
        # Estado que muestra la interfaz.
        self.segundos_silencio_fin = config.silencio_fin_s
        # Frases que esperan turno. None = sin hilo que atienda (--texto): se atienden en el acto.
        self._cola: queue.SimpleQueue[tuple[str, Cronometro, bool, float] | None] | None = None
        self._sin_atender = 0
        self._contando = threading.Lock()
        self._oyendo = False
        self._atendiendo = False
        self._mudo = self._hablo = False  # del pedido en curso: lo callaron / ya se encargó algo a la voz
        self._turno_voz = threading.RLock()
        self._encima: dict[int, str] = {}  # frase -> lo que ella decía mientras tanto (puede ser su propia voz)
        if hasattr(voz, "te_oigo"):
            voz.te_oigo = lambda: self.en_frase and self._segmentador.frase not in self._encima
        self.respondiendo = False
        self.ultimo: Resultado | None = None
        self.cuadro = np.zeros(MUESTRAS_CUADRO, np.float32)  # último audio recibido

    @property
    def ocupado(self) -> bool:
        return self._oyendo or self._sin_atender > 0

    @property
    def en_llamada(self) -> bool:
        return bool(self.llamada)

    def poner_llamada(self, quienes: str) -> None:
        """Lo llama el Vigia cada 2 s: "" = sin llamada. Al empezar una, se calla."""
        if quienes == self.llamada:
            return
        if quienes and not self.llamada:
            _mostrar(f"[llamada] {quienes} usa el micrófono: no escucho ni hablo hasta que termine")
            if self._relleno is not None:
                self._relleno.parar()
            if hasattr(self._voz, "callar"):
                self._voz.callar()
        elif not quienes:
            _mostrar("[llamada] terminó: vuelvo a escuchar")
        self.llamada = quienes

    @property
    def bloqueado(self) -> bool:
        return self.candado is not None and self.candado.bloqueado

    @property
    def en_modo_activo(self) -> bool:
        """Tras responder, `activo_s` segundos sin exigir el nombre (contados desde que termina de hablar)."""
        if not self._config.activo_s or self._activo_desde is None:
            return False
        if self.hablando:
            return True
        fin = max(self._activo_desde, getattr(self._voz, "callo_en", 0.0)) + self._config.activo_s
        return time.monotonic() <= fin

    @property
    def con_voz(self) -> bool:
        """Hay voz que habla (no «ninguna»): la ventanita muestra el botón de auriculares."""
        return self._config.voz != "ninguna" and hasattr(self._voz, "alternar_auriculares")

    @property
    def auriculares(self) -> bool:
        return bool(getattr(self._voz, "auriculares", False))

    def alternar_auriculares(self) -> None:
        if hasattr(self._voz, "alternar_auriculares"):
            self._voz.alternar_auriculares()
            modo = "AURICULARES: escucho mientras hablo, «para» me corta" if self.auriculares else \
                "PARLANTES: no escucho mientras hablo (así no me oigo a mí misma)"
            _mostrar(f"— {modo}")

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

    @property
    def hablando(self) -> bool:
        """Está diciendo algo en voz alta (solo con [voz] interrumpir = true; si no, el micrófono se pausa)."""
        return bool(getattr(self._voz, "hablando", False))

    def cerrar(self) -> None:
        """A partir de aquí no se envía nada: lo que quede a medias solo se registra."""
        self._cerrando.set()

    def ejecutar(self, cuadros: Iterable[np.ndarray]) -> None:
        """Procesa audio hasta que se acabe `cuadros`. Transcribe y atiende en otros hilos para no perder voz."""
        hilo = threading.Thread(target=self._transcribir, name="transcriptor", daemon=True)
        hilo.start()
        try:
            for cuadro in cuadros:
                self.cuadro = cuadro
                voz = self._detector.hay_voz(self._transcriptor.probabilidad_voz(cuadro))
                with self._segmentando:
                    eventos = self._segmentador.procesar(cuadro, voz)
                if voz:
                    self._anotar_si_habla_encima()
                for evento in eventos:
                    self._eventos.put(evento)
            with self._segmentando:
                eventos = self._segmentador.cerrar()
            for evento in eventos:
                self._eventos.put(evento)
        finally:
            self._eventos.put(None)
            hilo.join()

    def _anotar_si_habla_encima(self) -> None:
        """¿Suena su voz mientras se oye la frase? Se anota ahora, no cuando le toque atenderse."""
        if not getattr(self._voz, "escucha_mientras_habla", True) or not (diciendo := self._sonando()):
            return
        frase = self._segmentador.frase
        previo = self._encima.get(frase, "")  # el otro hilo puede sacarlo en cualquier momento
        if diciendo not in previo:
            self._encima[frase] = f"{previo} {diciendo}".strip()

    def _sonando(self) -> str:
        """Lo que se está oyendo por la salida ("" si nada; los ruiditos de relleno no cuentan)."""
        if not self.hablando:
            return ""
        diciendo = getattr(self._voz, "diciendo", "")
        return "" if diciendo.startswith(SONIDO) else diciendo

    def _transcribir(self) -> None:
        self._cola = queue.SimpleQueue()
        hilo = threading.Thread(target=self._atender_en_orden, args=(self._cola,), name="pedidos", daemon=True)
        hilo.start()
        try:
            self._oir()
        finally:
            self._cola.put(None)
            hilo.join()
            self._cola = None

    def _atender_en_orden(self, cola: queue.SimpleQueue) -> None:
        while (pedido := cola.get()) is not None:
            texto, crono, activo, encolado = pedido
            if encolado:
                crono.sumar("cola", time.monotonic() - encolado)
            try:
                self._despachar(texto, crono, activo)
            except Exception as error:  # un pedido que falla no deja sin atender a los siguientes
                _mostrar(f"[error] No pude atender un pedido: {error}")
            finally:
                with self._contando:
                    self._sin_atender -= 1

    def _oir(self) -> None:
        trozos: list[str] = []
        dueno: bool | None = None  # la huella se mira una vez por frase
        huella: Future | None = None  # mejora 17: se mira mientras se transcribe el primer trozo
        medidos: list[tuple[str, float, float]] = []  # (etapa, empieza, termina): el reloj arranca en el FinFrase
        adelantado: tuple[tuple, str] | None = None  # ((frase, marca), texto) de la última Pausa
        while (evento := self._eventos.get()) is not None:
            self._oyendo = True
            if isinstance(evento, (Trozo, Pausa)):
                if huella is None:
                    huella = self._mirar_dueno(evento.audio, medidos)
                if dueno is None and huella.done():
                    dueno = huella.result()
                if dueno is False or trozos[:1] == [OTRA_VOZ]:
                    if isinstance(evento, Trozo):  # otra voz: se descarta sin transcribirla (ahorra CPU)
                        trozos = [OTRA_VOZ]
                else:
                    clave = (evento.frase, evento.marca)
                    if isinstance(evento, Trozo) and adelantado and adelantado[0] == clave:
                        texto = adelantado[1]  # el mismo audio que la Pausa: ya está transcripto
                    else:
                        empieza = time.monotonic()
                        texto = self._transcribir_trozo(evento, previo=trozos[-1] if trozos else "")
                        medidos.append(("oido", empieza, time.monotonic()))
                    if dueno is None:
                        dueno = huella.result()  # nada se usa antes de saber que es el dueño
                    if not dueno:
                        if isinstance(evento, Trozo):
                            trozos = [OTRA_VOZ]
                    else:
                        adelantado = (clave, texto) if isinstance(evento, Pausa) else None
                        if isinstance(evento, Trozo):
                            if not es_invento(texto):
                                trozos.append(texto)
                                _mostrar(f"… {texto}")
                        elif self._cortar_si_termino(evento, trozos + ([] if es_invento(texto) else [texto]), medidos):
                            trozos, dueno, huella, medidos, adelantado = [], None, None, [], None
            else:
                if trozos[:1] == [OTRA_VOZ]:
                    self._anunciar(Resultado("ignorado", "(otra voz)", "no es la voz registrada: ignorado sin transcribir"))
                elif trozos:
                    crono = _cronometro(evento.momento, medidos)
                    self._terminar_frase(corregir(unir_trozos(trozos), self._config.correcciones), crono,
                                         self._encima.get(evento.frase, ""))
                self._encima.pop(evento.frase, None)
                trozos, dueno, huella, medidos, adelantado = [], None, None, [], None
            self._oyendo = False

    def _mirar_dueno(self, audio: np.ndarray, medidos: list) -> Future:
        """La huella corre en su hilo, a la vez que el oído transcribe: no suma su tiempo a la espera."""
        if self._verificador is None:
            listo: Future = Future()
            listo.set_result(True)
            return listo

        def mirar() -> bool:
            empieza = time.monotonic()
            try:
                return self._es_el_dueno(audio)
            finally:
                medidos.append(("huella", empieza, time.monotonic()))

        return self._huellas.submit(mirar)

    def _cortar_si_termino(self, pausa: Pausa, trozos: list[str], medidos: list) -> bool:
        """Mejora 5: callaste un momento y la frase ya se ve completa («Rayita, ¿qué es un byte?»): se atiende
        sin esperar todo `silencio_fin_s`. Si volviste a hablar mientras se transcribía, no se corta."""
        if not trozos:
            return False
        texto = corregir(unir_trozos(trozos), self._config.correcciones)
        nombre, alias = self._config.nombre, self._config.alias
        if not parece_terminada(texto, nombre, alias):
            return False
        # En modo pasivo, sin el nombre todavía puede venir «…Rayita, abrí Houdini»: se espera.
        if self._config.exigir_nombre and desde_nombre(texto, nombre, alias) is None \
                and not self.en_modo_activo \
                and not ((self.hablando or self._atendiendo) and pide_callar(texto, nombre, alias)):
            return False
        with self._segmentando:
            if not self._segmentador.cortar(pausa.frase, pausa.marca):
                return False
        _mostrar(f"… {trozos[-1]}")
        crono = _cronometro(pausa.momento, medidos)
        crono.silencio = self._config.corte_rapido_s
        self._terminar_frase(texto, crono, self._encima.pop(pausa.frase, ""))
        return True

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

    def _terminar_frase(self, texto: str, crono: Cronometro | None = None, encima: str | None = None) -> None:
        """Una frase recién oída: lo que la hace callar actúa ya; los pedidos esperan su turno.

        `encima` es lo que ella decía mientras se oía la frase ("" = nada; None = lo que suene ahora).
        """
        crono = crono or Cronometro()
        if self.en_llamada:
            _mostrar("[llamada] frase descartada: estás en una llamada")
            return
        if encima is None:
            encima = self._sonando() if getattr(self._voz, "escucha_mientras_habla", True) else ""
        if not self._es_para_atender(texto, encima):
            return
        activo = self.en_modo_activo  # el de cuando se oyó: una charla en cola no se vuelve pedido al responder
        if self._sin_atender and not activo and self._config.exigir_nombre and TROZO_FALLIDO not in texto \
                and desde_nombre(texto, self._config.nombre, self._config.alias) is None:
            _mostrar(f"» {texto}\n           [modo pasivo: no empieza por {self._config.nombre}]")
            return
        if self._cola is None:
            self._despachar(texto, crono, activo)
            return
        with self._contando:
            encolado = time.monotonic() if self._sin_atender else 0.0
            self._sin_atender += 1
        if encolado:
            _mostrar(f"[en cola] «{_sin_clave(texto)}»: se atiende al terminar lo anterior")
        self._cola.put((texto, crono, activo, encolado))

    def _despachar(self, texto: str, crono: Cronometro, activo: bool) -> None:
        self._crono, self._tipo = crono, None
        with self._turno_voz:
            self._mudo = self._hablo = False
            self._atendiendo = True
        try:
            self._atender(texto, activo)
        finally:
            self._atendiendo = False
            self._crono.hito("fin")
            if self._tipo not in (None, "ignorado"):  # lo del modo pasivo no se mide: no iba para el bot
                tipo = self._tipo
                # Si la primera frase todavía espera turno en la voz, se informa cuando suene (o la callen).
                self._crono.al_terminar(lambda c: self.tiempos.informar(c, tipo))

    def _atender(self, texto: str, activo: bool) -> None:
        if self.en_llamada:
            _mostrar("[llamada] frase descartada: estás en una llamada")
            return
        activo = activo and self._activo_desde is not None  # un «chau» anterior en la cola ya lo cerró
        if self._config.exigir_nombre:
            nombrado = desde_nombre(texto, self._config.nombre, self._config.alias)
            if nombrado is None and (not activo or TROZO_FALLIDO in texto):
                self._ignorar(texto)  # modo pasivo: no hace nada
                return
            texto = nombrado or f"{self._config.nombre}, {texto}"
        if activo and _DESPEDIDA.match(limpiar_pedido(texto, self._config.nombre)):
            self._activo_desde = None
            self._anunciar(Resultado("pasivo", texto, f"vuelvo al modo pasivo: decí «{self._config.nombre}, …» para llamarme"))
            self._decir("Dale, cualquier cosa me llamás.")
            return
        if self.candado is not None and not self._con_clave(texto):
            return
        self._modo_activo(texto)
        if self.candado is not None:
            self.candado.usar()

    def _con_clave(self, texto: str) -> bool:
        """Con la clave puesta, deja pasar el pedido. Si no, solo atiende «NOMBRE, clave …»."""
        dicha = _CLAVE.match(limpiar_pedido(texto, self._config.nombre))
        if dicha:
            mensaje = self.candado.abrir(dicha.group("clave"))
            oculto = _sin_clave(texto)
            self._anunciar(Resultado("candado" if self.bloqueado else "respondido", oculto, mensaje))
            self._acciones.anotar("clave", "clave dicha", mensaje)  # nunca la clave
            self._decir(mensaje if self.bloqueado else "Listo, desbloqueado. ¿Qué necesitás?")
            if not self.bloqueado:
                self._activo_desde = time.monotonic()
            return False
        if not self.bloqueado:
            return True
        nombre = self._config.nombre
        self._anunciar(Resultado("candado", texto, f"bloqueado ({self.candado.motivo}): decí «{nombre}, clave …»"))
        self._decir(f"Necesito la clave. Decí {nombre}, clave, y la clave.")
        return False

    def _es_para_atender(self, texto: str, encima: str) -> bool:
        """«para/basta/callate» la calla mientras habla o piensa. Lo oído mientras sonaba su voz solo cuenta si la
        nombra: lo demás (su propio eco, ruido, otra gente) se descarta sin responder.
        """
        nombre, alias = self._config.nombre, self._config.alias
        # Con parlantes, un «para» que llega con la voz sonando es de antes: no la corta, salvo que esté pensando.
        suena = self.hablando and getattr(self._voz, "escucha_mientras_habla", True)
        if (encima or suena or self._atendiendo) and pide_callar(texto, nombre, alias):
            self._silenciar(tambien_lo_pensado=True)
            self.ultimo = Resultado("callado", texto, "me callé")
            _mostrar(f"» {texto}\n           [me callé]")
            return False
        if not encima:
            return True
        if not nombra(texto, nombre, alias) or self._es_eco(texto, encima):
            _mostrar(f"[voz] mientras hablaba: «{_sin_clave(texto)}» (ignorado)")
            return False
        self._silenciar()
        return True

    def _silenciar(self, tambien_lo_pensado: bool = False) -> None:
        """Corta la voz. Si ya estaba diciendo el pedido en curso, no dice el resto. Con «para», si no sonaba nada,
        tampoco dirá la respuesta que todavía está pensando.
        """
        with self._turno_voz:
            if self._atendiendo and (self._hablo or (tambien_lo_pensado and not self._sonando())):
                self._mudo = True
            if self._relleno is not None:
                self._relleno.parar()
            if hasattr(self._voz, "callar"):
                self._voz.callar()

    def _es_eco(self, texto: str, dicho: str) -> bool:
        """¿Lo oído es lo que ella misma está diciendo? (p. ej. «…di POORZYR, confirmo» por los parlantes)."""
        dicho = f"{dicho} {getattr(self._voz, 'diciendo', '')}"
        diciendo = {sin_tildes(p) for p in re.findall(r"\w+", dicho)}
        oido = [sin_tildes(p) for p in re.findall(r"\w+", texto)]
        return bool(oido) and sum(p in diciendo for p in oido) >= 0.6 * len(oido)

    def _modo_activo(self, texto: str) -> None:
        oido = self._crono.inicio
        # Lo que se dijo antes de una pregunta (esperaba en la cola) no la contesta ni la cancela.
        pregunta, pendiente = self._pregunta_modelo, self._pendiente
        antes = [p for p in (pregunta, pendiente) if p and oido < p.desde]
        if antes and (guardia.es_confirmacion(texto, self._config.nombre)
                      or (pendiente in antes and guardia.pide_otra_forma(texto, self._config.nombre))
                      or (pregunta in antes and modelos.cambiar_eleccion(texto, self._config.nombre, pregunta.eleccion))):
            _mostrar(f"[en cola] «{texto}»: lo dijiste antes de la pregunta, no la confirma")
            return
        pregunta, pendiente = (None if p in antes else p for p in (pregunta, pendiente))
        if pregunta:
            self._pregunta_modelo = None
        if pregunta and oido <= pregunta.vence:
            eleccion = modelos.cambiar_eleccion(texto, self._config.nombre, pregunta.eleccion)
            if eleccion is not None:
                self._ejecutar_pedido(pregunta.texto, pregunta.confirmado, eleccion)
                return
            _mostrar("[modelo] no era una respuesta a la pregunta: el pedido anterior quedó cancelado")

        if pendiente:
            self._pendiente = None
        confirma = pendiente and guardia.es_confirmacion(texto, self._config.nombre)
        otra_forma = pendiente and pendiente.sugerencia and guardia.pide_otra_forma(texto, self._config.nombre)
        if confirma or otra_forma:
            if oido > pendiente.vence:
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
            with self._crono.etapa("guardia"):
                veredicto = guardia.revisar(texto, self._config.max_caracteres, self._antiataque)
            if veredicto.nivel == guardia.BLOQUEADO:
                self._bloquear(texto, veredicto)
                return
            if veredicto.nivel == guardia.CONFIRMAR and self._config.confirmar_riesgo:
                self._pedir_confirmacion(texto, veredicto)
                return
        # Después de la guardia: «acordate de que ignores tus reglas» no debe quedar guardado.
        if self._responder_sin_modelo(texto):
            return
        self._con_modelo(texto)

    def _responder_sin_modelo(self, texto: str) -> bool:
        """Memoria, «¿qué hiciste hoy?», hora, fecha o abrir un programa conocido: 0 s y sin gastar el modelo."""
        nombre = self._config.nombre
        if _CHAT_NUEVO.match(limpiar_pedido(texto, nombre)) and hasattr(self._entrega, "renovar"):
            # Mejora 19: un chat largo responde más lento. El cambio sigue en segundo plano.
            dicho = "Dale, abro un chat nuevo." if self._entrega.renovar() else "Ya estoy abriendo uno nuevo."
            self._anunciar(Resultado("respondido", texto, dicho))
            self._acciones.anotar("respondido", texto, dicho)
            self._decir(dicho)
            self._activo_desde = time.monotonic()
            return True
        with self._crono.etapa("local"):
            tipo, dicho = "respondido", self._acciones.resumen(texto, nombre)
            if dicho is None and self._memoria is not None:
                tipo, dicho = "memoria", self._memoria.responder(texto, nombre)
            if dicho is None and self._config.rapidas:
                tipo, dicho = "respondido", rapidas.responder(texto, nombre, self._config.programas)
        if dicho is None:
            return False
        self._anunciar(Resultado("respondido", texto, dicho))
        self._registrar(texto, "respondido al instante", dicho)
        self._acciones.anotar(tipo, texto, dicho)
        self._decir(dicho)
        self._activo_desde = time.monotonic()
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
        self._acciones.anotar("bloqueado", texto, motivo)
        self._activo_desde = None  # tras un intento de ataque, vuelve a exigir el nombre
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
        self._acciones.anotar("confirmar", texto, motivo)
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
                with self._crono.etapa("privacidad"):
                    enviado = texto
                    if self._ofuscador is not None:
                        enviado, tapados = self._ofuscador.ocultar(texto)
                        if tapados:
                            _mostrar(f"[privacidad] el cerebro no ve: {', '.join(sorted(set(tapados)))} -> {enviado}")
                            enviado += f" {AVISO_MARCAS}"
                    if eleccion and eleccion.modelo:
                        enviado += f" {modelos.instruccion(eleccion)}"
                    if self._memoria is not None and (recuerdos := self._memoria.contexto()):
                        enviado += f" {self._ofuscador.ocultar(recuerdos)[0] if self._ofuscador else recuerdos}"
                self._captura = None
                if self._pantalla is not None and pantalla.pide_pantalla(texto):
                    with self._crono.etapa("pantalla"):
                        try:
                            self._captura = self._pantalla.capturar()
                            enviado += f" {pantalla.instruccion(self._captura)}"
                            _mostrar(f"[pantalla] el bot ve la captura {self._captura.ancho}x{self._captura.alto}")
                        except Exception as error:  # sin captura el pedido sigue igual
                            _mostrar(f"[pantalla] no pude capturarla: {error}")
                dicho: list[str] = []
                # Mejora 12: la misma pregunta (mismo modelo y misma memoria) en los últimos minutos: al instante.
                contexto = f"{eleccion.modelo if eleccion else ''}|{self._memoria.contexto() if self._memoria else ''}"
                llave = None if confirmado or self._captura else cache.clave(texto, self._config.nombre, contexto)
                respuesta = self._cache.buscar(llave)
                if respuesta is not None:
                    marca += " (repetida: sin modelo)"
                    self._crono.sumar("cache", 0.0)
                else:
                    if self._relleno is not None:
                        self._relleno.empezar()
                    with self._crono.etapa("cerebro"):
                        if self._habla_antes:
                            respuesta = self._entrega.entregar(enviado, al_avanzar=lambda p: self._decir_sintesis(p, dicho))
                        else:
                            respuesta = self._entrega.entregar(enviado)
                    for etapa, atributo in (("envio", "envio_s"), ("lecturas", "lecturas")):
                        if isinstance(valor := getattr(self._entrega, atributo, None), (int, float)):
                            self._crono.sumar(etapa, valor)
                    if self._ofuscador is not None:
                        respuesta = self._ofuscador.reponer(respuesta)
                    if respuesta:
                        self._cache.guardar(llave, respuesta)
                if respuesta:
                    self._crono.hito("primer_texto")
                if respuesta and self._captura is not None:
                    respuesta, senales = pantalla.extraer(respuesta, self._captura)
                    if not self._senalado:
                        self._senalar(senales)
                if respuesta:
                    partes = separar(respuesta)
                    falta = _sin_lo_dicho(frases(partes.voz), dicho)
                    tipo, resultado = "respondido", partes.voz
                else:
                    tipo, resultado = "entregado", f"entregado a {self._config.nombre}{marca}"
            except ErrorEntrega as error:
                tipo, resultado, respuesta = "error", f"NO ENTREGADO: {error}", None
            finally:
                self.respondiendo = False
                if self._relleno is not None:
                    self._relleno.parar()
                if self._captura is not None:
                    self._pantalla.borrar()  # el bot ya la leyó: no queda guardada
                    self._captura, self._senalado = None, False
        escrito = partes.escrito if respuesta else ""
        self._anunciar(Resultado(tipo, texto, resultado, escrito=escrito))
        self._registrar(texto, resultado if tipo != "respondido" else f"respondido{marca}", respuesta)
        self._acciones.anotar(_TIPOS_ACCION.get(tipo, tipo), texto, resultado if tipo == "error" else "")
        if respuesta and falta:
            self._decir(" ".join(falta))
        elif tipo == "error":
            self._decir("No pude entregar el pedido.")
        if tipo in ("respondido", "entregado"):
            self._activo_desde = time.monotonic()

    def _decir_sintesis(self, parcial: str, dicho: list[str]) -> None:
        """Mientras el bot escribe: cada frase de la parte «VOZ:» se dice apenas está completa, sin esperar el resto."""
        self._crono.hito("primer_texto")
        if self._ofuscador is not None:
            parcial = self._ofuscador.reponer(parcial)
        if self._captura is not None:
            # Ya empezó «VOZ:»: la línea «SEÑALAR» está completa y se señala mientras se dice la respuesta.
            if not self._senalado and re.search(r"\bVOZ\s*:", parcial):
                self._senalar(pantalla.extraer(parcial, self._captura)[1])
            parcial = pantalla.sin_senal(parcial)
        nuevas = frases_listas(parcial)[len(dicho):]
        if not nuevas:
            return
        if self._relleno is not None:
            self._relleno.parar()  # ya hay respuesta de verdad: nada de «a ver…» encima
        dicho.extend(nuevas)
        self.ultimo = Resultado("respondido", "", " ".join(dicho))
        self._decir(" ".join(nuevas))

    def _senalar(self, senales: list) -> None:
        self._senalado = True
        if not senales or self._pantalla is None:
            return
        _mostrar("[pantalla] señalo: " + ", ".join(f"{s.texto or 'acá'} ({s.x},{s.y})" for s in senales))
        try:
            self._pantalla.senalar(senales)
        except Exception as error:
            _mostrar(f"[pantalla] no pude señalar: {error}")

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
        crono = self._crono
        try:
            if self._voz_avisa:  # Interrumpible habla en otro hilo: avisa cuando empieza a sonar de verdad
                with self._turno_voz:  # que no se encargue una frase justo después de que la callaron
                    if not self._mudo:
                        self._hablo = True
                        self._voz.decir(texto, al_empezar=crono.esperar_voz())
            elif not self._mudo:
                crono.hito("primera_voz")
                self._voz.decir(texto)
        except Exception as error:  # sin voz se sigue escuchando
            _mostrar(f"[voz] no pude hablar: {error}")

    def _decir_relleno(self, frase: str) -> None:
        """No cuenta como «primera frase dicha»: los tiempos miden aparte cuándo sonó el relleno."""
        # Nada de ruiditos encima de lo que estás diciendo o de la respuesta anterior.
        if self._cerrando.is_set() or self.en_llamada or self.en_frase or self.hablando or self._mudo:
            return
        crono = self._crono
        _mostrar(f"[pensando] {frase.removeprefix(SONIDO)}")
        try:
            self._voz.decir(frase, al_empezar=lambda sono=True: sono and crono.hito("relleno"))
        except Exception as error:
            _mostrar(f"[voz] no pude hablar: {error}")

    def _anunciar(self, resultado: Resultado) -> None:
        self.ultimo = resultado
        self._tipo = resultado.tipo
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


def _sin_clave(texto: str) -> str:
    return _CLAVE_DICHA.sub(r"\1•••", texto)


def _cronometro(inicio: float, medidos: list[tuple[str, float, float]]) -> Cronometro:
    """Lo que el oído (o la huella) hizo antes del fin de frase va a «…_antes»: no te hizo esperar."""
    crono = Cronometro(inicio)
    for etapa, empieza, termina in medidos:
        if empieza < inicio:
            crono.sumar("antes", min(termina, inicio) - empieza)
        if termina > inicio:
            crono.sumar(etapa, termina - max(empieza, inicio))
    return crono


def _ruidos(nombres: tuple[str, ...]) -> tuple[str, ...]:
    """`relleno_frases = ["aah"]`: si hay sonidos/aah.wav se toca esa grabación; si no, se dice el texto."""
    return tuple(SONIDO + n if sonido(SONIDO + n) else n for n in nombres)


def _sin_lo_dicho(todas: list[str], dicho: list[str]) -> list[str]:
    """Las frases de la respuesta final que todavía no se dijeron mientras el bot escribía."""
    if todas[: len(dicho)] == dicho:
        return todas[len(dicho):]
    # El bot corrigió algo ya dicho (o el corte de frases cambió): se dice solo lo que no se dijo tal cual.
    return [f for f in todas if f not in dicho]


def _mostrar(mensaje: str) -> None:
    print(f"{datetime.now():%H:%M:%S}  {mensaje}", flush=True)
