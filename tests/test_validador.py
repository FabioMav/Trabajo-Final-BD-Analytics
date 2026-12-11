# -*- coding: utf-8 -*-
"""Pruebas del validador del lote (se ejecutan en GitHub Actions antes de validar el lote real)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import validar  # noqa: E402

FC = {"handle": "7862114221923", "nombre": "Live Collagen X 10G", "precio_bs": "8.40",
      "precio_anterior_bs": None, "fecha_captura": "2026-12-01T19:47:30Z"}
HX = {"id_producto": "605090", "nombre": "Super Collagen Plus Vitamina C x 120 t", "precio_bs": "260.00",
      "precio_anterior_bs": None, "fecha_captura": "2026-12-08T21:04:13Z"}


def lote(fc_filas, hx_filas):
    d = tempfile.mkdtemp()
    for nombre, filas in (("farmacorp", fc_filas), ("hipermaxi", hx_filas)):
        with open(os.path.join(d, f"{nombre}.json"), "w", encoding="utf-8") as f:
            json.dump(filas, f)
    return d


class TestValidador(unittest.TestCase):
    def test_lote_valido(self):
        self.assertEqual(validar.validar_lote(lote([FC], [HX])), [])

    def test_precio_negativo(self):
        errores = validar.validar_lote(lote([{**FC, "precio_bs": "-5"}], [HX]))
        self.assertTrue(any("precio_bs" in e and "fuera del rango" in e for e in errores))

    def test_precio_no_numerico(self):
        errores = validar.validar_lote(lote([FC], [{**HX, "precio_bs": "abc"}]))
        self.assertTrue(any("no es un número" in e for e in errores))

    def test_precio_demasiado_alto(self):
        self.assertTrue(validar.validar_lote(lote([{**FC, "precio_bs": "99999"}], [HX])))

    def test_nombre_vacio(self):
        errores = validar.validar_lote(lote([{**FC, "nombre": ""}], [HX]))
        self.assertTrue(any("'nombre'" in e for e in errores))

    def test_id_repetido(self):
        errores = validar.validar_lote(lote([FC, FC], [HX]))
        self.assertTrue(any("repetido" in e for e in errores))

    def test_falta_columna(self):
        sin_precio = {k: v for k, v in HX.items() if k != "precio_bs"}
        errores = validar.validar_lote(lote([FC], [sin_precio]))
        self.assertTrue(any("faltan columnas" in e for e in errores))

    def test_precio_anterior_vacio_es_valido(self):
        self.assertEqual(validar.validar_lote(lote([{**FC, "precio_anterior_bs": ""}], [HX])), [])

    def test_falta_archivo(self):
        d = tempfile.mkdtemp()
        self.assertTrue(validar.validar_lote(d))


class TestLoteDelRepositorio(unittest.TestCase):
    def test_referencia_es_valida(self):
        raiz = os.path.join(os.path.dirname(__file__), "..")
        self.assertEqual(validar.validar_lote(os.path.join(raiz, "datos", "referencia")), [])


if __name__ == "__main__":
    unittest.main()
