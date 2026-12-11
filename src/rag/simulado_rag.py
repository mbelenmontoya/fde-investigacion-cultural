"""Modelo simulado para el responder, sin API key.

Imita a un LLM razonable para RAG: responde SOLO con los fragmentos del contexto,
cita el documento de origen y, si la pregunta no tiene respuesta en el contexto,
devuelve requiere_humano = true. No reemplaza al modelo real; sirve para demostrar y
testear el flujo sin internet ni clave.
"""

import json
import re

_PALABRA = re.compile(r"[\wáéíóúüñ]+", re.UNICODE)
_VACIAS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al", "a",
    "en", "y", "o", "que", "cual", "cuales", "como", "cuando", "cuanto", "es", "son",
    "se", "su", "sus", "por", "para", "con", "sin", "lo", "le", "les", "mi", "tu",
    "the", "of", "and", "cada", "qué", "cuál", "cómo", "cuándo", "hay",
}


def _tokens(texto: str) -> set[str]:
    return {t for t in _PALABRA.findall(texto.lower()) if len(t) > 2 and t not in _VACIAS}


def _fragmentos_del_prompt(sistema: str) -> list[tuple[str, str]]:
    """Recupera (documento, texto) de cada fragmento incrustado en el prompt de sistema."""
    frags = []
    patron = re.compile(r"\[\d+\] documento: (.+?) \| sección: .+?\n(.*?)(?=\n\n\[\d+\] documento:|\Z)",
                        re.DOTALL)
    for doc, texto in patron.findall(sistema):
        frags.append((doc.strip(), texto.strip()))
    return frags


def _mejor_oracion(texto: str, consulta: set[str]) -> str:
    oraciones = re.split(r"(?<=[.!?])\s+", texto)
    return max(oraciones, key=lambda o: len(_tokens(o) & consulta), default=texto)


def simulado_rag(sistema: str, mensajes: list[dict], proveedor: str) -> tuple[str, int, int]:
    consulta = _tokens(mensajes[-1]["content"])
    fragmentos = _fragmentos_del_prompt(sistema)

    puntuados = [(doc, texto, len(_tokens(texto) & consulta)) for doc, texto in fragmentos]
    puntuados.sort(key=lambda x: x[2], reverse=True)

    # Si ningún fragmento comparte términos con la pregunta, no hay evidencia suficiente.
    if not puntuados or puntuados[0][2] == 0:
        salida = {"respuesta": None, "fuentes": [], "requiere_humano": True, "confianza": 0.2}
    else:
        doc, texto, mejor = puntuados[0]
        fuentes = list(dict.fromkeys(d for d, _, p in puntuados if p > 0))[:2]
        salida = {
            "respuesta": _mejor_oracion(texto, consulta),
            "fuentes": fuentes,
            "requiere_humano": False,
            "confianza": round(min(0.95, 0.55 + 0.1 * mejor), 2),
        }
    texto_json = json.dumps(salida, ensure_ascii=False)
    # tokens de entrada/salida aproximados (el simulado no llama a ninguna API)
    return texto_json, len(sistema) // 4, len(texto_json) // 4
