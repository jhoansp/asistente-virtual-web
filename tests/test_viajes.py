"""
Pruebas de vuelos, taxis y transporte (src/viajes.py) sin red: el
geocodificador es falso y los enlaces se revisan por sus parametros.
"""

import sys
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import clima  # noqa: E402
import viajes  # noqa: E402
from asistente import responder  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402

HOY = date(2026, 12, 18)  # viernes
LUGARES = {
    "quito": ("Quito", "Ecuador", -0.22, -78.51),
    "madrid": ("Madrid", "España", 40.42, -3.70),
    "cuenca": ("Cuenca", "Ecuador", -2.90, -79.00),
}
QUITO = {"nombre": "tu ubicación", "pais": "", "latitud": -0.18, "longitud": -78.47,
         "zona_horaria": "auto"}


def geocodificador_falso(url, parametros):
    if url != clima.URL_GEOCODIFICACION:
        raise AssertionError("viajes no deberia consultar el clima")
    datos = LUGARES.get(parametros["name"].lower())
    if not datos:
        return {}
    nombre, pais, lat, lon = datos
    return {"results": [{"name": nombre, "country": pais, "latitude": lat, "longitude": lon}]}


def parametros(url):
    """Parametros de un enlace como diccionario simple."""
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


class TestAeropuertos(unittest.TestCase):
    def test_cercano(self):
        self.assertEqual(viajes.aeropuerto_cercano(-0.22, -78.51)["iata"], "UIO")
        self.assertEqual(viajes.aeropuerto_cercano(40.42, -3.70)["iata"], "MAD")
        self.assertEqual(viajes.aeropuerto_cercano(-2.90, -79.00)["iata"], "CUE")

    def test_distancia(self):
        # Quito - Guayaquil: unos 270 km en linea recta
        self.assertAlmostEqual(viajes.distancia_km(-0.22, -78.51, -2.17, -79.92), 267, delta=10)


class TestRespuestas(unittest.TestCase):
    def vuelo(self, texto, ubicacion=None):
        return viajes.responder_vuelo(texto, geocodificador_falso, HOY,
                                      (lambda: ubicacion) if ubicacion else None)

    def test_vuelo_con_fecha(self):
        respuesta, enlaces = self.vuelo("vuelo de Quito a Madrid mañana")
        self.assertIn("(UIO)", respuesta)
        self.assertIn("(MAD)", respuesta)
        self.assertIn("19/12/2026", respuesta)
        google, skyscanner = enlaces[0][1], enlaces[1][1]
        self.assertEqual(parametros(google)["q"], "Flights from UIO to MAD on 2026-12-19")
        self.assertTrue(skyscanner.endswith("/transport/flights/uio/mad/261219/"))

    def test_vuelo_sin_origen_pide_ubicacion(self):
        with self.assertRaises(viajes.FaltaDato):
            self.vuelo("vuelos baratos a Madrid")
        respuesta, _ = self.vuelo("vuelos baratos a Madrid", ubicacion=QUITO)
        self.assertIn("(UIO)", respuesta)

    def test_aeropuerto_mas_cercano(self):
        respuesta, enlaces = self.vuelo("aeropuerto más cercano a Cuenca")
        self.assertIn("(CUE)", respuesta)
        self.assertEqual(parametros(enlaces[0][1])["travelmode"], "driving")

    def test_taxi_al_aeropuerto(self):
        respuesta, enlaces = viajes.responder_taxi("pide un taxi al aeropuerto", geocodificador_falso,
                                                   HOY, lambda: QUITO)
        self.assertIn("Mariscal Sucre", respuesta)
        uber = parametros(enlaces[0][1])
        self.assertEqual(uber["pickup"], "my_location")  # Uber usa el GPS del telefono
        self.assertEqual(uber["dropoff[latitude]"], "-0.125")

    def test_taxi_entre_ciudades(self):
        respuesta, enlaces = viajes.responder_taxi("uber de Quito a Cuenca", geocodificador_falso, HOY)
        uber = parametros(enlaces[0][1])
        self.assertEqual((uber["pickup[nickname]"], uber["dropoff[nickname]"]), ("Quito", "Cuenca"))
        self.assertIn("km en línea recta", respuesta)

    def test_taxi_sin_destino(self):
        respuesta, enlaces = viajes.responder_taxi("llama un taxi", geocodificador_falso, HOY)
        self.assertEqual(len(enlaces), 1)
        self.assertNotIn("dropoff[latitude]", parametros(enlaces[0][1]))

    def test_transporte_ruta(self):
        respuesta, enlaces = viajes.responder_transporte("como llego en metro a Sol")
        p = parametros(enlaces[0][1])
        self.assertEqual((p["destination"], p["travelmode"]), ("Sol", "transit"))
        self.assertNotIn("origin", p)  # Maps usa la ubicacion del usuario

    def test_transporte_cerca(self):
        _, enlaces = viajes.responder_transporte("paradas de bus cerca")
        self.assertEqual(parametros(enlaces[0][1])["query"], "paradas de bus")
        _, enlaces = viajes.responder_transporte("estaciones de metro en Madrid")
        self.assertEqual(parametros(enlaces[0][1])["query"], "estaciones de metro en Madrid")


class TestAsistenteViajes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clasificador = ClasificadorIntenciones()

    def preguntar(self, frase):
        return responder(frase, self.clasificador, obtener_json=geocodificador_falso, hoy=HOY)

    def test_intenciones_y_enlaces(self):
        for frase, intencion, enlace in [
            ("quiero un vuelo de Quito a Madrid", "vuelo", "google.com/travel/flights"),
            ("pide un uber de Quito a Cuenca", "taxi", "m.uber.com/ul/"),
            ("como llego en bus a Cuenca", "transporte", "google.com/maps/dir/"),
        ]:
            with self.subTest(frase=frase):
                respuesta, i, _ = self.preguntar(frase)
                self.assertEqual(i, intencion)
                self.assertIn(enlace, respuesta)

    def test_lugar_no_encontrado(self):
        respuesta, _, _ = self.preguntar("quiero un vuelo de Quito a Xyzlandia")
        self.assertIn("No encontré 'Xyzlandia'", respuesta)

    def test_consola_sin_ubicacion(self):
        respuesta, _, _ = self.preguntar("vuelos baratos a Madrid")
        self.assertIn("¿Desde dónde sales?", respuesta)


if __name__ == "__main__":
    unittest.main()
