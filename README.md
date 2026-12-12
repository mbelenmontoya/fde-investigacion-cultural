# fde-investigacion-cultural · Motor LLM base (Preentrega 2)

Motor de la Preentrega 2 del curso Forward Deployed Engineer, sobre el caso de la PE1:
**investigacion de contexto cultural por marca**. El motor recibe un pedido (marca, perfil,
periodo y zona), se lo pasa a un modelo real y devuelve un resumen cultural **validado con
Pydantic**, junto con **tokens, costo en USD y latencia en ms**.

## Historia de usuario (PE1)

Como operadora de contenido, quiero que el asistente investigue el contexto cultural del
periodo para cada marca y me devuelva un resumen estructurado (efemerides, conversaciones a
aprovechar y temas a evitar), para no rehacer esa investigacion a mano cada mes.

## Contrato de datos (`src/contratos.py`)

| Clase | Campo | Regla de validacion |
|---|---|---|
| Entrada | `marca` | texto de 2 a 120 caracteres |
| Entrada | `perfil_marca` | texto de 10 a 2000 caracteres |
| Entrada | `zona` | texto de 2 a 80 caracteres |
| Entrada | `pais` | opcional, formato ISO-2 `AR` (patron) |
| Entrada | `periodo_inicio` / `periodo_fin` | fechas; `fin` no puede ser anterior a `inicio` |
| Salida | `holidays` / `awareness_dates` | lista de fechas con `scope` en `country`/`zone`/`global` (Enum) |
| Salida | `seasonal_mood` | texto de 20 a 600 caracteres |
| Salida | `conversations_to_lean_into` | al menos 1 item |
| Salida | `confianza` | numero entre 0 y 1 (rango) |
| Salida | regla de negocio | si la confianza es menor a 0.6, `requiere_humano` tiene que ser `true` |
| Salida | regla del caso | toda fecha tiene que caer dentro del periodo pedido |
| Salida | campos extra | prohibidos: el modelo no puede inventar campos |

La regla "toda fecha dentro del periodo" ataca el hallazgo de la PE1 (fechas fuera de rango):
el periodo viaja por contexto a la validacion y una fecha fuera de el invalida la salida.

## Cuatro proveedores sin tocar el motor

| Proveedor | Modelo | Plan | Clave en `.env` |
|---|---|---|---|
| Groq | `openai/gpt-oss-20b` | gratis | `GROQ_API_KEY` |
| Google | `gemini-3.5-flash-lite` | gratis | `GEMINI_API_KEY` |
| OpenAI | `gpt-6-luna` | pago | `OPENAI_API_KEY` |
| Anthropic | `claude-haiku-5-5` | pago | `ANTHROPIC_API_KEY` |

Viene con Groq, que no pide tarjeta. Modelos y precios son los publicados en noviembre de 2026:
verificalos en la pagina de cada proveedor antes de medir.

## Como correrlo desde un clon limpio

```bash
git clone https://github.com/<usuario>/fde-investigacion-cultural.git
cd fde-investigacion-cultural
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env
# Abri .env y completa al menos una clave, por ejemplo: GROQ_API_KEY=gsk_...
```

| Para | Comando |
|---|---|
| Una ejecucion exitosa y una con entrada invalida | `python src/motor.py` |
| Con otro proveedor | `python src/motor.py --proveedor google` |
| Medir las 5 consultas (genera `resultados/medicion_<proveedor>.md`) | `python src/medir.py` |
| Comparar todos los proveedores con clave | `python src/medir.py --todos` |
| Ver el reintento y el error estructurado sin gastar | `python src/demo_reintento.py` |
| Correr las pruebas sin API key | `pytest` |
| Probar el flujo sin clave (modelo simulado) | `python src/motor.py --simulado` · `python src/medir.py --simulado` |

## Como funciona el motor

1. **Valida la entrada** con `Entrada`. Si falla, devuelve `VALIDACION_ENTRADA` sin gastar tokens.
2. **Revisa el proveedor y su clave**. Si falta, devuelve `CONFIGURACION` con el nombre de la variable.
3. **Arma el prompt** desde `prompts/sistema_v1.txt` e inyecta el esquema JSON de `Salida`.
4. **Llama al modelo**, pide JSON y **valida** con `Salida`, pasando el periodo por contexto.
5. Si la salida es invalida (incluida una fecha fuera del periodo), **registra que campo fallo**,
   le muestra los errores al modelo y **reintenta una vez**. Si vuelve a fallar, devuelve
   `VALIDACION_SALIDA` con la lista de errores.
6. Traduce los **errores de la API** a cuatro etapas: `CONFIGURACION`, `API_LIMITE`,
   `API_CONEXION` y `API_ERROR`.
7. Toda respuesta trae `tokens_entrada`, `tokens_salida`, `costo_usd`, `latencia_ms`,
   `proveedor`, `modelo` y `plan`.

## Decisiones y trade-offs

- **Modelo:** para investigar y resumir en un JSON corto alcanza un modelo chico; se elige el
  que cumple la meta de latencia con el menor costo estimado (comparar con `medir.py --todos`).
- **Prompt de sistema:** define el rol de analista cultural y 6 reglas, entre ellas no incluir
  fechas fuera del periodo y bajar la confianza cuando no hay certeza.
- **Cuando la salida no valida:** registra el campo que fallo, reintenta una vez con los
  errores a la vista del modelo y, si vuelve a fallar, devuelve un error estructurado. El
  pedido queda para que lo revise una persona.

---

# Módulo RAG con permisos y búsqueda híbrida (Preentrega 3)

Extiende el motor con conocimiento propio: ahora responde con **los documentos del
caso**, no solo con lo que sabe el modelo. La regla de oro: **cada rol recibe solo lo
que le corresponde**, y el filtro de permisos se aplica **antes** de recuperar.

## Documentos y roles

Los documentos del caso viven en `documentos/` (markdown con front matter: `documento`,
`roles`). Cada fragmento hereda esos roles como metadato.

| Rol | Ve |
|---|---|
| `operadora` | todas las cuentas y el playbook interno |
| `cliente_hara` | solo los documentos de la cuenta Hara |
| `cliente_bechus` | solo los documentos de la cuenta Bechu's Craft |

Documentos restringidos: `playbook-interno-automa.md` (solo operadora) y
`perfil-marca-bechus.md` (otra cuenta, invisible para `cliente_hara`).

## Cómo corre el RAG

| Paso | Comando |
|---|---|
| Ingestar los documentos a ChromaDB (un comando) | `python src/rag/ingesta.py` |
| Responder una consulta con fuentes | `python src/rag/responder.py "¿cuál es el tono de Hara?" --usuario cliente_hara` |
| Medición top-k con 2 configs de fragmentado (+ tradeoff costo/latencia/calidad) | `python src/rag/medir.py` |
| Evidencia híbrida vs solo-vectorial | `python src/rag/evidencia.py` |
| Evidencia del objeto `usage` del proveedor (origen de los tokens) | `python src/rag/demo_usage.py` |
| Tests de permisos y no-fuga | `pytest tests/test_rag.py` |

Sin internet ni API key, agregá `--offline` (embedding local por hashing) y `--simulado`
(modelo simulado) para probar el flujo. La **evidencia real** del PDF (medición y el caso
donde la vectorial falla) se genera **sin** `--offline`, con el embedding de ChromaDB.

## Flujo (ingesta → búsqueda → respuesta)

1. **Ingesta** (`src/rag/ingesta.py`): parte cada documento por secciones y en ventanas de
   palabras con solapamiento; guarda cada fragmento en ChromaDB con `documento`, `seccion`
   y un booleano `rol_<rol>` por cada rol que puede leerlo.
2. **Búsqueda** (`src/rag/buscar.py`): filtra por rol en la consulta a la base, corre
   **vectorial** (ChromaDB) y **léxica** (BM25) solo sobre lo permitido, y fusiona con **RRF**.
3. **Respuesta** (`src/rag/responder.py`): arma el prompt solo con lo recuperado, llama al
   motor, **cita el documento de origen** y devuelve `requiere_humano = true` si no hay
   evidencia (por ejemplo, cuando un rol no tiene acceso: no recupera nada).

## Decisiones (criterio de la rúbrica)

- **Tamaño de fragmento.** Las fichas del caso son cortas y muy estructuradas por sección
  (tono, qué nunca decimos, fechas propias…). Comparo dos configuraciones: *grande* (110
  palabras ≈ una sección) y *chica* (50 palabras), ambas con 15% de solapamiento. La grande
  mantiene cada idea completa (no corta una regla de marca a la mitad) y da trazabilidad
  directa (fragmento ≈ sección); la chica mejora el recall cuando una sección mezcla temas,
  a costa de más fragmentos y más ruido. **Gana la que da mejor recall@k y MRR sobre las
  preguntas de prueba** (ver `resultados/medicion_rag.md`). El 15% de solapamiento evita
  perder contexto en los bordes sin inflar el índice (la clase marcó 10% como baseline).
- **ChromaDB vs Pinecone.** Para este caso —un puñado de documentos por cuenta, un solo
  proceso, datos de prueba— ChromaDB alcanza: corre local, gratis y sin servicio aparte.
  Convendría Pinecone (o un vectorial gestionado) cuando el cliente escale a muchas cuentas
  y millones de fragmentos y necesite baja latencia con alta concurrencia, alta
  disponibilidad gestionada y filtrado por metadatos a gran escala sin mantener
  infraestructura propia. Mientras el volumen sea chico, el costo y la operación de un
  servicio gestionado no se justifican.

## Embeddings

Por defecto usa el modelo local de ChromaDB (`all-MiniLM-L6-v2`, se descarga la primera
vez). En entornos sin internet, `--offline` usa un embedding local por hashing, suficiente
para ingesta, permisos, medición y tests; no reemplaza al modelo real para la evidencia.

## Mejoras aplicadas de la corrección de la PE2

Los dos puntos "para mejorar" de la devolución de la PE2 se incorporan acá (no se tocó
la PE2 ya entregada):

1. **Mostrar el objeto `usage` del proveedor (origen de los tokens).** `src/rag/demo_usage.py`
   hace una llamada real y muestra el objeto `usage` crudo del SDK al lado de los
   `tokens_entrada`/`tokens_salida` que el motor lee de él (`llamar_modelo_detallado` en
   `src/proveedores.py`). Además el responder ahora reporta `tokens_entrada`, `tokens_salida`,
   `costo_usd` y `latencia_ms` en cada respuesta.
2. **Explicar el intercambio costo / latencia / calidad con los resultados medidos.**
   `src/rag/medir.py` agrega la latencia media de recuperación por configuración y una
   sección "Costo, latencia y calidad" que cruza recall@k y MRR (calidad) con la cantidad
   de fragmentos (costo del índice) y la latencia medida, y explica el efecto en los tokens
   y el costo por respuesta. Queda en `resultados/medicion_rag.md`.
