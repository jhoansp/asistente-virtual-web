"""
Pruebas del asistente completo con respuestas falsas de Open-Meteo,
asi corren sin red (por ejemplo, en GitHub Actions).
"""

import sys
import unittest
import urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import clima  # noqa: E402
from asistente import responder  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402

HOY = date(2026, 12, 18)  # viernes


def api_falsa(url, parametros):
    """Imita las respuestas de Open-Meteo con datos fijos."""
    if url == clima.URL_NOMINATIM:
        return []  # la alternativa tampoco conoce los lugares inventados
    if url == clima.URL_GEOCODIFICACION:
        if parametros["name"].lower() == "quito":
            return {"results": [{"name": "Quito", "country": "Ecuador", "latitude": -0.22,
                                 "longitude": -78.51, "timezone": "America/Guayaquil"}]}
        return {}
    if "current" in parametros:
        if parametros.get("temperature_unit") == "fahrenheit":
            return {"current": {"temperature_2m": 58.3, "apparent_temperature": 55.8,
                                "relative_humidity_2m": 77, "wind_speed_10m": 3.8,
                                "weather_code": 3, "uv_index": 2.5}}
        return {"current": {"temperature_2m": 14.6, "apparent_temperature": 13.2,
                            "relative_humidity_2m": 77, "wind_speed_10m": 6.1,
                            "weather_code": 3, "uv_index": 2.5}}
    fechas = [f"2026-12-{18 + i}" for i in range(parametros["forecast_days"])]
    return {"daily": {"time": fechas,
                      "temperature_2m_max": [20 + i for i in range(len(fechas))],
                      "temperature_2m_min": [9 + i for i in range(len(fechas))],
                      "precipitation_probability_max": [10 * i for i in range(len(fechas))],
                      "weather_code": [61] * len(fechas),
                      "uv_index_max": [8.2] * len(fechas),
                      "sunrise": [f"{f}T06:07" for f in fechas],
                      "sunset": [f"{f}T18:19" for f in fechas]}}


class TestAsistente(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clasificador = ClasificadorIntenciones()

    def preguntar(self, frase):
        return responder(frase, self.clasificador, obtener_json=api_falsa, hoy=HOY)[0]

    def test_clima_actual(self):
        r = self.preguntar("que clima hace en Quito")
        self.assertIn("Quito, Ecuador", r)
        self.assertIn("nublado", r)
        self.assertIn("15 °C", r)  # 14.6 redondeado

    def test_pronostico_manana(self):
        r = self.preguntar("va a llover mañana en Quito")
        self.assertIn("mañana", r)
        self.assertIn("10% de probabilidad", r)  # segundo dia de la api falsa

    def test_pronostico_semana(self):
        r = self.preguntar("pronostico de esta semana en Quito")
        self.assertEqual(len(r.splitlines()), 1 + 7)

    def test_uv_actual(self):
        # 2.5 se redondea a 3 (como Math.round de JS) -> nivel moderado
        self.assertIn("Índice UV 3 (moderado).", self.preguntar("que clima hace en Quito"))

    def test_uv_y_sol_en_pronostico(self):
        r = self.preguntar("va a llover mañana en Quito")
        self.assertIn("UV máximo 8 (muy alto).", r)
        self.assertIn("Sale el sol a las 06:07 y se pone a las 18:19.", r)

    def test_fahrenheit(self):
        r = responder("que clima hace en Quito", self.clasificador, obtener_json=api_falsa,
                      hoy=HOY, unidad="fahrenheit")[0]
        self.assertIn("58 °F", r)
        self.assertIn("4 mph", r)
        self.assertNotIn("°C", r)

    def test_lugar_con_otra_fecha(self):
        # El pronostico empieza el 19 (lugar adelantado) aunque para el usuario es el 18
        def api_adelantada(url, parametros):
            datos = api_falsa(url, parametros)
            if "daily" in datos:
                datos["daily"]["time"] = [f"2026-12-{19 + i}" for i in range(len(datos["daily"]["time"]))]
            return datos
        semana = responder("pronostico de esta semana en Quito", self.clasificador,
                           obtener_json=api_adelantada, hoy=HOY)[0]
        self.assertIn("hoy:", semana.splitlines()[1])
        manana = responder("va a llover mañana en Quito", self.clasificador,
                           obtener_json=api_adelantada, hoy=HOY)[0]
        self.assertIn("mañana", manana)
        self.assertIn("10% de probabilidad", manana)  # segundo dia del pronostico

    def test_lugar_no_encontrado(self):
        self.assertIn("No encontré", self.preguntar("que clima hace en Xyzlandia"))

    def test_geocodificar_respaldo_caido(self):
        """Open-Meteo dice que no existe y Nominatim no responde: mal escrito, no error de red."""
        def red(url, parametros):
            if url == clima.URL_GEOCODIFICACION:
                return {}  # sin resultados
            raise urllib.error.URLError("Nominatim caido")
        with self.assertRaises(clima.LugarNoEncontrado):
            clima.geocodificar("Qutio", red)

        def todo_caido(url, parametros):
            raise urllib.error.URLError("sin red")
        # Si ninguna fuente respondio no se sabe si existe: error de red
        with self.assertRaises(urllib.error.URLError):
            clima.geocodificar("Quito", todo_caido)

    def test_sin_lugar(self):
        self.assertIn("De qué ciudad", self.preguntar("como esta el clima"))

    def test_aqui_sin_ubicacion(self):
        # En la consola no hay ubicacion: pide la ciudad
        self.assertIn("no puedo saber tu ubicación", self.preguntar("que clima hace aqui"))

    def test_aqui_con_ubicacion(self):
        lugar = {"nombre": "tu ubicación", "pais": "", "latitud": -0.22,
                 "longitud": -78.51, "zona_horaria": "auto"}
        r = responder("que clima hace aqui", self.clasificador, obtener_json=api_falsa,
                      hoy=HOY, obtener_ubicacion=lambda: lugar)[0]
        self.assertTrue(r.startswith("En tu ubicación ahora"))
        # "en mi ubicacion" no se busca como si fuera una ciudad
        r = responder("va a llover mañana en mi ubicación", self.clasificador,
                      obtener_json=api_falsa, hoy=HOY, obtener_ubicacion=lambda: lugar)[0]
        self.assertIn("tu ubicación mañana", r)

    # En la api falsa el dia i tiene lluvia 10*i %, maxima 20+i, minima 9+i y UV 8.2
    def test_paraguas_hoy_no_hace_falta(self):
        r = self.preguntar("necesito paraguas en Quito")
        self.assertTrue(r.startswith("No hace falta paraguas"), r)
        self.assertIn("hoy hay 0%", r)

    def test_paraguas_por_si_acaso(self):
        r = self.preguntar("llevo paraguas el domingo en Quito")  # dia 2: 20%
        self.assertTrue(r.startswith("Por si acaso"), r)

    def test_paraguas_si(self):
        r = self.preguntar("debo llevar paraguas el jueves en Quito")  # dia 6: 60%
        self.assertTrue(r.startswith("Sí, lleva paraguas"), r)
        self.assertIn("el jueves 24", r)

    def test_ropa_hoy(self):
        r = self.preguntar("que ropa me pongo en Quito")  # 9 a 20 °C, UV 8
        self.assertIn("ropa ligera y una chaqueta para la mañana y la noche", r)
        self.assertIn("protector solar", r)
        self.assertNotIn("paraguas", r)

    def test_ropa_con_lluvia(self):
        r = self.preguntar("como me visto el jueves en Quito")  # 15 a 26 °C, 60%
        self.assertIn("ropa fresca", r)
        self.assertIn("Lleva paraguas o impermeable (60% de lluvia)", r)

    def test_ropa_en_fahrenheit(self):
        # 20 °F son unos -7 °C: el consejo se calcula en °C
        r = responder("que ropa me pongo en Quito", self.clasificador,
                      obtener_json=api_falsa, hoy=HOY, unidad="fahrenheit")[0]
        self.assertIn("ropa de abrigo", r)

    def test_compras_sin_red(self):
        def sin_red(url, parametros):
            raise AssertionError("compras no deberia usar la red")
        r, intencion, _ = responder("el iphone 15 cuesta 1200 aqui y 900 en amazon con envio de 60",
                                    self.clasificador, obtener_json=sin_red, hoy=HOY)
        self.assertEqual(intencion, "compras")
        self.assertIn("te ahorrarías unos 96,00", r)
        self.assertIn("  Amazon (EE. UU.): https://www.amazon.com/s?k=iphone+15", r)

    def test_bolsa_con_la_copia_diaria_y_sin_red(self):
        def sin_red(url, parametros):
            raise urllib.error.URLError("sin red")
        r, intencion, _ = responder("como esta la bolsa hoy", self.clasificador, obtener_json=sin_red, hoy=HOY)
        self.assertEqual(intencion, "bolsa")
        self.assertIn("Índices: S&P 500", r)
        self.assertIn("no es 100% certero ni asesoría financiera", r)
        # Cripto sin CoinGecko: responde con la copia diaria
        r, intencion, _ = responder("precio del bitcoin", self.clasificador, obtener_json=sin_red, hoy=HOY)
        self.assertEqual(intencion, "bolsa")
        self.assertIn("CoinGecko no respondió", r)

    def test_deportes_sin_red_usa_la_copia_publicada(self):
        def sin_red(url, parametros):
            raise urllib.error.URLError("sin red")
        r, intencion, _ = responder("como quedo el Barcelona", self.clasificador, obtener_json=sin_red, hoy=HOY)
        self.assertEqual(intencion, "deportes")
        self.assertIn("Barcelona (LaLiga):", r)
        self.assertIn("Fuente: copia de ESPN del", r)

    def test_contabilidad(self):
        def sin_red(url, parametros):
            raise AssertionError("contabilidad no deberia usar la red")
        r, intencion, _ = responder("cuanto es el iva de 100", self.clasificador, obtener_json=sin_red, hoy=HOY)
        self.assertEqual(intencion, "contabilidad")
        self.assertIn("Total con IVA: 115,00", r)

    def test_saludo(self):
        self.assertTrue(self.preguntar("hola").startswith("Hola"))


if __name__ == "__main__":
    unittest.main()
