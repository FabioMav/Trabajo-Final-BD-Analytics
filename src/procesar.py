# -*- coding: utf-8 -*-
"""
Procesa el lote de entrada y genera los archivos del dashboard (etapas 2, 4 y 5).

  1. Prepara los originales del lote con las reglas de preparacion.py.
  2. Aplica el modelo guardado (modelo/modelo_precio.joblib), SIN reentrenar.
  3. Calcula los indicadores, hallazgos y recomendaciones a partir de los datos.
  4. Escribe public/data/dashboard.json y public/data/productos_preparados.csv.

Uso:  python src/procesar.py datos/lote public
"""
import json
import os
import sys
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from pipeline import a_json, fechas, matriz, preparar  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def kpis(productos, pares):
    """Las mismas fórmulas que el dashboard calcula en JavaScript (para contrastarlas)."""
    k1 = productos.groupby("fuente")["id_producto"].nunique().to_dict()
    k2 = float(pares["brecha_pct"].mean()) if len(pares) else None
    k3 = (productos.groupby("fuente")["en_promocion"].mean() * 100).round(2).to_dict()
    return {"k1_productos": k1, "k2_brecha_media_pct": None if k2 is None else round(k2, 2), "k3_promocion_pct": k3}


def es(x, d=1, signo=False):
    """Número con coma decimal (formato es-BO)."""
    t = f"{x:+.{d}f}" if signo else f"{x:.{d}f}"
    return t.replace(".", ",")


def textos(productos, pares, metricas):
    """Hallazgos y recomendaciones redactados con los números del lote (no son textos fijos)."""
    h, r = [], []
    if len(pares):
        n = len(pares)
        caros = int((pares["brecha_pct"] > 0.5).sum())
        h.append(f"En {n} productos equivalentes, Farmacorp es más cara en {caros} y nunca más barata por más de 0,5 %: "
                 f"brecha mediana {es(pares['brecha_pct'].median(), 1, True)} %, media {es(pares['brecha_pct'].mean(), 1, True)} %.")
        por_marca = pares.groupby("marca")["brecha_pct"].agg(["mean", "count", "min", "max"])
        por_marca = por_marca[por_marca["count"] >= 2].sort_values("mean", ascending=False)
        if len(por_marca):
            m = por_marca.index[0]
            fila = por_marca.iloc[0]
            h.append(f"La marca {m.title()} concentra las diferencias: en sus {int(fila['count'])} pares, Farmacorp "
                     f"cobra entre {fila['min']:+.0f} % y {fila['max']:+.0f} % más (media {fila['mean']:+.0f} %).")
            top = pares[pares["marca"] == m].sort_values("brecha_pct", ascending=False).head(3)
            r.append(f"Revisar primero el precio de lista de los productos {m.title()} con mayor brecha: "
                     + "; ".join(f"{t.nombre_farmacorp} ({t.brecha_pct:+.0f} %)" for t in top.itertuples()) + ".")
        r.append("En los pares con brecha menor al 3 %, el precio ya está alineado con el competidor: no hace falta actuar.")
    promo = productos.groupby("fuente").agg(p=("en_promocion", "mean"),
                                            d=("descuento_pct", lambda s: s[s > 0].median() if (s > 0).any() else 0))
    if {"farmacorp", "hipermaxi"} <= set(promo.index):
        h.append(f"Promociones: {promo.loc['farmacorp','p']*100:.0f} % de la oferta de Farmacorp y "
                 f"{promo.loc['hipermaxi','p']*100:.0f} % de la de Hipermaxi, con descuentos medianos de "
                 f"{promo.loc['farmacorp','d']:.0f} % y {promo.loc['hipermaxi','d']:.0f} %.")
    h.append(f"El modelo estima el precio de lista con un MAE de {metricas['mae_modelo_bs']:.0f} Bs en productos que no vio, "
             f"frente a {metricas['mae_referencia_bs']:.0f} Bs de la referencia sencilla (mediana por forma y tipo).")
    r.append("Usar el precio estimado solo como señal para revisar un producto, no como precio sugerido: "
             f"el error típico es de unos {metricas['mae_modelo_bs']:.0f} Bs.")
    r.append("Repetir la captura cada semana con los mismos actores y revisar el informe de Evidently antes de decidir.")
    return h, r


def main(carpeta_lote="datos/lote", salida="public"):
    productos, pares, log = preparar(carpeta_lote)
    modelo = joblib.load(os.path.join(RAIZ, "modelo", "modelo_precio.joblib"))
    with open(os.path.join(RAIZ, "modelo", "metricas.json"), encoding="utf-8") as f:
        metricas = json.load(f)
    with open(os.path.join(RAIZ, "modelo", "shap_global.json"), encoding="utf-8") as f:
        shap_global = json.load(f)

    productos["estimado_bs"] = np.exp(modelo.predict(matriz(productos))).round(2)
    productos["dif_estimado_pct"] = ((productos["precio_lista_bs"] - productos["estimado_bs"]) / productos["estimado_bs"] * 100).round(1)

    cols = ["fuente", "id_producto", "nombre", "marca", "tipo", "forma", "cantidad_unidades", "precio_bs",
            "precio_anterior_bs", "precio_lista_bs", "en_promocion", "descuento_pct", "precio_unitario_bs",
            "estimado_bs", "dif_estimado_pct", "url_producto"]
    filas = [{c: a_json(v) for c, v in zip(cols, fila)} for fila in productos[cols].itertuples(index=False)]
    pares_cols = ["nombre_farmacorp", "nombre_hipermaxi", "marca", "precio_farmacorp", "precio_hipermaxi", "brecha_pct", "estado"]
    forma_fc = productos[productos["fuente"] == "farmacorp"].set_index("id_producto")["forma"]
    pares_out = []
    for p in pares.itertuples(index=False):
        d = {c: a_json(getattr(p, c)) for c in pares_cols}
        d["forma"] = a_json(forma_fc.get(p.id_farmacorp))
        pares_out.append(d)

    hallazgos, recomendaciones = textos(productos, pares, metricas)
    salida_data = os.path.join(salida, "data")
    os.makedirs(salida_data, exist_ok=True)
    dashboard = {
        "generado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "commit": os.environ.get("GITHUB_SHA", "local"),
        "repositorio": os.environ.get("GITHUB_REPOSITORY", ""),
        "lote": {"carpeta": carpeta_lote, "fechas_captura": fechas(productos),
                 "productos_validos": productos.groupby("fuente").size().to_dict(),
                 "filas_excluidas_preparacion": int(len(log))},
        "fuentes": {
            "farmacorp": "https://farmacorp.com/collections/vitaminas-y-suplementos",
            "hipermaxi": "https://www.hipermaxi.com/santa-cruz/farmacia-pampa-de-la-isla/seccion/203",
        },
        "unidades": {"precios": "Bs (bolivianos)", "precio_unitario": "Bs por unidad (tableta, cápsula, sobre...)",
                     "brecha": "% respecto del precio de Hipermaxi", "promocion": "% de productos de la tienda"},
        "kpis_python": kpis(productos, pares),
        "productos": filas,
        "pares": pares_out,
        "modelo": {"metricas": metricas, "shap_global": shap_global},
        "hallazgos": hallazgos,
        "recomendaciones": recomendaciones,
        "limitaciones": [
            "Precios publicados en línea de una sucursal de Santa Cruz; no reflejan ventas, demanda, stock ni rentabilidad.",
            "Las dos tiendas se capturaron con Apify en las fechas indicadas; los precios pueden cambiar entre capturas.",
            "Los equivalentes se emparejan por marca, tipo, forma, cantidad y dosis, con revisión manual; puede faltar alguno.",
            "El precio estimado se calcula para todos los productos, incluidos los usados para entrenar; el error real del modelo es el MAE de prueba.",
            "SHAP describe cómo usa el modelo cada variable; no demuestra causalidad.",
        ],
    }
    with open(os.path.join(salida_data, "dashboard.json"), "w", encoding="utf-8") as f:
        json.dump(dashboard, f, ensure_ascii=False, indent=1)
    productos.to_csv(os.path.join(salida_data, "productos_preparados.csv"), index=False)
    pares.to_csv(os.path.join(salida_data, "pares_equivalentes.csv"), index=False)
    print(f"OK: {len(productos)} productos, {len(pares)} pares -> {salida_data}/dashboard.json")
    print("KPIs (Python):", json.dumps(dashboard["kpis_python"], ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
