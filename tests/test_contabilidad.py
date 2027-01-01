"""Pruebas de los calculos de contabilidad (src/contabilidad.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from contabilidad import dinero, extraer_datos, leer_numero, porcentaje, responder  # noqa: E402


class TestLectura(unittest.TestCase):
    def test_numeros(self):
        casos = {"1500": 1500, "1.500": 1500, "1,500": 1500, "2,5": 2.5, "2.5": 2.5,
                 "1.500,50": 1500.5, "1,500.50": 1500.5, "1.000.000": 1_000_000, "0,75": 0.75}
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(leer_numero(texto), esperado)

    def test_clasifica_los_numeros(self):
        d = extraer_datos("préstamo de 10 mil al 12,5% a 3 años")
        self.assertEqual((d["montos"], d["tasa"], d["anos"]), ([10000], 12.5, 3))
        d = extraer_datos("compro a 80 y vendo a 100")
        self.assertEqual((d["costo"], d["venta"]), (80, 100))
        d = extraer_datos("depreciacion de 5000 en 60 meses con valor residual 500")
        self.assertEqual((d["montos"], d["meses"], d["residual"]), ([5000], 60, 500))

    def test_formato(self):
        self.assertEqual(dinero(1234.5), "1.234,50")
        self.assertEqual(dinero(0.005), "0,01")  # .5 hacia arriba
        self.assertEqual(dinero(2_000_000), "2.000.000,00")
        self.assertEqual(porcentaje(15), "15%")
        self.assertEqual(porcentaje(16.666), "16,67%")


class TestCalculos(unittest.TestCase):
    def test_decimos(self):
        r = responder("si gano 800 al mes cuanto es mi decimo tercero")
        self.assertIn("800,00 al mes y 12 meses trabajados: 800,00", r)
        self.assertIn("6 meses trabajados: 300,00", responder("decimo tercero de 600 por 6 meses"))
        r = responder("decimo cuarto si trabaje 8 meses")
        self.assertIn("(8 de 12 = 66,67% del SBU)", r)
        # No se inventa el valor del salario basico
        self.assertNotRegex(r, r"\d{3},\d{2}")

    def test_iva(self):
        self.assertIn("IVA (15%) de 100,00: 15,00. Total con IVA: 115,00.", responder("IVA de 100"))
        self.assertIn("base sin IVA 100,00 e IVA 15,00", responder("115 con IVA incluido"))
        self.assertIn("IVA (21%)", responder("IVA en España de 100"))
        self.assertIn("IVA (13%)", responder("IVA en Costa Rica de 100"))
        r = responder("IVA 12% de 80")
        self.assertIn("9,60", r)
        self.assertNotIn("tarifa de", r)  # la tasa la dio el usuario

    def test_porcentaje_y_descuento(self):
        self.assertEqual(responder("el 20% de 150"), "El 20% de 150,00 es 30,00.")
        self.assertIn("ahorras 30,00 y pagas 170,00", responder("descuento del 15% en 200"))

    def test_interes(self):
        self.assertIn("150,00. Total: 1.150,00", responder("interés simple de 1000 al 5% por 3 años"))
        # 1000 * 1.05^10 = 1628.89
        self.assertIn("monto final 1.628,89", responder("interés compuesto de 1000 al 5% por 10 años"))
        # 10000 * (1 + 0.06/12)^18 = 10939.29
        self.assertIn("10.939,29", responder("interés compuesto de 10 mil al 6% por 18 meses mensual"))

    def test_prestamo(self):
        # Formula del sistema frances: 10000 al 12% anual en 24 cuotas = 470.73
        r = responder("cuota de un préstamo de 10000 al 12% a 24 meses")
        self.assertIn("cuota mensual 470,73", r)
        self.assertIn("1.297,63 de intereses", r)
        self.assertIn("cuota mensual 500,00", responder("crédito de 12000 al 0% a 2 años"))

    def test_depreciacion(self):
        self.assertIn("900,00 por año (75,00 por mes)",
                      responder("depreciación de 5000 en 5 años con valor residual 500"))

    def test_margen(self):
        r = responder("margen si compro a 80 y vendo a 100")
        self.assertIn("ganancia de 20,00", r)
        self.assertIn("Margen sobre la venta: 20%; recargo sobre el costo: 25%", r)
        self.assertIn("pérdida de 20,00", responder("compré a 120 y vendí a 100"))

    def test_faltan_datos(self):
        self.assertIn("Necesito el monto, la tasa anual y el plazo", responder("préstamo de 5000"))
        self.assertIn("Puedo calcular", responder("ayúdame con contabilidad"))


if __name__ == "__main__":
    unittest.main()
