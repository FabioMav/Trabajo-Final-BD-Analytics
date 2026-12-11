# Precios de vitaminas y suplementos: Farmacorp vs. Hipermaxi

Proyecto integrador de **Big Data Analytics** (UNIVALLE) · Fabio Mavric · diciembre de 2026

Este repositorio compara los precios **publicados en línea** de vitaminas y suplementos de **Farmacorp** (negocio analizado) con los de **Hipermaxi Farmacia** (competidor), en Santa Cruz. Valida cada lote de datos, aplica un modelo de precio entrenado en Colab, genera un dashboard y un informe de monitoreo con Evidently, y publica todo en GitHub Pages **solo si las comprobaciones pasan**.

> Estudio académico independiente. No implica respaldo de Farmacorp ni de Hipermaxi. Los datos son precios publicados: no permiten conocer ventas, demanda, stock ni rentabilidad.

## Estructura

```
datos/
  referencia/   farmacorp.json, hipermaxi.json   captura inicial (fija): Farmacorp 01/12, Hipermaxi 08/12
  lote/         farmacorp.json, hipermaxi.json   lote que procesa cada ejecución (originales de Apify)
modelo/
  modelo_precio.joblib      Pipeline de scikit-learn (transformaciones + Random Forest)
  metricas.json             MAE del modelo y de la referencia en el conjunto de prueba
  shap_global.json          importancia de cada variable (SHAP)
  prueba_predicciones.csv   ejemplos: precio real, estimado del modelo y de la referencia
src/
  preparacion.py   reglas de limpieza, atributos y emparejamiento (las mismas del notebook)
  pipeline.py      une los pasos de preparación para una carpeta de datos
  validar.py       validador estricto del lote original (falla con código 1)
  procesar.py      prepara el lote, aplica el modelo y escribe public/data/dashboard.json
  monitoreo.py     compara referencia vs. lote con Evidently -> public/monitoreo.html
  entrenar.py      reproduce el entrenamiento del notebook (no corre en Actions)
tests/test_validador.py   pruebas del validador
sitio/            index.html, app.js, estilos.css, vendor/chart.umd.js (Chart.js 4.4.1)
.github/workflows/pipeline.yml
```

## Cómo reproducir el procesamiento

Requiere Python 3.13.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m unittest discover -s tests -v                    # 1. pruebas del validador
python src/validar.py datos/lote                           # 2. validar el lote
python src/procesar.py datos/lote public                   # 3. preparar + modelo + dashboard.json
python src/monitoreo.py datos/referencia datos/lote public # 4. Evidently
cp -r sitio/* public/                                      # 5. armar el sitio
python -m http.server -d public 8000                       # ver en http://localhost:8000
```

Para volver a entrenar el modelo (no hace falta para procesar): `pip install shap` y `python src/entrenar.py datos/referencia modelo`.

## Qué hace el workflow (`.github/workflows/pipeline.yml`)

En cada push a `main`:

- **ci**: instala dependencias → corre las pruebas del validador → **valida el lote** (si una fila incumple una regla, el job falla y nada se publica) → procesa el lote y aplica el modelo guardado (no reentrena) → genera el informe de Evidently → sube la carpeta `public/` como artefacto de esta ejecución.
- **cd** (`needs: ci`): publica en GitHub Pages ese mismo artefacto. Si `ci` falla, `cd` se omite y el sitio conserva la última versión válida.

El dashboard muestra al pie el **commit** con el que se generó.

## Reglas del validador (`src/validar.py`)

| Regla | Acción si falla |
|---|---|
| Existen `farmacorp.json` e `hipermaxi.json` y se leen como JSON con filas | Lote rechazado |
| Columnas obligatorias (id, nombre, precio_bs, fecha_captura) | Lote rechazado |
| `nombre` no vacío | Lote rechazado |
| `precio_bs` numérico, mayor que 0 y menor que 5.000 Bs | Lote rechazado |
| `precio_anterior_bs` vacío o numérico no negativo | Lote rechazado |
| id de producto sin repetir dentro de la tienda | Lote rechazado |

El validador revisa los **originales** antes de cualquier limpieza: un dato inválido no se corrige ni se descarta en silencio.

## Escenarios demostrados

| # | Cambio | Resultado esperado |
|---|---|---|
| 1 | Publicación inicial: `datos/lote` = captura de referencia | ci y cd en verde; Pages muestra el commit |
| 2 | Actualización válida: `datos/lote` = captura del 11/12 | ci y cd en verde; indicadores, predicciones y Evidently actualizados |
| 3 | Error controlado: un `precio_bs` negativo en `datos/lote/farmacorp.json` | ci falla en «Validar el lote»; cd omitido; Pages conserva el commit del escenario 2 |
| 4 | Recuperación: se restaura el valor original | ci y cd en verde; Pages muestra el nuevo commit |

## Fuentes

- Farmacorp: https://farmacorp.com/collections/vitaminas-y-suplementos (Apify, Cheerio Scraper, listado JSON público de la colección)
- Hipermaxi Farmacia Pampa de la Isla: https://www.hipermaxi.com/santa-cruz/farmacia-pampa-de-la-isla/seccion/203 (Apify, Web Scraper)

Apoyo de IA: el código se desarrolló con asistencia de Claude (Anthropic) y se verificó ejecutando las pruebas, el validador y el flujo completo, y contrastando los indicadores del dashboard con los calculados en Python.
