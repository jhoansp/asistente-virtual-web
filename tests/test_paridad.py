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
]


def leer_textos(ruta):
    with ruta.open(encoding="utf-8") as f:
        return [fila["texto"] for fila in csv.DictReader(f)]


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


if __name__ == "__main__":
    unittest.main()
