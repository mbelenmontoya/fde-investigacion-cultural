"""Modelo simulado del caso: arma una respuesta valida sin API key, para demos offline.

Se usa con  --simulado  en motor.py y medir.py. Lee el periodo del pedido y devuelve
siempre fechas dentro de el, asi se puede ver el motor funcionando sin gastar ni tener clave.
Para la entrega real, corre sin --simulado con tu clave en .env.
"""

import json


def _conf_y_humano(perfil: str) -> tuple[float, bool]:
    """Baja la confianza cuando el perfil es vago o no da para contenido de marca."""
    p = perfil.lower()
    if any(x in p for x in ("b2b", "industrial", "tecnica", "repuestos")):
        return 0.45, True
    if any(x in p for x in ("no sabemos", "capaz", "mixto", "a veces")):
        return 0.55, True
    return 0.82, False


def simulado_cultural(sistema: str, mensajes: list[dict], proveedor: str) -> tuple[str, int, int]:
    """Imita a llamar_modelo(): devuelve (texto_json, tokens_entrada, tokens_salida)."""
    pedido = json.loads(mensajes[0]["content"])
    inicio = pedido["periodo_inicio"]  # YYYY-MM-DD, siempre dentro del periodo
    conf, humano = _conf_y_humano(pedido.get("perfil_marca", ""))

    salida = {
        "holidays": [
            {"fecha": inicio, "nombre": "Fecha del periodo", "scope": "zone",
             "angulo": "Momento relevante para la audiencia de la marca en este periodo."}
        ],
        "awareness_dates": [],
        "seasonal_mood": ("Clima estacional del periodo con foco en lo que la audiencia "
                          "esta viviendo; se adapta al perfil de la marca."),
        "conversations_to_lean_into": ["Conversacion puntual del periodo con su angulo"],
        "conversations_to_avoid": ["Tema sensible que conviene evitar en estas fechas"],
        "confianza": conf,
        "requiere_humano": humano,
    }
    texto = json.dumps(salida, ensure_ascii=False)
    # Tokens aproximados de un pedido tipico; sirven para ver la medicion sin API.
    return texto, 1200, 180
