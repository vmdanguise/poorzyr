"""Mejora 21: frases de relleno mientras el bot piensa («a ver…», «dejame pensar»), para que la espera no sea muda.

Solo cuando el pedido va al cerebro y la respuesta se dice aquí. Si a los `primero_s` todavía no sonó nada
de la respuesta, dice una frase corta; si a los `segundo_s` sigue sin haber nada, una de «ya casi».
En cuanto llega la primera frase real (o la callan con «para») ya no dice más. Nunca repite las últimas usadas.
"""

from __future__ import annotations

import random
import threading
from collections import deque

FRASES = (
    "A ver…", "Mmm…", "Ajá…", "Eh… a ver.", "Bueno…", "Dale.", "Okey…", "Sí, sí…",
    "Dejame pensar.", "Dame un segundito.", "Dame un ratito.", "Un momento…", "Estoy pensando…",
    "Pará que lo pienso.", "Esperá que lo veo.",
    "Estoy analizando…", "Lo estoy revisando.", "Dejame ver bien.", "Lo estoy buscando.", "Ya lo estoy mirando.",
    "Entiendo lo que planteás.", "Buena pregunta.", "Ah, interesante.", "Te entiendo.", "Ya veo por dónde vas.",
    "Claro…",
)
TARDANDO = (
    "Ya casi lo tengo.", "Un poquito más…", "Esto me lleva un toque más.", "Sigo con eso, ya te digo.",
    "Ahí va, ya casi.",
)


class Relleno:
    """`decir(frase)` hace sonar la frase (en la cola de la voz, para no pisarse con la respuesta)."""

    def __init__(self, decir, primero_s: float = 1.0, segundo_s: float = 8.0,
                 frases: tuple[str, ...] = FRASES, tardando: tuple[str, ...] = TARDANDO, azar: random.Random | None = None):
        self._decir = decir
        self.primero_s, self.segundo_s = primero_s, segundo_s
        self._frases, self._tardando = tuple(frases) or FRASES, tuple(tardando)
        self._azar = azar or random.Random()
        self._recientes: deque[str] = deque(maxlen=max(1, min(8, len(self._frases) // 2)))
        self._lock = threading.Lock()
        self._parar: threading.Event | None = None

    def empezar(self) -> None:
        """Arranca la espera de un pedido nuevo (corta la del anterior, si quedó alguna)."""
        self.parar()
        parar = threading.Event()
        with self._lock:
            self._parar = parar
        threading.Thread(target=self._esperar, args=(parar,), name="relleno", daemon=True).start()

    def parar(self) -> None:
        """Llegó la respuesta, la callaron o terminó el pedido: no se dice más relleno."""
        with self._lock:
            parar, self._parar = self._parar, None
        if parar is not None:
            parar.set()

    def _esperar(self, parar: threading.Event) -> None:
        if parar.wait(self.primero_s) or not self._decir_si_sigue(parar, self._elegir(self._frases)):
            return
        if self._tardando and self.segundo_s > self.primero_s and not parar.wait(self.segundo_s - self.primero_s):
            self._decir_si_sigue(parar, self._elegir(self._tardando))

    def _decir_si_sigue(self, parar: threading.Event, frase: str) -> bool:
        with self._lock:  # con el lock: parar() no puede colarse entre la revisión y el encargo a la voz
            if parar.is_set():
                return False
            self._decir(frase)
        return True

    def _elegir(self, opciones: tuple[str, ...]) -> str:
        libres = [f for f in opciones if f not in self._recientes] or list(opciones)
        frase = self._azar.choice(libres)
        self._recientes.append(frase)
        return frase
