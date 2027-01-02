"""
Pruebas de src/utilidades.py (hora, fecha, cuentas, divisas, sitios cercanos,
distancia y emergencias), de los partidos de un dia y de los animes por genero,
con red falsa y paridad contra JavaScript (tests/utilidades.mjs).

La comprobacion mas importante es que las reglas no le quiten al modelo frases
que ya entendia: se pasan todas las frases etiquetadas de data/.
"""

import csv
import json
import shutil
import subprocess
import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import anime  # noqa: E402
import actualizar_divisas  # noqa: E402
import clima  # noqa: E402
import deportes  # noqa: E402
import utilidades  # noqa: E402
from asistente import SIN_PRONOSTICO, Conversacion, responder  # noqa: E402
from extraer import extraer_dia, extraer_fecha, extraer_lugar, extraer_ruta, ruta_local  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402

HOY = date(2027, 1, 2)  # sabado
AHORA = datetime(2027, 1, 2, 3, 5, tzinfo=timezone.utc)
ZONA = "America/Guayaquil"
QUITO = {"nombre": "tu ubicación", "pais": "", "latitud": -0.18, "longitud": -78.47, "zona_horaria": ZONA}
COPIA = {"date": "2026-12-31", "usd": {c: i + 0.5 for i, c in enumerate(utilidades.MONEDAS)} | {"usd": 1}}

# frase -> (intencion, campos que deben coincidir) o None si decide el modelo
CASOS = {
    "que hora es": ("hora", {"lugar": None}), "¿Qué hora es en Tokio?": ("hora", {"lugar": "Tokio"}),
    "dime la hora en nueva york por favor": ("hora", {"lugar": "nueva york"}),
    "a que hora juega barcelona": None, "a que hora sale el sol": None, "que hora es buena para viajar": None,
    "que dia es hoy": ("fecha", {"fecha": "2027-01-02"}), "que fecha es mañana": ("fecha", {"fecha": "2027-01-03"}),
    "a cuanto estamos": ("fecha", {"fecha": "2027-01-02"}), "que dia fue ayer": ("fecha", {"fecha": "2027-01-01"}),
    "que dia cae el 24 de mayo": ("fecha", {"fecha": "2027-05-24", "cuenta": False}),
    "cuantos dias faltan para navidad": ("fecha", {"fecha": "2027-12-25", "cuenta": True}),
    "cuanto falta para el 1 de enero": ("fecha", {"fecha": "2028-01-01", "cuenta": True}),
    "que dia es la final de la champions": None, "que dia juega emelec": None, "que dia es el 31 de febrero": None,
    "cuanto es 25 por 4": ("calculo", {"valor": 100}), "2 + 2": ("calculo", {"valor": 4}),
    "2+3*4": ("calculo", {"valor": 14}), "(3+4)*2,5": ("calculo", {"valor": 17.5}),
    "raiz cuadrada de 81": ("calculo", {"valor": 9}), "1.500 dividido para 12": ("calculo", {"valor": 125}),
    "5 al cuadrado": ("calculo", {"valor": 25}), "2 elevado a la 10": ("calculo", {"valor": 1024}),
    "-5 + 3": ("calculo", {"valor": -2}), "10 entre 4": ("calculo", {"valor": 2.5}), "7x8": ("calculo", {"valor": 56}), "(12,5 + 7) x 4": ("calculo", {"valor": 78}),
    "10 / 0": ("calculo", {"error": "No se puede dividir para cero."}),
    "raiz de -4": ("calculo", {}), "9^9^9": ("calculo", {}), "2 +": None, "(2+3": None, "100": None,
    "099-123-4567": None, "10/12/2026": None, "iva de 100": None, "15% de 230": None, "100 mas iva": None,
    "100 dolares en euros": ("divisas", {"de": "usd", "a": "eur", "cantidad": 100}),
    "50 mil pesos colombianos a dolares": ("divisas", {"de": "cop", "a": "usd", "cantidad": 50000}),
    "a cuanto esta el euro": ("divisas", {"de": "eur", "a": None, "cantidad": 1}),
    "precio del dolar en colombia": ("divisas", {"de": "usd", "a": "cop"}), "como va el dolar": ("divisas", {"de": "usd"}),
    "iphone de 500 dolares": None, "cuanto cuesta una tele de 300 dolares": None, "dolar": None, "cuantas libras son 2 kilos": None,
    "cuanto vale el sol": None, "aqui 500 dolares y afuera 400 dolares": None, "cuanto vale bitcoin en dolares": None,
    "farmacia cerca de mi": ("cercanos", {"busqueda": "farmacias", "lugar": None}),
    "restaurantes en Ambato": ("cercanos", {"busqueda": "restaurantes", "lugar": "Ambato"}),
    "donde queda el supermaxi mas cercano": ("cercanos", {"busqueda": "Supermaxi", "tipos": None}),
    "donde puedo comer cerca": ("cercanos", {"busqueda": "restaurantes"}),
    "donde hay un cajero automatico": ("cercanos", {"busqueda": "cajeros automáticos"}),
    "como llego al hospital metropolitano": None, "taxi a una farmacia cerca": None, "paradas de bus cerca": None,
    "donde queda el hospital metropolitano": None, "como llego al parque de las iguanas": None,
    "aeropuerto mas cercano": None, "que me pongo para ir al parque": None,
    "que distancia hay entre Quito y Cuenca": ("distancia", {"origen": "Quito", "destino": "Cuenca"}),
    "cuanto se demora de quito a guayaquil en carro": ("distancia", {"origen": "quito", "destino": "guayaquil"}),
    "cuanto tarda un vuelo de quito a madrid": None, "cuanto demora el bus de quito a ambato": None,
    "emergencia": ("emergencia", {"crisis": False}), "llama a la policia": ("emergencia", {"crisis": False}),
    "numero de la ambulancia en colombia": ("emergencia", {"pais": "colombia"}),
    "me quiero morir": ("emergencia", {"crisis": True}),
    "hora en londres": ("hora", {"lugar": "londres"}), "hora de dormir": None,
    "cuanto falta para semana santa": ("fecha", {"fecha": "2027-03-21", "cuenta": True}),
    "cuando es carnaval": ("fecha", {"fecha": "2027-02-08"}), "que dia cae viernes santo": ("fecha", {"fecha": "2027-03-26"}),
    "cuando es navidad": ("fecha", {"fecha": "2027-12-25"}), "cuando es el partido": None, "cuando juega ecuador": None,
    "cuanto es la mitad de 50": ("calculo", {"valor": 25}), "el doble de 12": ("calculo", {"valor": 24}),
    "quiero comer pizza cerca": ("cercanos", {"busqueda": "pizzerías"}),
    "donde queda la estacion de policia mas cercana": ("cercanos", {"busqueda": "puestos de policía"}),
    "hoteles en baños de agua santa": ("cercanos", {"lugar": "Baños de Agua Santa"}),
    "que tan lejos esta cuenca de quito": ("distancia", {"origen": "quito", "destino": "cuenca"}),
    "distancia de quito a rio de janeiro": ("distancia", {"origen": "quito", "destino": "Río de Janeiro"}),
    "como estas": ("saludo", {}), "no me sirve": ("queja", {}), "no me sirve ese vuelo": None,
    "como te llamas": ("identidad", {}), "gracias crack": ("gracias", {}), "gracias adios": None,
    "gracias hasta luego": None, "hola": None, "": None, "clima en Quito": None,
}
SEGUIR = [("en Madrid", "hora"), ("Lima", "hora"), ("mañana", "hora"), ("el yen", "divisas"), ("el euro en peru", "divisas"),
          ("farmacias", "cercanos"), ("bancos en Lima", "cercanos"), ("que hora es en Lima", "clima_actual"),
          ("mañana", "clima_actual"), ("Emelec", "deportes")]
SEGUIR_DIVISAS = [("a libras", "20 euros a dolares"), ("en yenes", "50 mil pesos colombianos a dolares"),
                  ("a Madrid", "20 euros a dolares"), ("a libras", "como va el dolar"), ("a libras", None)]


def lugar(nombre, pais, lat, lon, zona):
    return {"results": [{"name": nombre, "country": pais, "latitude": lat, "longitude": lon, "timezone": zona}]}


def partido(liga, hora, local, visita, estado="pre", gl="0", gv="0"):
    return {"uid": f"s:600~l:{liga}~e:1", "date": hora, "competitions": [{
        "status": {"type": {"state": estado, "shortDetail": "45'"}},
        "competitors": [{"homeAway": "home", "score": gl, "team": {"displayName": local}},
                        {"homeAway": "away", "score": gv, "team": {"displayName": visita}}]}]}


def sitio(nombre, tipo, lat, lon):
    return {"name": nombre, "type": tipo, "lat": str(lat), "lon": str(lon)}


def serie(titulo, slug):
    return {"attributes": {"canonicalTitle": titulo, "slug": slug, "averageRating": "88.9", "startDate": "2023-09-29",
                           "titles": {"en": titulo}, "episodeCount": 12, "status": "finished"}}


MUCHAS = [serie("Naruto", "naruto")] + [serie(f"Serie {i}", f"s{i}") for i in range(8)]
GEO = clima.URL_GEOCODIFICACION
# "url|dato que distingue" -> respuesta. Lo que no esta aqui "esta caido"
RED = {
    f"{GEO}|Tokio": lugar("Tokio", "Japón", 35.69, 139.69, "Asia/Tokyo"),
    f"{GEO}|Quito": lugar("Quito", "Ecuador", -0.22, -78.51, ZONA),
    f"{GEO}|Cuenca": lugar("Cuenca", "Ecuador", -2.9, -79.01, ZONA),
    f"{GEO}|Isla": lugar("Isla", "", 10.0, 100.0, None), f"{GEO}|Ambato": lugar("Ambato", "Ecuador", -1.25, -78.62, ZONA),
    f"{utilidades.URL_DIVISAS}|": {"date": "2027-01-01", "usd": {**COPIA["usd"], "usd": 1, "eur": 0.95, "jpy": 163.0}},
    f"{clima.URL_NOMINATIM}|pharmacy": [
        sitio("Fybeca", "pharmacy", -0.181, -78.471), sitio("", "pharmacy", -0.1801, -78.4701),
        sitio("Sana Sana", "pharmacy", -0.183, -78.47), sitio("Cruz Azul", "pharmacy", -0.1845, -78.47),
        sitio("FYBÉCA", "pharmacy", -0.1812, -78.471), sitio("Bar Farmacia", "bar", -0.18, -78.47)],
    f"{clima.URL_NOMINATIM}|atm": [sitio("", "atm", -0.181, -78.47)],
    f"{clima.URL_NOMINATIM}|restaurant": [sitio("La Casa", "restaurant", -1.251, -78.62)],
    f"{clima.URL_NOMINATIM}|Supermaxi": [],
    f"{deportes.ESPN}/soccer/all/scoreboard|20270101": {"events": [
        partido("740", "2027-01-02T01:00Z", "Betis", "Sevilla", "post", "2", "1"),
        partido("660", "2027-01-01T23:30Z", "Emelec", "Aucas", "in", "1", "0"),
        partido("999", "2027-01-01T20:00Z", "Otro", "Equipo")]},
    f"{deportes.ESPN}/soccer/all/scoreboard|20270102": {"events": []},
    f"{deportes.ESPN}/soccer/all/scoreboard|20261231": {"events": [
        partido("700", f"2026-12-31T{h:02d}:00Z", f"L{h}", f"V{h}", "post", "1", "1") for h in range(18)]},
    f"{anime.KITSU}/anime|action": {"data": MUCHAS[:5]},
    f"{anime.KITSU}/anime|action,comedy": {"data": MUCHAS},
    f"{anime.KITSU}/anime|naruto": {"data": [serie("Naruto", "naruto")], "included": [
        {"type": "categories", "attributes": {"slug": s}} for s in ("ninja", "action", "comedy", "drama")]},
    f"{anime.KITSU}/anime|nada": {"data": []},
}
COPIA_DEPORTES = {"actualizado": "2027-01-01T11:17:00Z", "ligas": {
    "esp.1/jornada": {"events": [partido("740", "2027-01-03T20:00Z", "Celta", "Depor"),
                                 partido("740", "2027-01-09T20:00Z", "Lejano", "Partido")]},
    "esp.1/tabla": {}, "nba/jornada": {"events": []}}}
DIAS = [("quien gano anoche", None), ("partidos de hoy", None), ("partidos de ayer", None),
        ("partidos de pasado mañana", COPIA_DEPORTES), ("hola", None), ("partidos de futbol", None),
        ("goleadores de la premier", None)]
ANIMES = ["recomiendame un anime de accion", "anime parecido a naruto"]
RESPONDER = [
    ("hora", {"lugar": None}), ("hora", {"lugar": "Tokio"}), ("hora", {"lugar": "Isla"}),
    ("fecha", {"fecha": "2027-01-02", "cuenta": False}), ("fecha", {"fecha": "2027-01-03", "cuenta": True}),
    ("fecha", {"fecha": "2027-01-03", "cuenta": False}), ("fecha", {"fecha": "2027-01-01", "cuenta": False}),
    ("fecha", {"fecha": "2026-05-24", "cuenta": False}), ("fecha", {"fecha": "2027-12-25", "cuenta": True}),
    ("fecha", {"fecha": "2028-02-29", "cuenta": False}),
    ("divisas", {"de": "usd", "a": None, "cantidad": 1}), ("divisas", {"de": "jpy", "a": None, "cantidad": 1}),
    ("divisas", {"de": "usd", "a": "eur", "cantidad": 1234.5}), ("divisas", {"de": "eur", "a": "jpy", "cantidad": 2}),
    ("cercanos", {"busqueda": "farmacias", "frase": "pharmacy", "tipos": ["pharmacy"], "lugar": None}),
    ("cercanos", {"busqueda": "cajeros automáticos", "frase": "atm", "tipos": ["atm"], "lugar": None}),
    ("cercanos", {"busqueda": "restaurantes", "frase": "restaurant", "tipos": ["restaurant"], "lugar": "Ambato"}),
    ("cercanos", {"busqueda": "Supermaxi", "frase": "Supermaxi", "tipos": None, "lugar": None}),
    ("cercanos", {"busqueda": "cines", "frase": "cinema", "tipos": ["cinema"], "lugar": None}),  # Nominatim caido
    ("distancia", {"origen": "Quito", "destino": "Cuenca"}), ("distancia", {"origen": None, "destino": "Tokio"}),
    ("emergencia", {"crisis": False, "pais": None}), ("emergencia", {"crisis": False, "pais": "peru"}),
    ("emergencia", {"crisis": True, "pais": None}), ("identidad", {}), ("gracias", {}), ("saludo", {}), ("queja", {}),
]


def red(url, p):
    clave = f"{url}|" + str(p.get("name", p.get("q", p.get("filter[categories]", p.get("filter[text]", p.get("dates", ""))))))
    if clave not in RED:
        raise OSError("caido: " + url)
    return RED[clave]


def resolver(intencion, datos, obtener=red):
    return utilidades.responder(intencion, datos, obtener, HOY, AHORA, lambda: QUITO, copia=lambda: COPIA)


def etiquetadas():
    for archivo in ("intenciones", "prueba_manual", "prueba_masiva", "prueba_ciega"):
        with (RAIZ / "data" / f"{archivo}.csv").open(encoding="utf-8") as f:
            for fila in csv.DictReader(f):
                yield fila["texto"], fila["intencion"]


class TestDetectar(unittest.TestCase):
    def test_casos(self):
        for frase, esperado in CASOS.items():
            with self.subTest(frase=frase):
                r = utilidades.detectar(frase, HOY)
                if esperado is None:
                    self.assertIsNone(r)
                else:
                    self.assertIsNotNone(r)
                    self.assertEqual(r[0], esperado[0])
                    self.assertEqual({k: r[1].get(k) for k in esperado[1]}, esperado[1])

    def test_no_le_quita_frases_al_modelo(self):
        """De las frases etiquetadas, las reglas solo se llevan "otro" (y los "gracias" sueltos)."""
        for texto, intencion in etiquetadas():
            r, forzada = utilidades.detectar(texto, HOY), utilidades.forzar(texto)
            with self.subTest(texto=texto):
                if r:
                    self.assertTrue(intencion == "otro" or intencion == r[0] or (intencion, r[0]) == ("despedida", "gracias"), r)
                if forzada:
                    self.assertEqual(forzada, intencion)

    def test_forzar(self):
        for frase, esperada in {"a que hora se oculta el sol hoy": "pronostico", "hay indice uv alto": "clima_actual",
                                "precio de un bloqueador solar": None, "noticias de hoy": "otro",
                                "noticias de bitcoin": None, "como va la formula 1": "otro", "guantes de boxeo baratos": None,
                                "what is the weather in london": "clima_actual", "weather tomorrow in Lima": "pronostico", "clima en Quito": None}.items():
            with self.subTest(frase=frase):
                self.assertEqual(utilidades.forzar(frase), esperada)


class TestExtraccion(unittest.TestCase):
    def test_lugares(self):
        for frase, esperado in {
                "clima en santo domingo": "santo domingo", "clima en Santo Domingo el domingo": "Santo Domingo",
                "como va a estar el clima el lunes en la playa": None, "a cuantos grados estamos": None,
                "clima atacames": "atacames", "tiempo loco": None, "clima hoy": None, "clima en dakar": "dakar",
                "que clima hace en la mitad del mundo": "Mitad del Mundo", "voy a gibraltar": "gibraltar",
                "clima el 15 de marzo en quito": "quito"}.items():
            with self.subTest(frase=frase):
                self.assertEqual(extraer_lugar(frase), esperado)

    def test_nombres_compuestos(self):
        """En minusculas, los nombres con "de/del" se leen enteros (antes "janeiro", "plata", "carmen")."""
        for escrito, nombre in {"rio de janeiro": "Río de Janeiro", "mar del plata": "Mar del Plata",
                                "CIUDAD DEL ESTE": "Ciudad del Este", "santa cruz de la sierra": "Santa Cruz de La Sierra",
                                "viña del mar": "Viña del Mar", "la paz": "La Paz", "los angeles": "Los Ángeles", "ciudad de méxico": "Ciudad de México"}.items():
            with self.subTest(escrito=escrito):
                self.assertEqual(extraer_lugar(f"va a llover en {escrito} mañana"), nombre)
                self.assertEqual(extraer_ruta(f"vuelo de quito a {escrito}"), ("quito", nombre))
        self.assertEqual(extraer_lugar("clima en el aeropuerto de quito"), "quito")
        self.assertEqual(extraer_lugar("weather in london tomorrow"), "london")

    def test_rutas(self):
        self.assertEqual(extraer_ruta("vuelos de guayaquil a nueva york el 15 de marzo"), ("guayaquil", "nueva york"))
        self.assertEqual(extraer_ruta("vuelos baratos a miami en febrero"), (None, "miami"))
        self.assertEqual(ruta_local("taxi para el aeropuerto mañana a las 5"), (None, "aeropuerto"))
        self.assertEqual(ruta_local("quiero ir a la playa este fin de semana")[1], "playa")
        self.assertEqual(ruta_local("taxi a santo domingo")[1], "santo domingo")

    def test_fechas(self):
        self.assertEqual(extraer_fecha("el 15 de marzo", HOY), date(2027, 3, 15))
        self.assertEqual(extraer_fecha("el 1 de enero", HOY), date(2028, 1, 1))  # ya paso: el proximo
        self.assertEqual(extraer_fecha("2 de enero", HOY), HOY)
        self.assertEqual(extraer_fecha("primero de mayo del 2030", HOY), date(2030, 5, 1))
        self.assertIsNone(extraer_fecha("31 de febrero", HOY))
        self.assertEqual(extraer_dia("clima el 5 de enero en Quito", HOY), 3)


class TestGeocodificar(unittest.TestCase):
    def test_pais_es_su_capital(self):
        pedidos = []

        def api(url, p):
            pedidos.append(p["name"])
            return lugar(p["name"], "", 1, 1, ZONA)
        for pais in ("mexico", "Inglaterra", "España", "EEUU"):
            clima.geocodificar(pais, api)
        self.assertEqual(pedidos, ["Ciudad de México", "Londres", "Madrid", "Washington"])

    def test_capital_del_mismo_nombre(self):
        def api(nombres):
            return lambda u, p: {"results": [{"name": n, "country": c, "feature_code": f, "population": h, "latitude": 1,
                                              "longitude": 1} for n, c, f, h in nombres]}
        casos = [([("La Paz", "México", "PPLA", 250141), ("La Paz", "Bolivia", "PPLG", 2004652)], "Bolivia"),
                 ([("Hamilton", "Canadá", "PPLA2", 519949), ("Hamilton", "Bermudas", "PPLC", 902)], "Canadá"),
                 ([("Cuenca", "Ecuador", "PPLA", 636996), ("Cuenca", "España", "PPLA2", 54898)], "Ecuador")]
        for nombres, pais in casos:
            with self.subTest(pais=pais):
                self.assertEqual(clima.geocodificar(nombres[0][0], api(nombres))["pais"], pais)

    def test_prefiere_el_pais_de_la_persona(self):
        """(buscado, pais de la persona, resultados de Open-Meteo, pais esperado)."""
        casos = [
            ("tena", "ecuador", [("Cheonan", "Corea del Sur", "PPL", 658831), ("Tena", "Ecuador", "PPLA", 17172)], "Ecuador"),
            ("salinas", "ecuador", [("Salinas", "Estados Unidos", "PPLA2", 157380), ("Salinas", "Ecuador", "PPLA3", None),
                                    ("Salinas", "Ecuador", "PPL", 43862)], "Ecuador"),
            ("salinas", None, [("Salinas", "Estados Unidos", "PPLA2", 157380), ("Salinas", "Ecuador", "PPL", 43862)],
             "Estados Unidos"),
            ("valencia", "ecuador", [("Valencia", "España", "PPLA", 824340), ("Valencia", "Ecuador", "PPLA2", 18841)], "España"),
            ("santiago", "ecuador", [("Santiago de Chile", "Chile", "PPLC", 4837295), ("Santiago", "Ecuador", "PPL", 300)], "Chile"),
            ("concepcion", "ecuador", [("Concepción", "Chile", "PPLA", 215413), ("Concepción", "Ecuador", "PPLA3", None)], "Chile"),
            ("toledo", "ecuador", [("Toledo", "España", "PPLA", 83000), ("Toledo", "Ecuador", "PPL", None)], "España"),
            ("florencia", "ecuador", [("Florencia", "Colombia", "PPLA", 168346), ("Florencia", "Italia", "PPLA", 367150)], "Italia"),
            ("florencia", "colombia", [("Florencia", "Colombia", "PPLA", 168346), ("Florencia", "Italia", "PPLA", 367150)],
             "Colombia"),
        ]
        entrada = []
        for buscado, pais, filas, esperado in casos:
            resultados = [{"name": n, "country": c, "feature_code": f, "population": h, "latitude": 1, "longitude": 1}
                          for n, c, f, h in filas]
            entrada.append([buscado, pais, resultados])
            with self.subTest(buscado=buscado, pais=pais):
                self.assertEqual(clima.geocodificar(buscado, lambda u, p: {"results": resultados}, pais)["pais"], esperado)
        if shutil.which("node"):
            codigo = ("import(process.argv[1]).then(async (c) => { const r = []; for (const [n, p, results] of "
                      "JSON.parse(process.argv[2])) r.push((await c.geocodificar(n, async () => ({ results }), p)).pais); "
                      "console.log(JSON.stringify(r)); })")
            js = subprocess.run(["node", "-e", codigo, (RAIZ / "web" / "clima.js").as_uri(), json.dumps(entrada)],
                                capture_output=True, text=True, check=True, encoding="utf-8")
            self.assertEqual(json.loads(js.stdout), [c[3] for c in casos])


class TestRespuestas(unittest.TestCase):
    def test_hora(self):
        self.assertEqual(resolver("hora", {"lugar": "Tokio"})[0],
                         "En Tokio, Japón son las 12:05 del sábado 2 de enero (zona horaria Asia/Tokyo).")
        self.assertIn("hora aproximada", resolver("hora", {"lugar": "Isla"})[0])
        self.assertIn("según tu dispositivo", resolver("hora", {"lugar": None})[0])

    def test_divisas(self):
        self.assertIn("1.000,00 dólares estadounidenses = 950,00 euros.\nTasa de referencia del 01/01/2027 (currency-api).",
                      resolver("divisas", {"de": "usd", "a": "eur", "cantidad": 1000})[0])

        def caida(url, p):
            raise OSError("sin red")
        self.assertIn("31/12/2026 (copia guardada en el sitio",
                      resolver("divisas", {"de": "usd", "a": "eur", "cantidad": 1}, caida)[0])

    def test_copia_publicada(self):
        """La copia del sitio tiene todas las monedas."""
        copia = utilidades.cargar_divisas()
        self.assertEqual(set(copia["usd"]), set(utilidades.MONEDAS))
        self.assertEqual(copia["usd"]["usd"], 1)
        self.assertEqual(actualizar_divisas.resumir(copia)["usd"], copia["usd"])
        with self.assertRaises(ValueError):
            actualizar_divisas.resumir({"date": "2027-01-01", "usd": {**copia["usd"], "eur": 0}})

    def test_cercanos(self):
        texto, enlaces = resolver(*RESPONDER[14])
        # Ordenadas, sin repetir, sin el bar y sin la que no tiene nombre (hay suficientes con nombre)
        self.assertEqual([x.split(",")[0] for x in texto.splitlines()[1:]], ["- Fybeca", "- Sana Sana", "- Cruz Azul"])
        self.assertEqual(len(enlaces), 4)
        self.assertIn("- Sin nombre, a 111 m", resolver(*RESPONDER[15])[0])
        self.assertIn("del centro", resolver(*RESPONDER[16])[0])
        self.assertIn("No encontré Supermaxi cerca de ti", resolver(*RESPONDER[17])[0])
        self.assertIn("Aquí puedes ver cines cerca de ti", resolver(*RESPONDER[18])[0])

    def test_partidos_del_dia(self):
        r, _ = deportes.responder("quien gano anoche", red, [], ZONA, None, "ecuador", HOY)
        self.assertIn("LaLiga:\n- Betis 2-1 Sevilla (final)\nLigaPro Ecuador:\n- Emelec 1-0 Aucas (45')", r)
        self.assertNotIn("Otro", r)  # liga desconocida
        r, _ = deportes.responder("partidos de pasado mañana", red, [], ZONA, lambda: COPIA_DEPORTES, "ecuador",
                                  date(2027, 1, 1))
        self.assertIn("Celta vs Depor", r)
        self.assertIn("copia de ESPN", r)
        self.assertNotIn("Lejano", r)
        self.assertIsNone(deportes.pide_dia("cuando juega emelek hoy"))  # equipo mal escrito: se sugiere

    def test_equipo_del_pais(self):
        equipos = deportes.cargar_equipos()
        self.assertEqual(deportes._equipo_local({"seleccion"}, equipos, "mexico")[2], "México")
        self.assertEqual(deportes._equipo_local({"liga"}, equipos, "ecuador")[2], "Liga de Quito")
        self.assertIsNone(deportes._equipo_local({"liga"}, equipos, "peru"))

    def test_anime(self):
        r, _ = anime.responder("anime parecido a naruto", red, HOY)
        self.assertIn("mismo género que Naruto", r)
        self.assertNotIn("1. Naruto", r)
        self.assertEqual(len(r.splitlines()), 6)
        self.assertIn("Animes de acción", anime.responder("un anime de accion", red, HOY)[0])
        self.assertIsNone(anime.genero_de("de que trata el drama de kaguya"))


class TestConversacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modelo = ClasificadorIntenciones()

    def test_seguimiento_de_hora(self):
        c = Conversacion(self.modelo, obtener_json=red, hoy=HOY)
        self.assertIn("Tokio", c.decir("que hora es en Tokio")[0])
        respuesta, intencion, _ = c.decir("¿y en Quito?")
        self.assertEqual(intencion, "hora")
        self.assertIn("Quito, Ecuador", respuesta)

    def test_pronostico_lejano_se_dice(self):
        self.assertEqual(responder("clima en Quito el 15 de marzo", self.modelo, red, HOY)[0], SIN_PRONOSTICO)

    def test_casa_no_se_inventa(self):
        self.assertIn("No sé dónde queda tu casa", responder("llevame a casa en taxi", self.modelo, red, HOY)[0])


@unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
class TestParidad(unittest.TestCase):
    def test_mismo_resultado(self):
        frases = [[f, "2027-01-02", "ecuador"] for f in CASOS] + [[t, "2027-01-02", "ecuador"] for t, _ in etiquetadas()]
        frases += [["cuantos pesos son 20 dolares", "2027-01-02", p] for p in ("mexico", "colombia", "ecuador", None)]
        frases += [[f, h, "ecuador"] for h in ("2028-02-29", "2026-12-31") for f in
                   ("que dia es el 29 de febrero", "cuanto falta para el ano nuevo", "que dia es el lunes")]
        entrada = {"detectar": frases, "seguir": SEGUIR, "seguirDivisas": SEGUIR_DIVISAS, "responder": RESPONDER, "dias": DIAS, "anime": ANIMES,
                   "hoy": HOY.isoformat(), "ahora": AHORA.isoformat(), "zona": ZONA, "red": RED, "copia": COPIA}
        salida = subprocess.run(["node", str(RAIZ / "tests" / "utilidades.mjs")], input=json.dumps(entrada),
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(salida.returncode, 0, salida.stderr[-2000:])
        js = json.loads(salida.stdout)
        for (texto, hoy, pais), d, f, cuando in zip(frases, js["detectar"], js["forzar"], js["fechas"]):
            dia = date.fromisoformat(hoy)
            with self.subTest(frase=texto, hoy=hoy, pais=pais):
                py = utilidades.detectar(texto, dia, pais)
                self.assertEqual(d, json.loads(json.dumps(py)))
                self.assertEqual(f, utilidades.forzar(texto))
                fecha = extraer_fecha(texto, dia)
                self.assertEqual(cuando, fecha.isoformat() if fecha else None)
        for (resto, tema), r in zip(SEGUIR, js["seguir"]):
            with self.subTest(resto=resto, tema=tema):
                self.assertEqual(r, utilidades.seguir(resto, tema, HOY))
        esperadas = [utilidades.seguir(resto, "divisas", HOY, anterior=previa) for resto, previa in SEGUIR_DIVISAS]
        self.assertEqual(js["seguirDivisas"], esperadas)
        self.assertEqual(esperadas[:2], ["20 euros a libras", "50.000 pesos colombianos en yenes"])
        self.assertIsNone(esperadas[2])
        self.assertEqual(js["pascuas"], [utilidades._pascua(a).isoformat() for a in range(2020, 2060)])
        normal = lambda r: [r[0], [list(e) for e in r[1]]]  # noqa: E731
        for (intencion, datos), r in zip(RESPONDER, js["respuestas"]):
            if intencion == "hora" and not datos["lugar"]:
                continue  # depende de la zona del equipo; la de JS se fija con "zona"
            with self.subTest(intencion=intencion, datos=datos):
                self.assertEqual(r, normal(resolver(intencion, datos)))
        for (texto, copia), r in zip(DIAS, js["dias"]):
            with self.subTest(texto=texto):
                py = deportes.responder(texto, red, [], ZONA, lambda: copia, "ecuador", date(2027, 1, 1))
                self.assertEqual(r, normal(py))
        for texto, r in zip(ANIMES, js["anime"]):
            with self.subTest(texto=texto):
                self.assertEqual(r, normal(anime.responder(texto, red, HOY)))


if __name__ == "__main__":
    unittest.main()
