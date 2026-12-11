# -*- coding: utf-8 -*-
"""
Entrenamiento del modelo de precio (etapa 3). Es el mismo código del notebook de Colab
(Mavric_Fabio_Etapas_2y3_Preparacion_Modelo.ipynb); se deja aquí para poder reproducirlo.
El workflow de GitHub Actions NO reentrena: solo carga modelo/modelo_precio.joblib.

Uso:  python src/entrenar.py datos/referencia modelo
"""
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, os.path.dirname(__file__))
from pipeline import CAT, NUM, matriz, preparar, fechas  # noqa: E402


def nuevo_pipeline(hoja):
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=3, sparse_output=False), CAT),
        ("num", SimpleImputer(strategy="median", add_indicator=True), NUM),
    ])
    return Pipeline([("pre", pre), ("modelo", RandomForestRegressor(n_estimators=300, min_samples_leaf=hoja, random_state=42))])


def main(carpeta="datos/referencia", salida="modelo"):
    productos, pares, _ = preparar(carpeta)
    X, y, grupos = matriz(productos), np.log(productos["precio_lista_bs"]), productos["grupo_producto"]
    real = productos["precio_lista_bs"]

    i_ent, i_resto = next(GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=42).split(X, y, grupos))
    a, b = next(GroupShuffleSplit(n_splits=1, test_size=0.50, random_state=42).split(X.iloc[i_resto], y.iloc[i_resto], grupos.iloc[i_resto]))
    i_val, i_pru = i_resto[a], i_resto[b]

    def referencia(i_e, i_p):
        med = productos.iloc[i_e].groupby(["forma", "tipo"])["precio_lista_bs"].median()
        gen = productos.iloc[i_e]["precio_lista_bs"].median()
        return np.array([med.get((f, t), gen) for f, t in zip(productos.iloc[i_p]["forma"], productos.iloc[i_p]["tipo"])])

    validacion = {}
    for hoja in [1, 2, 3, 5]:
        m = nuevo_pipeline(hoja).fit(X.iloc[i_ent], y.iloc[i_ent])
        validacion[hoja] = mean_absolute_error(real.iloc[i_val], np.exp(m.predict(X.iloc[i_val])))
    hoja = min(validacion, key=validacion.get)

    i_fin = np.concatenate([i_ent, i_val])
    modelo = nuevo_pipeline(hoja).fit(X.iloc[i_fin], y.iloc[i_fin])
    pred = np.exp(modelo.predict(X.iloc[i_pru]))
    ref = referencia(i_fin, i_pru)
    r = real.iloc[i_pru].values

    def mdape(p):
        return float(np.median(np.abs(p - r) / r) * 100)

    metricas = {
        "mae_modelo_bs": round(float(mean_absolute_error(r, pred)), 2),
        "mae_referencia_bs": round(float(mean_absolute_error(r, ref)), 2),
        "mdape_modelo_pct": round(mdape(pred), 1),
        "mdape_referencia_pct": round(mdape(ref), 1),
        "mae_validacion_por_hoja": {str(k): round(v, 2) for k, v in validacion.items()},
        "min_samples_leaf": int(hoja),
        "n_entrenamiento": int(len(i_fin)), "n_prueba": int(len(i_pru)),
        "n_grupos": int(grupos.nunique()), "predictoras": CAT + NUM,
        "objetivo": "precio_lista_bs (se entrena con su logaritmo)",
        "captura_entrenamiento": fechas(productos),
        "version_sklearn": sklearn.__version__,
    }

    import shap
    pre = modelo.named_steps["pre"]
    xt = pre.transform(X.iloc[i_pru])
    valores = shap.TreeExplainer(modelo.named_steps["modelo"]).shap_values(xt)
    nombres = pre.get_feature_names_out()

    def original(c):
        c = c.split("__", 1)[1]
        for v in CAT + NUM:
            if c == v or c.startswith(v + "_") or c == f"missingindicator_{v}":
                return v
        return c

    imp = pd.DataFrame(np.abs(valores), columns=nombres).T.groupby(original).sum().mean(axis=1).sort_values(ascending=False)

    ejemplos = productos.iloc[i_pru][["fuente", "id_producto", "nombre"]].copy()
    ejemplos["precio_real_bs"] = r
    ejemplos["estimado_modelo_bs"] = pred.round(2)
    ejemplos["estimado_referencia_bs"] = ref.round(2)
    ejemplos["error_modelo_bs"] = (pred - r).round(2)

    os.makedirs(salida, exist_ok=True)
    joblib.dump(modelo, os.path.join(salida, "modelo_precio.joblib"))
    with open(os.path.join(salida, "metricas.json"), "w", encoding="utf-8") as f:
        json.dump(metricas, f, ensure_ascii=False, indent=2)
    with open(os.path.join(salida, "shap_global.json"), "w", encoding="utf-8") as f:
        json.dump(imp.round(4).to_dict(), f, ensure_ascii=False, indent=2)
    ejemplos.to_csv(os.path.join(salida, "prueba_predicciones.csv"), index=False)
    print(json.dumps(metricas, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
