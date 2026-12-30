"""Cuánto tarda cada etapa de un pedido, para saber dónde se va el tiempo.

El reloj arranca cuando la frase se da por terminada (tras `silencio_fin_s` sin voz). Las etapas que duran
(oído, guardia, cerebro…) se suman; los hitos (primer texto del bot, primera frase dicha, fin) se miden desde
el arranque. Se guarda en registros/tiempos.jsonl sin el texto dicho; `poorzyr.cmd --tiempos` lo muestra.
"""

from __future__ import annotations

import json
import statistics
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

# Orden y nombre con que se muestran. «antes» = antes de que se dé la frase por terminada (no suma a la espera).
ETAPAS = {
    "antes": "oído mientras hablabas",
    "huella": "huella de voz",
    "oido": "oído tras callar",
    "cola": "espera al pedido anterior",
    "guardia": "guardia",
    "local": "respuesta al instante",
    "cache": "pregunta repetida (sin modelo)",
    "pantalla": "captura de pantalla",
    "privacidad": "ocultar datos",
    "envio": "envío a Orca",
    "lecturas": "lecturas del chat",
    "cerebro": "cerebro (envío + espera)",
}
HITOS = {
    "relleno": "relleno («mmm…»)",
    "primer_texto": "primer texto del bot",
    "primera_voz": "primera frase dicha",
    "fin": "pedido resuelto",
}


class Cronometro:
    """Los tiempos de un pedido. `inicio` es time.monotonic() del fin de la frase."""

    def __init__(self, inicio: float | None = None, silencio: float | None = None):
        self.inicio = time.monotonic() if inicio is None else inicio
        self.silencio = silencio  # el silencio que cerró esta frase, si no fue `silencio_fin_s` (corte rápido)
        self.etapas: dict[str, float] = {}
        self.hitos: dict[str, float] = {}
        self._lock = threading.Lock()
        self._en_cola = 0  # frases encargadas a la voz que todavía no sonaron
        self._informar = None

    def esperar_voz(self):
        """Para `voz.decir(…, al_empezar=…)`: la primera frase que suene marca «primera_voz»."""
        with self._lock:
            self._en_cola += 1

        def al_empezar(sono: bool = True) -> None:
            if sono:
                self.hito("primera_voz")
            with self._lock:
                self._en_cola -= 1
                listo = self._en_cola == 0 or "primera_voz" in self.hitos
                informar, self._informar = (self._informar, None) if listo else (None, self._informar)
            if informar:
                informar(self)

        return al_empezar

    def al_terminar(self, informar) -> None:
        """Llama a `informar(self)` ya, o cuando suene la primera frase si todavía espera turno."""
        with self._lock:
            if self._en_cola and "primera_voz" not in self.hitos:
                self._informar = informar
                return
        informar(self)

    @contextmanager
    def etapa(self, nombre: str) -> Iterator[None]:
        empieza = time.monotonic()
        try:
            yield
        finally:
            self.sumar(nombre, time.monotonic() - empieza)

    def sumar(self, nombre: str, segundos: float) -> None:
        self.etapas[nombre] = self.etapas.get(nombre, 0.0) + segundos

    def hito(self, nombre: str) -> None:
        """Solo cuenta la primera vez (la primera frase dicha, no la última)."""
        self.hitos.setdefault(nombre, max(0.0, time.monotonic() - self.inicio))


class Tiempos:
    """Junta los cronómetros: los muestra (con `mostrar`) y los guarda en `archivo` (si no es None)."""

    def __init__(self, archivo: Path | None, silencio_s: float, mostrar: bool = False):
        self._archivo, self._silencio_s, self._mostrar = archivo, silencio_s, mostrar
        self.medidos: list[dict] = []

    def informar(self, crono: Cronometro, tipo: str) -> dict:
        medida = medir(crono, tipo, self._silencio_s)
        self.medidos.append(medida)
        if self._mostrar:
            print(f"           [tiempos] {linea(medida)}", flush=True)
        if self._archivo is not None:
            try:
                self._archivo.parent.mkdir(parents=True, exist_ok=True)
                with self._archivo.open("a", encoding="utf-8") as archivo:
                    archivo.write(json.dumps(medida, ensure_ascii=False) + "\n")
            except OSError as error:
                print(f"[tiempos] no pude guardar: {error}", flush=True)
        return medida

    def resumen(self) -> str:
        return resumen(self.medidos)


def medir(crono: Cronometro, tipo: str, silencio_s: float) -> dict:
    if crono.silencio is not None:
        silencio_s = crono.silencio
    medida = {"hora": datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "silencio": silencio_s}
    medida |= {k: round(v, 3) for k, v in crono.etapas.items()}
    medida |= {k: round(v, 3) for k, v in crono.hitos.items()}
    if "fin" in crono.hitos:
        medida["total"] = round(silencio_s + crono.hitos["fin"], 3)  # desde que dejaste de hablar
    if "primera_voz" in crono.hitos:
        medida["hasta_oirla"] = round(silencio_s + crono.hitos["primera_voz"], 3)
    return medida


def linea(medida: dict) -> str:
    partes = [f"silencio {medida['silencio']:.2f}"]
    for clave, nombre in (ETAPAS | HITOS).items():
        if clave in medida and clave != "lecturas":
            partes.append(f"{nombre} {medida[clave]:.2f}")
    if "lecturas" in medida:
        partes.append(f"{medida['lecturas']:.0f} lecturas del chat")
    if "hasta_oirla" in medida:
        partes.append(f"HASTA OÍRLA {medida['hasta_oirla']:.2f} s")
    if "total" in medida:
        partes.append(f"TOTAL {medida['total']:.2f} s")
    return " · ".join(partes)


def leer(archivo: Path, ultimos: int = 200) -> list[dict]:
    if not archivo.is_file():
        return []
    medidas = []
    for texto in archivo.read_text(encoding="utf-8").splitlines()[-ultimos:]:
        try:
            medidas.append(json.loads(texto))
        except ValueError:
            continue
    return medidas


def resumen(medidas: list[dict]) -> str:
    """Mediana (y el peor caso) de cada etapa, separando lo que respondió al instante de lo que fue al cerebro."""
    if not medidas:
        return "Todavía no hay tiempos medidos: usalo un rato y volvé a mirar."
    grupos: dict[str, list[dict]] = {}
    for medida in medidas:
        grupos.setdefault("cerebro" if "cerebro" in medida else "al instante y avisos", []).append(medida)
    lineas = []
    for grupo, lista in grupos.items():
        lineas.append(f"{grupo} ({len(lista)} pedidos)         mediana    peor")
        for clave, nombre in ({"silencio": "silencio para cerrar la frase"} | ETAPAS | HITOS |
                              {"hasta_oirla": "HASTA OÍRLA (desde que callaste)", "total": "TOTAL (desde que callaste)"}).items():
            valores = [m[clave] for m in lista if clave in m]
            if valores:
                unidad = "" if clave == "lecturas" else " s"
                lineas.append(f"  {nombre:<34}{statistics.median(valores):7.2f}{unidad:<2}{max(valores):7.2f}{unidad}")
    return "\n".join(lineas)
