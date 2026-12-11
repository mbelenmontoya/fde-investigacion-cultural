"""Función de embedding para el RAG, enchufable.

Por defecto usa el modelo local de ChromaDB (all-MiniLM-L6-v2, se descarga la primera
vez, necesita internet). Es el que corre en tu máquina y el que genera la evidencia real.

El modo offline usa un embedding local por hashing de palabras, sin descargar nada.
Sirve para correr los tests y la medición en entornos sin internet; no reemplaza al
modelo real para la evidencia del PDF.

Elegí con:  --offline   (o la variable RAG_EMBEDDING=offline)
"""

import hashlib
import math
import os
import re

from chromadb.api.types import Documents, EmbeddingFunction, Embeddings

DIM_OFFLINE = 256
_PALABRA = re.compile(r"[\wáéíóúüñ]+", re.UNICODE)


def _tokens(texto: str) -> list[str]:
    return _PALABRA.findall(texto.lower())


class EmbeddingLocalOffline(EmbeddingFunction):
    """Embedding determinístico sin descarga: unigramas y bigramas hasheados a un vector.

    Captura solapamiento léxico y de pares de palabras, normalizado a norma 1. No es un
    modelo semántico entrenado; es suficiente para verificar el pipeline sin internet.
    """

    def __init__(self, dim: int = DIM_OFFLINE):
        self.dim = dim

    def _vector(self, texto: str) -> list[float]:
        vec = [0.0] * self.dim
        toks = _tokens(texto)
        grams = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
        for g in grams:
            h = int(hashlib.md5(g.encode("utf-8")).hexdigest(), 16)
            vec[h % self.dim] += 1.0 if h & 1 else -1.0
        norma = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norma for x in vec]

    # ChromaDB llama a la función con una lista de textos y espera una lista de vectores.
    def __call__(self, input: Documents) -> Embeddings:
        return [self._vector(t) for t in input]

    # ChromaDB >=0.5 pide estos métodos en las funciones de embedding propias.
    @staticmethod
    def name() -> str:
        return "offline-hashing"

    @staticmethod
    def build_from_config(config):
        return EmbeddingLocalOffline()

    def get_config(self) -> dict:
        return {"dim": self.dim}


def embedding_por_defecto():
    """Modelo local de ChromaDB (all-MiniLM-L6-v2). Necesita internet la primera vez."""
    from chromadb.utils import embedding_functions
    return embedding_functions.DefaultEmbeddingFunction()


def elegir_embedding(offline: bool | None = None):
    """offline=True fuerza el embedding sin descarga; por defecto, el real de ChromaDB."""
    if offline is None:
        offline = os.getenv("RAG_EMBEDDING", "").lower() == "offline"
    return EmbeddingLocalOffline() if offline else embedding_por_defecto()
