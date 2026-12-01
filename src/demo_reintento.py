"""Muestra el manejo de errores sin API key, con un modelo simulado.

Correlo con:  python src/demo_reintento.py

Caso A: el modelo responde mal, el motor registra el campo, reintenta y se corrige.
Caso B: el modelo responde mal dos veces y el motor devuelve un error estructurado.
"""

import json

from modelo_simulado import ModeloSimulado
from motor import procesar

MAL = ('{"holidays": [{"fecha": "2026-12-25", "nombre": "Navidad", "scope": "nacional", '
       '"angulo": "corto"}], "awareness_dates": [], "seasonal_mood": "fin de anio", '
       '"conversations_to_lean_into": [], "conversations_to_avoid": [], '
       '"confianza": 1.4, "requiere_humano": false}')

BIEN = ('{"holidays": [{"fecha": "2026-12-25", "nombre": "Navidad", "scope": "global", '
        '"angulo": "Cierre de anio y reunion: invita a mensajes de descanso y gratitud."}], '
        '"awareness_dates": [], "seasonal_mood": "Cierre de anio con clima de balance y '
        'descanso; en el hemisferio sur arranca el verano y sube la energia social.", '
        '"conversations_to_lean_into": ["Rituales de cierre de anio para el bienestar"], '
        '"conversations_to_avoid": ["Promesas de resultados rapidos de salud"], '
        '"confianza": 0.82, "requiere_humano": false}')

PEDIDO = {"marca": "Hara Vital",
          "perfil_marca": "Marca de bienestar y terapias alternativas; tono calido y cercano.",
          "zona": "Cono Sur", "pais": "AR",
          "periodo_inicio": "2026-12-01", "periodo_fin": "2026-12-31"}

print("== Caso A: falla el primer intento y el reintento lo corrige ==")
print(json.dumps(procesar(PEDIDO, llamar=ModeloSimulado([MAL, BIEN])),
                 ensure_ascii=False, indent=2))

print("\n== Caso B: falla dos veces y devuelve un error estructurado ==")
print(json.dumps(procesar(PEDIDO, llamar=ModeloSimulado([MAL, MAL])),
                 ensure_ascii=False, indent=2))
