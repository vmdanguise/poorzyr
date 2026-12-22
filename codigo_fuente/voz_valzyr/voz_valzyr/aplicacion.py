"""Une las piezas: audio -> detección de voz -> trozos -> Whisper -> entrega o simulacro."""

from __future__ import annotations

import json
import queue
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np

from .config import RAIZ, Config
from .entrega import ErrorEntrega
from .segmentador import MUESTRAS_CUADRO, DetectorVoz, FinFrase, Segmentador, Trozo
from .texto import corregir, desde_nombre, es_invento, unir_trozos

REGISTRO = RAIZ / "registros" / "transcripciones.jsonl"
TROZO_FALLIDO = "[trozo no transcrito]"


@dataclass(frozen=True)
class Resultado:
    """Qué pasó con la última frase."""

    tipo: str  # entregado, prueba, ignorado, error o cerrado
    texto: str
    detalle: str
    momento: float = field(default_factory=time.monotonic)


class Aplicacion:
    """`entrega` es None en modo prueba: el texto solo se muestra y se registra."""

    def __init__(self, config: Config, transcriptor, entrega=None, registro: Path = REGISTRO):
        self._config = config
        self._transcriptor = transcriptor
        self._entrega = entrega
        self._registro = registro
        self._detector = DetectorVoz()
        self._segmentador = Segmentador(config.silencio_fin_s, config.trozo_s)
        self._eventos: queue.SimpleQueue[Trozo | FinFrase | None] = queue.SimpleQueue()
        self._cerrando = threading.Event()
        # Estado que muestra la ventana.
        self.segundos_silencio_fin = config.silencio_fin_s
        self.ocupado = False
        self.ultimo: Resultado | None = None
        self.cuadro = np.zeros(MUESTRAS_CUADRO, np.float32)  # último audio recibido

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
        hilo = threading.Thread(target=self._transcribir, name="whisper", daemon=True)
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
        while (evento := self._eventos.get()) is not None:
            self.ocupado = True
            if isinstance(evento, Trozo):
                texto = self._transcribir_trozo(evento, previo=trozos[-1] if trozos else "")
                if not es_invento(texto):
                    trozos.append(texto)
                    _mostrar(f"… {texto}")
            else:
                if trozos:
                    self._terminar_frase(corregir(unir_trozos(trozos), self._config.correcciones))
                trozos = []
            self.ocupado = False

    def _transcribir_trozo(self, trozo: Trozo, previo: str) -> str:
        try:
            return self._transcriptor.transcribir(trozo.audio, previo)
        except Exception as error:  # un fallo de la GPU no debe parar la escucha
            _mostrar(f"[error] Whisper falló: {error}")
            return TROZO_FALLIDO

    def _terminar_frase(self, texto: str) -> None:
        if self._config.exigir_nombre:
            nombrado = desde_nombre(texto, self._config.titulo)
            if nombrado is None:
                self._ignorar(texto)
                return
            texto = nombrado
        if self._entrega is None:
            tipo, resultado = "prueba", "prueba: no enviado"
        elif self._cerrando.is_set():
            tipo, resultado = "cerrado", "no enviado: se cerró la aplicación"
        else:
            try:
                self._entrega.entregar(texto)
                tipo, resultado = "entregado", "entregado a VALZYR"
            except ErrorEntrega as error:
                tipo, resultado = "error", f"NO ENTREGADO: {error}"
        self._anunciar(Resultado(tipo, texto, resultado))
        self._registrar(texto, resultado)

    def _ignorar(self, texto: str) -> None:
        """No iba para VALZYR: se ve en pantalla, pero no se envía ni se guarda en disco."""
        # Si Whisper falló en algún trozo, el nombre pudo perderse ahí: eso es un error, no un descarte.
        if TROZO_FALLIDO in texto:
            self._anunciar(Resultado("error", texto, "no enviado: Whisper falló y no sé si era para VALZYR"))
        else:
            self._anunciar(Resultado("ignorado", texto, f"no enviado: no empieza por {self._config.titulo}"))

    def _anunciar(self, resultado: Resultado) -> None:
        self.ultimo = resultado
        _mostrar(f"» {resultado.texto}\n           [{resultado.detalle}]")

    def _registrar(self, texto: str, resultado: str) -> None:
        linea = {
            "hora": datetime.now().isoformat(timespec="seconds"),
            "resultado": resultado,
            "texto": texto,
        }
        self._registro.parent.mkdir(parents=True, exist_ok=True)
        with self._registro.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(linea, ensure_ascii=False) + "\n")


def _mostrar(mensaje: str) -> None:
    print(f"{datetime.now():%H:%M:%S}  {mensaje}", flush=True)
