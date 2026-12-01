"""Pruebas sin API key: corren con  pytest  (o  uv run pytest)."""

import pytest
from pydantic import ValidationError

from contratos import Entrada, Salida
from modelo_simulado import ModeloSimulado
from motor import procesar
from proveedores import PROVEEDORES, a_formato_google, clasificar_error, datos_proveedor

PERIODO = {"periodo_inicio": "2026-12-01", "periodo_fin": "2026-12-31"}
PEDIDO = {"marca": "Hara Vital",
          "perfil_marca": "Marca de bienestar; tono calido y cercano.",
          "zona": "Cono Sur", "pais": "AR", **PERIODO}
CTX = {"periodo_inicio": __import__("datetime").date(2026, 12, 1),
       "periodo_fin": __import__("datetime").date(2026, 12, 31)}

BIEN = ('{"holidays": [{"fecha": "2026-12-25", "nombre": "Navidad", "scope": "global", '
        '"angulo": "Cierre de anio: invita a mensajes de descanso y gratitud."}], '
        '"awareness_dates": [], "seasonal_mood": "Cierre de anio con clima de balance y '
        'descanso en el hemisferio sur.", "conversations_to_lean_into": ["Rituales de cierre"], '
        '"conversations_to_avoid": ["Promesas de salud rapidas"], '
        '"confianza": 0.82, "requiere_humano": false}')
# scope invalido, angulo corto, confianza fuera de rango, sin conversaciones.
MAL = ('{"holidays": [{"fecha": "2026-12-25", "nombre": "Navidad", "scope": "nacional", '
       '"angulo": "corto"}], "awareness_dates": [], "seasonal_mood": "fin", '
       '"conversations_to_lean_into": [], "conversations_to_avoid": [], '
       '"confianza": 1.4, "requiere_humano": false}')
# valido como esquema, pero con una fecha FUERA del periodo pedido.
FUERA_DE_PERIODO = ('{"holidays": [{"fecha": "2026-11-20", "nombre": "Dia X", "scope": "zone", '
                    '"angulo": "Una fecha que cae antes del periodo pedido."}], '
                    '"awareness_dates": [], "seasonal_mood": "Clima de cierre de anio con '
                    'foco en el descanso.", "conversations_to_lean_into": ["Algo del periodo"], '
                    '"conversations_to_avoid": [], "confianza": 0.8, "requiere_humano": false}')


# --- Contrato ----------------------------------------------------------------
def test_entrada_rechaza_pais_con_formato_incorrecto():
    with pytest.raises(ValidationError):
        Entrada(**{**PEDIDO, "pais": "argentina"})


def test_entrada_rechaza_periodo_invertido():
    with pytest.raises(ValidationError):
        Entrada(**{**PEDIDO, "periodo_inicio": "2026-12-31", "periodo_fin": "2026-12-01"})


def test_entrada_rechaza_marca_demasiado_corta():
    with pytest.raises(ValidationError):
        Entrada(**{**PEDIDO, "marca": "H"})


def test_salida_rechaza_scope_inventado_y_confianza_fuera_de_rango():
    with pytest.raises(ValidationError) as info:
        Salida.model_validate_json(MAL)
    campos = {str(e["loc"][0]) for e in info.value.errors()}
    assert {"confianza", "conversations_to_lean_into"} <= campos


def test_salida_rechaza_fecha_fuera_del_periodo():
    with pytest.raises(ValidationError):
        Salida.model_validate_json(FUERA_DE_PERIODO, context=CTX)


def test_salida_acepta_fecha_dentro_del_periodo():
    salida = Salida.model_validate_json(BIEN, context=CTX)
    assert salida.holidays[0].fecha.isoformat() == "2026-12-25"


def test_salida_rechaza_campos_inventados():
    with pytest.raises(ValidationError):
        Salida(seasonal_mood="Un clima de cierre de anio con foco en el descanso.",
               conversations_to_lean_into=["algo"], confianza=0.9, requiere_humano=False,
               inventado=10)


def test_baja_confianza_exige_humano():
    with pytest.raises(ValidationError):
        Salida(seasonal_mood="Un clima de cierre de anio con foco en el descanso.",
               conversations_to_lean_into=["algo"], confianza=0.4, requiere_humano=False)


# --- Motor ---------------------------------------------------------------------
@pytest.mark.parametrize("proveedor", PROVEEDORES)
def test_ok_en_el_primer_intento_con_cada_proveedor(proveedor):
    r = procesar(PEDIDO, proveedor, llamar=ModeloSimulado([BIEN]))
    assert r["ok"] and r["intentos"] == 1 and r["proveedor"] == proveedor
    assert r["modelo"] == datos_proveedor(proveedor)["modelo"]
    assert r["costo_usd"] > 0


def test_reintenta_una_vez_y_se_corrige():
    modelo = ModeloSimulado([MAL, BIEN])
    r = procesar(PEDIDO, "groq", llamar=modelo)
    assert r["ok"] and r["intentos"] == 2 and modelo.llamadas == 2
    assert r["tokens_entrada"] == 1800  # suma los tokens de los dos intentos


def test_si_falla_dos_veces_devuelve_error_estructurado():
    r = procesar(PEDIDO, "groq", llamar=ModeloSimulado([MAL, MAL]))
    assert not r["ok"] and r["etapa"] == "VALIDACION_SALIDA"
    assert any(e["campo"] == "confianza" for e in r["errores"])


def test_fecha_fuera_de_periodo_falla_la_validacion():
    r = procesar(PEDIDO, "groq", llamar=ModeloSimulado([FUERA_DE_PERIODO, FUERA_DE_PERIODO]))
    assert not r["ok"] and r["etapa"] == "VALIDACION_SALIDA"


def test_acepta_json_envuelto_en_bloque_de_codigo():
    r = procesar(PEDIDO, "anthropic", llamar=ModeloSimulado(["```json\n" + BIEN + "\n```"]))
    assert r["ok"]


def test_entrada_invalida_no_llama_al_modelo():
    modelo = ModeloSimulado([BIEN])
    r = procesar({**PEDIDO, "pais": "argentina"}, "groq", llamar=modelo)
    assert r["etapa"] == "VALIDACION_ENTRADA" and modelo.llamadas == 0
    assert r["costo_usd"] == 0


def test_proveedor_desconocido_es_error_de_configuracion():
    r = procesar(PEDIDO, "mistral", llamar=ModeloSimulado([BIEN]))
    assert r["etapa"] == "CONFIGURACION"


def test_falta_la_clave(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    r = procesar(PEDIDO, "groq")
    assert r["etapa"] == "CONFIGURACION" and r["errores"][0]["campo"] == "GROQ_API_KEY"


# --- Errores de API ------------------------------------------------------------
class ErrorFalso(Exception):
    def __init__(self, status_code=None):
        super().__init__("error de prueba")
        self.status_code = status_code


@pytest.mark.parametrize("error, etapa", [
    (ErrorFalso(401), "CONFIGURACION"),
    (ErrorFalso(429), "API_LIMITE"),
    (ConnectionError("sin red"), "API_CONEXION"),
    (TimeoutError("tardo"), "API_CONEXION"),
    (ErrorFalso(500), "API_ERROR"),
])
def test_clasificar_errores_de_api(error, etapa):
    assert clasificar_error(error)[0] == etapa


def test_error_de_api_devuelve_error_estructurado():
    def modelo_sin_red(sistema, mensajes, proveedor):
        raise ConnectionError("sin red")

    r = procesar(PEDIDO, "google", llamar=modelo_sin_red)
    assert not r["ok"] and r["etapa"] == "API_CONEXION" and r["intentos"] == 1


# --- Adaptadores -----------------------------------------------------------------
def test_formato_google_renombra_al_asistente():
    mensajes = [{"role": "user", "content": "hola"}, {"role": "assistant", "content": "{}"}]
    assert a_formato_google(mensajes) == [
        {"role": "user", "parts": [{"text": "hola"}]},
        {"role": "model", "parts": [{"text": "{}"}]},
    ]
