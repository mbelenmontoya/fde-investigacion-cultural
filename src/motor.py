"""Motor LLM base de la investigacion cultural (Preentrega 2).

Recibe un pedido (marca, periodo, zona), lo valida, se lo pasa a un modelo real
(OpenAI, Anthropic, Google o Groq) y devuelve un resumen cultural validado con Pydantic,
junto con tokens, costo y latencia.

Correlo con:  python src/motor.py
Otro proveedor: python src/motor.py --proveedor google
"""

import argparse
import json
import logging
import time

from pydantic import ValidationError

from configuracion import CONFIG, RAIZ
from contratos import Entrada, Salida
from proveedores import (
    PROVEEDORES,
    clasificar_error,
    datos_proveedor,
    falta_clave,
    llamar_modelo,
    proveedor_activo,
)

logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
log = logging.getLogger("motor")


# --- 1. Prompt: vive en un archivo aparte, no dentro de la funcion ----------
def armar_prompt_sistema() -> str:
    plantilla = (RAIZ / CONFIG["prompt"]["archivo"]).read_text(encoding="utf-8")
    esquema = json.dumps(Salida.model_json_schema(), ensure_ascii=False, indent=2)
    return plantilla.replace("{esquema_json}", esquema)


# --- 2. Medicion y errores ---------------------------------------------------
def calcular_costo(tokens_entrada: int, tokens_salida: int, proveedor: str) -> float:
    """Usa la tarifa paga del modelo. En un plan gratuito es lo que costaria pagando."""
    datos = datos_proveedor(proveedor)
    costo = (
        tokens_entrada / 1_000_000 * datos["precio_entrada"]
        + tokens_salida / 1_000_000 * datos["precio_salida"]
    )
    return round(costo, 6)


def describir_errores(error: ValidationError) -> list[dict]:
    """Convierte un ValidationError en una lista simple: que campo y por que."""
    return [
        {
            "campo": ".".join(str(parte) for parte in e["loc"]) or "(respuesta completa)",
            "problema": e["msg"],
        }
        for e in error.errors()
    ]


def extraer_json(texto: str) -> str:
    """Si el modelo envuelve el JSON en ```json ... ```, nos quedamos con el objeto."""
    inicio, fin = texto.find("{"), texto.rfind("}")
    return texto[inicio:fin + 1] if inicio != -1 and fin > inicio else texto


def armar_resultado(ok, etapa, proveedor, intentos, tokens_entrada, tokens_salida,
                    inicio, **datos):
    """Toda respuesta del motor, exitosa o no, lleva la misma medicion."""
    conocido = proveedor in PROVEEDORES
    return {
        "ok": ok,
        "etapa": etapa,
        **datos,
        "intentos": intentos,
        "tokens_entrada": tokens_entrada,
        "tokens_salida": tokens_salida,
        "costo_usd": calcular_costo(tokens_entrada, tokens_salida, proveedor) if conocido else 0,
        "latencia_ms": int((time.perf_counter() - inicio) * 1000),
        "proveedor": proveedor,
        "modelo": datos_proveedor(proveedor)["modelo"] if conocido else None,
        "plan": datos_proveedor(proveedor)["plan"] if conocido else None,
        "version_prompt": CONFIG["prompt"]["version"],
    }


# --- 3. El motor -------------------------------------------------------------
def procesar(datos: dict, proveedor: str | None = None, llamar=None) -> dict:
    """llamar sirve para las pruebas: les pasamos un modelo simulado y no se usa ninguna API."""
    inicio = time.perf_counter()
    proveedor = proveedor_activo(proveedor)
    tokens_entrada = tokens_salida = 0
    intentos = 0

    # Etapa 1: validar la entrada ANTES de gastar tokens.
    try:
        entrada = Entrada(**datos)
    except ValidationError as error:
        log.warning("Entrada invalida: %s", describir_errores(error))
        return armar_resultado(False, "VALIDACION_ENTRADA", proveedor, 0, 0, 0, inicio,
                               errores=describir_errores(error))

    # El periodo viaja por contexto a la validacion de la salida: toda fecha que
    # devuelva el modelo tiene que caer dentro de el (hallazgo de la PE1).
    contexto = {"periodo_inicio": entrada.periodo_inicio, "periodo_fin": entrada.periodo_fin}

    # Etapa 2: revisar que el proveedor exista y que su clave este en .env.
    if proveedor not in PROVEEDORES:
        return armar_resultado(False, "CONFIGURACION", proveedor, 0, 0, 0, inicio,
                               errores=[{"campo": "proveedor", "problema":
                                         f"usa uno de estos: {', '.join(PROVEEDORES)}"}])
    if llamar is None:
        variable = falta_clave(proveedor)
        if variable:
            return armar_resultado(False, "CONFIGURACION", proveedor, 0, 0, 0, inicio,
                                   errores=[{"campo": variable,
                                             "problema": "falta la clave en el archivo .env"}])
        llamar = llamar_modelo

    sistema = armar_prompt_sistema()
    mensajes = [{"role": "user", "content": entrada.model_dump_json()}]

    # Etapa 3: llamar al modelo y validar. Si falla la validacion, un reintento.
    max_intentos = 1 + CONFIG["motor"]["max_reintentos_validacion"]
    errores: list[dict] = []
    for intentos in range(1, max_intentos + 1):
        try:
            texto, t_in, t_out = llamar(sistema, mensajes, proveedor)
        except Exception as error:
            # Atrapamos cualquier error, pero SOLO alrededor de la llamada al proveedor
            # y sin esconderlo: lo clasificamos y guardamos su tipo y su mensaje.
            etapa, problema = clasificar_error(error)
            log.error("Intento %d: error de API (%s): %s", intentos, etapa, problema)
            return armar_resultado(False, etapa, proveedor, intentos, tokens_entrada,
                                   tokens_salida, inicio,
                                   errores=[{"campo": "api", "problema": problema}])

        tokens_entrada += t_in
        tokens_salida += t_out

        try:
            salida = Salida.model_validate_json(extraer_json(texto), context=contexto)
            return armar_resultado(True, "OK", proveedor, intentos, tokens_entrada,
                                   tokens_salida, inicio, salida=salida.model_dump(mode="json"))
        except ValidationError as error:
            errores = describir_errores(error)
            for e in errores:
                log.warning("Intento %d: fallo el campo '%s': %s",
                            intentos, e["campo"], e["problema"])
            # Para el reintento, le mostramos al modelo su respuesta y que corregir.
            mensajes.append({"role": "assistant", "content": texto})
            mensajes.append({"role": "user", "content":
                             "Tu respuesta no cumple el esquema. Corregi estos errores y "
                             "devolve solo el JSON: " + json.dumps(errores, ensure_ascii=False)})

    # Si llegamos aca, fallo la validacion en todos los intentos.
    return armar_resultado(False, "VALIDACION_SALIDA", proveedor, intentos, tokens_entrada,
                           tokens_salida, inicio, errores=errores)


# --- 4. Prueba rapida: una ejecucion exitosa y una con error -----------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prueba rapida del motor")
    parser.add_argument("--proveedor", choices=PROVEEDORES, help="por defecto, el de config.toml")
    parser.add_argument("--simulado", action="store_true",
                        help="usa un modelo simulado, sin API key (solo para demostrar el flujo)")
    args = parser.parse_args()
    proveedor = args.proveedor
    llamar = None
    if args.simulado:
        from simulado_cultural import simulado_cultural
        llamar = simulado_cultural

    print("== Ejecucion 1: pedido valido ==")
    ok = procesar({"marca": "Hara Vital",
                   "perfil_marca": "Marca de bienestar y terapias alternativas; tono calido, "
                                   "cercano, enfocado en introspeccion y autocuidado.",
                   "zona": "Cono Sur", "pais": "AR",
                   "periodo_inicio": "2026-12-01", "periodo_fin": "2026-12-31"},
                  proveedor, llamar=llamar)
    print(json.dumps(ok, ensure_ascii=False, indent=2))

    print("\n== Ejecucion 2: entrada invalida (no gasta tokens) ==")
    error = procesar({"marca": "H", "perfil_marca": "corto", "zona": "x",
                      "pais": "argentina",
                      "periodo_inicio": "2026-12-31", "periodo_fin": "2026-12-01"},
                     proveedor, llamar=llamar)
    print(json.dumps(error, ensure_ascii=False, indent=2))
