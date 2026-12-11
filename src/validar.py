# -*- coding: utf-8 -*-
"""
Validador estricto del lote de entrada (etapa 5).

Revisa los archivos ORIGINALES exportados de Apify, antes de cualquier limpieza:
si una fila incumple una regla, el lote se rechaza y el programa termina con código 1,
para que GitHub Actions bloquee la publicación. Nada se corrige ni se descarta en silencio.

Uso:  python src/validar.py datos/lote
"""
import json
import math
import os
import sys

PRECIO_MAX = 5000.0
OBLIGATORIOS = {
    "farmacorp": ["handle", "nombre", "precio_bs", "fecha_captura"],
    "hipermaxi": ["id_producto", "nombre", "precio_bs", "fecha_captura"],
}
CLAVE = {"farmacorp": "handle", "hipermaxi": "id_producto"}


def _numero(valor):
    """Convierte '8.40', 'Bs 8,40' u 8.4 a float. Devuelve None si no se puede."""
    if valor is None:
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return float(valor)
    texto = str(valor).replace("Bs", "").replace(",", ".").strip()
    try:
        return float(texto)
    except ValueError:
        return None


def validar_archivo(ruta, fuente):
    """Devuelve la lista de errores del archivo (vacía si es válido)."""
    errores = []
    nombre = os.path.basename(ruta)
    try:
        with open(ruta, encoding="utf-8") as f:
            filas = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        return [f"{nombre}: no se puede leer como JSON ({e})"]
    if not isinstance(filas, list) or not filas:
        return [f"{nombre}: el archivo no contiene filas"]

    faltan = [c for c in OBLIGATORIOS[fuente] if c not in filas[0]]
    if faltan:
        return [f"{nombre}: faltan columnas obligatorias {faltan}"]

    vistos = {}
    for i, fila in enumerate(filas, start=1):
        for campo in OBLIGATORIOS[fuente]:
            if fila.get(campo) in (None, ""):
                errores.append(f"{nombre}, fila {i}, campo '{campo}': vacío")
        if not str(fila.get("nombre") or "").strip():
            continue
        precio = _numero(fila.get("precio_bs"))
        if precio is None or math.isnan(precio):
            errores.append(f"{nombre}, fila {i}, campo 'precio_bs': '{fila.get('precio_bs')}' no es un número")
        elif not (0 < precio < PRECIO_MAX):
            errores.append(f"{nombre}, fila {i}, campo 'precio_bs': {precio} fuera del rango (0, {PRECIO_MAX:.0f}) Bs")
        anterior = fila.get("precio_anterior_bs")
        if anterior not in (None, ""):
            a = _numero(anterior)
            if a is None or a < 0:
                errores.append(f"{nombre}, fila {i}, campo 'precio_anterior_bs': '{anterior}' no es válido")
        clave = str(fila.get(CLAVE[fuente]))
        if clave in vistos:
            errores.append(f"{nombre}, fila {i}, campo '{CLAVE[fuente]}': '{clave}' repetido (ya está en la fila {vistos[clave]})")
        else:
            vistos[clave] = i
    return errores


def validar_lote(carpeta):
    errores = []
    for fuente in ("farmacorp", "hipermaxi"):
        ruta = os.path.join(carpeta, f"{fuente}.json")
        if not os.path.exists(ruta):
            errores.append(f"falta el archivo {ruta}")
            continue
        errores += validar_archivo(ruta, fuente)
    return errores


def main():
    carpeta = sys.argv[1] if len(sys.argv) > 1 else "datos/lote"
    errores = validar_lote(carpeta)
    if errores:
        print(f"VALIDACIÓN FALLIDA: {len(errores)} error(es) en {carpeta}")
        for e in errores[:50]:
            print("  -", e)
        sys.exit(1)
    print(f"OK: el lote {carpeta} cumple todas las reglas.")


if __name__ == "__main__":
    main()
