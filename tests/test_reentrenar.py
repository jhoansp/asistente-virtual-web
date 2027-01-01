"""Pruebas de la descarga desde Supabase y del control de calidad (sin red)."""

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


def supabase_falso(filas):
    """Imita la API REST: aplica limit/offset y guarda las consultas recibidas."""
    consultas = []

    def obtener_json(url, clave):
        consultas.append(url)
        p = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        desde, limite = int(p["offset"]), int(p["limit"])
        return filas[desde:desde + limite]

    return obtener_json, consultas


class TestDescargar(unittest.TestCase):
    def test_filtra_y_quita_duplicados(self):
        filas = [
            {"texto": "clima en Quito", "intencion_correcta": "clima_actual"},
            {"texto": "Clima en QUITO!", "intencion_correcta": "clima_actual"},  # duplicado
            {"texto": "  ", "intencion_correcta": "saludo"},                     # vacia
            {"texto": "dime algo", "intencion_correcta": "inventada"},           # no existe
            {"texto": "dime algo", "intencion_correcta": "otro"},
        ]
        obtener, consultas = supabase_falso(filas)
        resultado = dr.descargar("https://x.supabase.co/", "clave", obtener)
        self.assertEqual(resultado, [("clima en Quito", "clima_actual"), ("dime algo", "otro")])
        # Solo pide filas revisadas y con intencion correcta
        self.assertIn("revisada=eq.true", consultas[0])
        self.assertIn("intencion_correcta=not.is.null", consultas[0])

    def test_pagina_resultados(self):
        filas = [{"texto": f"frase {i}", "intencion_correcta": "otro"}
                 for i in range(dr.TAMANO_PAGINA + 5)]
        obtener, consultas = supabase_falso(filas)
        self.assertEqual(len(dr.descargar("https://x.supabase.co", "clave", obtener)), len(filas))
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
        # Si se agrega una intencion al modelo hay que agregarla aqui y en supabase/
        clases = json.loads((RAIZ / "modelo" / "clases.json").read_text(encoding="utf-8"))
        self.assertEqual(set(clases), dr.INTENCIONES)
        for sql in ("esquema.sql", "actualizar_intenciones.sql"):
            texto = (RAIZ / "supabase" / sql).read_text(encoding="utf-8")
            with self.subTest(sql=sql):
                self.assertTrue(all(f"'{c}'" in texto for c in clases))


if __name__ == "__main__":
    unittest.main()
