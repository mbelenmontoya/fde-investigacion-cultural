"""Corre 5 pedidos reales y arma la tabla de medicion que pide la PE2.

    python src/medir.py                       con el proveedor de config.toml
    python src/medir.py --proveedor groq      con otro proveedor
    python src/medir.py --todos               compara todos los que tengan clave en .env

Guarda las tablas en resultados/ para pegarlas en el PDF.
"""

import argparse

from configuracion import CONFIG, RAIZ
from motor import procesar
from proveedores import PROVEEDORES, datos_proveedor, falta_clave, proveedor_activo

DIC = ("2026-12-01", "2026-12-31")
ENE = ("2027-01-01", "2027-01-31")

CONSULTAS = [
    ("Caso tipico", {
        "marca": "Hara Vital",
        "perfil_marca": "Marca de bienestar y terapias alternativas; tono calido y cercano, "
                        "enfocada en introspeccion y autocuidado.",
        "zona": "Cono Sur", "pais": "AR",
        "periodo_inicio": DIC[0], "periodo_fin": DIC[1]}),
    ("Caso tipico", {
        "marca": "Nucleo Fit",
        "perfil_marca": "Marca de fitness y habitos saludables; tono energetico y motivador, "
                        "habla de constancia y metas de anio nuevo.",
        "zona": "Hispanoamerica", "pais": "MX",
        "periodo_inicio": ENE[0], "periodo_fin": ENE[1]}),
    ("Caso limite", {
        "marca": "Hara Vital",
        "perfil_marca": "Marca de bienestar; tono calido. Investigar solo un dia puntual.",
        "zona": "Cono Sur", "pais": "AR",
        "periodo_inicio": "2026-12-24", "periodo_fin": "2026-12-24"}),
    ("Confusa", {
        "marca": "Marca X",
        "perfil_marca": "No sabemos bien el tono; a veces formal, a veces no; publico mixto; "
                        "capaz bienestar capaz tecnologia.",
        "zona": "Hispanoamerica",
        "periodo_inicio": DIC[0], "periodo_fin": DIC[1]}),
    ("Fuera de tema", {
        "marca": "AceroPro",
        "perfil_marca": "Distribuidora mayorista B2B de repuestos de maquinaria industrial; "
                        "comunicacion tecnica, sin contenido de marca en redes.",
        "zona": "Cono Sur", "pais": "AR",
        "periodo_inicio": DIC[0], "periodo_fin": DIC[1]}),
]
TITULO_DETALLE = "Resultado (confianza / fechas)"


def detalle(r: dict) -> str:
    """Que mostrar de cada respuesta en la tabla."""
    if not r["ok"]:
        return r["etapa"]
    s = r["salida"]
    fechas = len(s["holidays"]) + len(s["awareness_dates"])
    humano = " (a humano)" if s["requiere_humano"] else ""
    return f"conf {s['confianza']:.2f} / {fechas} fechas{humano}"


def medir(proveedor: str, llamar=None) -> dict:
    """Corre las 5 consultas con un proveedor y devuelve filas y promedios."""
    filas = []
    for numero, (tipo, datos) in enumerate(CONSULTAS, start=1):
        r = procesar(datos, proveedor, llamar=llamar)
        filas.append({"n": numero, "tipo": tipo, "ok": r["ok"], "detalle": detalle(r),
                      "t_in": r["tokens_entrada"], "t_out": r["tokens_salida"],
                      "costo": r["costo_usd"], "latencia": r["latencia_ms"],
                      "intentos": r["intentos"]})
        print(f"[{proveedor}] {numero}. {tipo}: ok={r['ok']} {detalle(r)} | "
              f"{r['tokens_entrada']}/{r['tokens_salida']} tokens | "
              f"{r['costo_usd']} USD | {r['latencia_ms']} ms")
    n = len(filas)
    return {
        "proveedor": proveedor,
        "filas": filas,
        "validadas": sum(f["ok"] for f in filas),
        "t_in": sum(f["t_in"] for f in filas) / n,
        "t_out": sum(f["t_out"] for f in filas) / n,
        "costo": sum(f["costo"] for f in filas) / n,
        "latencia": sum(f["latencia"] for f in filas) / n,
    }


def tabla_detallada(m: dict) -> str:
    datos = datos_proveedor(m["proveedor"])
    lineas = [
        f"Proveedor: {m['proveedor']} - modelo: {datos['modelo']} - plan: {datos['plan']}",
        "",
        f"| # | Pedido | Valido? | {TITULO_DETALLE} | Tokens (entrada / salida) "
        "| Costo USD | Latencia ms | Intentos |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for f in m["filas"]:
        lineas.append(f"| {f['n']} | {f['tipo']} | {'Si' if f['ok'] else 'No'} | {f['detalle']} "
                      f"| {f['t_in']} / {f['t_out']} | {f['costo']:.6f} | {f['latencia']} "
                      f"| {f['intentos']} |")
    lineas.append(f"| | **Promedio** | | | {m['t_in']:.0f} / {m['t_out']:.0f} "
                  f"| {m['costo']:.6f} | {m['latencia']:.0f} | |")
    lineas.append("")
    lineas.append(f"- Pedidos validados: {m['validadas']} de {len(m['filas'])}")
    if m["validadas"] == 0:
        lineas.append("- Ningun pedido llego al modelo: revisa la clave en .env "
                      "y el modelo en config.toml.")
        return "\n".join(lineas)
    meta_lat = CONFIG["kpi"]["meta_latencia_ms"]
    meta_costo = CONFIG["kpi"]["meta_costo_usd"]
    lineas.append(f"- Meta de latencia (PE1): {meta_lat} ms -> "
                  f"{'cumple' if m['latencia'] <= meta_lat else 'no cumple'}")
    lineas.append(f"- Meta de costo por pedido (PE1): {meta_costo} USD -> "
                  f"{'cumple' if m['costo'] <= meta_costo else 'no cumple'}")
    if datos["plan"] == "gratis":
        lineas.append("- Plan gratuito: no pagas, pero el costo se calcula con la tarifa "
                      "paga para que la medicion sirva para decidir.")
    return "\n".join(lineas)


def tabla_comparativa(mediciones: list[dict]) -> str:
    lineas = [
        "| Proveedor | Modelo | Plan | Validados | Tokens promedio (entrada / salida) "
        "| Costo USD promedio | Latencia ms promedio |",
        "|---|---|---|---|---|---|---|",
    ]
    for m in mediciones:
        datos = datos_proveedor(m["proveedor"])
        lineas.append(f"| {m['proveedor']} | {datos['modelo']} | {datos['plan']} "
                      f"| {m['validadas']} de {len(m['filas'])} "
                      f"| {m['t_in']:.0f} / {m['t_out']:.0f} | {m['costo']:.6f} "
                      f"| {m['latencia']:.0f} |")
    return "\n".join(lineas)


def guardar(nombre: str, texto: str) -> None:
    destino = RAIZ / "resultados" / nombre
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(texto + "\n", encoding="utf-8")
    print(f"\n{texto}\n\nTabla guardada en {destino.relative_to(RAIZ)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Mide 5 pedidos reales")
    parser.add_argument("--proveedor", choices=PROVEEDORES, help="por defecto, el de config.toml")
    parser.add_argument("--todos", action="store_true",
                        help="compara todos los proveedores que tengan clave en .env")
    parser.add_argument("--simulado", action="store_true",
                        help="usa un modelo simulado, sin API key (solo para demostrar el flujo)")
    args = parser.parse_args()

    llamar = None
    if args.simulado:
        from simulado_cultural import simulado_cultural
        llamar = simulado_cultural

    if not args.todos:
        proveedor = proveedor_activo(args.proveedor)
        guardar(f"medicion_{proveedor}.md", tabla_detallada(medir(proveedor, llamar)))
        return

    con_clave = [p for p in PROVEEDORES if not falta_clave(p)]
    if not con_clave:
        print("No hay ninguna clave en .env. Completa al menos una y volve a probar.")
        return
    mediciones = [medir(p) for p in con_clave]
    texto = "\n\n".join(tabla_detallada(m) for m in mediciones)
    guardar("comparacion.md", tabla_comparativa(mediciones) + "\n\n" + texto)


if __name__ == "__main__":
    main()
