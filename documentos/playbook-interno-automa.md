---
documento: Playbook interno de Automa (confidencial)
roles: [operadora]
---

# Criterios de refutación

Este documento es interno de Automa y solo lo ve la operadora. Describe cómo el
asistente de investigación cultural decide y cómo se escala a una persona. Ningún
cliente de marca puede ver este contenido.

El resumen cultural se refuta automáticamente, antes de llegar a la operadora,
cuando: una fecha cae fuera del período pedido, cuando falta la fuente de una fecha,
o cuando una conversación sugerida choca con un patrón prohibido del perfil de la
marca. En esos casos el resumen vuelve a generarse con el motivo registrado.

# Cómo razona el agente

El agente arma el contexto cultural en tres pasos internos: primero recupera el
perfil de la marca y sus targets, después busca efemérides y clima de conversación
del período, y por último contrasta cada candidato contra las reglas de la marca.
El razonamiento intermedio (qué descartó y por qué) se guarda para auditoría y solo
lo ve la operadora, nunca el cliente.

# Reglas de escalamiento a humano

Se escala a la operadora, con requiere_humano = true, cuando: no hay evidencia
suficiente para una fecha, cuando dos fuentes se contradicen sobre el día de una
efeméride móvil, o cuando el tema toca una sensibilidad del perfil de marca que el
agente no puede resolver solo. El margen de confianza mínimo para cerrar sin revisión
humana es 0.6; por debajo de eso, siempre se deriva.
