"""Evidencia de búsqueda híbrida: consultas donde la híbrida acierta y la solo-vectorial falla.

El criterio de la PE3 pide mostrar al menos 2 consultas (un código de producto o un
nombre exacto) donde la búsqueda híbrida acierta y la solo vectorial falla. El caso
clásico (Módulo 3) son identificadores casi idénticos: para un embedding semántico
`RC-0073`, `RC-0037` y `RH-0073` quedan casi en el mismo punto, así que la vectorial
puede traer el equivocado; BM25 encuentra la coincidencia literal exacta.

Se mide a nivel FRAGMENTO: la posición del fragmento que contiene el token exacto en
cada búsqueda. Si la híbrida lo pone más arriba que la solo vectorial (o la vectorial
no lo trae), la híbrida gana.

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

# Consultas de token exacto. Rol: cliente_hara. `token` es la cadena literal que
# identifica al fragmento correcto. Cada código vive diluido en prosa de bienestar y
# compite contra un chunk "Índice de referencias" denso en códigos (INV-0071, INV-0072…):
# para el embedding ese índice queda más cerca de un código suelto, así que la vectorial
# suele traerlo a él (que NO tiene el código exacto) y la híbrida corrige con BM25. Cada
# producto usa un prefijo distinto para que BM25 solo premie al chunk del código exacto.
CONSULTAS = [
    {"consulta": "RC-7310", "token": "RC-7310", "rol": "cliente_hara",
     "clase": "código de producto (distractor: índice de códigos INV-00xx)"},
    {"consulta": "SV-3705", "token": "SV-3705", "rol": "cliente_hara",
     "clase": "código de producto (distractor: índice de códigos INV-00xx)"},
    {"consulta": "HN-9920", "token": "HN-9920", "rol": "cliente_hara",
     "clase": "código de producto (distractor: índice de códigos INV-00xx)"},
]


def _rank_token(resultados: list[dict], token: str) -> int | None:
    """Posición (1-based) del primer fragmento cuyo texto contiene el token exacto."""
    t = token.lower()
    for pos, r in enumerate(resultados, start=1):
        if t in r["texto"].lower():
            return pos
    return None


def generar(offline: bool, k: int = 5) -> str:
    coleccion, _ = ingestar(offline=offline, nombre="evidencia")
    emb = "offline (hashing)" if offline else "ChromaDB por defecto (semántico)"
    filas = []
    for c in CONSULTAS:
        hib = _rank_token(buscar(coleccion, c["consulta"], c["rol"], k), c["token"])
        vec = _rank_token(buscar_solo_vectorial(coleccion, c["consulta"], c["rol"], k), c["token"])
        # La híbrida gana si deja el fragmento correcto más arriba, o si la vectorial no lo trae.
        gana = hib is not None and (vec is None or hib < vec)
        filas.append((c, hib, vec, gana))

    lineas = [f"# Evidencia de búsqueda híbrida (top-{k})", "",
              f"Embedding: {emb}", "",
              "Posición del fragmento que contiene el token exacto en cada búsqueda "
              "(— = no aparece en el top-k).", "",
              "| Consulta | Clase | Híbrida | Solo vectorial | Híbrida gana |",
              "|---|---|---|---|---|"]
    for c, hib, vec, gana in filas:
        lineas.append(f"| `{c['consulta']}` | {c['clase']} | {hib if hib else '—'} | "
                      f"{vec if vec else '—'} | {'sí ✓' if gana else 'no'} |")
    ganadas = sum(1 for *_, g in filas if g)
    lineas += ["", f"Consultas donde la híbrida le gana a la solo vectorial: {ganadas} de {len(filas)}."]
    if offline:
        lineas += ["", "> Nota: con el embedding offline (lexical) la vectorial también acierta. "
                   "Para la evidencia del PDF corré `python src/rag/evidencia.py` (sin --offline)."]
    return "\n".join(lineas)


def depurar(offline: bool, k: int = 5):
    """Imprime el top-k de cada búsqueda por consulta, para ver qué rankea la vectorial."""
    coleccion, _ = ingestar(offline=offline, nombre="evidencia")
    for c in CONSULTAS:
        print(f"\n### Consulta: {c['consulta']}  (token esperado: {c['token']})")
        for etiqueta, fn in [("HÍBRIDA", buscar), ("SOLO VECTORIAL", buscar_solo_vectorial)]:
            print(f"  {etiqueta}:")
            for pos, r in enumerate(fn(coleccion, c["consulta"], c["rol"], k), start=1):
                tiene = "★" if c["token"].lower() in r["texto"].lower() else " "
                print(f"   {pos}. {tiene} {r['documento']} :: {r['seccion']}  (puntaje {r['puntaje']})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evidencia híbrida vs solo-vectorial")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--debug", action="store_true", help="muestra el top-k de cada búsqueda")
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    if args.debug:
        depurar(args.offline, args.k)
    else:
        texto = generar(args.offline, args.k)
        print(texto)
        SALIDA.write_text(texto + "\n", encoding="utf-8")
        print(f"\n(Guardado en {SALIDA.relative_to(RAIZ)})")
