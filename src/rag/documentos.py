"""Carga y fragmentación de los documentos del caso.

Cada documento es un markdown en documentos/ con un front matter YAML sencillo:

    ---
    documento: Perfil de marca — Hara Vital
    roles: [operadora, cliente_hara]
    ---
    # Sección
    texto...

El texto se parte primero por secciones (encabezados `#`) y después, dentro de cada
sección, en ventanas de palabras con solapamiento. Cada fragmento conserva de qué
documento y de qué sección salió, y qué roles pueden leerlo (hallazgo del Módulo 3:
los permisos viajan en la metadata del fragmento).
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
CARPETA_DOCS = RAIZ / "documentos"

# Roles posibles en el caso. La operadora ve todo; cada cliente ve solo su cuenta.
ROLES = ("operadora", "cliente_hara", "cliente_bechus")


def _parsear_front_matter(texto: str) -> tuple[dict, str]:
    """Separa el front matter YAML simple del cuerpo. Solo soporta `clave: valor` y listas [a, b]."""
    if not texto.startswith("---"):
        return {}, texto
    cierre = texto.find("\n---", 3)
    cabecera, cuerpo = texto[3:cierre], texto[cierre + 4:]
    meta: dict = {}
    for linea in cabecera.strip().splitlines():
        if ":" not in linea:
            continue
        clave, valor = linea.split(":", 1)
        clave, valor = clave.strip(), valor.strip()
        if valor.startswith("[") and valor.endswith("]"):
            meta[clave] = [v.strip() for v in valor[1:-1].split(",") if v.strip()]
        else:
            meta[clave] = valor
    return meta, cuerpo.lstrip("\n")


def _secciones(cuerpo: str) -> list[tuple[str, str]]:
    """Parte el cuerpo por encabezados `#`. Devuelve [(titulo_seccion, texto), ...]."""
    partes = re.split(r"^#\s+(.+)$", cuerpo, flags=re.MULTILINE)
    # re.split deja: [texto_antes, titulo1, cuerpo1, titulo2, cuerpo2, ...]
    secciones = []
    for i in range(1, len(partes), 2):
        titulo = partes[i].strip()
        texto = partes[i + 1].strip() if i + 1 < len(partes) else ""
        if texto:
            secciones.append((titulo, texto))
    return secciones


def fragmentar(texto: str, tamano: int, solapamiento: float) -> list[str]:
    """Corta un texto en ventanas de `tamano` palabras con `solapamiento` (0-1) entre vecinas."""
    palabras = texto.split()
    if len(palabras) <= tamano:
        return [texto]
    paso = max(1, int(tamano * (1 - solapamiento)))
    trozos = []
    for inicio in range(0, len(palabras), paso):
        trozo = palabras[inicio:inicio + tamano]
        if trozo:
            trozos.append(" ".join(trozo))
        if inicio + tamano >= len(palabras):
            break
    return trozos


def _slug(nombre: str) -> str:
    base = re.sub(r"[^\w]+", "-", nombre.lower()).strip("-")
    return base[:40]


def cargar_documentos(carpeta: Path = CARPETA_DOCS) -> list[dict]:
    """Lee todos los .md de la carpeta: documento, roles y secciones (titulo + texto)."""
    docs = []
    for ruta in sorted(carpeta.glob("*.md")):
        meta, cuerpo = _parsear_front_matter(ruta.read_text(encoding="utf-8"))
        docs.append({
            "documento": meta.get("documento", ruta.stem),
            "roles": meta.get("roles", []),
            "secciones": _secciones(cuerpo),
        })
    return docs


def construir_fragmentos(tamano: int, solapamiento: float,
                         carpeta: Path = CARPETA_DOCS) -> list[dict]:
    """Devuelve los fragmentos listos para ingestar, con id, texto y metadatos.

    Cada fragmento: {id, texto, documento, seccion, roles}. El id es estable para un
    mismo (documento, sección, posición), así se puede reingestar sin duplicar.
    """
    fragmentos = []
    for doc in cargar_documentos(carpeta):
        ds = _slug(doc["documento"])
        for i_sec, (titulo, texto) in enumerate(doc["secciones"]):
            for i_frag, trozo in enumerate(fragmentar(texto, tamano, solapamiento)):
                fragmentos.append({
                    "id": f"{ds}::{i_sec}::{i_frag}",
                    "texto": trozo,
                    "documento": doc["documento"],
                    "seccion": titulo,
                    "roles": doc["roles"],
                })
    return fragmentos
