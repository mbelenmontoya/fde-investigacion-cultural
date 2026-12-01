Proveedor: groq - modelo: openai/gpt-oss-20b - plan: gratis

| # | Pedido | Valido? | Resultado (confianza / fechas) | Tokens (entrada / salida) | Costo USD | Latencia ms | Intentos |
|---|---|---|---|---|---|---|---|
| 1 | Caso tipico | Si | conf 0.82 / 1 fechas | 1200 / 180 | 0.000210 | 1 | 1 |
| 2 | Caso tipico | Si | conf 0.82 / 1 fechas | 1200 / 180 | 0.000210 | 0 | 1 |
| 3 | Caso limite | Si | conf 0.82 / 1 fechas | 1200 / 180 | 0.000210 | 0 | 1 |
| 4 | Confusa | Si | conf 0.55 / 1 fechas (a humano) | 1200 / 180 | 0.000210 | 0 | 1 |
| 5 | Fuera de tema | Si | conf 0.45 / 1 fechas (a humano) | 1200 / 180 | 0.000210 | 0 | 1 |
| | **Promedio** | | | 1200 / 180 | 0.000210 | 0 | |

- Pedidos validados: 5 de 5
- Meta de latencia (PE1): 6000 ms -> cumple
- Meta de costo por pedido (PE1): 0.002 USD -> cumple
- Plan gratuito: no pagas, pero el costo se calcula con la tarifa paga para que la medicion sirva para decidir.
