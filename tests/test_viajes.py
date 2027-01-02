"""
Pruebas de vuelos, taxis y transporte (src/viajes.py) sin red: el
geocodificador es falso y los enlaces se revisan por sus parametros.
"""

import sys
import unittest
import urllib.error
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


# Respuesta falsa de Overpass: dos paradas con el mismo nombre (una a cada lado
# de la calle), una sin nombre y una estacion que es via (trae "center")
OVERPASS = {"elements": [
    {"type": "node", "lat": 40.4205, "lon": -3.7005, "tags": {"name": "Sol", "highway": "bus_stop"}},
    {"type": "node", "lat": 40.4206, "lon": -3.7004, "tags": {"name": "Sol", "highway": "bus_stop"}},
    {"type": "node", "lat": 40.4230, "lon": -3.7000, "tags": {"highway": "bus_stop"}},
    {"type": "way", "center": {"lat": 40.4300, "lon": -3.7000}, "tags": {"name": "Gran Vía"}},
]}


def geocodificador_falso(url, parametros):
    if url == clima.URL_NOMINATIM:
        if parametros["q"] in ("bus stop", "metro station"):
            raise TimeoutError()  # paradas: Nominatim caido, para probar el respaldo de Overpass
        return []
    if url in viajes.URLS_OVERPASS:
        return OVERPASS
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

    def transporte(self, texto, obtener_json=geocodificador_falso, ubicacion=None):
        return viajes.responder_transporte(texto, obtener_json, HOY,
                                           (lambda: ubicacion) if ubicacion else None)

    def test_paradas_con_openstreetmap(self):
        respuesta, enlaces = self.transporte("paradas de bus cerca de Madrid")
        lineas = respuesta.splitlines()
        # Sol una sola vez, ordenadas por distancia, y la via con su centro
        self.assertEqual(len(lineas), 1 + 3)
        self.assertTrue(lineas[1].startswith("- Sol, a "), lineas)
        self.assertIn("Parada sin nombre", lineas[2])
        self.assertIn("Gran Vía, a 1,1 km", lineas[3])
        self.assertEqual(parametros(enlaces[0][1])["query"], "40.4205,-3.7005")
        self.assertEqual(parametros(enlaces[-1][1])["query"], "paradas de bus en Madrid")

    def test_paradas_cerca_del_usuario(self):
        madrid = dict(QUITO, latitud=40.42, longitud=-3.70)
        respuesta, _ = self.transporte("hay metro cerca de aca", ubicacion=madrid)
        self.assertIn("más cercanas a ti (OpenStreetMap)", respuesta)

    def test_servidor_caido_usa_el_siguiente(self):
        pedidos = []

        def primero_caido(url, parametros):
            pedidos.append(url)
            if url == viajes.URLS_OVERPASS[0]:
                raise urllib.error.URLError("caido")
            return geocodificador_falso(url, parametros)
        respuesta, _ = self.transporte("paradas de bus en Madrid", primero_caido)
        self.assertIn("- Sol", respuesta)
        self.assertEqual([u for u in pedidos if "interpreter" in u], viajes.URLS_OVERPASS[:2])

    def test_nominatim_primero(self):
        """Si Nominatim responde no se espera a Overpass; filtra el tipo y la distancia."""
        pedidos = []

        def con_nominatim(url, parametros):
            pedidos.append((url, parametros.get("viewbox")))
            if url == clima.URL_NOMINATIM:
                if len(pedidos) < 3:  # el geocodificador y el primer radio, sin paradas
                    return []
                return [{"name": "Lejos", "type": "bus_stop", "lat": "40.60", "lon": "-3.70"},
                        {"name": "Callao", "type": "bus_stop", "lat": "40.4290", "lon": "-3.7000"},
                        {"name": "", "type": "bus_stop", "lat": "40.4285", "lon": "-3.7000"},
                        {"name": "Hotel", "type": "hotel", "lat": "40.4201", "lon": "-3.7000"}]
            return geocodificador_falso(url, parametros)
        respuesta, _ = self.transporte("paradas de bus en Madrid", con_nominatim)
        self.assertEqual(respuesta.splitlines()[1:], ["- Parada sin nombre, a 945 m", "- Callao, a 1,0 km"])
        self.assertFalse([u for u, _ in pedidos if "interpreter" in u])
        self.assertEqual(len({v for _, v in pedidos if v}), 2)  # dos radios distintos

    def test_sin_paradas_lo_dice(self):
        respuesta, enlaces = self.transporte(
            "paradas de bus en Madrid",
            lambda u, p: [] if u == clima.URL_NOMINATIM else geocodificador_falso(u, p))
        self.assertIn("no tiene paradas de bus en los 1,8 km a la redonda", respuesta)
        self.assertEqual(len(enlaces), 1)

    def test_todos_caidos_queda_google_maps(self):
        def overpass_caido(url, parametros):
            if url in viajes.URLS_OVERPASS:
                raise TimeoutError()
            return geocodificador_falso(url, parametros)
        respuesta, enlaces = self.transporte("paradas de bus en Madrid", overpass_caido)
        self.assertIn("según Google Maps", respuesta)
        self.assertEqual(parametros(enlaces[0][1])["query"], "paradas de bus en Madrid")

    def test_sin_ubicacion_queda_google_maps(self):
        _, enlaces = self.transporte("paradas de bus cerca")
        self.assertEqual(parametros(enlaces[0][1])["query"], "paradas de bus")


class TestRedundancia(unittest.TestCase):
    def test_geocodificar_con_nominatim_si_open_meteo_falla(self):
        def open_meteo_caido(url, parametros):
            if url == clima.URL_GEOCODIFICACION:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", None, None)
            return [{"name": "Madrid", "display_name": "Madrid, España", "lat": "40.4167",
                     "lon": "-3.7033", "address": {"country": "España"}}]
        lugar = clima.geocodificar("Madrid", open_meteo_caido)
        self.assertEqual((lugar["nombre"], lugar["pais"], lugar["latitud"]), ("Madrid", "España", 40.4167))

    def test_ambos_caidos_informa_el_error(self):
        def todo_caido(url, parametros):
            raise urllib.error.URLError("sin red")
        with self.assertRaises(urllib.error.URLError):
            clima.geocodificar("Madrid", todo_caido)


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
