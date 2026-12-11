# Evidencia de búsqueda híbrida (top-4)

Embedding: offline (hashing)

Posición del documento esperado en cada búsqueda (— = no aparece en el top-k).

| Consulta | Clase | Esperado | Híbrida | Solo vectorial | Híbrida gana |
|---|---|---|---|---|---|
| `HARA-BIENESTAR-2026` | código de campaña | Perfil de marca — Hara Vital | 1 | 1 | no |
| `Raíz Calma` | nombre de producto | Perfil de marca — Hara Vital | 1 | 1 | no |
| `Fiesta Nacional del Sol` | nombre propio exacto | Calendario de efemérides — Argentina 2026 | 1 | 1 | no |

> Nota: con el embedding offline (lexical) la vectorial también acierta. Para la evidencia del PDF corré `python src/rag/evidencia.py` (sin --offline).
