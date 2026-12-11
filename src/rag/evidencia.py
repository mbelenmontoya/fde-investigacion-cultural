"""Evidencia de búsqueda híbrida: consultas donde la híbrida acierta y la solo-vectorial falla.

Corre cada consulta de prueba con búsqueda híbrida y con búsqueda solo vectorial, y
muestra en qué posición aparece el documento esperado en cada una. Son los casos del
criterio "búsqueda híbrida con evidencia" de la Pre-Entrega 3: códigos de producto o
nombres exactos, donde BM25 encuentra la coincidencia literal y el embedding semántico
por sí solo no.

Importante: con --offline el embedding es lexical, así que la vectorial también acierta.
La evidencia para el PDF se genera SIN --offline (embedding real de ChromaDB).

    python src/rag/evidencia.py           # evidencia real (necesita internet)
    python src/rag/evidencia.py --offline # solo para probar el flujo
"""

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
SALIDA = RAIZ / "resultados" / "evidencia_hibrida.md"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from buscar import buscar, buscar_solo_vectorial  # noqa: E402
from ingesta import ingestar  # noqa: E402

# Consultas con token exacto y el documento que debería aparecer. Rol: cliente_hara.
CONSULTAS = [
    {"consulta": "HARA-BIENESTAR-2026", "rol": "cliente_hara",
     "esperado": "Perfil de marca — Hara Vital", "clase": "código de campaña"},
    {"consulta": "Raíz Calma", "rol": "cliente_hara",
     "esperado": "Perfil de marca — Hara Vital", "clase": "nombre de producto"},
    {"consulta": "Fiesta Nacional del Sol", "rol": "cliente_hara",
     "esperado": "Calendario de efemérides — Argentina 2026", "clase": "nombre propio exacto"},
]


def _rank(resultados, documento):
    for pos, r in enumerate(resultados, start=1):
        if r["documento"] == documento:
            return pos
    return None


def generar(offline: bool, k: int = 4) -> str:
    coleccion, _ = ingestar(offline=offline, nombre="evidencia")
    emb = "offline (hashing)" if offline else "ChromaDB por defecto (semántico)"
    filas = []
    for c in CONSULTAS:
        hib = _rank(buscar(coleccion, c["consulta"], c["rol"], k), c["esperado"])
        vec = _rank(buscar_solo_vectorial(coleccion, c["consulta"], c["rol"], k), c["esperado"])
        filas.append((c, hib, vec))

    lineas = [f"# Evidencia de búsqueda híbrida (top-{k})", "",
              f"Embedding: {emb}", "",
              "Posición del documento esperado en cada búsqueda (— = no aparece en el top-k).", "",
              "| Consulta | Clase | Esperado | Híbrida | Solo vectorial | Híbrida gana |",
              "|---|---|---|---|---|---|"]
    for c, hib, vec in filas:
        gana = "sí ✓" if (hib is not None and (vec is None or hib < vec)) else "no"
        lineas.append(f"| `{c['consulta']}` | {c['clase']} | {c['esperado']} | "
                      f"{hib if hib else '—'} | {vec if vec else '—'} | {gana} |")
    if offline:
        lineas += ["", "> Nota: con el embedding offline (lexical) la vectorial también acierta. "
                   "Para la evidencia del PDF corré `python src/rag/evidencia.py` (sin --offline)."]
    return "\n".join(lineas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evidencia híbrida vs solo-vectorial")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--k", type=int, default=4)
    args = parser.parse_args()
    texto = generar(args.offline, args.k)
    print(texto)
    SALIDA.write_text(texto + "\n", encoding="utf-8")
    print(f"\n(Guardado en {SALIDA.relative_to(RAIZ)})")
