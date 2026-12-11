# -*- coding: utf-8 -*-
"""
Preparación de los catálogos de vitaminas y suplementos (Farmacorp e Hipermaxi).

Este módulo es la única fuente de las reglas de la etapa 2: lo usan el notebook de Colab
y, más adelante, el workflow de GitHub Actions (procesar.py), para que las transformaciones
sean exactamente las mismas en los dos lugares.
"""
import json
import re
import unicodedata

import numpy as np
import pandas as pd

PRECIO_MAX = 5000.0
COLUMNAS = ["fuente", "id_producto", "nombre", "marca_fuente", "precio_bs", "precio_anterior_bs",
            "disponible", "url_producto", "fecha_captura"]


# ----------------------------------------------------------------------------- lectura
def leer_farmacorp(ruta):
    """Lee el JSON exportado de Cheerio Scraper (listado JSON de la colección)."""
    with open(ruta, encoding="utf-8") as f:
        filas = json.load(f)
    df = pd.DataFrame(filas)
    return pd.DataFrame({
        "fuente": "farmacorp",
        "id_producto": df["handle"].astype(str),
        "nombre": df["nombre"],
        "marca_fuente": df["marca"],
        "precio_bs": df["precio_bs"],
        "precio_anterior_bs": df.get("precio_anterior_bs"),
        "disponible": df.get("disponible"),
        "url_producto": df.get("url_producto"),
        "fecha_captura": df["fecha_captura"],
    })


def _hipermaxi_desde_texto(item):
    """Formato de Website Content Crawler: un bloque de texto donde cada producto termina en 'Agregar'."""
    texto = re.sub(r"\s+", " ", item.get("text") or "")
    filas = []
    for trozo in re.split(r"\bAgregar\b", texto):
        precios = re.findall(r"Bs\.?\s*(\d+(?:[.,]\d{1,2})?)", trozo)
        if not precios:
            continue
        nombre = trozo[:re.search(r"Bs\.?\s*\d", trozo).start()]
        nombre = re.sub(r"^.*VITAMINAS Y SUPLEMENTOS", "", nombre)
        nombre = re.sub(r"-?\d+\s*%\s*OFF", "", nombre, flags=re.I).strip(" -|")
        if not nombre:
            continue
        filas.append({
            "nombre": nombre,
            "precio_bs": precios[0].replace(",", "."),
            "precio_anterior_bs": precios[1].replace(",", ".") if len(precios) > 1 else None,
        })
    df = pd.DataFrame(filas)
    # Sin identificador en el texto: se usa el nombre normalizado como id estable
    df["id_producto"] = df["nombre"].map(lambda n: "txt-" + normalizar(n).replace(" ", "-"))
    df["url_producto"] = None
    fecha = (item.get("crawl") or {}).get("loadedTime") or (item.get("metadata") or {}).get("loadedTime")
    df["fecha_captura"] = fecha
    return df


def leer_hipermaxi(ruta):
    """Acepta el JSON de Web Scraper (una fila por producto) o el de Website Content Crawler (texto)."""
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    items = datos if isinstance(datos, list) else [datos]
    if items and "text" in items[0] and "nombre" not in items[0]:
        df = pd.concat([_hipermaxi_desde_texto(it) for it in items], ignore_index=True)
    else:
        df = pd.DataFrame(items)
    return pd.DataFrame({
        "fuente": "hipermaxi",
        "id_producto": df["id_producto"].astype(str),
        "nombre": df["nombre"],
        "marca_fuente": None,
        "precio_bs": df["precio_bs"],
        "precio_anterior_bs": df.get("precio_anterior_bs"),
        "disponible": True,
        "url_producto": df.get("url_producto"),
        "fecha_captura": df.get("fecha_captura"),
    })


# ----------------------------------------------------------------------------- validación
def _a_numero(serie):
    return pd.to_numeric(serie.astype(str).str.replace("Bs", "", regex=False)
                         .str.replace(",", ".", regex=False).str.strip()
                         .replace({"None": np.nan, "nan": np.nan, "": np.nan}), errors="coerce")


def validar(df):
    """Aplica las reglas de la etapa 2. Devuelve (filas válidas, log de problemas)."""
    log = []
    faltan = [c for c in ["fuente", "nombre", "precio_bs", "fecha_captura"] if c not in df.columns]
    if faltan:
        raise ValueError(f"Lote rechazado: faltan columnas obligatorias {faltan}")

    df = df.copy()
    df["precio_bs"] = _a_numero(df["precio_bs"])
    df["precio_anterior_bs"] = _a_numero(df["precio_anterior_bs"])

    invalido = df["precio_bs"].isna() | (df["precio_bs"] <= 0) | (df["precio_bs"] >= PRECIO_MAX)
    for _, f in df[invalido].iterrows():
        log.append({"fuente": f["fuente"], "id_producto": f["id_producto"], "campo": "precio_bs",
                    "problema": "precio no numérico, <= 0 o >= 5000", "accion": "fila excluida"})
    sin_nombre = df["nombre"].isna() | (df["nombre"].astype(str).str.strip() == "")
    for _, f in df[sin_nombre].iterrows():
        log.append({"fuente": f["fuente"], "id_producto": f["id_producto"], "campo": "nombre",
                    "problema": "nombre vacío", "accion": "fila excluida"})
    df = df[~(invalido | sin_nombre)]

    dup = df.duplicated(["fuente", "id_producto"], keep="first")
    for _, f in df[dup].iterrows():
        log.append({"fuente": f["fuente"], "id_producto": f["id_producto"], "campo": "id_producto",
                    "problema": "duplicado en el lote", "accion": "se conserva el primero"})
    df = df[~dup]

    # Precio anterior: null, 0 o no mayor que el precio actual = sin promoción
    df.loc[~(df["precio_anterior_bs"] > df["precio_bs"]), "precio_anterior_bs"] = np.nan
    return df.reset_index(drop=True), pd.DataFrame(log, columns=["fuente", "id_producto", "campo", "problema", "accion"])


# ----------------------------------------------------------------------------- atributos
def normalizar(s):
    s = unicodedata.normalize("NFKD", str(s).lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


ACCESORIOS = r"porta\s*pastill|pill\s*box|organizador"
UNIDAD = (r"(tabletas?|tab\b\.?|t\b|comprimidos?|comp\b\.?|c[aá]psulas?|caps?\b\.?|softgels?|sobres?|"
          r"ampollas?|amp\b\.?|viales?|gomitas?|gomas?|gummies|perlas?|grageas?|sticks?|sob\b\.?|sb\b|unidades)")

FORMAS = [  # orden importa: se asigna la primera que coincide
    ("gomita", r"gomitas?|gummies|\bgomas\b"),
    ("sobre", r"\bsobres?\b|sachets?|\bstick|\bsob\b|\dsob\b|\bsb\b"),
    ("ampolla", r"ampollas?|viales?|\bamp\b"),
    ("capsula", r"c[aá]psulas?|\bcaps?\b|\dcaps?\b|softgels?|perlas?"),
    ("tableta", r"tabletas?|comprimidos?|\bcomp\b|\bc omp\b|\btab\b|grageas?|eferv|\bx \d+ ?t\b|masticables?"),
    ("liquido", r"jarabes?|\bjbe\b|suspensi[oó]n|soluci[oó]n|gotas|\bgtas\b|emulsi[oó]n|\d\s*ml\b|\bml\b"),
    ("polvo", r"polvo|\bscoop|\bpote\b|\blata\b|\d\s*(g|gr|kg)\b|\bx\s*\d+\s*(g|gr|kg)\b"),
]

TIPOS = [  # orden importa
    ("colageno", r"colag|collagen|hidrolageno"),
    ("proteina_aminoacidos", r"protein|whey|bcaa|glutamin|amino|citrul|creatin|argin|lysin|glutath"),
    ("nutricion_completa", r"pediasure|ensure|primaplus|fontactiv|pvm|nutrinat|batido|diabest|ovocare|forty|vivex|maddre dha .* \d+ ?g"),
    ("omega", r"omega|fish oil|dha|epa|primula"),
    ("hierro_prenatal", r"hierro|ferr|prenatal|maternal|folico|fortalex"),
    ("multivitaminico", r"multi|full spectrum|centrum|supradyn|complex|pan vimin|immuvit|cerebrin|tonico|nutrivitamin|apetitol|vita toro|dextroamin|xtra vigor"),
    ("complejo_b", r"complejo b|vitamina b|\bb12\b|\bb1\b|\bb6\b|tiamina|coba vimin|b vimin|neurobion|balanced b"),
    ("vitamina_c", r"vitamina c|vitamin c|vitamicin c|vit c|triple c|\bc vimin\b|acido ascorbico|redoxon"),
    ("vitamina_d", r"vitamina d|vit d|\bd3\b|deblax|ensolvit|acd vimin|derovit"),
    ("vitamina_e", r"vitamina e|vitamin e"),
    ("magnesio", r"magnesi"),
    ("calcio", r"calcio|calcium|osteovit|steovit|vical"),
    ("zinc", r"\bzinc\b"),
    ("biotina", r"biotin"),
    ("probiotico", r"probiot|lactobac|acidophil|biogaia|bagovital|bacillus|baciflora|deoflora"),
    ("articular", r"glucosamin|condroitin"),
    ("sueno", r"melaton"),
    ("hierbas_antioxidantes", r"curcuma|ginkgo|echinacea|prostaguard|noni|resveratrol|\bnad\b|colostrum|garlic|\bajo\b|cranberry|arandano|saw palmetto|isoflavona|shark|cartilag|maca|warmi|gluco aid"),
    ("fibra", r"fibra|linaza|psyllium"),
]

MARCAS_EXTRA = ["alfa", "xtralife", "terbol", "vimin", "colnatur", "carolina", "maddre", "pediasure",
                "fontactiv", "primaplus", "pvm", "deblax", "ensolvit", "isoton", "nutrazul", "la justicia",
                "hidrolageno", "bagovital", "derovit", "evix", "immuvit", "fortalex", "ferricom", "inti",
                "biogaia", "gnc", "21 century", "natures bounty", "solquifar", "live", "miki", "noni"]


def _primera(texto, reglas):
    for etiqueta, patron in reglas:
        if re.search(patron, texto):
            return etiqueta
    return None


def _cantidad(n):
    """Unidades por envase: el número que va justo antes de la palabra de la unidad."""
    m = re.findall(r"(\d+)\s*" + UNIDAD, n)
    if m:
        return max(int(x[0]) for x in m)
    if re.search(r"\bx\s*(unidad|tableta|tab|sobre|sob|ampolla|amp|capsula|c[aá]psula|cap|comp|gragea)\b", n):
        return 1
    return np.nan


def _dosis(n):
    """Dosis principal: en mg (mcg convertidos) y en UI por separado."""
    mg = re.search(r"(\d+(?:[.,]\d+)?)\s*(mg|mcg|µg)\b", n)
    ui = re.search(r"(\d+(?:[.,]\d+)?)\s*(ui|iu)\b", n)
    dosis_mg = np.nan
    if mg:
        v = float(mg.group(1).replace(",", "."))
        dosis_mg = v / 1000 if mg.group(2) in ("mcg", "µg") else v
    dosis_ui = float(ui.group(1).replace(",", ".")) if ui else np.nan
    return dosis_mg, dosis_ui


def _contenido(n):
    g = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|k|gr|g)\b", n)
    ml = re.search(r"(\d+(?:[.,]\d+)?)\s*ml\b", n)
    cont_g = np.nan
    if g:
        v = float(g.group(1).replace(",", "."))
        cont_g = v * 1000 if g.group(2) in ("kg", "k") else v
    cont_ml = float(ml.group(1).replace(",", ".")) if ml else np.nan
    return cont_g, cont_ml


def agregar_atributos(df, marcas_conocidas=()):
    """Extrae del nombre forma, cantidad, dosis, contenido y tipo; calcula precios derivados."""
    df = df.copy()
    nn = df["nombre"].map(normalizar)
    # versión que conserva el punto entre dígitos para leer decimales
    df["es_accesorio"] = nn.str.contains(ACCESORIOS)
    df["forma"] = nn.map(lambda n: _primera(n, FORMAS))
    df["cantidad_unidades"] = df["nombre"].str.lower().map(_cantidad)
    dosis = df["nombre"].str.lower().map(_dosis)
    df["dosis_mg"] = [d[0] for d in dosis]
    df["dosis_ui"] = [d[1] for d in dosis]
    cont = df["nombre"].str.lower().map(_contenido)
    df["contenido_g"] = [c[0] for c in cont]
    df["contenido_ml"] = [c[1] for c in cont]
    # Si no tiene unidades pero sí contenido, es un envase de polvo o de líquido
    df.loc[df["forma"].isna() & df["contenido_g"].notna(), "forma"] = "polvo"
    df.loc[df["forma"].isna() & df["contenido_ml"].notna(), "forma"] = "liquido"
    df["tipo"] = nn.map(lambda n: _primera(n, TIPOS) or "otro")

    # Algunas "marcas" de la fuente son nombres de nutrientes: no sirven para reconocer la marca en un nombre
    genericas = {"vitamina c", "vitamina", "complejo", "tiamina", "alfa b1", "glucosamin", "inmune", "sigma complex"}
    marcas = sorted({normalizar(m) for m in list(marcas_conocidas) + MARCAS_EXTRA if m} - genericas,
                    key=len, reverse=True)

    def marca(fila, n):
        if isinstance(fila["marca_fuente"], str) and fila["marca_fuente"].strip():
            return normalizar(fila["marca_fuente"])
        for m in marcas:
            if re.search(r"\b" + re.escape(m) + r"\b", n):
                return m
        return n.split(" ")[0]

    df["marca"] = [marca(f, n) for (_, f), n in zip(df.iterrows(), nn)]
    df["marca"] = df["marca"].replace({"ana maria la justicia": "la justicia", "21st century": "21 century"})

    df["en_promocion"] = df["precio_anterior_bs"].notna()
    df["precio_lista_bs"] = df["precio_anterior_bs"].fillna(df["precio_bs"])
    df["descuento_pct"] = np.where(df["en_promocion"],
                                   (df["precio_anterior_bs"] - df["precio_bs"]) / df["precio_anterior_bs"] * 100, 0.0)
    df["precio_unitario_bs"] = df["precio_bs"] / df["cantidad_unidades"]
    df["nombre_norm"] = nn
    return df


# ----------------------------------------------------------------------------- emparejamiento
def _sin_marca(n, marca):
    return re.sub(r"\b" + re.escape(marca) + r"\b", " ", n) if marca else n


def _iguales(a, b, tol=0.05):
    if pd.isna(a) and pd.isna(b):
        return True
    if pd.isna(a) or pd.isna(b):
        return None          # no se puede comparar
    return abs(a - b) <= tol * max(a, b)


def emparejar(fc, hx, umbral=0.55):
    """Busca, para cada producto de Hipermaxi, su equivalente en Farmacorp.

    Candidato = misma marca, mismo tipo de suplemento y misma forma (si se conoce). Se exige igual cantidad, dosis y contenido cuando ambos los tienen.
    estado = 'automatico' si todo coincide y la similitud supera el umbral; 'revisar' si falta
    algún atributo para confirmar.
    """
    import difflib
    pares = []
    for _, h in hx.iterrows():
        cands = fc[(fc["marca"] == h["marca"]) & (fc["tipo"] == h["tipo"])]
        if pd.notna(h["forma"]):
            cands = cands[cands["forma"].isna() | (cands["forma"] == h["forma"])]
        mejor = None
        for _, f in cands.iterrows():
            checks = [_iguales(h[c], f[c]) for c in ("cantidad_unidades", "dosis_mg", "dosis_ui", "contenido_g", "contenido_ml")]
            if any(c is False for c in checks):
                continue
            sim = difflib.SequenceMatcher(None, _sin_marca(h["nombre_norm"], h["marca"]),
                                          _sin_marca(f["nombre_norm"], f["marca"])).ratio()
            if mejor is None or sim > mejor[0]:
                mejor = (sim, f, any(c is None for c in checks))
        if mejor and mejor[0] >= umbral:
            sim, f, incompleto = mejor
            pares.append({
                "id_hipermaxi": h["id_producto"], "nombre_hipermaxi": h["nombre"], "precio_hipermaxi": h["precio_lista_bs"],
                "id_farmacorp": f["id_producto"], "nombre_farmacorp": f["nombre"], "precio_farmacorp": f["precio_lista_bs"],
                "marca": h["marca"], "similitud": round(sim, 2),
                "estado": "revisar" if (incompleto or sim < 0.7) else "automatico",
            })
    p = pd.DataFrame(pares)
    if len(p):
        p = p.sort_values("similitud", ascending=False).drop_duplicates("id_farmacorp")
        p["brecha_pct"] = (p["precio_farmacorp"] - p["precio_hipermaxi"]) / p["precio_hipermaxi"] * 100
    return p.reset_index(drop=True)


def asignar_grupos(df, pares):
    """grupo_producto: el mismo id para un producto y su equivalente en la otra tienda."""
    df = df.copy()
    df["grupo_producto"] = df["fuente"] + ":" + df["id_producto"].astype(str)
    for k, p in pares.iterrows():
        g = f"par:{k}"
        df.loc[(df["fuente"] == "farmacorp") & (df["id_producto"] == p["id_farmacorp"]), "grupo_producto"] = g
        df.loc[(df["fuente"] == "hipermaxi") & (df["id_producto"] == p["id_hipermaxi"]), "grupo_producto"] = g
    return df