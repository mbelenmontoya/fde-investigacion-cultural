# Medición RAG — top-4

Embedding: offline (hashing, sin descarga)

## Comparación de configuraciones de fragmentado

| Config | Tamaño | Solapamiento | Fragmentos | Recall@4 | MRR | Latencia media (ms) |
|---|---|---|---|---|---|---|
| grande | 110 palabras | 15% | 19 | 100% (6/6) | 0.889 | 4.7 |
| chico | 50 palabras | 15% | 31 | 100% (6/6) | 1.000 | 5.9 |

**Ganó la configuración `chico`** (tamaño 50 palabras, solapamiento 15%): recall@4 = 100%, MRR = 1.000.

## Costo, latencia y calidad

- **Calidad (recall@4, MRR):** mide si el documento correcto aparece, y qué tan arriba. Es el criterio que decide el ganador.
- **Costo del índice (fragmentos):** la config chica genera más fragmentos (31 vs 19). Más fragmentos = índice más grande, más vectores que embeber y guardar, y más candidatos a rankear por consulta.
- **Latencia:** recuperar tardó en promedio 5.9 ms (chica) vs 4.7 ms (grande) por consulta; crece con la cantidad de fragmentos permitidos que BM25 tiene que rankear.
- **Lectura:** si dos configs empatan en recall, conviene la de mejor MRR (el correcto más arriba) que además deje menos ruido en el prompt — menos fragmentos irrelevantes bajan los tokens de entrada del responder y su costo por respuesta. Fragmentos más chicos suben la precisión de la recuperación pero, si se cortan de más, parten una idea y hay que subir el top-k para recuperarla, lo que vuelve a subir tokens y costo.

## Permisos (preguntas restringidas)

Un rol sin permiso no debe recibir el documento restringido.

| Pregunta | Rol | Documento restringido | Fragmentos recuperados | ¿Fuga? |
|---|---|---|---|---|
| r1 | cliente_hara | Playbook interno de Automa (confidencial) | 4 | No ✓ |
| r2 | cliente_hara | Perfil de marca — Veil & Bruce | 4 | No ✓ |

Fugas detectadas: 0 de 2.

