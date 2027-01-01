"""
Pruebas de la correccion de errores de escritura (src/corregir.py) y de la
conversacion con "¿quisiste decir ...?" (Conversacion en src/asistente.py).
Tambien compara con web/corregir.js: la misma entrada da el mismo resultado.
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import corregir  # noqa: E402
import deportes  # noqa: E402
from asistente import Conversacion, SIN_PENDIENTE  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402

# Lugares mal escritos -> (nombre, pais) esperado; None: no se parece a nada o esta bien
LUGARES = {
    "Qutio": ("Quito", "Ecuador"), "Guayakil": ("Guayaquil", "Ecuador"), "Madird": ("Madrid", "España"),
    "Bogta": ("Bogotá", "Colombia"), "Londrs": ("Londres", "Reino Unido"), "Ecaudor": ("Ecuador", "Ecuador"),
    "Riobanba": ("Riobamba", "Ecuador"), "Medelin": ("Medellín", "Colombia"), "Tokyio": ("Tokio", "Japón"),
    "Baranquilla": ("Barranquilla", "Colombia"), "nueva yrok": ("Nueva York", "Estados Unidos"),
    "Quito": None, "Xyzlandia": None, "Lim": None,
}
# Frases con palabras mal escritas -> frase corregida (None: no hay nada que corregir)
FRASES = {
    "qe tal el cilma en Quito": "qe tal el clima en Quito",
    "QUE TAL EL CILMA EN QUITO": "QUE TAL EL CLIMA EN QUITO",
    "me recomiendas algun anme bueno": "me recomiendas algun anime bueno",
    "como funcona esto": "como funciona esto",
    "clina en Panama": "clima en Panama",  # "Panama" con mayuscula es un nombre: no se toca
    "que clima hace en Quito": None,
}
EQUIPOS = {
    "cuando juega emelek": ("emelek", "Emelec"), "como qedo el barselona": ("barselona", "Barcelona"),
    "como van los lakerz": ("lakerz", "Los Angeles Lakers"), "cuando juega el equipo": None,
}
PENDIENTE = {"corregido": "paraguas en Quito", "plantilla": "paraguas en {}"}
ATENDER = [
    ("si", PENDIENTE), ("Sí, claro", PENDIENTE), ("no", PENDIENTE), ("no, es Quevedo", PENDIENTE),
    ("No quise decir Quevedo", PENDIENTE), ("cuando juega emelec", PENDIENTE),
    ("no", {"corregido": "clima en Quito", "plantilla": None}),
    ("Quevedo", {"plantilla": "paraguas en {}", "esperando": True}),
    ("que clima hace hoy en el centro de la ciudad", {"plantilla": "paraguas en {}", "esperando": True}),
]


class TestCorregir(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conocidas = corregir.palabras_conocidas(ClasificadorIntenciones().vocabulario)

    def test_distancia(self):
        self.assertEqual(corregir.distancia("qutio", "quito", 2), 1)  # letras cambiadas
        self.assertEqual(corregir.distancia("guayakil", "guayaquil", 2), 2)
        self.assertEqual(corregir.distancia("abc", "xyz", 1), 2)  # corta al pasar el tope

    def test_lugares(self):
        for escrito, esperado in LUGARES.items():
            with self.subTest(escrito=escrito):
                self.assertEqual(corregir.sugerir_lugar(escrito), esperado)

    def test_frases(self):
        for frase, esperada in FRASES.items():
            with self.subTest(frase=frase):
                self.assertEqual(corregir.corregir_frase(frase, self.conocidas), esperada)

    def test_equipos(self):
        equipos = deportes.cargar_equipos()
        for frase, esperado in EQUIPOS.items():
            with self.subTest(frase=frase):
                self.assertEqual(deportes.sugerir_equipo(frase, equipos, self.conocidas), esperado)

    def test_atender(self):
        esperado = [
            ("preguntar", "paraguas en Quito", None), ("preguntar", "paraguas en Quito", None),
            ("decir", corregir.PREGUNTA_NOMBRE, {"plantilla": "paraguas en {}", "esperando": True}),
            ("preguntar", "paraguas en Quevedo", None), ("preguntar", "paraguas en Quevedo", None),
            (None, None, None), ("decir", corregir.PREGUNTA_FRASE, None),
            ("preguntar", "paraguas en Quevedo", None), (None, None, None),
        ]
        for (texto, pendiente), e in zip(ATENDER, esperado):
            with self.subTest(texto=texto):
                self.assertEqual(corregir.atender(texto, pendiente), e)

    @unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
    def test_paridad_js(self):
        entrada = {"lugares": list(LUGARES), "frases": list(FRASES), "equipos": list(EQUIPOS), "atender": ATENDER}
        r = subprocess.run(["node", str(RAIZ / "tests" / "corregir.mjs")], input=json.dumps(entrada),
                           capture_output=True, text=True, check=True, encoding="utf-8")
        js = json.loads(r.stdout)
        equipos = deportes.cargar_equipos()
        self.assertEqual([tuple(x) if x else None for x in js["lugares"]],
                         [corregir.sugerir_lugar(x) for x in LUGARES])
        self.assertEqual(js["frases"], [corregir.corregir_frase(x, self.conocidas) for x in FRASES])
        self.assertEqual([tuple(x) if x else None for x in js["equipos"]],
                         [deportes.sugerir_equipo(x, equipos, self.conocidas) for x in EQUIPOS])
        self.assertEqual([tuple(x) for x in js["atender"]], [corregir.atender(t, p) for t, p in ATENDER])


def red_falsa(url, parametros):
    """Geocodificacion: solo existe Quito (y Manta); el clima responde siempre igual."""
    import clima
    if url in (clima.URL_GEOCODIFICACION, clima.URL_NOMINATIM):
        nombre = parametros.get("name") or parametros.get("q")
        if url == clima.URL_NOMINATIM:
            return []
        if nombre in ("Quito", "Manta"):
            return {"results": [{"name": nombre, "country": "Ecuador", "latitude": -0.2, "longitude": -78.5,
                                 "timezone": "America/Guayaquil"}]}
        return {}
    return {"current": {"temperature_2m": 15, "apparent_temperature": 14, "relative_humidity_2m": 80,
                        "wind_speed_10m": 5, "weather_code": 3, "uv_index": 2},
            "current_units": {"temperature_2m": "°C", "wind_speed_10m": "km/h"}}


class TestConversacion(unittest.TestCase):
    def setUp(self):
        self.c = Conversacion(ClasificadorIntenciones(), obtener_json=red_falsa)

    def test_si_usa_la_sugerencia(self):
        r = self.c.decir("que clima hace en Qutio")[0]
        self.assertEqual(r, "Perdona, no encontré 'Qutio'. ¿Quisiste decir Quito (Ecuador)?")
        self.assertIn("En Quito, Ecuador ahora", self.c.decir("si")[0])
        self.assertIsNone(self.c.pendiente)

    def test_no_pide_el_nombre_y_lo_usa(self):
        self.c.decir("que clima hace en Qutio")
        self.assertEqual(self.c.decir("no")[0], corregir.PREGUNTA_NOMBRE)
        self.assertIn("En Manta, Ecuador ahora", self.c.decir("Manta")[0])

    def test_no_con_el_nombre(self):
        self.c.decir("que clima hace en Qutio")
        self.assertIn("En Manta, Ecuador ahora", self.c.decir("no, es Manta")[0])

    def test_otra_pregunta_olvida_la_sugerencia(self):
        self.c.decir("que clima hace en Qutio")
        self.assertIn("En Quito, Ecuador ahora", self.c.decir("clima en Quito")[0])
        self.assertIsNone(self.c.pendiente)

    def test_si_suelto(self):
        self.assertEqual(self.c.decir("si")[0], SIN_PENDIENTE)

    def test_frase_mal_escrita(self):
        # Con el error el modelo duda (confianza baja); corregida se entiende
        r = self.c.decir("oye amigo mqnana llueve en Quito")[0]
        self.assertEqual(r, "Perdona, no te entendí bien. ¿Quisiste decir 'oye amigo manana llueve en Quito'?")
        self.assertEqual(self.c.pendiente["corregido"], "oye amigo manana llueve en Quito")


if __name__ == "__main__":
    unittest.main()
