"""Pruebas de la extraccion de lugar y dia (no necesitan red)."""

import sys
import unittest
from datetime import date
from pathlib import Path

# Permite importar los modulos de src/ al correr desde la raiz del repo
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from extraer import extraer_dia, extraer_lugar  # noqa: E402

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
        ("el viernes en Lima", 7),      # mismo dia de la semana -> el siguiente
        ("el lunes en Lima", 3),
        ("fin de semana en Lima", 1),
        ("pronostico de esta semana en Lima", -1),
        ("clima de los proximos dias en Lima", -1),
    ]

    def test_casos(self):
        for frase, esperado in self.CASOS:
            with self.subTest(frase=frase):
                self.assertEqual(extraer_dia(frase, hoy=HOY), esperado)


if __name__ == "__main__":
    unittest.main()
