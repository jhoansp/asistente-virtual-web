"""Pruebas de la descarga de reportes de GitHub y del control de calidad (sin red)."""

import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import descargar_revisadas as dr  # noqa: E402
from control_calidad import comparar  # noqa: E402


def github_falso(reportes):
    """Imita la API de issues: pagina con per_page/page y guarda las consultas recibidas."""
    consultas = []

    def obtener_json(url, token):
        consultas.append(url)
        p = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        pagina, tamano = int(p["page"]), int(p["per_page"])
        return reportes[(pagina - 1) * tamano:pagina * tamano]

    return obtener_json, consultas


def reporte(numero, frase, correcta, **extra):
    return {"number": numero, "body": f"frase: {frase}\nentendi: otro\ncorrecta: {correcta}\n", **extra}


class TestDescargar(unittest.TestCase):
    def test_filtra_y_quita_duplicados(self):
        reportes = [
            reporte(3, "Clima en QUITO!", "clima_actual"),                 # duplicado (el 1 es mas antiguo)
            reporte(1, "clima en Quito", "clima_actual"),
            reporte(2, "dime algo", "inventada"),                          # intencion que no existe
            reporte(4, "dime algo", "otro"),
            {"number": 5, "body": "texto libre sin formato"},             # no sigue el formato
            reporte(6, "x" * 300, "otro"),                                 # demasiado larga
            reporte(7, "hola que tal", "saludo", pull_request={}),        # un pull request, no un reporte
        ]
        obtener, consultas = github_falso(reportes)
        resultado = dr.descargar("dueno/repo", "token", obtener)
        self.assertEqual(resultado, [("clima en Quito", "clima_actual"), ("dime algo", "otro")])
        # Solo pide reportes con la etiqueta que pone el dueno del repositorio
        self.assertIn("labels=revisada", consultas[0])
        self.assertIn("/repos/dueno/repo/issues", consultas[0])

    def test_pagina_resultados(self):
        reportes = [reporte(i, f"frase {i}", "otro") for i in range(dr.POR_PAGINA + 5)]
        obtener, consultas = github_falso(reportes)
        self.assertEqual(len(dr.descargar("dueno/repo", "", obtener)), len(reportes))
        self.assertEqual(len(consultas), 2)

    def test_huella_detecta_cambios(self):
        with tempfile.TemporaryDirectory() as carpeta:
            csv_ = Path(carpeta) / "revisadas.csv"
            huella = Path(carpeta) / "huella.txt"
            filas = [("clima en Lima", "clima_actual")]
            self.assertTrue(dr.guardar(filas, csv_, huella))   # primera vez: cambio
            self.assertFalse(dr.guardar(filas, csv_, huella))  # mismas frases: sin cambio
            self.assertTrue(dr.guardar(filas + [("hola", "saludo")], csv_, huella))


class TestControlCalidad(unittest.TestCase):
    def metricas(self, precision, ejemplos=100):
        return {"precision_prueba_manual": precision, "ejemplos_entrenamiento": ejemplos}

    def test_aprueba_si_mejora_o_iguala(self):
        self.assertTrue(comparar(self.metricas(0.9), self.metricas(0.9))[0])
        self.assertTrue(comparar(self.metricas(0.9), self.metricas(0.95))[0])

    def test_rechaza_si_empeora(self):
        self.assertFalse(comparar(self.metricas(1.0), self.metricas(0.9667))[0])

    def test_rechaza_si_suben_las_dudosas(self):
        anterior = dict(self.metricas(1.0), dudosas_prueba_manual=0.07)
        self.assertFalse(comparar(anterior, dict(self.metricas(1.0), dudosas_prueba_manual=0.2))[0])
        self.assertTrue(comparar(anterior, dict(self.metricas(1.0), dudosas_prueba_manual=0.05))[0])

    def test_sin_dudosas_en_metricas_antiguas(self):
        # Las metricas de antes de este campo no lo traen: solo se compara la precision
        nueva = dict(self.metricas(1.0), dudosas_prueba_manual=0.5)
        self.assertTrue(comparar(self.metricas(1.0), nueva)[0])


class TestIntenciones(unittest.TestCase):
    def test_coinciden_con_el_modelo(self):
        # Si se agrega una intencion al modelo hay que agregarla aqui y en web/reportes.js
        clases = json.loads((RAIZ / "modelo" / "clases.json").read_text(encoding="utf-8"))
        self.assertEqual(set(clases), dr.INTENCIONES)
        reportes_js = (RAIZ / "web" / "reportes.js").read_text(encoding="utf-8")
        self.assertTrue(all(f"{c}:" in reportes_js for c in clases))


if __name__ == "__main__":
    unittest.main()
