"""Pruebas de compras (src/compras.py): lectura de precios, producto, calculo y enlaces."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import compras  # noqa: E402

# frase -> (producto, precio en el pais, precio afuera, envio)
CASOS = {
    "el iphone 15 cuesta 1200 aqui y 900 en amazon con envio de 60": ("iphone 15", 1200, 900, 60),
    "una playstation 5 vale 650 aca, en ebay 480 y el envio 90": ("playstation 5", 650, 480, 90),
    "tele samsung de 55 pulgadas cuesta 700 aqui y 760 en amazon": ("tele samsung de 55 pulgadas", 700, 760, None),
    "cuanto cuesta un iphone 16 pro max en españa": ("iphone 16 pro max", None, None, None),
    "la laptop lenovo cuesta 800 en ecuador y en amazon 700": ("laptop lenovo", 800, 700, None),
    "el iphone 15 cuesta 1200 y en amazon 900": ("iphone 15", 1200, 900, None),
    "en amazon cuesta 300 y aqui 280": (None, 280, 300, None),
    "iphone 15 de 128 gb cuesta 1.100 aqui, en amazon 799,99 mas 45,50 de envio": ("iphone 15 de 128 gb", 1100, 799.99, 45.5),
    "donde compro un iphone 15 barato": ("iphone 15", None, None, None),
    "precio de audifonos sony en mexico": ("audifonos sony", None, None, None),
    "ofertas de zapatillas nike en amazon": ("zapatillas nike", None, None, None),
    "busca una funda de celular": ("funda de celular", None, None, None),
    "quiero comprar un xiaomi redmi note 13 con envio a ecuador": ("xiaomi redmi note 13", None, None, None),
    "el televisor cuesta 2 mil aqui y 1500 en amazon": ("televisor", 2000, 1500, None),
    "iphone 15 en amazon cuesta 900 y aqui 1200 dolares": ("iphone 15", 1200, 900, None),
    "unos airpods valen 250 dolares en ecuador, en amazon 179 mas envio de 20": ("airpods", 250, 179, 20),
    "nintendo switch 2 aqui 600 y afuera 450": ("nintendo switch 2", 600, 450, None),
    "comparar precios": (None, None, None, None),
}


# Frases largas y coloquiales (como se escriben de verdad): solo el producto
PRODUCTOS_FRASES_LARGAS = {
    "Ok oye estoy buscando un macbook pro de 2020 dime que puedes encontrar de ofertas sobre el": "macbook pro 2020",
    "Investiga el precio de un macbook pro 2020": "macbook pro 2020",
    "hay alguna oferta de iphone 13 por ahi": "iphone 13",
    "cuanto me saldria traer unos audifonos de estados unidos": "audifonos",
    "quiero regalarle un perfume a mi mama donde lo compro barato": "perfume",
    "averigua cuanto vale una ps4 usada": "ps4 usada",
    "en que tienda encuentro un galaxy s23 mas barato": "galaxy s23",
    "que precio tiene el xbox series x": "xbox series x",
    "hay descuentos en zapatos este fin de semana": "zapatos",
    "buscame un celular bueno y barato": "celular",
    "cual es el precio de una moto honda": "moto honda",
    "vale la pena comprar en aliexpress unos auriculares": "auriculares",
    "me recomiendas donde comprar una cocina de induccion": "cocina de induccion",
    "la laptop 800 aqui y 650 en amazon": "laptop",
    "quiero un samsung a15 que sea barato": "samsung a15",
    "estoy viendo comprar una tele de 50 pulgadas cual me conviene": "tele de 50 pulgadas",
    "tienes idea del precio de una bici electrica": "bici electrica",
}


class TestLectura(unittest.TestCase):
    def test_frases_largas(self):
        for frase, esperado in PRODUCTOS_FRASES_LARGAS.items():
            with self.subTest(frase=frase):
                self.assertEqual(compras.extraer_producto(frase), esperado)
                # Ni el ano ni el numero de modelo son precios
                if "cuesta" not in frase and " aqui" not in frase:
                    self.assertEqual(compras.leer_precios(frase)["pais"], None)

    def test_casos(self):
        for frase, esperado in CASOS.items():
            with self.subTest(frase=frase):
                p = compras.leer_precios(frase)
                self.assertEqual((compras.extraer_producto(frase), p["pais"], p["exterior"], p["envio"]), esperado)


class TestRespuestas(unittest.TestCase):
    def test_calculo_del_ahorro(self):
        r, enlaces = compras.responder("el iphone 15 cuesta 1200 aqui y 900 en amazon con envio de 60", "ecuador")
        # 900 + 60 = 960; IVA 15% = 144; total 1104; ahorro 96 (8% de 1200)
        self.assertIn("Afuera: 900,00 + envío 60,00 + IVA de Ecuador (15%) 144,00 = 1.104,00 estimado.", r)
        self.assertIn("te ahorrarías unos 96,00 (8% menos)", r)
        self.assertIn("no incluye aranceles", r)
        self.assertEqual(len(enlaces), 5)

    def test_sale_mas_caro_afuera(self):
        r, _ = compras.responder("tele samsung de 55 pulgadas cuesta 700 aqui y 760 en amazon", "ecuador")
        # 760 + IVA 114 = 874 -> 174 mas caro
        self.assertIn("Te conviene comprar en tu país: afuera saldría 174,00 más caro.", r)
        self.assertIn("No me dijiste el envío; lo tomé como 0.", r)

    def test_iva_del_pais_nombrado(self):
        r, _ = compras.responder("la laptop cuesta 1000 en colombia y 700 en amazon", "ecuador")
        self.assertIn("IVA de Colombia (19%) 133,00 = 833,00", r)

    def test_sin_precios_no_inventa_ninguno(self):
        r, enlaces = compras.responder("donde compro un iphone 15 barato", "ecuador")
        self.assertIn("no invento ofertas", r)
        # Los unicos numeros son los del producto y del ejemplo que se le da al usuario
        numeros = re.findall(r"\d+", r.replace("iphone 15", "").split("Si me das los precios")[0])
        self.assertEqual(numeros, [])
        self.assertEqual([e for e, _ in enlaces],
                         ["MercadoLibre Ecuador", "Google Shopping", "Amazon (EE. UU.)", "eBay", "AliExpress"])

    def test_enlaces(self):
        _, enlaces = compras.responder("donde compro audifonos sony", "mexico")
        urls = dict(enlaces)
        self.assertEqual(urls["MercadoLibre México"], "https://listado.mercadolibre.com.mx/audifonos-sony")
        self.assertEqual(urls["Google Shopping"], "https://www.google.com/search?tbm=shop&hl=es&gl=mx&q=audifonos+sony")
        self.assertEqual(urls["Amazon (EE. UU.)"], "https://www.amazon.com/s?k=audifonos+sony")
        for url in urls.values():
            self.assertTrue(url.startswith("https://") and " " not in url)

    def test_espana_sin_mercadolibre(self):
        _, enlaces = compras.responder("donde compro una bici", "espana")
        self.assertEqual([e for e, _ in enlaces][:2], ["Amazon España", "Google Shopping"])

    def test_pais_desconocido_usa_ecuador(self):
        r, _ = compras.responder("donde compro una bici", "narnia")
        self.assertIn("para Ecuador", r)


if __name__ == "__main__":
    unittest.main()
