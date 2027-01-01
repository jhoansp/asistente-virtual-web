"""
Frases reales que Orbi respondia mal (enero de 2027) y su arreglo:
  - "quiero llegar al mercado de la Ofelia": intencion transporte y destino completo
  - "taxi al parque la Carolina": el sitio se busca cerca del usuario, no en todo el mundo
  - "tablet samsung en Quito": el pais sale de la ciudad y "en quito" no es parte del producto
  - nombres de aeropuerto en espanol y "Paises Bajos" en vez de "Holanda"
Con paridad contra JavaScript (tests/rutas.mjs).
"""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import clima  # noqa: E402
import compras  # noqa: E402
import viajes  # noqa: E402
from extraer import es_sitio_local, ruta_local  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402

# frase -> (origen, destino, es sitio local)
RUTAS = {
    "ayudame quier llegar al mercado de la ofelia dame ubicaciones desde mi ubicacion":
        (None, "mercado de la ofelia", True),
    "quiero un taxi al parque la carolian": (None, "parque la carolian", True),
    "como llegar a la mitad del mundo desde mi ubicacion": (None, "mitad del mundo", True),
    "quiero ir al centro comercial el jardin": (None, "centro comercial el jardin", True),
    "taxi de Quito al aeropuerto": ("Quito", "aeropuerto", True),
    "necesito un uber de Lima a Cusco": ("Lima", "Cusco", False),
    "como llego en bus a Ciudad de Mexico": (None, "Ciudad de Mexico", False),
    "cuanto cobra un uber hasta el Quicentro Shopping por favor": (None, "Quicentro Shopping", False),
    "paradas de bus cerca": (None, None, False),
}
# frase -> (producto, pais)
PRODUCTOS = {
    "donde compro una tablet samsung en quito": ("tablet samsung", "Ecuador"),
    "precio de un iphone 15 en Ciudad de Mexico": ("iphone 15", "México"),
    "donde compro un iphone 15": ("iphone 15", "España"),  # sin ciudad: el pais recibido
}
AEROPUERTOS = {"Mariscal Sucre International Airport": "Aeropuerto Internacional Mariscal Sucre",
               "Anaa Airport": "Aeropuerto Anaa", "Lakenheath Air Base": "Base Aérea Lakenheath",
               "Aeropuerto de Madrid": "Aeropuerto de Madrid"}


class TestRutasLocales(unittest.TestCase):
    def test_intenciones(self):
        c = ClasificadorIntenciones()
        for frase, esperada in [
                ("ayudame quier llegar al mercado de la ofelia dame ubicaciones desde mi ubicacion", "transporte"),
                ("como llego al mercado de la ofelia", "transporte"),
                ("donde queda el hospital metropolitano", "transporte"),
                ("quiero un taxi al parque la carolian", "taxi"),
                ("traduce hello al espanol", "otro")]:
            with self.subTest(frase=frase):
                intencion, confianza = c.predecir(frase)
                self.assertEqual(intencion, esperada)
                self.assertGreaterEqual(confianza, 0.45)

    def test_rutas(self):
        for frase, (origen, destino, local) in RUTAS.items():
            with self.subTest(frase=frase):
                self.assertEqual(ruta_local(frase), (origen, destino))
                self.assertEqual(es_sitio_local(destino), local)

    def test_productos(self):
        for frase, (producto, pais) in PRODUCTOS.items():
            with self.subTest(frase=frase):
                self.assertEqual(compras.extraer_producto(frase), producto)
                self.assertIn(f"'{producto}' para {pais}.", compras.responder(frase, "espana")[0])

    def test_aeropuertos(self):
        for ingles, espanol in AEROPUERTOS.items():
            self.assertEqual(viajes.nombre_aeropuerto(ingles), espanol)

    def test_holanda(self):
        lugar = clima.geocodificar("Amsterdam", lambda u, p: {"results": [
            {"name": "Ámsterdam", "country": "Holanda", "latitude": 52.37, "longitude": 4.89, "timezone": "Europe/Amsterdam"}]})
        self.assertEqual(lugar["pais"], "Países Bajos")

    def test_taxi_a_sitio_cercano(self):
        pedidos = []
        quito = {"nombre": "Quito", "latitud": -0.18, "longitud": -78.47}

        def red(url, parametros):
            pedidos.append((url, parametros))
            if url == clima.URL_NOMINATIM:
                return [{"name": "Parque La Carolina", "lat": "-0.1806", "lon": "-78.4853"}]
            raise AssertionError(url)
        respuesta, enlaces = viajes.responder_taxi("quiero un taxi al parque la carolina", red, None, lambda: quito)
        self.assertIn("hasta Parque La Carolina ya cargado", respuesta)
        self.assertIn("dropoff%5Blatitude%5D=-0.1806", enlaces[0][1])
        # La busqueda queda limitada a los alrededores del usuario
        self.assertEqual(pedidos[0][1]["bounded"], 1)
        self.assertEqual(pedidos[0][1]["viewbox"], "-78.77,0.12,-78.17,-0.48")

    def test_taxi_a_sitio_no_encontrado(self):
        quito = {"nombre": "Quito", "latitud": -0.18, "longitud": -78.47}
        respuesta, enlaces = viajes.responder_taxi("quiero un taxi al parque la carolian",
                                                   lambda u, p: [], None, lambda: quito)
        self.assertTrue(respuesta.startswith("No encontré 'parque la carolian' en el mapa abierto"))
        self.assertEqual(enlaces[1][0], "Ver la ruta (Google Maps)")
        self.assertIn("destination=parque+la+carolian", enlaces[1][1])

    def test_ruta_a_sitio(self):
        respuesta, enlaces = viajes.responder_transporte(
            "ayudame quier llegar al mercado de la ofelia dame ubicaciones desde mi ubicacion")
        self.assertEqual(respuesta, "Ruta en transporte público desde donde estás hasta mercado de la ofelia "
                                    "en Google Maps, con horarios y transbordos:")
        self.assertIn("destination=mercado+de+la+ofelia", enlaces[0][1])

    @unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
    def test_paridad_js(self):
        entrada = {"rutas": list(RUTAS), "productos": list(PRODUCTOS), "aeropuertos": list(AEROPUERTOS)}
        r = subprocess.run(["node", str(RAIZ / "tests" / "rutas.mjs")], input=json.dumps(entrada),
                           capture_output=True, text=True, check=True, encoding="utf-8")
        js = json.loads(r.stdout)
        for frase, (o, d, local) in zip(RUTAS, js["rutas"]):
            self.assertEqual(tuple(ruta_local(frase)) + (es_sitio_local(ruta_local(frase)[1]),), (o, d, local))
        for frase, (producto, linea) in zip(PRODUCTOS, js["productos"]):
            with self.subTest(frase=frase):
                self.assertEqual(producto, compras.extraer_producto(frase))
                self.assertEqual(linea, compras.responder(frase, "espana")[0].split("\n")[0])
        self.assertEqual(js["aeropuertos"], [viajes.nombre_aeropuerto(a) for a in AEROPUERTOS])


if __name__ == "__main__":
    unittest.main()
