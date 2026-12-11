"""Búsqueda híbrida con permisos: vectorial + BM25, fusionadas con RRF.

La regla de oro (Módulo 3): el filtro por rol se aplica EN la consulta a la base, no
después de recuperar. Tanto la búsqueda vectorial como la léxica parten de los
fragmentos que el rol puede leer; un fragmento prohibido nunca entra al ranking ni,
por lo tanto, al prompt que después se le manda al modelo.

- Vectorial: ChromaDB con where={rol_<usuario>: True}.
- Léxica: se traen SOLO los fragmentos permitidos y recién ahí se rankean con BM25.
- Fusión: Reciprocal Rank Fusion (RRF), sin normalizar puntajes.
"""

import re
import sys
from pathlib import Path

from rank_bm25 import BM25Okapi

sys.path.insert(0, str(Path(__file__).resolve().parent))
from documentos import ROLES  # noqa: E402

K_RRF = 60          # constante de RRF: suaviza la ventaja de los primeros puestos
K_CANDIDATOS = 10   # cuántos trae cada búsqueda antes de fusionar
_PALABRA = re.compile(r"[\wáéíóúüñ]+", re.UNICODE)


def _tokens(texto: str) -> list[str]:
    return _PALABRA.findall(texto.lower())


def _filtro_rol(usuario: str) -> dict:
    """where de ChromaDB: solo fragmentos que este rol puede leer."""
    return {f"rol_{usuario}": True}


def _permitidos(coleccion, usuario: str) -> dict:
    """Trae TODOS los fragmentos que el rol puede leer (para la parte léxica)."""
    return coleccion.get(where=_filtro_rol(usuario), include=["documents", "metadatas"])


def buscar_vectorial(coleccion, consulta: str, usuario: str, k: int = K_CANDIDATOS) -> list[str]:
    """Devuelve ids de fragmentos por cercanía semántica, ya filtrados por rol."""
    res = coleccion.query(query_texts=[consulta], n_results=k, where=_filtro_rol(usuario))
    return res["ids"][0] if res["ids"] else []


def buscar_lexica(coleccion, consulta: str, usuario: str, k: int = K_CANDIDATOS) -> list[str]:
    """BM25 sobre los fragmentos permitidos. Primero filtra por rol, después rankea."""
    permitidos = _permitidos(coleccion, usuario)
    ids, textos = permitidos["ids"], permitidos["documents"]
    if not ids:
        return []
    bm25 = BM25Okapi([_tokens(t) for t in textos])
    puntajes = bm25.get_scores(_tokens(consulta))
    orden = sorted(range(len(ids)), key=lambda i: puntajes[i], reverse=True)
    return [ids[i] for i in orden[:k] if puntajes[i] > 0]


def _rrf(listas: list[list[str]], k_rrf: int = K_RRF) -> dict[str, float]:
    """Reciprocal Rank Fusion: suma 1/(k + posición) por cada lista donde aparece el id."""
    puntajes: dict[str, float] = {}
    for lista in listas:
        for posicion, id_ in enumerate(lista, start=1):
            puntajes[id_] = puntajes.get(id_, 0.0) + 1.0 / (k_rrf + posicion)
    return puntajes


def _detalle(coleccion, ids: list[str], puntajes: dict[str, float]) -> list[dict]:
    """Arma los resultados finales con documento, sección, texto y puntaje de fusión."""
    if not ids:
        return []
    datos = coleccion.get(ids=ids, include=["documents", "metadatas"])
    por_id = {i: (d, m) for i, d, m in zip(datos["ids"], datos["documents"], datos["metadatas"])}
    salida = []
    for id_ in ids:
        doc, meta = por_id[id_]
        salida.append({
            "fragmento_id": id_,
            "documento": meta["documento"],
            "seccion": meta["seccion"],
            "texto": doc,
            "puntaje": round(puntajes[id_], 5),
        })
    return salida


def buscar(coleccion, consulta: str, usuario: str, k: int = 4,
           candidatos: int = K_CANDIDATOS) -> list[dict]:
    """Búsqueda híbrida con permisos. Devuelve hasta k fragmentos, el mejor primero.

    Cada resultado: {fragmento_id, documento, seccion, texto, puntaje}.
    """
    if usuario not in ROLES:
        return []  # rol desconocido = sin acceso a nada (opción segura)
    vec = buscar_vectorial(coleccion, consulta, usuario, candidatos)
    lex = buscar_lexica(coleccion, consulta, usuario, candidatos)
    puntajes = _rrf([vec, lex])
    ids_ordenados = sorted(puntajes, key=lambda i: puntajes[i], reverse=True)[:k]
    return _detalle(coleccion, ids_ordenados, puntajes)


def buscar_solo_vectorial(coleccion, consulta: str, usuario: str, k: int = 4) -> list[dict]:
    """Solo búsqueda vectorial, para comparar contra la híbrida en la evidencia del PDF."""
    if usuario not in ROLES:
        return []
    ids = buscar_vectorial(coleccion, consulta, usuario, k)
    puntajes = {id_: 1.0 / (K_RRF + pos) for pos, id_ in enumerate(ids, start=1)}
    return _detalle(coleccion, ids, puntajes)
