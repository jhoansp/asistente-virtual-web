"""Pruebas de bolsa (src/bolsa.py) y del actualizador diario (src/actualizar_bolsa.py), sin red."""

import json
import math
import sys
import unittest
import urllib.error
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import actualizar_bolsa as ab  # noqa: E402
import bolsa  # noqa: E402

DATOS = json.loads((RAIZ / "tests" / "datos" / "bolsa_prueba.json").read_text(encoding="utf-8"))
HOY = date(2027, 1, 1)


def serie(n, inicio=100.0, paso=0.01, fin=HOY):
    """n cierres diarios que crecen 'paso' (1% = 0.01) cada dia, terminando en 'fin'."""
    return [(fin - timedelta(days=n - 1 - i), inicio * (1 + paso) ** i) for i in range(n)]


def sin_red(url, parametros):
    raise urllib.error.URLError("sin red")


class TestEstadisticas(unittest.TestCase):
    def test_crecimiento_constante(self):
        e = ab.estadisticas(ab.validar(serie(252), HOY), "accion")
        self.assertAlmostEqual(e["dia"], 1.0, places=2)
        self.assertAlmostEqual(e["mes"], (1.01 ** 21 - 1) * 100, places=2)
        self.assertAlmostEqual(e["ano"], (1.01 ** 251 - 1) * 100, places=1)
        self.assertEqual(e["volatilidad"], 0.0)  # rendimientos identicos
        self.assertEqual(e["tendencia"], "alcista")
        self.assertEqual(e["caida_max"], 0.0)

    def test_caida_y_volatilidad(self):
        # Sube a 200 y cae a 150: caida maxima -25%
        cierres = [100, 200, 150] * 80 + [100, 200, 150]
        s = [(HOY - timedelta(days=len(cierres) - 1 - i), c) for i, c in enumerate(cierres)]
        e = ab.estadisticas(ab.validar(s, HOY), "accion")
        self.assertEqual(e["caida_max"], -50.0)  # de 200 a 100
        rend = [math.log(b / a) for a, b in zip(cierres, cierres[1:])]
        media = sum(rend) / len(rend)
        esperado = math.sqrt(sum((x - media) ** 2 for x in rend) / (len(rend) - 1)) * math.sqrt(252) * 100
        self.assertAlmostEqual(e["volatilidad"], esperado, places=1)
        self.assertEqual(e["dia"], -25.0)

    def test_pocos_datos_sin_ano_ni_tendencia(self):
        e = ab.estadisticas(ab.validar(serie(40), HOY), "accion")
        self.assertIsNone(e["ano"])
        self.assertIsNone(e["tendencia"])

    def test_validar_rechaza_datos_malos(self):
        for mala, motivo in [(serie(10), "pocos"), (serie(60, fin=HOY - timedelta(days=30)), "viejo"),
                             (serie(59) + [(HOY, -5.0)], "negativo"), (serie(59) + [(HOY, float("nan"))], "nan"),
                             (serie(59) + [(HOY, None)], "nulo")]:
            with self.subTest(motivo=motivo), self.assertRaises(ab.SerieInvalida):
                ab.validar(mala, HOY)


def yahoo(cierres_por_simbolo):
    """Respuesta de Yahoo falsa con los cierres dados."""
    def obtener(url, parametros=None, como_json=True):
        simbolo = next((s for s in cierres_por_simbolo if url.endswith("/" + s.replace("^", "%5E"))), None)
        if simbolo is None or cierres_por_simbolo[simbolo] is None:
            raise urllib.error.URLError("caido")
        s = cierres_por_simbolo[simbolo]
        from datetime import datetime, timezone
        tiempos = [int(datetime(f.year, f.month, f.day, 21, tzinfo=timezone.utc).timestamp()) for f, _ in s]
        return {"chart": {"result": [{"timestamp": tiempos, "indicators": {"quote": [{"close": [c for _, c in s]}]}}]}}
    return obtener


class TestActualizar(unittest.TestCase):
    def test_todo_bien(self):
        datos = ab.actualizar(HOY, yahoo({a[0]: serie(252) for a in ab.ACTIVOS}))
        self.assertEqual(len(datos["activos"]), len(ab.ACTIVOS))
        self.assertEqual(datos["fallidos"], [])
        self.assertTrue(all(a["fuente"] == "Yahoo Finance" for a in datos["activos"]))

    def test_uno_falla_conserva_el_anterior(self):
        cierres = {a[0]: serie(252) for a in ab.ACTIVOS}
        cierres["AAPL"] = None  # Yahoo falla y Stooq tambien (no esta en la red falsa)
        anterior = {"activos": [{"simbolo": "AAPL", "fecha": "2026-12-30", "cierre": 1.0}]}
        datos = ab.actualizar(HOY, yahoo(cierres), anterior)
        self.assertEqual(datos["fallidos"], ["AAPL"])
        aapl = next(a for a in datos["activos"] if a["simbolo"] == "AAPL")
        self.assertEqual((aapl["fecha"], aapl["cierre"]), ("2026-12-30", 1.0))

    def test_muchos_fallos_no_escribe(self):
        cierres = {a[0]: (None if i % 3 == 0 else serie(252)) for i, a in enumerate(ab.ACTIVOS)}
        with self.assertRaises(SystemExit):
            ab.actualizar(HOY, yahoo(cierres))

    def test_stooq_de_respaldo(self):
        csv = "Date,Open,High,Low,Close,Volume\n" + "\n".join(
            f"{f.isoformat()},1,1,1,{c},1" for f, c in serie(60))

        def obtener(url, parametros=None, como_json=True):
            if "yahoo" in url:
                raise urllib.error.URLError("caido")
            self.assertEqual(parametros["s"], "^spx")
            return csv
        datos, fuente = ab.obtener_activo(ab.ACTIVOS[0], HOY, obtener)
        self.assertEqual(fuente, "Stooq")
        self.assertAlmostEqual(datos["dia"], 1.0, places=2)


class TestArchivoPublicado(unittest.TestCase):
    """web/datos/bolsa.json (el que se publica) esta completo y es coherente."""

    def test_campos(self):
        datos = bolsa.cargar()
        self.assertEqual({a["simbolo"] for a in datos["activos"]}, {a[0] for a in ab.ACTIVOS})
        vistos = {}
        for a in datos["activos"]:
            with self.subTest(simbolo=a["simbolo"]):
                self.assertIn(a["tipo"], {"indice", "accion", "etf", "cripto"})
                self.assertGreater(a["cierre"], 0)
                date.fromisoformat(a["fecha"])
                self.assertTrue(a["alias"])
                self.assertEqual(a["tipo"] == "cripto", bool(a["coingecko"]))
                for alias in a["alias"]:  # ningun alias apunta a dos activos
                    self.assertNotIn(bolsa.normalizar(alias), vistos)
                    vistos[bolsa.normalizar(alias)] = a["simbolo"]


class TestRespuestas(unittest.TestCase):
    FRASES = ["como esta la bolsa hoy", "mejores inversiones", "como va Apple", "precio del bitcoin",
              "criptomonedas", "", "cuanto vale el oro"]

    def test_siempre_lleva_el_aviso(self):
        for frase in self.FRASES:
            with self.subTest(frase=frase):
                respuesta, _ = bolsa.responder(frase, sin_red, DATOS)
                self.assertTrue(respuesta.endswith(bolsa.AVISO))

    def test_formatos(self):
        self.assertEqual(bolsa.numero(1234.5), "1.234,50")
        self.assertEqual(bolsa.numero(-0.004), "0,00")
        self.assertEqual(bolsa.cambio(1.2), "+1,20%")
        self.assertEqual(bolsa.cambio(-3.0627), "-3,06%")
        self.assertEqual(bolsa.cambio(None), "s. d.")
        self.assertEqual(bolsa.precio(0.046155), "0,0462")
        self.assertEqual(bolsa.precio(49257), "49.257,00")

    def test_cripto_con_coingecko_y_sin_el(self):
        vivo = lambda url, p: {"bitcoin": {"usd": 50000.5, "usd_24h_change": 1.234}}  # noqa: E731
        r, enlaces = bolsa.responder("precio del bitcoin", vivo, DATOS)
        self.assertIn("Bitcoin: 50.000,50 USD (24 h: +1,23%).\nFuente: CoinGecko, en vivo.", r)
        self.assertEqual(enlaces[0][1], "https://www.coingecko.com/es/monedas/bitcoin")
        r, _ = bolsa.responder("precio del bitcoin", sin_red, DATOS)
        self.assertIn("Fuente: copia diaria (CoinGecko no respondió ahora).", r)

    def test_mejores_ordenados_por_rendimiento_sobre_riesgo(self):
        r, _ = bolsa.responder("mejores inversiones", sin_red, DATOS)
        candidatos = [a for a in DATOS["activos"] if a["tipo"] in ("accion", "etf") and a["ano"] is not None]
        mejor = max(candidatos, key=lambda a: a["ano"] / a["volatilidad"])
        self.assertIn(f"1. {mejor['nombre']}:", r)
        self.assertIn("Método: rendimiento del año dividido por su volatilidad", r)

    def test_resumen_subidas_y_bajadas_con_el_signo_correcto(self):
        r, _ = bolsa.responder("como esta la bolsa hoy", sin_red, DATOS)
        suben = r.split("Más subieron: ")[1].split("\n")[0]
        bajan = r.split("Más bajaron: ")[1].split("\n")[0]
        # Cada porcentaje de "subieron" es positivo y cada uno de "bajaron", negativo
        import re
        self.assertTrue(all(x.startswith("+") for x in re.findall(r"[+-]?\d+,\d+%", suben)))
        self.assertTrue(all(x.startswith("-") for x in re.findall(r"[+-]?\d+,\d+%", bajan)))
        self.assertTrue(re.findall(r"\d+,\d+%", suben) and re.findall(r"\d+,\d+%", bajan))


if __name__ == "__main__":
    unittest.main()
