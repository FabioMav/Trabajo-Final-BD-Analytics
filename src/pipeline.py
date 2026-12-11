# -*- coding: utf-8 -*-
"""Integra preparacion.py en un solo paso: originales de una captura -> tabla de productos y pares."""
import os

import numpy as np
import pandas as pd

import preparacion as P

# Revisión manual (etapa 2): pares que el emparejamiento automático propone pero NO son el mismo producto
DESCARTADOS = ["Fibra Venet Saborizada"]

CAT = ["fuente", "marca", "tipo", "forma"]
NUM = ["cantidad_unidades", "dosis_mg", "dosis_ui", "contenido_g", "contenido_ml"]


def preparar(carpeta):
    """Lee farmacorp.json e hipermaxi.json de una carpeta y devuelve (productos, pares, log)."""
    crudo_fc = P.leer_farmacorp(os.path.join(carpeta, "farmacorp.json"))
    crudo_hx = P.leer_hipermaxi(os.path.join(carpeta, "hipermaxi.json"))
    fc, log_fc = P.validar(crudo_fc)
    hx, log_hx = P.validar(crudo_hx)
    marcas = crudo_fc["marca_fuente"].dropna().unique()
    fc = P.agregar_atributos(fc, marcas)
    hx = P.agregar_atributos(hx, marcas)

    pares = P.emparejar(fc, hx)
    if len(pares):
        pares = pares[~pares["nombre_hipermaxi"].str.contains("|".join(DESCARTADOS), case=False)].reset_index(drop=True)

    productos = P.asignar_grupos(pd.concat([fc, hx], ignore_index=True), pares)
    productos = productos[~productos["es_accesorio"]].reset_index(drop=True)
    log = pd.concat([log_fc, log_hx], ignore_index=True)
    return productos, pares, log


def matriz(productos):
    X = productos[CAT + NUM].copy()
    X["forma"] = X["forma"].fillna("desconocida")
    return X


def fechas(productos):
    """Fecha de captura (día) de cada fuente."""
    out = {}
    for fuente, g in productos.groupby("fuente"):
        f = pd.to_datetime(g["fecha_captura"], errors="coerce", utc=True).dropna()
        out[fuente] = f.min().strftime("%Y-%m-%d") if len(f) else None
    return out


def a_json(valor):
    """Convierte NaN/numpy a tipos que JSON acepta."""
    if isinstance(valor, (np.floating, float)):
        return None if np.isnan(valor) else round(float(valor), 4)
    if isinstance(valor, (np.integer,)):
        return int(valor)
    if isinstance(valor, (np.bool_,)):
        return bool(valor)
    return valor
