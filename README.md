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
