"""
Comprueba que web/features.js y web/extraer.js dan exactamente lo mismo que
src/features.py y src/extraer.py. Si no coinciden, la web clasificaria distinto
que el modelo entrenado. Se salta si no hay Node.js instalado.
"""

import csv
import json
import shutil
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from anime import extraer_titulo  # noqa: E402
from extraer import extraer_dia, extraer_lugar, extraer_ruta, pide_ubicacion  # noqa: E402
from features import normalizar, rasgos  # noqa: E402

# Frases extra con casos raros: tildes, enie, signos, mayusculas, espacios
EXTRA = [
    "¿Qué tiempo hará MAÑANA en Ñuñoa?", "  clima   en\tSão Paulo  ", "¡Hola!",
    "temperatura en Zürich", "Pronóstico: Reikiavik, Islandia", "123 clima 456",
    "el clima de mañana en Tokio", "va a llover el miércoles en Bogotá?",
    "clima de Ciudad de México por favor", "en", "", "de de de",
    "cuantos grados hay en El Cairo", "fin de semana en Lima",
    "¿Qué clima hace AQUÍ?", "va a llover mañana por acá", "clima en mi ubicación",
    "temperatura donde estoy", "aquiles en Quito", "acapulco",
    "uber desde aqui a la Ciudad de Mexico", "vuelos para Madrid desde Bogotá",
    "taxi de quito hasta cumbaya", "paradas de bus cerca", "a la", "desde desde hasta",
    "de qué trata El viaje de Chihiro", "cuantos episodios tiene Attack on Titan?", "anime", "de de",
]


def leer_textos(ruta):
    with ruta.open(encoding="utf-8") as f:
        return [fila["texto"] for fila in csv.DictReader(f)]


def leer_intenciones(ruta):
    with ruta.open(encoding="utf-8") as f:
        return [fila["intencion"] for fila in csv.DictReader(f)]


@unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
class TestParidad(unittest.TestCase):
    def comparar(self, frases, hoy):
        entrada = json.dumps({"frases": frases, "hoy": hoy.isoformat()})
        resultado = subprocess.run(
            ["node", str(RAIZ / "tests" / "paridad.mjs")],
            input=entrada, capture_output=True, text=True, check=True, encoding="utf-8")
        js = json.loads(resultado.stdout)
        for frase, r in zip(frases, js):
            with self.subTest(frase=frase, hoy=hoy):
                self.assertEqual(r["normalizada"], normalizar(frase))
                self.assertEqual(r["rasgos"], sorted(rasgos(normalizar(frase))))
                self.assertEqual(r["lugar"], extraer_lugar(frase))
                self.assertEqual(r["dia"], extraer_dia(frase, hoy=hoy))
                self.assertEqual(r["ubicacion"], pide_ubicacion(frase))
                origen, destino = extraer_ruta(frase)
                self.assertEqual(r["ruta"], {"origen": origen, "destino": destino})
                self.assertEqual(r["titulo"], extraer_titulo(frase))

    def test_todas_las_frases(self):
        frases = (leer_textos(RAIZ / "data" / "intenciones.csv")
                  + leer_textos(RAIZ / "data" / "prueba_manual.csv")
                  + leer_textos(RAIZ / "data" / "prueba_masiva.csv") + EXTRA)
        self.comparar(frases, date(2026, 12, 18))

    def test_cada_dia_de_la_semana(self):
        # Las reglas de dias dependen de que dia es hoy: se prueban los 7
        frases = ["el lunes en Lima", "el sabado en Lima", "el domingo en Lima",
                  "fin de semana en Lima", "mañana en Lima"]
        for desplazamiento in range(7):
            self.comparar(frases, date(2026, 12, 14) + timedelta(days=desplazamiento))


@unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
class TestParidadContabilidad(unittest.TestCase):
    """Los calculos de web/contabilidad.js dan el mismo texto que los de Python."""

    def test_mismas_respuestas(self):
        from contabilidad import responder
        frases = [
            "IVA de 100", "115 con IVA incluido", "IVA en España de 1.250,50", "IVA en Costa Rica de 99,99",
            "si gano 800 al mes cuanto es mi decimo tercero", "decimo tercero de 600 por 6 meses",
            "decimo cuarto si trabaje 8 meses", "aguinaldo",
            "IVA 12% de 80", "precio de 100 con IVA", "el 20% de 150", "descuento del 15% en 200",
            "el 33,333% de 1,000.50", "interés simple de 1000 al 5% por 3 años",
            "interés compuesto de 1000 al 5% por 10 años", "ahorro 10 mil al 6% por 18 meses mensual",
            "invierto 2500 al 7,5% por 4 años trimestral", "interes compuesto diaria de 100 al 3% por 1 año",
            "cuota de un préstamo de 10000 al 12% a 24 meses", "crédito de 2 millones al 0% a 2 años",
            "hipoteca de 120.000 al 9,5% a 20 años", "préstamo de 1000 al 10% a 2,5 meses",
            "depreciación de 5000 en 5 años con valor residual 500", "depreciar 1200 en 36 meses",
            "margen si compro a 80 y vendo a 100", "compré a 120 y vendí a 100", "margen de 0 a 50",
            "préstamo de 5000", "IVA", "ayúdame con contabilidad", "", "0% de 0", "100 por ciento de 7",
        ] + [t for t, i in zip(leer_textos(RAIZ / "data" / "intenciones.csv"),
                               leer_intenciones(RAIZ / "data" / "intenciones.csv")) if i == "contabilidad"]
        resultado = subprocess.run(
            ["node", str(RAIZ / "tests" / "contabilidad.mjs")], input=json.dumps(frases),
            capture_output=True, text=True, check=True, encoding="utf-8")
        for frase, js in zip(frases, json.loads(resultado.stdout)):
            with self.subTest(frase=frase):
                self.assertEqual(js, responder(frase))


def _paridad_js(entrada):
    """Corre tests/modulos.mjs con la entrada dada y devuelve sus respuestas."""
    resultado = subprocess.run(
        ["node", str(RAIZ / "tests" / "modulos.mjs")], input=json.dumps(entrada),
        capture_output=True, text=True, check=True, encoding="utf-8")
    return json.loads(resultado.stdout)


def _red_falsa(respuestas):
    """obtener_json que responde con lo grabado (misma clave que en modulos.mjs)."""
    import urllib.parse

    def obtener(url, parametros):
        r = respuestas.get(url + "?" + urllib.parse.urlencode(parametros))
        if r is None:
            raise OSError(f"sin respuesta grabada: {url}")
        if "__error" in r:
            raise OSError(r["__error"])
        return r
    return obtener


FRASES_DEPORTES = [
    "como quedo el Barcelona", "cuando juega Liga de Quito", "como le fue al barcelona de guayaquil",
    "tabla de la liga española", "en que puesto va el Real Madrid", "resultados de la premier",
    "como van los Lakers", "tabla de la NBA", "partidos de la champions", "la champions como va", "ultimo partido del Bayern",
    "tabla de la liga ecuatoriana", "en que puesto va Emelec", "resultados de la nfl", "hola", "",
    "¿Cómo quedó el BARÇA?", "en que posicion esta el Deportivo Cuenca",
    # Selecciones nacionales y Mundial
    "cuando juega ecuador", "como le fue a la tri", "resultados de la seleccion ecuatoriana",
    "tabla del mundial", "partidos del mundial", "quien gano el mundial de 2010", "tabla de posiciones de ecuador",
]


@unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
class TestParidadModulos(unittest.TestCase):
    """deportes.js, bolsa.js y compras.js dan el mismo texto y enlaces que Python."""

    def comparar(self, frases, js, python):
        self.assertEqual(len(js), len(frases))
        for frase, r_js in zip(frases, js):
            with self.subTest(frase=frase):
                respuesta, enlaces = python(frase)
                self.assertEqual(r_js["respuesta"], respuesta)
                self.assertEqual([tuple(e) for e in r_js["enlaces"]], list(enlaces))

    def test_deportes_con_datos_reales_de_espn(self):
        import deportes
        respuestas = json.loads((RAIZ / "tests" / "datos" / "deportes_espn.json").read_text(encoding="utf-8"))
        # Algunas fuentes "caidas" para probar el respaldo y los errores
        frases = FRASES_DEPORTES
        js = _paridad_js({"modulo": "deportes", "frases": frases, "respuestas": respuestas, "zona": "America/Guayaquil"})
        self.comparar(frases, js, lambda f: deportes.responder(
            f, _red_falsa(respuestas), zona="America/Guayaquil", copia=None))

    def test_deportes_con_espn_caido_usa_la_copia(self):
        import deportes
        respuestas = json.loads((RAIZ / "tests" / "datos" / "deportes_espn.json").read_text(encoding="utf-8"))
        # La copia se arma con las mismas respuestas grabadas; ESPN en vivo no responde nada
        copia = {"actualizado": "2027-01-01T05:17Z", "ligas": {}}
        for clave, valor in respuestas.items():
            for liga in deportes.LIGAS:
                if f"/{liga}/standings" in clave:
                    copia["ligas"][f"{liga}/tabla"] = valor
                if f"/{liga}/scoreboard" in clave:
                    copia["ligas"][f"{liga}/jornada"] = valor
        frases = ["tabla de la liga española", "en que puesto va Emelec", "resultados de la premier", "tabla de la NBA",
                  "clasificacion de la liga espanola"]
        js = _paridad_js({"modulo": "deportes", "frases": frases, "respuestas": {}, "zona": "America/Guayaquil",
                          "copia": copia})
        self.comparar(frases, js, lambda f: deportes.responder(
            f, _red_falsa({}), zona="America/Guayaquil", copia=lambda: copia))
        self.assertIn("Fuente: copia de ESPN del 01/01/2027 (ESPN no respondió ahora).", js[0]["respuesta"])

    def test_bolsa_en_vivo_y_con_coingecko_caido(self):
        import bolsa
        datos = json.loads((RAIZ / "tests" / "datos" / "bolsa_prueba.json").read_text(encoding="utf-8"))
        frases = ["como esta la bolsa hoy", "cuales son las mejores inversiones", "como va Apple",
                  "precio del bitcoin", "como estan las criptomonedas", "como va el S&P 500", "cuanto vale el oro",
                  "precio de dogecoin", "y el dow jones?", "en que conviene invertir", "acciones de MercadoLibre",
                  "cotización de ETH", "", "bolsa"]
        vivo = {"bitcoin": {"usd": 49257, "usd_24h_change": -3.0627}, "ethereum": {"usd": 1594.08, "usd_24h_change": 0.004},
                "solana": {"usd": 60.04, "usd_24h_change": -1.94}, "ripple": {"usd": 0.74205, "usd_24h_change": -3.24},
                "binancecoin": {"usd": 465.48, "usd_24h_change": 2}, "dogecoin": {"usd": 0.046155, "usd_24h_change": -3.35},
                "cardano": {"usd": 0.12395, "usd_24h_change": None}}
        criptos = [a for a in datos["activos"] if a["tipo"] == "cripto"]
        claves = [",".join(a["coingecko"] for a in criptos)] + [a["coingecko"] for a in criptos]

        def clave(ids):
            import urllib.parse
            return bolsa.COINGECKO + "?" + urllib.parse.urlencode(
                {"ids": ids, "vs_currencies": "usd", "include_24hr_change": "true"})

        for caido in (False, True):
            respuestas = {clave(ids): ({"__error": "caido"} if caido else {i: vivo[i] for i in ids.split(",")})
                          for ids in claves}
            js = _paridad_js({"modulo": "bolsa", "frases": frases, "respuestas": respuestas, "datos": datos})
            self.comparar(frases, js, lambda f: bolsa.responder(f, _red_falsa(respuestas), datos))

    def test_compras(self):
        import compras
        frases = [
            "donde compro un iphone 15 barato", "precio de audifonos sony en mexico",
            "ofertas de zapatillas nike en amazon", "el iphone 15 cuesta 1200 aqui y 900 en amazon con envio de 60",
            "la laptop lenovo cuesta 800 en ecuador y en amazon 700", "una playstation 5 vale 650 aca, en ebay 480 y el envio 90",
            "tele samsung de 55 pulgadas cuesta 700 aqui y 760 en amazon", "en amazon cuesta 300 y aqui 280",
            "busca una funda de celular", "comparar precios", "cuanto cuesta un iphone 16 pro max en españa",
            "Ok oye estoy buscando un macbook pro de 2020 dime que puedes encontrar de ofertas sobre el",
            "averigua cuanto vale una ps4 usada", "hay alguna oferta de iphone 13 por ahi",
            "en que tienda encuentro un galaxy s23 mas barato", "quiero regalarle un perfume a mi mama",
            "la laptop 800 aqui y 650 en amazon", "quiero un samsung a15 que sea barato",
            "tienes idea del precio de una bici electrica", "cuesta usd500 aqui", "el tv de 2021 cuesta 500 aca y 400 en ebay con envio de 30",
            "iphone 15 de 128 gb cuesta 1.100 aqui, en amazon 799,99 mas 45,50 de envio",
            "quiero comprar un xiaomi redmi note 13 con envio a ecuador", "el televisor cuesta 2 mil aqui y 1500 en amazon",
            "nintendo switch 2 aqui 600 y afuera 450", "Dónde compro una cámara Canon en Costa Rica",
            "cuesta 100 aqui y 100 en amazon", "", "ñandú de peluche",
        ]
        for pais in ("ecuador", "espana", "colombia", "narnia"):
            js = _paridad_js({"modulo": "compras", "frases": frases, "pais": pais})
            self.comparar(frases, js, lambda f: compras.responder(f, pais))


if __name__ == "__main__":
    unittest.main()
