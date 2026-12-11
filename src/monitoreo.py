# -*- coding: utf-8 -*-
"""
Monitoreo (etapa 6): compara el lote actual con la captura de referencia usando Evidently.

Genera public/monitoreo.html (informe de Evidently) y public/data/monitoreo.json (resumen
para el dashboard: cobertura por tienda, productos nuevos y retirados, columnas con cambio).
Un cambio de distribución es una SEÑAL para investigar; no demuestra que el modelo empeoró.

Uso:  python src/monitoreo.py datos/referencia datos/lote public
"""
import json
import os
import sys
import warnings

warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(__file__))
from pipeline import fechas, preparar  # noqa: E402

NUM = ["precio_bs", "precio_lista_bs", "precio_unitario_bs", "descuento_pct"]
CAT = ["fuente", "forma", "tipo"]


def main(carpeta_ref="datos/referencia", carpeta_act="datos/lote", salida="public"):
    from evidently import DataDefinition, Dataset, Report
    from evidently.presets import DataDriftPreset

    ref, _, _ = preparar(carpeta_ref)
    act, _, _ = preparar(carpeta_act)

    definicion = DataDefinition(numerical_columns=NUM, categorical_columns=CAT)
    reporte = Report([DataDriftPreset(drift_share=0.5)])
    snap = reporte.run(Dataset.from_pandas(act[NUM + CAT], data_definition=definicion),
                       Dataset.from_pandas(ref[NUM + CAT], data_definition=definicion))
    os.makedirs(os.path.join(salida, "data"), exist_ok=True)
    snap.save_html(os.path.join(salida, "monitoreo.html"))

    columnas, share = [], None
    for m in snap.dict()["metrics"]:
        nombre = m["metric_name"]
        if nombre.startswith("DriftedColumnsCount"):
            share = m["value"]["share"]
        elif nombre.startswith("ValueDrift"):
            col = nombre.split("column=")[1].split(",")[0]
            metodo = nombre.split("method=")[1].split(",")[0]
            p = float(m["value"])
            columnas.append({"columna": col, "metodo": metodo, "p_valor": round(p, 4), "cambio": p < 0.05})

    cobertura = {}
    for fuente in ("farmacorp", "hipermaxi"):
        r_ids = set(ref.loc[ref["fuente"] == fuente, "id_producto"])
        a_ids = set(act.loc[act["fuente"] == fuente, "id_producto"])
        comunes = act[(act["fuente"] == fuente) & act["id_producto"].isin(r_ids)].merge(
            ref[ref["fuente"] == fuente][["id_producto", "precio_bs"]], on="id_producto", suffixes=("", "_ref"))
        cobertura[fuente] = {
            "productos_referencia": len(r_ids), "productos_actual": len(a_ids),
            "nuevos": len(a_ids - r_ids), "retirados": len(r_ids - a_ids),
            "precio_cambiado": int((comunes["precio_bs"] - comunes["precio_bs_ref"]).abs().gt(0.005).sum()),
        }

    resumen = {
        "fechas_referencia": fechas(ref), "fechas_actual": fechas(act),
        "filas_referencia": len(ref), "filas_actual": len(act),
        "proporcion_columnas_con_cambio": share,
        "columnas": columnas, "cobertura": cobertura,
        "regla": "p-valor < 0,05 = cambio de distribución (K-S para numéricas; chi-cuadrado o Z para categóricas)",
    }
    with open(os.path.join(salida, "data", "monitoreo.json"), "w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=1)
    print("OK: monitoreo.html y monitoreo.json generados")
    print(json.dumps({"share": share, "cobertura": cobertura}, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
