"""Pruebas de la extraccion de lugar y dia (no necesitan red)."""

import sys
import unittest
from datetime import date
from pathlib import Path

# Permite importar los modulos de src/ al correr desde la raiz del repo
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from extraer import extraer_ruta, extraer_dia, extraer_lugar, pide_ubicacion  # noqa: E402

# Viernes 18 de diciembre de 2026, fecha fija para que las pruebas no cambien
HOY = date(2026, 12, 18)


class TestExtraerLugar(unittest.TestCase):
    CASOS = [
        ("que clima hace en Quito", "Quito"),
        ("como esta el clima en Buenos Aires ahora", "Buenos Aires"),
        ("temperatura en Los Angeles", "Los Angeles"),
        ("va a llover mañana en La Paz?", "La Paz"),
        ("que tal estara el tiempo el sabado en Rio de Janeiro", "Rio de Janeiro"),
        ("clima de Ciudad de México por favor", "Ciudad de México"),
        ("pronóstico de Panamá para el viernes", "Panamá"),
        ("oye y en Medellin como esta el clima", "Medellin"),
        ("voy a viajar a Cusco la proxima semana que clima habra", "Cusco"),
        ("el clima de mañana en Tokio", "Tokio"),
        ("que clima hace en buenos aires mañana", "buenos aires"),
        ("cuantos grados hay en El Cairo", "El Cairo"),
        ("como esta el clima", None),
        ("hola", None),
    ]

    def test_casos(self):
        for frase, esperado in self.CASOS:
            with self.subTest(frase=frase):
                self.assertEqual(extraer_lugar(frase), esperado)


class TestExtraerDia(unittest.TestCase):
    CASOS = [
        ("que clima hace en Quito", 0),
        ("clima hoy en Lima", 0),
        ("va a llover mañana en Lima", 1),
        ("pasado mañana en Lima", 2),
        ("el sabado en Lima", 1),       # HOY es viernes
        ("el viernes en Lima", 0),      # mismo dia de la semana -> hoy
        ("el lunes en Lima", 3),
        ("fin de semana en Lima", 1),
        ("pronostico de esta semana en Lima", -1),
        ("clima de los proximos dias en Lima", -1),
    ]

    def test_casos(self):
        for frase, esperado in self.CASOS:
            with self.subTest(frase=frase):
                self.assertEqual(extraer_dia(frase, hoy=HOY), esperado)


class TestPideUbicacion(unittest.TestCase):
    def test_si(self):
        for frase in ["que clima hace aqui", "¿Qué clima hace AQUÍ?", "va a llover mañana por acá",
                      "clima en mi ubicación", "temperatura donde estoy", "como esta mi ciudad"]:
            with self.subTest(frase=frase):
                self.assertTrue(pide_ubicacion(frase))

    def test_no(self):
        # Palabras que contienen "aqui"/"aca" no cuentan: Aquiles, Acapulco
        for frase in ["que clima hace en Quito", "clima en Acapulco", "hola Aquiles", "pronostico"]:
            with self.subTest(frase=frase):
                self.assertFalse(pide_ubicacion(frase))


class TestExtraerRuta(unittest.TestCase):
    def test_rutas(self):
        casos = {
            "quiero un vuelo de Quito a Madrid": ("Quito", "Madrid"),
            "vuelos baratos para Madrid desde Bogotá": ("Bogotá", "Madrid"),
            "vuelo a Lima, estoy en Guayaquil": ("Guayaquil", "Lima"),
            "pide un taxi al aeropuerto": (None, "aeropuerto"),
            "taxi de quito hasta cumbaya": ("quito", "cumbaya"),
            "uber desde aqui a la Ciudad de Mexico": (None, "Ciudad de Mexico"),
            "vuelos desde mi ubicación a Rio de Janeiro el viernes": (None, "Rio de Janeiro"),
            "paradas de bus cerca": (None, None),
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(extraer_ruta(frase), esperado)


if __name__ == "__main__":
    unittest.main()
