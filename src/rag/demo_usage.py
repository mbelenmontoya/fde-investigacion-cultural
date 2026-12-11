"""Evidencia del origen de los tokens: muestra el objeto `usage` crudo del proveedor.

Responde a la corrección de la PE2 ("mostrá un ejemplo del objeto usage del proveedor
para respaldar el origen de los tokens registrados"). Hace una llamada real al modelo
—la misma que usa el responder— y muestra el objeto `usage` tal cual lo devuelve el SDK,
al lado de los tokens que el motor lee de él.

Necesita una API key en .env. Elegí el proveedor con --proveedor (por defecto, config.toml).

    python src/rag/demo_usage.py
    python src/rag/demo_usage.py --proveedor google
"""

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src" / "rag"))

from proveedores import PROVEEDORES, llamar_modelo_detallado, proveedor_activo  # noqa: E402
from responder import armar_prompt  # noqa: E402

# Un contexto mínimo, del mismo formato que arma el responder.
CONTEXTO = [{"documento": "Perfil de marca — Hara Vital", "seccion": "Tono y voz",
             "texto": "El tono de Hara es cálido, cercano y sereno, enfocado en el autocuidado."}]
CONSULTA = "¿Cuál es el tono de voz de Hara?"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mostrar el objeto usage del proveedor")
    parser.add_argument("--proveedor", choices=PROVEEDORES)
    args = parser.parse_args()
    proveedor = proveedor_activo(args.proveedor)

    sistema = armar_prompt(CONTEXTO)
    mensajes = [{"role": "user", "content": CONSULTA}]
    texto, tokens_entrada, tokens_salida, usage = llamar_modelo_detallado(sistema, mensajes, proveedor)

    print(f"Proveedor: {proveedor}")
    print("\n--- Objeto `usage` crudo, tal como lo devuelve el SDK ---")
    print(repr(usage))
    print("\n--- Tokens que el motor registra (leídos de ese objeto) ---")
    print(f"tokens_entrada = {tokens_entrada}")
    print(f"tokens_salida  = {tokens_salida}")
    print("\n(OpenAI/Groq: prompt_tokens/completion_tokens · Anthropic: input_tokens/output_tokens · "
          "Google: usage_metadata.prompt_token_count + candidates/thoughts)")
