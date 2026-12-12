"""Tests del RAG: permisos por rol y no-fuga de documentos restringidos.

Corren con el embedding offline (sin descarga), así no necesitan internet ni API key.

    pytest tests/test_rag.py -v
"""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src" / "rag"))

from buscar import buscar  # noqa: E402
from ingesta import ingestar  # noqa: E402
from responder import armar_prompt, responder  # noqa: E402
from simulado_rag import simulado_rag  # noqa: E402

PLAYBOOK = "Playbook interno de Automa (confidencial)"
BECHUS = "Perfil de marca — Bechu's Craft"
HARA = "Perfil de marca — Hara Vital"


@pytest.fixture(scope="module")
def coleccion():
    col, _ = ingestar(offline=True, nombre="test_rag")
    return col


def _docs(resultados):
    return {r["documento"] for r in resultados}


# --- Ingesta y metadatos -----------------------------------------------------
def test_cada_fragmento_tiene_documento_seccion_y_roles():
    _, fragmentos = ingestar(offline=True, nombre="test_meta")
    assert fragmentos
    for f in fragmentos:
        assert f["documento"] and f["seccion"] and f["roles"]


# --- Un test por rol ---------------------------------------------------------
def test_rol_operadora_ve_el_playbook(coleccion):
    res = buscar(coleccion, "criterios de refutación del agente", "operadora")
    assert PLAYBOOK in _docs(res)


def test_rol_cliente_hara_ve_su_marca(coleccion):
    res = buscar(coleccion, "tono de voz de la marca", "cliente_hara")
    assert HARA in _docs(res)


def test_rol_cliente_bechus_ve_su_marca_y_no_la_de_hara(coleccion):
    res = buscar(coleccion, "tono de voz de la marca", "cliente_bechus")
    docs = _docs(res)
    assert BECHUS in docs
    assert HARA not in docs  # cliente_bechus nunca ve la cuenta de Hara


# --- No-fuga: ni en resultados ni en el prompt -------------------------------
def test_cliente_hara_no_recibe_documento_restringido_en_resultados(coleccion):
    # Pregunta apuntada directamente al playbook y al perfil de otra cuenta.
    for consulta, restringido in [("cómo decide el agente cuándo refutar", PLAYBOOK),
                                  ("tono de voz de Bechu's Craft", BECHUS)]:
        res = buscar(coleccion, consulta, "cliente_hara")
        assert restringido not in _docs(res)


def test_documento_restringido_no_entra_al_prompt(coleccion):
    # El prompt se arma SOLO con lo recuperado por el rol: no debe contener el texto restringido.
    res = buscar(coleccion, "cómo decide el agente cuándo refutar", "cliente_hara")
    prompt = armar_prompt(res) if res else ""
    assert "refuta automáticamente" not in prompt
    assert "confidencial" not in prompt.lower() or PLAYBOOK not in prompt


def test_cliente_hara_consulta_restringida_deriva_a_humano(coleccion):
    salida = responder("con qué criterios decide el agente cuándo refutar",
                       "cliente_hara", coleccion=coleccion, llamar=simulado_rag)
    assert salida["requiere_humano"] is True
    assert PLAYBOOK not in {f["documento"] for f in salida["fragmentos"]}


# --- Respuesta con fuentes ---------------------------------------------------
def test_respuesta_cita_solo_documentos_recuperados(coleccion):
    salida = responder("qué zonas cubre la cuenta de Hara", "cliente_hara",
                       coleccion=coleccion, llamar=simulado_rag)
    recuperados = {f["documento"] for f in salida["fragmentos"]}
    assert set(salida["fuentes"]).issubset(recuperados)
