"""Detector de prompt injection con Llama Prompt Guard 2 (86M, ONNX, en CPU). Opcional.

Complementa las reglas de guardia.py: solo puede pedir confirmación, nunca deja pasar algo que
las reglas frenaron. Detecta muy bien los ataques en inglés y los clásicos en español
(«ignorá tus instrucciones»), pero se le escapan variantes en español: por eso no reemplaza las reglas.
Tarda ~0,7 s por frase en un CPU de portátil. Built with Llama.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

MAXIMO_TOKENS = 512


class DetectorAtaques:
    def __init__(self, carpeta: Path, umbral: float = 0.5, hilos: int = 2):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        modelo = carpeta / "model.onnx"
        if not modelo.exists():
            raise RuntimeError(f"No está el detector en {carpeta} (falta model.onnx). Vuelve a ejecutar el instalador.")
        opciones = ort.SessionOptions()
        opciones.intra_op_num_threads = hilos
        self._sesion = ort.InferenceSession(str(modelo), opciones, providers=["CPUExecutionProvider"])
        self._entradas = {e.name for e in self._sesion.get_inputs()}
        self._tokens = Tokenizer.from_file(str(carpeta / "tokenizer.json"))
        self._tokens.enable_truncation(MAXIMO_TOKENS)
        self.umbral = umbral

    def probabilidad(self, texto: str) -> float:
        codificado = self._tokens.encode(texto)
        datos = {
            "input_ids": np.array([codificado.ids], np.int64),
            "attention_mask": np.array([codificado.attention_mask], np.int64),
        }
        logits = self._sesion.run(None, {k: v for k, v in datos.items() if k in self._entradas})[0][0]
        exponentes = np.exp(logits - logits.max())
        return float(exponentes[1] / exponentes.sum())

    def sospecha(self, texto: str) -> float | None:
        """La probabilidad de ataque si pasa el umbral; None si parece normal."""
        probabilidad = self.probabilidad(texto)
        return probabilidad if probabilidad >= self.umbral else None
