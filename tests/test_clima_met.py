"""
Respaldo del clima con MET Norway (src/clima.py y web/clima.js): se usa solo si
Open-Meteo falla, arma el pronostico diario por dia local y, sin probabilidad
de lluvia, decide con los mm. Sin red: respuestas con el formato de api.met.no.
"""

import json
import math
import shutil
import subprocess
import sys
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import asistente  # noqa: E402
import clima  # noqa: E402

QUITO = {"nombre": "Quito", "pais": "Ecuador", "latitud": -0.22985, "longitud": -78.52495,
         "zona_horaria": "America/Guayaquil"}


def respuesta_met(con_probabilidad=False, inicio=datetime(2027, 1, 1, 12, tzinfo=timezone.utc)):
    """Serie como la de locationforecast 2.0: 60 pasos de 1 hora y luego pasos de 6 horas."""
    pasos = []
    horas = list(range(60)) + list(range(60, 60 + 6 * 20, 6))
    for h in horas:
        t = inicio + timedelta(hours=h)
        local = (t - timedelta(hours=5)).hour  # Quito es UTC-5
        temp = 14 + 6 * math.sin((local - 9) / 24 * 2 * math.pi)  # maxima a media tarde
        lluvia = 1.2 if 15 <= local <= 17 and t.day == 2 else 0.0  # chubascos el 2 de enero por la tarde
        simbolo = "rainshowers_day" if lluvia else ("partlycloudy_day" if 6 <= local < 18 else "clearsky_night")
        bloque = {"summary": {"symbol_code": simbolo}, "details": {"precipitation_amount": lluvia}}
        if con_probabilidad:
            bloque["details"]["probability_of_precipitation"] = 80.0 if lluvia else 5.0
        datos = {"instant": {"details": {"air_temperature": round(temp, 1), "relative_humidity": 70.0,
                                         "wind_speed": 3.0, "ultraviolet_index_clear_sky": 9.0 if local == 12 else 1.0}}}
        datos["next_1_hours" if h < 60 else "next_6_hours"] = bloque
        pasos.append({"time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": datos})
    return {"type": "Feature", "properties": {"timeseries": pasos}}


def red_open_meteo_caida(met):
    """Open-Meteo responde 429 (limite de pedidos); MET responde bien."""
    def obtener(url, parametros):
        if url == clima.URL_MET:
            return met
        if url == clima.URL_CLIMA:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        raise AssertionError(f"pedido inesperado a {url}")
    return obtener


class TestMet(unittest.TestCase):
    def test_describir(self):
        self.assertEqual(clima.describir_met("lightrainshowersandthunder_day"), "chubascos ligeros con tormenta")
        self.assertEqual(clima.describir_met("fair_night"), "mayormente despejado")
        self.assertEqual(clima.describir_met("nuevo"), "condición desconocida")

    def test_intensidad_por_mm(self):
        self.assertEqual(clima.ajustar_intensidad("heavyrain_day", 3.3), "rain")
        self.assertEqual(clima.ajustar_intensidad("heavyrainshowersandthunder_day", 1.0), "lightrainshowersandthunder")
        self.assertEqual(clima.ajustar_intensidad("lightrain", 15), "heavyrain")
        self.assertEqual(clima.ajustar_intensidad("cloudy_day", 5), "cloudy_day")

    def test_actual(self):
        c = clima.clima_actual_met(QUITO, red_open_meteo_caida(respuesta_met()))
        self.assertEqual(c["fuente"], "MET Norway")
        self.assertAlmostEqual(c["viento"], 10.8)  # 3 m/s = 10,8 km/h
        self.assertEqual(c["descripcion"], "parcialmente nublado")
        f = clima.clima_actual_met(QUITO, red_open_meteo_caida(respuesta_met()), "fahrenheit")
        self.assertAlmostEqual(f["temperatura"], c["temperatura"] * 9 / 5 + 32)

    def test_pronostico_por_dia_local(self):
        dias = clima.pronostico_met(QUITO, 7, red_open_meteo_caida(respuesta_met()))
        self.assertEqual(len(dias), 7)
        # 12:00 UTC del 1 de enero son las 7:00 en Quito: el primer dia local es el 1
        self.assertEqual([d["fecha"] for d in dias[:2]], ["2027-01-01", "2027-01-02"])
        manana = dias[1]
        self.assertEqual(manana["descripcion"], "chubascos")  # gana el simbolo mas fuerte del dia
        self.assertEqual(manana["lluvia_mm"], 3.6)              # 3 horas de 1,2 mm
        self.assertIsNone(manana["prob_lluvia"])                # MET no la dio
        self.assertEqual(manana["uv_max"], 9.0)
        self.assertGreater(manana["maxima"], manana["minima"])
        # Sin zona conocida se usa la longitud (-78,5 / 15 = -5 horas): mismas fechas
        auto = clima.pronostico_met({**QUITO, "zona_horaria": "auto"}, 7, red_open_meteo_caida(respuesta_met()))
        self.assertEqual([d["fecha"] for d in auto], [d["fecha"] for d in dias])

    def test_con_probabilidad(self):
        dias = clima.pronostico_met(QUITO, 7, red_open_meteo_caida(respuesta_met(con_probabilidad=True)))
        self.assertEqual(dias[1]["prob_lluvia"], 80.0)

    def test_formato_cambiado(self):
        with self.assertRaises(ValueError):
            clima.pronostico_met(QUITO, 7, lambda u, p: {"otra": 1})

    def test_respuestas_con_respaldo(self):
        red = red_open_meteo_caida(respuesta_met())
        actual = asistente.responder_actual(QUITO, red)
        self.assertIn("Fuente: MET Norway (respaldo).", actual)
        self.assertIn("En Quito, Ecuador ahora: parcialmente nublado", actual)
        manana = asistente.responder_pronostico(QUITO, "como estara el clima manana", red)
        self.assertIn("con 3,6 mm de lluvia prevista", manana)
        semana = asistente.responder_pronostico(QUITO, "clima de esta semana", red)
        self.assertIn("lluvia 3,6 mm", semana)
        self.assertTrue(semana.endswith("Fuente: MET Norway (respaldo)."))
        paraguas = asistente.responder_paraguas(QUITO, "necesito paraguas manana", red)
        self.assertTrue(paraguas.startswith("Sí, lleva paraguas: en Quito, Ecuador mañana se esperan 3,6 mm"))
        self.assertIn("No hace falta paraguas", asistente.responder_paraguas(QUITO, "necesito paraguas hoy", red))
        self.assertIn("Lleva paraguas o impermeable (3,6 mm de lluvia)",
                      asistente.responder_ropa(QUITO, "que ropa me pongo manana", red))

    def test_open_meteo_primero(self):
        # Si Open-Meteo responde, MET no se consulta y no aparece "Fuente"
        pedidos = []

        def red(url, parametros):
            pedidos.append(url)
            return {"current": {"temperature_2m": 20, "apparent_temperature": 19, "relative_humidity_2m": 60,
                                "wind_speed_10m": 5, "weather_code": 0, "uv_index": 3}}
        self.assertNotIn("Fuente", asistente.responder_actual(QUITO, red))
        self.assertEqual(pedidos, [clima.URL_CLIMA])

    @unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
    def test_paridad_js(self):
        for unidad in ("celsius", "fahrenheit"):
            for probabilidad in (False, True):
                met = respuesta_met(probabilidad)
                with self.subTest(unidad=unidad, probabilidad=probabilidad):
                    r = subprocess.run(["node", str(RAIZ / "tests" / "clima_met.mjs")],
                                       input=json.dumps({"lugar": QUITO, "met": met, "unidad": unidad}),
                                       capture_output=True, text=True, check=True, encoding="utf-8")
                    js = json.loads(r.stdout)
                    red = red_open_meteo_caida(met)
                    py_actual = clima.clima_actual_met(QUITO, red, unidad)
                    py_dias = clima.pronostico_met(QUITO, 7, red, unidad)
                    for clave, valor in py_actual.items():
                        self.assertAlmostEqual(js["actual"][clave], valor) if isinstance(valor, float) \
                            else self.assertEqual(js["actual"][clave], valor)
                    self.assertEqual(len(js["dias"]), len(py_dias))
                    for dj, dp in zip(js["dias"], py_dias):
                        for clave, valor in dp.items():
                            if isinstance(valor, float):
                                self.assertAlmostEqual(dj[clave], valor)
                            else:
                                self.assertEqual(dj[clave], valor, clave)


if __name__ == "__main__":
    unittest.main()
