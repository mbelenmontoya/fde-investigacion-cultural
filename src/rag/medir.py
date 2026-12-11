"""Medición top-k del RAG, comparando dos configuraciones de fragmentado.

Para cada configuración (tamaño y solapamiento del fragmento) ingesta los documentos,
corre las preguntas de prueba y mide si el documento correcto aparece entre los
primeros k resultados (recall@k). Reporta cuál configuración ganó.

Además chequea los permisos sobre las preguntas restringidas: un rol sin permiso no
debe recibir el documento esperado.

Correlo:        python src/rag/medir.py
Sin internet:   python src/rag/medir.py --offline
"""

import argparse
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from buscar import buscar  # noqa: E402
from ingesta import ingestar  # noqa: E402

PREGUNTAS = RAIZ / "preguntas.json"
SALIDA = RAIZ / "resultados" / "medicion_rag.md"

# Las dos configuraciones de fragmentado que compara la medición.
CONFIGS = [
    {"nombre": "grande", "tamano": 110, "solapamiento": 0.15},
    {"nombre": "chico", "tamano": 50, "solapamiento": 0.15},
]


def cargar_preguntas() -> list[dict]:
    return json.loads(PREGUNTAS.read_text(encoding="utf-8"))["preguntas"]


def _rank_esperado(resultados: list[dict], documento: str) -> int | None:
    """Posición (1-based) del documento esperado entre los resultados, o None."""
    for pos, r in enumerate(resultados, start=1):
        if r["documento"] == documento:
            return pos
    return None


def medir_config(config: dict, preguntas: list[dict], k: int, offline: bool) -> dict:
    coleccion, fragmentos = ingestar(
        tamano=config["tamano"], solapamiento=config["solapamiento"],
        offline=offline, nombre=f"medicion_{config['nombre']}")

    normales = [p for p in preguntas if p["tipo"] == "normal"]
    aciertos, suma_rr, detalle, suma_latencia = 0, 0.0, [], 0.0
    for p in normales:
        t0 = time.perf_counter()
        res = buscar(coleccion, p["pregunta"], p["rol"], k)
        suma_latencia += (time.perf_counter() - t0) * 1000  # ms
        rank = _rank_esperado(res, p["documento_esperado"])
        if rank:
            aciertos += 1
            suma_rr += 1 / rank
        detalle.append({"id": p["id"], "rank": rank})

    return {
        "nombre": config["nombre"],
        "tamano": config["tamano"],
        "solapamiento": config["solapamiento"],
        "fragmentos": len(fragmentos),
        "recall": aciertos / len(normales),
        "mrr": suma_rr / len(normales),
        "latencia_ms": suma_latencia / len(normales),
        "detalle": detalle,
        "total_normales": len(normales),
        "aciertos": aciertos,
    }


def chequear_permisos(preguntas: list[dict], k: int, offline: bool) -> list[dict]:
    """Para cada restringida: el rol sin permiso NO debe recibir el documento esperado."""
    coleccion, _ = ingestar(offline=offline, nombre="medicion_permisos")
    salida = []
    for p in [p for p in preguntas if p["tipo"] == "restringida"]:
        res = buscar(coleccion, p["pregunta"], p["rol"], k)
        docs = {r["documento"] for r in res}
        salida.append({
            "id": p["id"], "rol": p["rol"], "documento": p["documento_esperado"],
            "fuga": p["documento_esperado"] in docs, "recuperados": len(res),
        })
    return salida


def elegir_ganador(mediciones: list[dict]) -> dict:
    """Gana el de mayor recall@k; a igualdad, el de mejor MRR (el correcto más arriba)."""
    return max(mediciones, key=lambda m: (m["recall"], m["mrr"]))


def informe(mediciones: list[dict], permisos: list[dict], ganador: dict, k: int,
            offline: bool) -> str:
    emb = "offline (hashing, sin descarga)" if offline else "ChromaDB por defecto (semántico)"
    lineas = [
        f"# Medición RAG — top-{k}", "",
        f"Embedding: {emb}", "",
        "## Comparación de configuraciones de fragmentado", "",
        "| Config | Tamaño | Solapamiento | Fragmentos | Recall@%d | MRR | Latencia media (ms) |" % k,
        "|---|---|---|---|---|---|---|",
    ]
    for m in mediciones:
        lineas.append(f"| {m['nombre']} | {m['tamano']} palabras | "
                      f"{int(m['solapamiento']*100)}% | {m['fragmentos']} | "
                      f"{m['recall']*100:.0f}% ({m['aciertos']}/{m['total_normales']}) | "
                      f"{m['mrr']:.3f} | {m['latencia_ms']:.1f} |")
    lineas += ["", f"**Ganó la configuración `{ganador['nombre']}`** "
               f"(tamaño {ganador['tamano']} palabras, solapamiento "
               f"{int(ganador['solapamiento']*100)}%): recall@{k} = {ganador['recall']*100:.0f}%, "
               f"MRR = {ganador['mrr']:.3f}.", ""]

    # Tradeoff costo / latencia / calidad, con los números medidos (corrección de la PE2).
    grande = max(mediciones, key=lambda m: m["tamano"])
    chico = min(mediciones, key=lambda m: m["tamano"])
    lineas += [
        "## Costo, latencia y calidad", "",
        "- **Calidad (recall@%d, MRR):** mide si el documento correcto aparece, y qué tan "
        "arriba. Es el criterio que decide el ganador." % k,
        f"- **Costo del índice (fragmentos):** la config chica genera más fragmentos "
        f"({chico['fragmentos']} vs {grande['fragmentos']}). Más fragmentos = índice más "
        "grande, más vectores que embeber y guardar, y más candidatos a rankear por consulta.",
        f"- **Latencia:** recuperar tardó en promedio {chico['latencia_ms']:.1f} ms (chica) "
        f"vs {grande['latencia_ms']:.1f} ms (grande) por consulta; crece con la cantidad de "
        "fragmentos permitidos que BM25 tiene que rankear.",
        "- **Lectura:** si dos configs empatan en recall, conviene la de mejor MRR (el correcto "
        "más arriba) que además deje menos ruido en el prompt — menos fragmentos irrelevantes "
        "bajan los tokens de entrada del responder y su costo por respuesta. Fragmentos más "
        "chicos suben la precisión de la recuperación pero, si se cortan de más, parten una "
        "idea y hay que subir el top-k para recuperarla, lo que vuelve a subir tokens y costo.",
        "",
    ]

    lineas += ["## Permisos (preguntas restringidas)", "",
               "Un rol sin permiso no debe recibir el documento restringido.", "",
               "| Pregunta | Rol | Documento restringido | Fragmentos recuperados | ¿Fuga? |",
               "|---|---|---|---|---|"]
    for p in permisos:
        lineas.append(f"| {p['id']} | {p['rol']} | {p['documento']} | "
                      f"{p['recuperados']} | {'SÍ ⚠️' if p['fuga'] else 'No ✓'} |")
    fugas = sum(p["fuga"] for p in permisos)
    lineas += ["", f"Fugas detectadas: {fugas} de {len(permisos)}.", ""]
    return "\n".join(lineas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Medición top-k con dos configuraciones")
    parser.add_argument("--offline", action="store_true", help="embedding local sin descarga")
    parser.add_argument("--k", type=int, default=4, help="top-k a evaluar")
    args = parser.parse_args()

    preguntas = cargar_preguntas()
    mediciones = [medir_config(c, preguntas, args.k, args.offline) for c in CONFIGS]
    permisos = chequear_permisos(preguntas, args.k, args.offline)
    ganador = elegir_ganador(mediciones)

    texto = informe(mediciones, permisos, ganador, args.k, args.offline)
    print(texto)
    SALIDA.write_text(texto + "\n", encoding="utf-8")
    print(f"\n(Guardado en {SALIDA.relative_to(RAIZ)})")
