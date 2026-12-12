# Evidencia de búsqueda híbrida (top-5)

Embedding: ChromaDB por defecto (semántico)

Posición del fragmento que contiene el token exacto en cada búsqueda (— = no aparece en el top-k).

| Consulta | Clase | Híbrida | Solo vectorial | Híbrida gana |
|---|---|---|---|---|
| `RC-7310` | código de producto (distractor: índice de códigos INV-00xx) | 1 | 2 | sí ✓ |
| `SV-3705` | código de producto (distractor: índice de códigos INV-00xx) | 1 | 3 | sí ✓ |
| `HN-9920` | código de producto (distractor: índice de códigos INV-00xx) | 1 | 1 | no |

Consultas donde la híbrida le gana a la solo vectorial: 2 de 3.
