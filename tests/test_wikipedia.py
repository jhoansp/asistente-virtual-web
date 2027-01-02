"""
Cultura general (src/wikipedia.py y web/wikipedia.js): reconocer la pregunta, elegir
el dato vigente, no inventar y los respaldos. Red falsa: nunca se consulta Wikimedia.
"""

import csv
import json
import shutil
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import asistente  # noqa: E402
import wikipedia  # noqa: E402

HOY = date(2027, 1, 2)


def item(i, rango="normal", **calificadores):
    """Una afirmacion de Wikidata que apunta a otro elemento; calificadores: P582="+2020-..."."""
    return valor({"id": i}, rango, **calificadores)


def valor(v, rango="normal", **calificadores):
    return {"rank": rango, "mainsnak": {"datavalue": {"value": v}},
            "qualifiers": {p: [{"datavalue": {"value": {"time": t}}}] for p, t in calificadores.items()}}


def fecha(t, precision=11):
    return valor({"time": t + "T00:00:00Z", "precision": precision})


def medida(cantidad, unidad):
    return valor({"amount": cantidad, "unit": "http://www.wikidata.org/entity/" + unidad})


def buscar(*entidades):
    return {"search": [{"id": i, "label": n, "description": d} for i, n, d in entidades]}


def paginas(*datos, redirige=()):
    """Respuesta de Wikipedia: (titulo, texto, elemento de Wikidata o "" si es una lista de significados)."""
    return {"query": {"redirects": [{"from": a, "to": b} for a, b in redirige],
                      "pages": [{"index": i + 1, "title": t, "extract": x,
                                 "pageprops": {"wikibase_item": q} if q else {"disambiguation": ""}}
                                for i, (t, x, q) in enumerate(datos)]}}


def titulo(nombre, titulo_real, q, texto="Texto."):
    """La entrada de RED para un articulo que se encuentra por su titulo exacto."""
    return {f"query|{'|'.join(wikipedia.titulos(nombre))}|": paginas(
        (titulo_real, texto, q), redirige=[(t, titulo_real) for t in wikipedia.titulos(nombre) if t != titulo_real])}


def nombres(**n):
    return {"entities": {i: {"labels": {"es": {"value": v}}} for i, v in n.items()}}


BOLIVAR = ("Simón Bolívar (Caracas, 24 de julio de 1783-Santa Marta, 17 de diciembre de 1830) fue un militar y político "
           "venezolano.\nOtro párrafo.")
# "accion|lo buscado|propiedad" -> respuesta; lo que no esta devuelve {} (sin resultados)
RED = {
    **titulo("francia", "Francia", "Q142"),
    "wbsearchentities|francia|": buscar(("Q142", "Francia", "país de Europa")),
    "wbgetclaims|Q142|P36": {"claims": {"P36": [item("Q1", P582="+1871-01-01"), item("Q90", "preferred")]}},
    "wbgetentities|Q90|": nombres(Q90="París"),
    **titulo("estados unidos", "Estados Unidos", "Q30"),
    "wbgetclaims|Q30|P36": {"claims": {"P36": [item("Q61")]}}, "wbgetentities|Q61|": nombres(Q61="Washington D. C."),
    # Dos presidentes: el que termino no cuenta aunque aparezca antes
    **titulo("Ecuador", "Ecuador", "Q736"),
    "wbgetclaims|Q736|P35": {"claims": {"P35": [item("Q2", P580="+2017-05-24", P582="+2021-05-24"), item("Q3", P580="+2023-11-23")]}},
    "wbgetentities|Q3|": nombres(Q3="Persona Actual"),
    **titulo("fifa", "FIFA", "Q253414"),
    "wbgetclaims|Q253414|P488": {"claims": {"P488": [item("Q7", P580="+2016-02-26")]}},
    "wbgetentities|Q7|": nombres(Q7="Quien Preside"),
    # Solo hay un cargo ya terminado: no se da
    **titulo("narnia", "Narnia", "Q4"),
    "wbgetclaims|Q4|P35": {"claims": {"P35": [item("Q2", P582="+1950-01-01")]}},
    **titulo("españa", "España", "Q29"),
    "wbgetclaims|Q29|P35": {"claims": {"P35": [item("Q5")]}}, "wbgetclaims|Q29|P6": {"claims": {"P6": [item("Q6")]}},
    "wbgetentities|Q5|": nombres(Q5="El Rey"), "wbgetentities|Q6|": nombres(Q6="Jefe del Gobierno"),
    **titulo("quito", "Quito", "Q2900"),
    "wbgetclaims|Q2900|P1082": {"claims": {"P1082": [valor({"amount": "+1619146"}, P585="+2010-01-01"),
                                                    valor({"amount": "+2679722"}, P585="+2022-01-01")]}},
    **titulo("suiza", "Suiza", "Q39"),
    "wbgetclaims|Q39|P37": {"claims": {"P37": [item("Q188"), item("Q150"), item("Q652")]}},
    "wbgetentities|Q188|Q150|Q652|": nombres(Q188="alemán", Q150="francés", Q652="italiano"),
    "search|everest|": paginas(("Monte Everest", "El monte Everest es la montaña más alta.", "Q513")),
    "wbgetclaims|Q513|P2044": {"claims": {"P2044": [medida("+8848.86", "Q11573")]}},
    # "Messi" redirige al jugador; Wikidata, por alias, encuentra antes la ciudad de Mesina
    **titulo("messi", "Lionel Messi", "Q615"),
    "wbsearchentities|messi|": buscar(("Q13666", "Mesina", "ciudad de Italia")),
    "wbgetclaims|Q13666|P2044": {"claims": {"P2044": [medida("+3", "Q11573")]}},
    "wbgetclaims|Q615|P569": {"claims": {"P569": [fecha("+1987-06-24")]}},
    "wbgetclaims|Q615|P2048": {"claims": {"P2048": [medida("+170", "Q174728")]}},
    **titulo("einstein", "Albert Einstein", "Q937"),
    "wbgetclaims|Q937|P569": {"claims": {"P569": [fecha("+1879-03-14")]}},
    "wbgetclaims|Q937|P570": {"claims": {"P570": [fecha("+1955-04-18")]}},
    **titulo("platon", "Platón", "Q859"),
    "wbgetclaims|Q859|P569": {"claims": {"P569": [fecha("-0427-01-01", 9)]}},
    **titulo("colombia", "Colombia", "Q739"),
    "wbgetclaims|Q739|P2046": {"claims": {"P2046": [medida("+1141748", "Q712226")]}},
    # Un siglo no es una fecha: no se da
    **titulo("homero", "Homero", "Q6691", "Homero es el nombre dado al aedo griego."),
    "wbgetclaims|Q6691|P569": {"claims": {"P569": [fecha("-0800-01-01", 7)]}},
    "search|homero|": paginas(("Homero", "Homero es el nombre dado al aedo griego.", "Q6691")),
    # La pelicula se busca con la palabra "película": hay un barco con el mismo nombre
    **titulo("titanic", "Titanic", "Q25173"),
    "search|titanic película|": paginas(("Titanic (película de 1997)", "Titanic es una película.", "Q44578")),
    "wbgetclaims|Q44578|P57": {"claims": {"P57": [item("Q42574")]}}, "wbgetentities|Q42574|": nombres(Q42574="James Cameron"),
    "search|avatar película|": paginas(("Avatar (película)", "Avatar es una película.", "Q24871"), ("Avatar (película de 1916)", "Película.", "Q1")),
    "search|pico mas alto|": paginas(("Everest", "Es de los picos más altos.", "Q513"), ("Pico más alto", "Es el Everest.", "Q2")),
    # Un manga no tiene autor (P50) sino creador (P170)
    **titulo("one piece", "One Piece", "Q673"),
    "wbgetclaims|Q673|P170": {"claims": {"P170": [item("Q241677")]}}, "wbgetentities|Q241677|": nombres(Q241677="Eiichirō Oda"),
    **titulo("simon bolivar", "Simón Bolívar", "Q8605", BOLIVAR),
    "search|simon bolivar|": paginas(("Simón Bolívar", BOLIVAR, "Q8605")),
    "wbsearchentities|simon bolivar|": buscar(("Q8605", "Simón Bolívar", "militar y político venezolano")),
    # "Iva" es una lista de significados, pero "IVA" es el impuesto
    "query|Iva|IVA|": paginas(("Iva", "Iva puede referirse a:", ""), ("Impuesto al valor agregado", "El IVA es un impuesto.", "Q7"),
                              redirige=[("IVA", "Impuesto al valor agregado")]),
    "query|Mercurio|": paginas(("Mercurio", "Mercurio puede referirse a:", "")),
    "search|mercurio|": paginas(("Mercurio", "Mercurio puede referirse a:", ""), ("Mercurio (planeta)", "Mercurio es un planeta.", "Q308"),
                                ("Hermes", "Hermes es el Mercurio griego.", "Q41484"), ("Mercurio (elemento)", "El mercurio es un metal.", "Q925")),
    "search|xqzzkw asdf|": paginas(("Teclado QWERTY", "El teclado es un dispositivo.", "Q8")),
    "search|elefante|": paginas(("Elephantidae", "Los elefantes son mamíferos.", "Q2372824")),
    # "montaña" y el estado de Montana no son lo mismo: faltan las demas palabras
    "search|montaña mas alta mundo|": paginas(("Montana", "Montana es un estado de Estados Unidos.", "Q1212")),
    **titulo("gravedad", "Gravedad", "Q11412", "La gravedad es un fenómeno natural."),
}

DETECTAR = {
    "¿Cuál es la capital de Francia?": ("dato", "capital", "francia"), "capital de la India": ("dato", "capital", "india"), "presidente de España": ("dato", "presidente", "españa"),
    "quien es el presidente": ("dato", "presidente", "Ecuador"), "presidenta de Mexico": ("dato", "presidente", "mexico"),
    "quien es el primer ministro del Reino Unido": ("dato", "gobierno", "reino unido"),
    "alcalde de Quito": ("dato", "alcalde", "quito"), "cuantos habitantes tiene Quito": ("dato", "poblacion", "quito"),
    "cuanta gente vive en Japón": ("dato", "poblacion", "japón"), "poblacion de China": ("dato", "poblacion", "china"),
    "que moneda usan en Japon": ("dato", "moneda", "japon"), "en que idioma hablan en suiza": ("dato", "idioma", "suiza"),
    "que idioma se habla en Brasil": ("dato", "idioma", "brasil"), "superficie de colombia": ("dato", "superficie", "colombia"),
    "cuando nacio Messi": ("dato", "nacimiento", "messi"), "donde nacio Shakira": ("dato", "lugar", "shakira"),
    "en que año murio Einstein": ("dato", "muerte", "einstein"), "cuantos años tiene Messi": ("dato", "edad", "messi"),
    "cuanto mide el everest": ("dato", "altura", "everest"), "oye, quien escribio don quijote porfa": ("dato", "autor", "don quijote"),
    "quien pinto la mona lisa": ("dato", "pintor", "la mona lisa"), "quien invento el telefono": ("dato", "inventor", "telefono"),
    "quien es messi": ("resumen", None, "messi"), "quien fue Simón Bolívar": ("resumen", None, "simón bolívar"),
    "que es la fotosintesis": ("resumen", None, "fotosintesis"), "que significa la palabra efímero": ("palabra", None, "efímero"),
    "cual es la montaña más alta": ("buscar", None, "montaña más alta"),
    "hablame de los incas": ("resumen", None, "incas"), "cuanto pesa un elefante": ("buscar", None, "elefante"),
    "por que el cielo es azul": ("abierta", None, "por que el cielo es azul"),
    "que es el bitcoin": ("resumen", None, "bitcoin"), "que es el indice uv": ("resumen", None, "indice uv"),
    "cuanto mide un iphone 15": ("dato", "altura", "iphone 15"), "presidente de la FIFA": ("dato", "presidente", "fifa"),
    "que es eso": None, "quien es ella": None, "quien es tu creador": None, "por que no me entiendes": None,
    "quien es mejor messi o cristiano": None, "que es lo que puedes hacer": None, "que es mejor ponerse hoy": None,
    "cuentame un chiste": None, "me siento triste": None, "como hago una pizza": None, "hola": None, "": None,
}
SEGUIR = {("la de Perú", "capital de Francia"): "capital de perú", ("el de peru", "quien es el presidente"): "quien es el presidente de peru",
          ("neymar", "quien es messi"): "quien es neymar", ("en Brasil", "que idioma se habla en Suiza"): "que idioma se habla en brasil",
          ("que es la luna", "capital de Francia"): "que es la luna", ("capital de Chile", "quien es messi"): "capital de Chile",
          ("mañana", "capital de Francia"): None, ("en Lima", "capital de Francia"): None,
          ("cuanto pesa", "capital de Francia"): None, ("de peru", "cuanto pesa un elefante"): None}
RECORTAR = {
    "Son Gokū (孫 悟空（ごくう）, Son Gokū?) es el protagonista.": "Son Gokū es el protagonista.",
    "One Piece (ワンピース, en mayúsculas)es un manga.": "One Piece es un manga.",
    "Albert Einstein (pronunciación en alemán: /ˈalbɛʁt ˈaɪnʃtaɪn/ ();\u200b Ulm, 14 de marzo de 1879) fue un físico. Nació allí.":
        "Albert Einstein (Ulm, 14 de marzo de 1879) fue un físico. Nació allí.",
    "Vive en Washington D. C. desde 1990 " + "y mucho más " * 50: None,
    "Uno dos tres. " + "Otra frase muy larga " * 40: "Uno dos tres.",
    "Naciones Unidas(NN. UU.), o ONU,es algo (en portugués: Sul ).": "Naciones Unidas (NN. UU.), o ONU, es algo (en portugués: Sul).",
    "Corto sin punto": "Corto sin punto",
}
# (pregunta, lo que se cae, comienzo esperado de la respuesta o "error")
RESPONDER = [
    ("capital de Francia", [], "La capital de Francia es París.\nFuente: Wikidata."),
    ("quien es el presidente", [], "Persona Actual ocupa la presidencia de Ecuador.\nFuente: Wikidata, que puede tardar"),
    ("presidente de la FIFA", [], "Quien Preside ocupa la presidencia de FIFA."),
    ("presidente de Narnia", [], "No tengo ese dato exacto. Puedes buscarlo aquí:"),
    ("presidente de España", [], "Jefe del Gobierno ocupa la presidencia de España."),
    ("cuantos habitantes tiene Quito", [], "Quito tiene 2.679.722 habitantes (2022)."),
    ("que idioma se habla en Suiza", [], "Idioma oficial de Suiza: alemán, francés y italiano."),
    ("cuanto mide el everest", [], "Monte Everest mide 8.848,86 m."),
    ("cuanto mide Messi", [], "Lionel Messi mide 1,7 m."),
    ("cuantos años tiene Messi", [], "Lionel Messi tiene 39 años: nació el 24 de junio de 1987."),
    ("cuantos años tiene Einstein", [], "Albert Einstein vivió 76 años: nació el 14 de marzo de 1879 y murió el 18 de abril de 1955."),
    ("cuando nacio Platon", [], "Platón nació en 427 a. C."),
    ("superficie de Colombia", [], "La superficie de Colombia es de 1.141.748 km²."),
    ("capital de Estados Unidos", [], "La capital de Estados Unidos es Washington D. C.\nFuente"),
    ("quien dirigio Titanic", [], "Dirección de Titanic: James Cameron."),
    ("quien dirigio Avatar", [], "'Avatar' puede ser varias cosas."), ("por que el cielo es azul", [], "No encontré una respuesta segura"),
    ("cual es el pico mas alto", [], "No tengo la respuesta exacta. Lo más cercano en Wikipedia es «Pico más alto»"),
    ("quien escribio One Piece", [], "Autoría de One Piece: Eiichirō Oda."),
    ("que es el iva", [], "El IVA es un impuesto."),
    ("que significa efimero", [], "No tengo un diccionario, pero"), ("que significa gravedad", [], "La gravedad es un fenómeno"),
    ("cual es la montaña mas alta del mundo", [], "No encontré una respuesta segura a eso."),
    ("cuando nacio Homero", [], "No tengo ese dato exacto. Lo más cercano en Wikipedia es «Homero»:"),
    ("quien fue Simon Bolivar", [], "Simón Bolívar (Caracas, 24 de julio de 1783-Santa Marta, 17 de diciembre de 1830) fue un militar y político venezolano.\nFuente"),
    ("que es mercurio", [], "'Mercurio' puede ser varias cosas."),
    ("quien es xqzzkw asdf", [], "No encontré nada sobre 'xqzzkw asdf'"),
    ("cuanto pesa un elefante", [], "No tengo la respuesta exacta. Lo más cercano en Wikipedia es «Elephantidae»:\nLos elefantes son"),
    # Respaldos: sin buscador, por titulo; sin Wikidata, Wikipedia; sin Wikipedia, Wikidata; sin nada, error
    ("capital de Francia", ["query", "search"], "La capital de Francia es París."),
    ("quien fue Simon Bolivar", ["search"], "Simón Bolívar (Caracas"),
    ("cuanto mide Messi", ["query", "search", "wbgetentities"], "error"),
    ("cuando nacio Homero", ["wbgetclaims"], "No pude consultar el dato exacto ahora. Lo más cercano"),
    ("quien fue Simon Bolivar", ["search", "query"], "Simón Bolívar: militar y político venezolano.\nFuente: Wikidata (Wikipedia no"),
    ("quien fue Simon Bolivar", ["search", "query", "wbsearchentities", "wbgetentities"], "error"),
]


def obtener(caidos=()):
    """La red falsa de Python (la de JavaScript esta en tests/wikipedia.mjs)."""
    def pedir(url, p):
        accion = p.get("generator") or p["action"]
        if accion in caidos:
            raise OSError("caido")
        buscado = next(p[k] for k in ("gsrsearch", "search", "entity", "ids", "titles") if k in p)
        return RED.get(f"{accion}|{buscado}|{p.get('property', '')}", {})
    return pedir


def responder(texto, caidos):
    try:
        respuesta, enlaces = wikipedia.responder(wikipedia.detectar(texto), obtener(caidos), HOY)
    except OSError:
        return "error"
    return [respuesta, [list(e) for e in enlaces]]


class TestWikipedia(unittest.TestCase):
    def test_detectar(self):
        for texto, esperado in DETECTAR.items():
            with self.subTest(texto=texto):
                r = wikipedia.detectar(texto)
                self.assertEqual(r and (r["tipo"], r.get("clave"), r["nombre"]), esperado)

    def test_no_le_quita_frases_a_otros_temas(self):
        """Lo que se mira antes que el modelo solo se lleva frases etiquetadas "otro"."""
        for archivo in ("intenciones", "prueba_manual", "prueba_masiva", "prueba_ciega"):
            with open(RAIZ / "data" / f"{archivo}.csv", encoding="utf-8") as f:
                for fila in csv.DictReader(f):
                    if wikipedia.detectar_dato(fila["texto"]):
                        with self.subTest(texto=fila["texto"]):
                            self.assertEqual(fila["intencion"], "otro")

    def test_seguir(self):
        for (resto, anterior), esperado in SEGUIR.items():
            with self.subTest(resto=resto, anterior=anterior):
                self.assertEqual(wikipedia.seguir(resto, anterior), esperado)

    def test_recortar(self):
        for texto, esperado in RECORTAR.items():
            with self.subTest(texto=texto[:40]):
                r = wikipedia.recortar(texto)
                self.assertLessEqual(len(r), wikipedia.LARGO_RESUMEN + 1)
                if esperado is None:
                    self.assertTrue(r.endswith("…"), r)  # "D. C." no termina la frase
                else:
                    self.assertEqual(r, esperado)

    def test_responder(self):
        for texto, caidos, esperado in RESPONDER:
            with self.subTest(texto=texto, caidos=caidos):
                r = responder(texto, caidos)
                self.assertTrue((r if r == "error" else r[0]).startswith(esperado), r)
                if r != "error":
                    self.assertTrue(r[1] and all(u.startswith(("https://es.wikipedia.org/", "https://www.wikidata.org/", "https://dle.rae.es/")) for _, u in r[1]))

    def test_ambiguo_da_opciones(self):
        etiquetas = [e for e, _ in responder("que es mercurio", [])[1]]
        self.assertEqual(etiquetas, ["Mercurio (planeta)", "Mercurio (elemento)", "Buscar en Wikipedia"])

    def test_conversacion(self):
        """Por el asistente completo: el modelo, el tema "saber" y el seguimiento."""
        from predecir import ClasificadorIntenciones
        charla = asistente.Conversacion(ClasificadorIntenciones(), obtener_json=obtener(), hoy=HOY)
        for texto, intencion, comienzo in [
                ("¿Cuál es la capital de Francia?", "saber", "La capital de Francia es París."),
                ("quien fue Simon Bolivar", "saber", "Simón Bolívar ("),
                ("cuanto pesa un elefante", "saber", "No tengo la respuesta exacta."),
                ("que es el bitcoin", "saber", "No encontré nada sobre 'bitcoin'"),
                ("cuentame un chiste", "otro", "Por ahora sé de")]:
            with self.subTest(texto=texto):
                r = charla.decir(texto)
                self.assertEqual(r[1], intencion)
                self.assertTrue(r[0].startswith(comienzo), r[0])

    @unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
    def test_paridad_con_javascript(self):
        entrada = {"detectar": list(DETECTAR), "seguir": list(SEGUIR), "recortar": list(RECORTAR), "hoy": HOY.isoformat(),
                   "responder": [[t, c] for t, c, _ in RESPONDER], "red": RED}
        salida = json.loads(subprocess.run(["node", str(RAIZ / "tests" / "wikipedia.mjs")], input=json.dumps(entrada),
                                           capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertEqual(salida["detectar"], [wikipedia.detectar(t) for t in DETECTAR])
        self.assertEqual(salida["datos"], [wikipedia.detectar_dato(t) for t in DETECTAR])
        self.assertEqual(salida["seguir"], list(SEGUIR.values()))
        self.assertEqual(salida["recortar"], [wikipedia.recortar(t) for t in RECORTAR])
        for (texto, caidos, _), js in zip(RESPONDER, salida["responder"]):
            with self.subTest(texto=texto, caidos=caidos):
                self.assertEqual(js, responder(texto, caidos))


if __name__ == "__main__":
    unittest.main()
