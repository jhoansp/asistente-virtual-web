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
                  + leer_textos(RAIZ / "data" / "prueba_manual.csv") + EXTRA)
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


if __name__ == "__main__":
    unittest.main()
