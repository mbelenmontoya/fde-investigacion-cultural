"""Respuesta con fuentes: genera la respuesta SOLO con lo recuperado y cita el origen.

Flujo:
1. Busca de forma híbrida y con permisos (buscar.py): el contexto ya viene filtrado
   por el rol, así que un documento prohibido nunca entra al prompt.
2. Si no hay fragmentos, devuelve requiere_humano = true SIN llamar al modelo.
3. Si hay, arma el prompt con esos fragmentos, llama al modelo (reusa el motor de la
   PE2) y valida la salida con Pydantic.
4. Nunca cita un documento que no esté entre los recuperados.

Correlo:        python src/rag/responder.py "¿cuál es el tono de Hara?" --usuario cliente_hara
Sin API key:    python src/rag/responder.py "..." --usuario cliente_hara --simulado
"""

import argparse
import json
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src" / "rag"))

from buscar import buscar  # noqa: E402
from configuracion import CONFIG  # noqa: E402
from ingesta import abrir_coleccion  # noqa: E402
from motor import calcular_costo  # noqa: E402  (reusa la medición de costo de la PE2)
from proveedores import PROVEEDORES, clasificar_error, llamar_modelo, proveedor_activo  # noqa: E402

PROMPT_RAG = RAIZ / "prompts" / "rag_sistema_v1.txt"


class RespuestaRAG(BaseModel):
    """Lo que el motor devuelve al responder una consulta sobre los documentos."""
    model_config = {"extra": "forbid"}

    respuesta: str | None = Field(default=None)
    fuentes: list[str] = Field(default_factory=list)
    requiere_humano: bool = False
    confianza: float = Field(ge=0, le=1, default=0.0)


def _formatear_contexto(fragmentos: list[dict]) -> str:
    return "\n\n".join(
        f"[{i}] documento: {f['documento']} | sección: {f['seccion']}\n{f['texto']}"
        for i, f in enumerate(fragmentos, start=1)
    )


def armar_prompt(fragmentos: list[dict]) -> str:
    plantilla = PROMPT_RAG.read_text(encoding="utf-8")
    esquema = json.dumps(RespuestaRAG.model_json_schema(), ensure_ascii=False, indent=2)
    return (plantilla
            .replace("{esquema_json}", esquema)
            .replace("{contexto}", _formatear_contexto(fragmentos)))


def _solo_fuentes_recuperadas(salida: RespuestaRAG, fragmentos: list[dict]) -> RespuestaRAG:
    """Descarta cualquier fuente citada que no esté entre los documentos recuperados."""
    recuperados = {f["documento"] for f in fragmentos}
    salida.fuentes = [d for d in salida.fuentes if d in recuperados]
    return salida


def responder(consulta: str, usuario: str, coleccion=None, k: int = 4,
              proveedor: str | None = None, llamar=None,
              offline: bool | None = None) -> dict:
    """Devuelve {ok, requiere_humano, respuesta, fuentes, confianza, fragmentos, ...}."""
    if coleccion is None:
        coleccion = abrir_coleccion(offline)
    proveedor = proveedor_activo(proveedor)

    fragmentos = buscar(coleccion, consulta, usuario, k)
    usados = [{"documento": f["documento"], "seccion": f["seccion"],
               "fragmento_id": f["fragmento_id"]} for f in fragmentos]

    # Sin evidencia recuperada: se deriva a un humano sin gastar tokens.
    if not fragmentos:
        return {"ok": True, "usuario": usuario, "requiere_humano": True,
                "respuesta": None, "fuentes": [], "confianza": 0.0,
                "motivo": "sin evidencia recuperada para este rol", "fragmentos": []}

    sistema = armar_prompt(fragmentos)
    mensajes = [{"role": "user", "content": consulta}]
    llamar = llamar or llamar_modelo

    inicio = time.perf_counter()
    try:
        texto, tokens_entrada, tokens_salida = llamar(sistema, mensajes, proveedor)
    except Exception as error:
        etapa, problema = clasificar_error(error)
        return {"ok": False, "usuario": usuario, "etapa": etapa,
                "errores": [{"campo": "api", "problema": problema}], "fragmentos": usados}
    latencia_ms = int((time.perf_counter() - inicio) * 1000)
    costo_usd = calcular_costo(tokens_entrada, tokens_salida, proveedor) if proveedor in PROVEEDORES else 0

    inicio, fin = texto.find("{"), texto.rfind("}")
    crudo = texto[inicio:fin + 1] if inicio != -1 and fin > inicio else texto
    try:
        salida = RespuestaRAG.model_validate_json(crudo)
    except ValidationError as error:
        return {"ok": False, "usuario": usuario, "etapa": "VALIDACION_SALIDA",
                "errores": [{"campo": ".".join(str(p) for p in e["loc"]), "problema": e["msg"]}
                            for e in error.errors()], "fragmentos": usados}

    salida = _solo_fuentes_recuperadas(salida, fragmentos)
    return {"ok": True, "usuario": usuario, "requiere_humano": salida.requiere_humano,
            "respuesta": salida.respuesta, "fuentes": salida.fuentes,
            "confianza": salida.confianza, "fragmentos": usados,
            "tokens_entrada": tokens_entrada, "tokens_salida": tokens_salida,
            "costo_usd": costo_usd, "latencia_ms": latencia_ms,
            "proveedor": proveedor, "modelo": CONFIG["proveedores"].get(proveedor, {}).get("modelo")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Responder una consulta con fuentes")
    parser.add_argument("consulta")
    parser.add_argument("--usuario", default="cliente_hara",
                        help="rol: operadora, cliente_hara o cliente_bechus")
    parser.add_argument("--proveedor", choices=PROVEEDORES)
    parser.add_argument("--simulado", action="store_true", help="sin API key, modelo simulado")
    parser.add_argument("--offline", action="store_true", help="embedding local sin descarga")
    args = parser.parse_args()

    llamar = None
    if args.simulado:
        from simulado_rag import simulado_rag
        llamar = simulado_rag

    resultado = responder(args.consulta, args.usuario, proveedor=args.proveedor,
                          llamar=llamar, offline=args.offline or args.simulado)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
