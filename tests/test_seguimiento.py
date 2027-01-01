"""
Pruebas de las preguntas de seguimiento ("¿y mañana?", "¿y en Lima?") en
src/seguimiento.py y en la Conversacion de src/asistente.py, y paridad con
web/seguimiento.js (misma entrada, mismo resultado).
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "tests"))

import bolsa  # noqa: E402
import compras  # noqa: E402
import deportes  # noqa: E402
import seguimiento as s  # noqa: E402
from asistente import Conversacion  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402
from test_corregir import red_falsa  # noqa: E402

QUITO = {"intencion": "clima_actual", "texto": "que clima hace en Quito", "lugar": "Quito", "dia": None}
SABADO = {"intencion": "pronostico", "texto": "el sabado en Quito", "lugar": "Quito", "dia": "el sabado"}
AQUI = {"intencion": "paraguas", "texto": "necesito paraguas aqui", "lugar": "aqui", "dia": None}
BARCELONA = {"intencion": "deportes", "texto": "como quedo el Barcelona"}
APPLE = {"intencion": "bolsa", "texto": "como va apple"}
IPHONE = {"intencion": "compras", "texto": "cuanto cuesta un iphone 15"}
# (texto, contexto, intencion_nueva) -> pregunta completa (None: no se completa)
CASOS = [
    ("¿y mañana?", QUITO, None, "como estara el clima manana en Quito"),
    ("¿y en Lima?", QUITO, None, "que clima hace en Lima"),
    ("y Lima", QUITO, None, "que clima hace en Lima"),
    ("y hoy", SABADO, None, "que clima hace hoy en Quito"),
    ("¿y en Lima?", SABADO, None, "como estara el clima el sabado en Lima"),  # conserva el dia
    ("y pasado mañana en Cuenca", QUITO, None, "como estara el clima pasado manana en Cuenca"),
    ("y el fin de semana", AQUI, None, "necesito paraguas el fin de semana aqui"),
    ("y que ropa me pongo", SABADO, "ropa", "que ropa me pongo el sabado en Quito"),
    ("y aqui?", QUITO, None, "que clima hace aqui"),
    ("y en Santo Domingo", QUITO, None, "que clima hace en Santo Domingo"),  # lugar, no el dia domingo
    ("y que tal", QUITO, None, None),
    ("¿y Emelec?", BARCELONA, None, "cuando juega Emelec"),
    ("y la tabla?", BARCELONA, None, "tabla de posiciones como quedo el Barcelona"),
    ("y la premier", BARCELONA, None, "cuando juega la premier"),
    ("y tesla?", APPLE, None, "como va tesla"),
    ("y un ipad?", IPHONE, None, "cuanto cuesta un ipad"),
    ("y algo", APPLE, None, None),
    ("mañana", QUITO, None, "como estara el clima manana en Quito"),
    ("hola que tal como estas hoy amigo mio", QUITO, None, "que clima hace hoy en Quito"),  # "hola" no es lugar
    ("y lima", QUITO, None, "que clima hace en lima"),
]


def resolver(texto, contexto, intencion_nueva):
    return s.resolver(texto, contexto,
                      buscar_equipo=lambda t: deportes.buscar_equipo(t, deportes.cargar_equipos()),
                      buscar_liga=deportes.buscar_liga,
                      buscar_activo=lambda t: bolsa.buscar_activo(t, bolsa.cargar()),
                      producto=compras.extraer_producto, intencion_nueva=intencion_nueva)


class TestSeguimiento(unittest.TestCase):
    def test_resolver(self):
        for texto, contexto, nueva, esperada in CASOS:
            with self.subTest(texto=texto, contexto=contexto["texto"]):
                self.assertEqual(resolver(texto, contexto, nueva), esperada)

    def test_es_seguimiento(self):
        for texto in ("¿y mañana?", "y en Lima", "mañana", "el sabado", "en Cuenca", "para Loja"):
            with self.subTest(texto=texto):
                self.assertTrue(s.es_seguimiento(texto))
        for texto in ("hola", "que clima hace en Quito", "y", "y que clima hace hoy en la ciudad de Quito amigo"):
            with self.subTest(texto=texto):
                self.assertFalse(s.es_seguimiento(texto))

    def test_contexto(self):
        self.assertEqual(s.contexto_de("va a llover el sabado en Quito", "paraguas"),
                         {"intencion": "paraguas", "texto": "va a llover el sabado en Quito",
                          "lugar": "Quito", "dia": "el sabado"})
        self.assertEqual(s.contexto_de("clima aqui", "clima_actual")["lugar"], "aqui")
        self.assertIsNone(s.contexto_de("hola", "saludo"))

    @unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
    def test_paridad_js(self):
        entrada = [[t, c, n] for t, c, n, _ in CASOS]
        r = subprocess.run(["node", str(RAIZ / "tests" / "seguimiento.mjs")], input=json.dumps(entrada),
                           capture_output=True, text=True, check=True, encoding="utf-8")
        for (texto, contexto, nueva, _), js in zip(CASOS, json.loads(r.stdout)):
            with self.subTest(texto=texto):
                self.assertEqual(js["seguimiento"], s.es_seguimiento(texto))
                self.assertEqual(js["soloDiaOLugar"], s.solo_dia_o_lugar(texto))
                self.assertEqual(js["completa"], resolver(texto, contexto, nueva))
                self.assertEqual(js["contexto"], s.contexto_de(texto, "pronostico"))


def red_con_pronostico(url, parametros):
    """Como red_falsa, pero tambien responde el pronostico de 7 dias."""
    if "forecast_days" in parametros:
        dias = [f"2027-01-{d:02d}" for d in range(1, 8)]
        return {"daily": {"time": dias, "temperature_2m_max": [20] * 7, "temperature_2m_min": [10] * 7,
                          "precipitation_probability_max": [30] * 7, "weather_code": [61] * 7,
                          "uv_index_max": [5] * 7, "sunrise": [f"{d}T06:05" for d in dias],
                          "sunset": [f"{d}T18:20" for d in dias]}}
    return red_falsa(url, parametros)


class TestConversacion(unittest.TestCase):
    def setUp(self):
        from datetime import date
        self.c = Conversacion(ClasificadorIntenciones(), obtener_json=red_con_pronostico, hoy=date(2027, 1, 1))

    def test_clima_y_seguimientos(self):
        self.assertIn("En Quito, Ecuador ahora", self.c.decir("que clima hace en Quito")[0])
        r, intencion, _ = self.c.decir("¿y mañana?")
        self.assertEqual(intencion, "pronostico")
        self.assertIn("Quito, Ecuador mañana", r)
        self.assertIn("Manta, Ecuador mañana", self.c.decir("¿y en Manta?")[0])  # conserva mañana

    def test_otro_tema_no_se_mezcla(self):
        self.c.decir("que clima hace en Quito")
        _, intencion, _ = self.c.decir("y como quedo el Barcelona")
        self.assertEqual(intencion, "deportes")

    def test_dia_tras_otro_tema_usa_el_ultimo_clima(self):
        self.c.decir("que clima hace en Quito")
        self.c.decir("cuanto es el iva de 100")
        self.assertIn("Quito, Ecuador mañana", self.c.decir("y mañana?")[0])


if __name__ == "__main__":
    unittest.main()
