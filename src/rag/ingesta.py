"""Ingesta: un solo comando procesa los documentos y los guarda en ChromaDB.

Lee todos los documentos de documentos/, los parte en fragmentos y los guarda en una
colección de ChromaDB. Cada fragmento lleva como metadatos su documento, su sección y
un campo rol_<rol> por cada rol que puede leerlo (True/False). Ese campo es lo que
después permite filtrar por permiso ANTES de recuperar.

Un comando:   python src/rag/ingesta.py
Sin internet: python src/rag/ingesta.py --offline
"""

import argparse
import sys
from pathlib import Path

import chromadb

sys.path.insert(0, str(Path(__file__).resolve().parent))
from documentos import ROLES, construir_fragmentos  # noqa: E402
from embeddings import elegir_embedding  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent.parent
RUTA_CHROMA = RAIZ / ".chroma"
COLECCION = "investigacion_cultural"

# Configuración de fragmentado por defecto. La medición compara esta contra otra.
TAMANO = 110
SOLAPAMIENTO = 0.15


def _metadatos(fragmento: dict) -> dict:
    """documento + sección + un booleano por rol (True si ese rol puede leer el fragmento)."""
    meta = {"documento": fragmento["documento"], "seccion": fragmento["seccion"]}
    for rol in ROLES:
        meta[f"rol_{rol}"] = rol in fragmento["roles"]
    return meta


def ingestar(tamano: int = TAMANO, solapamiento: float = SOLAPAMIENTO,
             offline: bool | None = None, nombre: str = COLECCION,
             ruta: Path = RUTA_CHROMA):
    """Construye (o reconstruye) la colección y devuelve (colección, fragmentos)."""
    fragmentos = construir_fragmentos(tamano, solapamiento)
    cliente = chromadb.PersistentClient(path=str(ruta))
    try:
        cliente.delete_collection(nombre)  # reingesta limpia: sin duplicados
    except Exception:
        pass
    coleccion = cliente.create_collection(
        name=nombre,
        embedding_function=elegir_embedding(offline),
        metadata={"hnsw:space": "cosine"},
    )
    coleccion.add(
        ids=[f["id"] for f in fragmentos],
        documents=[f["texto"] for f in fragmentos],
        metadatas=[_metadatos(f) for f in fragmentos],
    )
    return coleccion, fragmentos


def abrir_coleccion(offline: bool | None = None, nombre: str = COLECCION,
                    ruta: Path = RUTA_CHROMA):
    """Abre una colección ya ingestada, con la misma función de embedding."""
    cliente = chromadb.PersistentClient(path=str(ruta))
    return cliente.get_collection(name=nombre, embedding_function=elegir_embedding(offline))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingesta de los documentos a ChromaDB")
    parser.add_argument("--offline", action="store_true",
                        help="embedding local sin descarga (para correr sin internet)")
    parser.add_argument("--tamano", type=int, default=TAMANO, help="palabras por fragmento")
    parser.add_argument("--solapamiento", type=float, default=SOLAPAMIENTO,
                        help="solapamiento entre fragmentos (0-1)")
    args = parser.parse_args()

    coleccion, fragmentos = ingestar(args.tamano, args.solapamiento, args.offline)

    print(f"Ingesta OK → colección '{COLECCION}' en {RUTA_CHROMA}")
    print(f"Fragmentos: {len(fragmentos)}  (tamaño {args.tamano} palabras, "
          f"solapamiento {int(args.solapamiento * 100)}%)")
    print(f"Embedding: {'offline (hashing, sin descarga)' if args.offline else 'ChromaDB por defecto'}")
    print("\nPor documento (fragmentos · roles que pueden leerlo):")
    por_doc: dict = {}
    for f in fragmentos:
        por_doc.setdefault(f["documento"], {"n": 0, "roles": f["roles"]})
        por_doc[f["documento"]]["n"] += 1
    for doc, d in por_doc.items():
        print(f"  - {doc}: {d['n']} frag · {', '.join(d['roles'])}")
