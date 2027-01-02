"""
Utilidades que se reconocen con reglas, antes de preguntarle al modelo:
  hora       "que hora es en Tokio"
  fecha      "que dia cae el 24 de mayo", "cuantos dias faltan para navidad"
  calculo    "25 por 4", "raiz cuadrada de 81"
  divisas    "100 dolares en euros", "a cuanto esta el euro"
  cercanos   "farmacia cerca de mi", "restaurantes en Ambato"
  distancia  "que distancia hay entre Quito y Cuenca"
  emergencia numeros de emergencia del pais

Las reglas son estrictas a proposito: casi siempre exigen que no sobre ninguna
palabra (ver _sobra). Asi "cuanto cuesta un iPhone de 500 dolares" sigue siendo
una compra. Ante la duda no se reconoce nada y decide el modelo, como siempre.

web/utilidades.js es la copia en JavaScript (misma regla, mismo resultado).
"""

import json
import math
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import clima
import contabilidad
import viajes
from extraer import (MESES, extraer_dia, extraer_fecha, extraer_lugar, extraer_ruta, es_sitio_local,
                     pide_ubicacion, unir_nombres)
from features import normalizar

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
NOMBRES_MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
               "octubre", "noviembre", "diciembre"]

# Muletillas que no cambian lo que se pide
CORTESIA = {"oye", "hola", "orbi", "por", "favor", "porfa", "porfavor", "dime", "dame", "me", "puedes", "podrias",
            "decir", "decirme", "sabes", "quiero", "quisiera", "necesito", "saber", "ok", "gracias", "ahora", "ahorita",
            "mismo", "hoy", "y", "ayudame", "a"}


def _sobra(palabras, permitidas):
    """True si queda alguna palabra que no este permitida (ni sea muletilla)."""
    return any(p not in permitidas and p not in CORTESIA for p in palabras)


def _sin_nombre(palabras, nombre):
    """Las palabras sin las del nombre de un lugar."""
    del_nombre = set(normalizar(nombre or "").split())
    return [p for p in palabras if p not in del_nombre]


# ------------------------------------------------------------------ hora

_HORA = re.compile(r"\b(que horas?|hora actual|hora exacta|dime la hora|la hora (en|de)|^hora (local |actual )?en)\b")
RELLENO_HORA = {"que", "hora", "horas", "es", "son", "sera", "seran", "tienes", "tienen", "hay", "la", "el", "los",
                "las", "en", "de", "del", "actual", "exacta", "local", "das", "aqui", "aca"}


def _detectar_hora(texto, t, palabras):
    if not _HORA.search(t) or " a que hora" in f" {t}":
        return None
    lugar = None if pide_ubicacion(texto) else extraer_lugar(texto)
    return None if _sobra(_sin_nombre(palabras, lugar), RELLENO_HORA) else {"lugar": lugar}


def fecha_larga(f, con_anio=True):
    """'sábado 2 de enero de 2027'."""
    return f"{DIAS[f.weekday()]} {f.day} de {NOMBRES_MES[f.month - 1]}" + (f" de {f.year}" if con_anio else "")


def responder_hora(datos, obtener_json, ahora, pais=None, **_):
    if not datos["lugar"]:
        local = ahora.astimezone()
        return f"{_son_las(local)} del {fecha_larga(local, False)}, según tu dispositivo.".capitalize(), []
    lugar = clima.geocodificar(datos["lugar"], obtener_json, pais)
    local = clima.hora_local(lugar)(ahora)
    zona = lugar.get("zona_horaria") or "auto"
    nombre = f"{lugar['nombre']}, {lugar['pais']}" if lugar["pais"] else lugar["nombre"]
    # Sin zona conocida se calcula por la longitud: puede variar una hora y se dice
    nota = "hora aproximada" if zona == "auto" else f"zona horaria {zona}"
    return f"En {nombre} {_son_las(local)} del {fecha_larga(local, False)} ({nota}).", []


def _son_las(f):
    return ("es la" if f.hour == 1 else "son las") + f" {f.hour:02d}:{f.minute:02d}"


# ----------------------------------------------------------------- fecha

_FECHA = re.compile(r"\b(que (dia|fecha)|fecha de hoy|fecha actual|a cuantos? estamos|"
                    r"cuantos? (dias )?faltan?|cuantos dias (hay|quedan)|cuando (es|cae|empieza))\b")
FESTIVOS = {"navidad": (25, 12), "nochebuena": (24, 12), "ano nuevo": (1, 1), "fin de ano": (31, 12),
            "nochevieja": (31, 12), "san valentin": (14, 2), "halloween": (31, 10), "dia de reyes": (6, 1)}
# Fiestas que dependen de la Pascua: dias antes o despues del domingo de Pascua
MOVILES = {"semana santa": -7, "domingo de ramos": -7, "jueves santo": -3, "viernes santo": -2, "domingo de pascua": 0,
           "domingo de resurreccion": 0, "pascua": 0, "carnaval": -48}
RELLENO_FECHA = {"que", "dia", "dias", "fecha", "es", "sera", "fue", "cae", "estamos", "de", "del", "la", "el", "en",
                 "actual", "cuantos", "cuanto", "falta", "faltan", "para", "hay", "quedan", "hasta", "semana", "este",
                 "proximo", "cuando", "empieza"}


def _pascua(anio):
    """Domingo de Pascua (algoritmo gregoriano anonimo)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    n = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * n) // 451
    mes, dia = divmod(h + n - 7 * m + 114, 31)
    return date(anio, mes, dia + 1)


def _fecha_festivo(nombre, anio):
    if nombre in MOVILES:
        return _pascua(anio) + timedelta(days=MOVILES[nombre])
    dia, mes = FESTIVOS[nombre]
    return date(anio, mes, dia)


def _detectar_fecha(texto, t, palabras, hoy):
    if not _FECHA.search(t):
        return None
    objetivo, usadas = None, set()
    festivo = next((f for f in [*FESTIVOS, *MOVILES] if f" {f} " in f" {t} "), None)
    explicita = extraer_fecha(texto, hoy)
    if festivo:
        objetivo = _fecha_festivo(festivo, hoy.year)
        if objetivo < hoy:
            objetivo = _fecha_festivo(festivo, hoy.year + 1)
        usadas = set(festivo.split())
    elif explicita:
        objetivo = explicita
        usadas = {p for p in palabras if p.isdigit() or p in MESES or p == "primero"}
    elif "ayer" in palabras:
        objetivo, usadas = hoy - timedelta(days=1), {"ayer"}
    elif "semana" not in palabras:
        objetivo = hoy + timedelta(days=extraer_dia(texto, hoy))
        usadas = {"manana", "pasado"} | {normalizar(d) for d in DIAS}
    if not objetivo or _sobra([p for p in palabras if p not in usadas], RELLENO_FECHA):
        return None
    return {"fecha": objetivo.isoformat(), "cuenta": "falta" in t or "quedan" in t or "cuantos dias hay" in t}


def responder_fecha(datos, hoy, **_):
    f = date.fromisoformat(datos["fecha"])
    dias = (f - hoy).days
    if dias == 0:
        return f"Hoy es {fecha_larga(f)}.", []
    if datos["cuenta"] and dias > 0:
        return f"{'Falta 1 día' if dias == 1 else f'Faltan {dias} días'} para el {fecha_larga(f)}.", []
    cuando = {1: "Mañana es", -1: "Ayer fue"}.get(dias)
    if cuando:
        return f"{cuando} {fecha_larga(f)}.", []
    nota = f"faltan {dias} días" if dias > 0 else f"hace {-dias} días"
    return f"El {f.day} de {NOMBRES_MES[f.month - 1]} de {f.year} {'es' if dias > 0 else 'fue'} {DIAS[f.weekday()]} ({nota}).", []


# --------------------------------------------------------------- calculo

_INICIO_CALCULO = re.compile(r"^(?:(?:oye|orbi|hola|por favor|dime|cuanto|cuantos|es|son|da|dan|seria|calcula|calcular|"
                             r"calculame|resuelve|el|la|resultado|de|resultado de|hacer|suma|sumar|a)\s+)*")
# Palabras -> simbolo (en orden: las mas largas primero)
OPERADORES = [
    (r"\bdividid[oa]s? (?:para|por|entre)\b", "/"), (r"\bmultiplicad[oa]s? por\b", "*"),
    (r"\belevad[oa]s? a(?: la)?\b", "^"), (r"\bal cuadrado\b", "^2"), (r"\bal cubo\b", "^3"),
    (r"\b(?:la )?mitad de\b", "0,5 *"), (r"\bdoble de\b", "2 *"), (r"\btriple de\b", "3 *"),
    (r"\b(?:la )?raiz(?: cuadrada)? de\b", "r"), (r"\bmas\b", "+"), (r"\bmenos\b", "-"),
    (r"\bpor\b", "*"), (r"\bentre\b", "/"), (r"(?<=[\d)])\s*x\s*(?=[\d(])", "*"), ("[×·]", "*"), ("÷", "/"),
]
_PIEZAS = re.compile(r"\d+(?:[.,]\d+)*|[-+*/^()r]")
MAXIMO_CALCULO = 1e15  # mas alla un numero decimal ya no es exacto


def _expresion(texto):
    """'cuanto es 25 por 4?' -> ['25', '*', '4'], o None si no es solo una cuenta."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[¿?¡!=:]", " ", t).strip()
    # Telefonos y fechas ("099-123-4567", "10/12/2026") no son cuentas
    if re.fullmatch(r"\d+([-/])\d+\1\d+", t.replace(" ", "")):
        return None
    t = _INICIO_CALCULO.sub("", t + " ").strip()
    for patron, simbolo in OPERADORES:
        t = re.sub(patron, f" {simbolo} ", t)
    t = t.rstrip(" .,;")
    piezas = _PIEZAS.findall(t)
    if "".join(piezas) != re.sub(r"\s+", "", t) or not any(p in "+*/^r-" for p in piezas):
        return None
    return piezas if any(p[0].isdigit() for p in piezas) else None


class _Cuenta:
    """Calcula la expresion respetando el orden de las operaciones (sin eval)."""

    def __init__(self, piezas):
        self.piezas, self.i = piezas, 0

    def ver(self):
        return self.piezas[self.i] if self.i < len(self.piezas) else None

    def tomar(self):
        self.i += 1
        return self.piezas[self.i - 1]

    def suma(self):
        valor = self.producto()
        while self.ver() in ("+", "-"):
            valor = valor + self.producto() if self.tomar() == "+" else valor - self.producto()
        return valor

    def producto(self):
        valor = self.signo()
        while self.ver() in ("*", "/"):
            if self.tomar() == "*":
                valor *= self.signo()
            else:
                divisor = self.signo()
                if divisor == 0:
                    raise ZeroDivisionError
                valor /= divisor
        return valor

    def signo(self):
        if self.ver() == "-":
            self.tomar()
            return -self.signo()
        return self.potencia()

    def potencia(self):
        base = self.atomo()
        if self.ver() == "^":
            self.tomar()
            exponente = self.signo()
            if abs(exponente) > 100 or (base == 0 and exponente < 0) or (base < 0 and exponente != int(exponente)):
                raise OverflowError
            return math.pow(base, exponente)
        return base

    def atomo(self):
        pieza = self.ver()
        if pieza is None:
            raise SyntaxError
        self.tomar()
        if pieza == "r":
            valor = self.signo() if self.ver() == "-" else self.atomo()
            if valor < 0:
                raise ValueError
            return math.sqrt(valor)
        if pieza == "(":
            valor = self.suma()
            if self.ver() != ")":
                raise SyntaxError
            self.tomar()
            return valor
        if not pieza[0].isdigit():
            raise SyntaxError
        return contabilidad.leer_numero(pieza)


def numero(x, decimales=6):
    """1234.5 -> '1.234,5' (hasta 'decimales' cifras, sin ceros de sobra; .5 hacia arriba)."""
    escala = 10 ** decimales
    valor = math.floor(abs(x) * escala + 0.5)
    entero, resto = divmod(int(valor), escala)
    texto = f"{entero:,}".replace(",", ".")
    fraccion = f"{resto:0{decimales}d}".rstrip("0")
    return ("-" if x < 0 and valor else "") + texto + ("," + fraccion if fraccion else "")


def _detectar_calculo(texto):
    piezas = _expresion(texto)
    if not piezas:
        return None
    try:
        cuenta = _Cuenta(piezas)
        valor = cuenta.suma()
        if cuenta.ver() is not None:
            return None
    except SyntaxError:
        return None
    except ZeroDivisionError:
        return {"error": "No se puede dividir para cero."}
    except ValueError:
        return {"error": "La raíz cuadrada de un número negativo no es un número real."}
    except OverflowError:
        return {"error": "Ese número es demasiado grande para calcularlo con exactitud."}
    if abs(valor) > MAXIMO_CALCULO:
        return {"error": "Ese número es demasiado grande para calcularlo con exactitud."}
    simbolos = {"*": "×", "/": "÷", "r": "√", "-": "-"}
    partes = [numero(contabilidad.leer_numero(p)) if p[0].isdigit() else simbolos.get(p, p) for p in piezas]
    escrita = " ".join(partes).replace("( ", "(").replace(" )", ")").replace("√ ", "√").replace(" ^ ", "^")
    return {"expresion": escrita, "valor": valor}


def responder_calculo(datos, **_):
    return datos.get("error") or f"{datos['expresion']} = {numero(datos['valor'])}", []


# --------------------------------------------------------------- divisas

# Codigo -> (singular, plural)
MONEDAS = {
    "usd": ("dólar estadounidense", "dólares estadounidenses"), "eur": ("euro", "euros"),
    "gbp": ("libra esterlina", "libras esterlinas"), "jpy": ("yen", "yenes"), "cny": ("yuan", "yuanes"),
    "chf": ("franco suizo", "francos suizos"), "cad": ("dólar canadiense", "dólares canadienses"),
    "aud": ("dólar australiano", "dólares australianos"), "cop": ("peso colombiano", "pesos colombianos"),
    "mxn": ("peso mexicano", "pesos mexicanos"), "ars": ("peso argentino", "pesos argentinos"),
    "clp": ("peso chileno", "pesos chilenos"), "uyu": ("peso uruguayo", "pesos uruguayos"),
    "dop": ("peso dominicano", "pesos dominicanos"), "pen": ("sol peruano", "soles peruanos"),
    "brl": ("real brasileño", "reales brasileños"), "bob": ("boliviano", "bolivianos"),
    "pyg": ("guaraní", "guaraníes"), "ves": ("bolívar", "bolívares"), "gtq": ("quetzal", "quetzales"),
    "crc": ("colón costarricense", "colones costarricenses"), "krw": ("won surcoreano", "wones surcoreanos"),
    "inr": ("rupia india", "rupias indias"), "rub": ("rublo ruso", "rublos rusos"),
}
# Como lo escribe la gente -> codigo (gana la forma mas larga). "pesos" solo depende del pais
ALIAS_MONEDA = {
    "libra": "gbp", "libras": "gbp",
    "dolares canadienses": "cad", "dolar canadiense": "cad", "dolares australianos": "aud",
    "dolar australiano": "aud", "dolares americanos": "usd", "dolar americano": "usd",
    "dolares estadounidenses": "usd", "dolar estadounidense": "usd", "dolares": "usd", "dolar": "usd", "usd": "usd",
    "euros": "eur", "euro": "eur", "eur": "eur", "libras esterlinas": "gbp", "libra esterlina": "gbp", "gbp": "gbp",
    "yenes": "jpy", "yen": "jpy", "jpy": "jpy", "yuanes": "cny", "yuan": "cny", "francos suizos": "chf",
    "franco suizo": "chf", "pesos colombianos": "cop", "peso colombiano": "cop", "cop": "cop",
    "pesos mexicanos": "mxn", "peso mexicano": "mxn", "mxn": "mxn", "pesos argentinos": "ars",
    "peso argentino": "ars", "ars": "ars", "pesos chilenos": "clp", "peso chileno": "clp", "clp": "clp",
    "pesos uruguayos": "uyu", "peso uruguayo": "uyu", "pesos dominicanos": "dop", "peso dominicano": "dop",
    "soles peruanos": "pen", "sol peruano": "pen", "soles": "pen", "reales brasilenos": "brl",
    "real brasileno": "brl", "reales": "brl", "brl": "brl", "bolivianos": "bob", "boliviano": "bob",
    "guaranies": "pyg", "guarani": "pyg", "bolivares": "ves", "bolivar": "ves", "quetzales": "gtq",
    "quetzal": "gtq", "colones": "crc", "colon costarricense": "crc", "wones": "krw", "rupias": "inr", "rupia": "inr",
    "rublos": "rub", "rublo": "rub",
}
MONEDA_PAIS = {
    "ecuador": "usd", "espana": "eur", "mexico": "mxn", "colombia": "cop", "peru": "pen", "chile": "clp",
    "argentina": "ars", "bolivia": "bob", "uruguay": "uyu", "paraguay": "pyg", "venezuela": "ves",
    "guatemala": "gtq", "costa rica": "crc", "panama": "usd", "republica dominicana": "dop",
}
# Contra que se muestra una moneda sola ("a cuanto esta el dolar")
COMPARAR_DOLAR = ["eur", "cop", "pen", "mxn"]
RELLENO_DIVISA = {"cuanto", "cuantos", "es", "son", "el", "la", "los", "las", "en", "de", "del", "al", "un", "una",
                  "uno", "esta", "estan", "va", "como", "vale", "valen", "cuesta", "precio", "cotizacion", "valor",
                  "tipo", "cambio", "tasa", "convierte", "convertir", "conversion", "cambiar", "pasar", "pasa", "pasame",
                  "mil", "millon", "millones", "equivale", "equivalen", "serian", "seria", "que", "cuales", "cual", "tengo", "moneda", "para"}
# Una moneda sola necesita alguna palabra que pida su precio
PIDE_COTIZACION = {"cuanto", "precio", "cotizacion", "cambio", "tasa", "como", "valor", "vale", "va"}
URL_DIVISAS = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.min.json"
RUTA_DIVISAS = Path(__file__).resolve().parent.parent / "web" / "datos" / "divisas.json"


def _detectar_divisas(t, pais):
    relleno = f" {t} "
    halladas = []
    alias = dict(ALIAS_MONEDA)
    local = MONEDA_PAIS.get(pais)
    # "pesos" a secas: los del pais de la persona, si usa pesos
    if local in ("cop", "mxn", "ars", "clp", "uyu", "dop"):
        alias.update({"pesos": local, "peso": local})
    for nombre in sorted(alias, key=lambda n: (-len(n), n)):
        # Cada forma se tapa al encontrarla: "pesos colombianos" no cuenta otra vez como "pesos"
        while f" {nombre} " in relleno:
            i = relleno.index(f" {nombre} ")
            halladas.append((i, alias[nombre]))
            relleno = relleno[:i + 1] + "_" * len(nombre) + relleno[i + 1 + len(nombre):]
    halladas.sort()
    resto = [p for p in relleno.split() if set(p) != {"_"}]
    # "el dolar en Colombia": la segunda moneda es la del pais
    if len(halladas) == 1:
        nombrado = next((p for p in MONEDA_PAIS if f" {p} " in relleno), None)
        if nombrado:
            resto = [p for p in resto if p not in nombrado.split()]
            if MONEDA_PAIS[nombrado] != halladas[0][1]:
                halladas.append((len(relleno), MONEDA_PAIS[nombrado]))
    cifras = [p for p in resto if re.fullmatch(r"\d+", p)]
    if not halladas or len(halladas) > 2 or _sobra([p for p in resto if p not in cifras], RELLENO_DIVISA):
        return None
    if len(halladas) == 1 and not set(resto) & PIDE_COTIZACION:
        return None
    return [codigo for _, codigo in halladas]


def _cantidad(texto):
    """La cantidad de dinero de la frase (1 si no hay); None si hay varias."""
    cifras = re.findall(r"\d+(?:[.,]\d+)*", texto)
    if not cifras:
        return 1.0
    if len(cifras) > 1:
        return None
    # "50 mil pesos", "2 millones de pesos"
    t = normalizar(texto)
    factor = 1e6 if re.search(r"\d (millon|millones)\b", t) else 1e3 if re.search(r"\d mil\b", t) else 1
    return contabilidad.leer_numero(cifras[0]) * factor


def cargar_divisas(ruta=RUTA_DIVISAS):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def tasas(obtener_json, copia=cargar_divisas):
    """(fecha, {codigo: unidades por dolar}, es_copia): en vivo o la copia diaria del sitio."""
    try:
        datos = obtener_json(URL_DIVISAS, {})
        return datos["date"], datos["usd"], False
    except clima.ERRORES_DE_RED + (KeyError, TypeError):
        datos = copia()
        return datos["date"], datos["usd"], True


def _monto(x):
    """Dos decimales; las cantidades menores que 1, con mas cifras para que no salga 0,00."""
    return contabilidad.dinero(x) if abs(x) >= 1 or x == 0 else numero(x, 6 if abs(x) < 0.01 else 4)


def _en_moneda(x, codigo):
    singular, plural = MONEDAS[codigo]
    return f"{_monto(x)} {singular if x == 1 else plural}"


def responder_divisas(datos, obtener_json, pais, copia=cargar_divisas, **_):
    fecha, por_dolar, es_copia = tasas(obtener_json, copia)
    origen, destino = datos["de"], datos["a"]
    cantidad = datos["cantidad"]
    if destino:
        destinos = [destino]
    elif origen == "usd":
        local = MONEDA_PAIS.get(pais)
        destinos = ([local] if local not in (None, "usd") else []) + [m for m in COMPARAR_DOLAR if m != local]
    else:
        destinos = ["usd"]
        local = MONEDA_PAIS.get(pais)
        if local not in (None, "usd", origen):
            destinos.append(local)
    convertidos = [_en_moneda(cantidad * por_dolar[d] / por_dolar[origen], d) for d in destinos]
    a, m, d = fecha.split("-")
    nota = "copia guardada en el sitio, " if es_copia else ""
    if len(convertidos) == 1:
        cuerpo = f"{_en_moneda(cantidad, origen)} = {convertidos[0]}."
    else:
        cuerpo = f"{_en_moneda(cantidad, origen)} equivale a:\n" + "\n".join(f"- {c}" for c in convertidos)
    return (f"{cuerpo}\nTasa de referencia del {d}/{m}/{a} ({nota}currency-api). Los bancos y casas de cambio "
            "cobran un margen: el valor final puede variar."), []


# -------------------------------------------------------------- cercanos

# (palabras que lo nombran, nombre en plural, frase de Nominatim, tipos de OpenStreetMap)
CATEGORIAS = [
    (["farmacia", "farmacias", "botica", "drogueria"], "farmacias", "pharmacy", ["pharmacy"]),
    (["restaurante", "restaurantes", "restaurant", "donde comer", "puedo comer", "lugares para comer", "sitio para comer"],
     "restaurantes", "restaurant", ["restaurant", "fast_food", "food_court"]),
    (["pizza", "pizzeria", "pizzerias", "comer pizza"], "pizzerías", "pizza", ["restaurant", "fast_food"]),
    (["hamburguesa", "hamburguesas", "hamburgueseria"], "hamburgueserías", "burger", ["restaurant", "fast_food"]),
    (["sushi"], "restaurantes de sushi", "sushi", ["restaurant", "fast_food"]),
    (["heladeria", "heladerias", "helado", "helados"], "heladerías", "ice cream", ["ice_cream"]),
    (["cafeteria", "cafeterias", "cafe", "cafes"], "cafeterías", "cafe", ["cafe"]),
    (["cajero", "cajeros", "cajero automatico", "cajeros automaticos"], "cajeros automáticos", "atm", ["atm"]),
    (["banco", "bancos"], "bancos", "bank", ["bank"]),
    (["gasolinera", "gasolineras", "bomba de gasolina", "estacion de servicio"], "gasolineras", "fuel", ["fuel"]),
    (["hospital", "hospitales", "clinica", "clinicas", "centro de salud"], "hospitales y clínicas", "hospital",
     ["hospital", "clinic", "doctors"]),
    (["supermercado", "supermercados", "super"], "supermercados", "supermarket", ["supermarket"]),
    (["hotel", "hoteles", "hostal", "hostales", "hospedaje", "donde dormir"], "hoteles", "hotel",
     ["hotel", "hostel", "guest_house", "motel"]),
    (["policia", "upc", "comisaria", "estacion de policia", "puesto de policia"], "puestos de policía", "police", ["police"]),
    (["gimnasio", "gimnasios", "gym"], "gimnasios", "gym", ["fitness_centre", "sports_centre"]),
    (["parque", "parques"], "parques", "park", ["park"]),
    (["cine", "cines"], "cines", "cinema", ["cinema"]),
    (["panaderia", "panaderias"], "panaderías", "bakery", ["bakery"]),
    (["veterinaria", "veterinarias", "veterinario"], "veterinarias", "veterinary", ["veterinary"]),
    (["bar", "bares", "discoteca", "discotecas"], "bares y discotecas", "bar", ["bar", "pub", "nightclub"]),
    (["parqueadero", "parqueaderos", "estacionamiento", "parking"], "parqueaderos", "parking", ["parking"]),
    (["museo", "museos"], "museos", "museum", ["museum"]),
    (["iglesia", "iglesias"], "iglesias", "church", ["place_of_worship", "church"]),
    (["bano publico", "banos publicos", "bano"], "baños públicos", "toilets", ["toilets"]),
]
# Cadenas conocidas: se buscan por su nombre
MARCAS = {"supermaxi": "Supermaxi", "megamaxi": "Megamaxi", "tuti": "Tuti", "santa maria": "Santa María",
          "fybeca": "Fybeca", "sana sana": "Sana Sana", "cruz azul": "Cruz Azul", "primax": "Primax", "kfc": "KFC",
          "mcdonalds": "McDonald's", "burger king": "Burger King", "starbucks": "Starbucks", "oxxo": "OXXO",
          "mercadona": "Mercadona", "carrefour": "Carrefour", "exito": "Éxito", "walmart": "Walmart"}
_CERCA = re.compile(r"\b(cerca|cercan[oa]s?|mas proxim[oa]s?|por aqui|por aca|alrededor|a la vuelta|en mi zona)\b")
RELLENO_CERCA = {"cerca", "cercano", "cercana", "cercanos", "cercanas", "mas", "proximo", "proxima", "aqui", "aca",
                 "alrededor", "mi", "mis", "de", "del", "el", "la", "los", "las", "un", "una", "unos", "unas", "en", "que",
                 "hay", "donde", "queda", "quedan", "esta", "estan", "busco", "buscar", "busca", "encuentra",
                 "encontrar", "algun", "alguna", "algunos", "algunas", "cual", "cuales", "es", "son", "ubicacion",
                 "zona", "ciudad", "estoy", "buen", "buena", "buenos", "buenas", "bueno", "mejor", "mejores",
                 "recomiendame", "recomienda", "muestrame", "lugar", "lugares", "sitio", "sitios", "puedo", "comer",
                 "algo", "tienes", "al", "abierto", "abierta", "abiertos", "abiertas", "automatico", "ver", "dormir",
                 "para", "ir", "vuelta", "barato", "barata", "baratos", "baratas", "desde", "urgente", "llegar", "como",
                 "llego"}
RADIOS_CERCA = [700, 2500, 6000]  # metros: se amplia solo si aparecen pocos
RADIO_CIUDAD = 4000
SITIOS_MAXIMOS = 5
SITIOS_SUFICIENTES = 3


def _detectar_cercanos(texto, t, palabras):
    relleno = f" {t} "
    encontrada = None
    for nombre, mostrar in MARCAS.items():
        if f" {nombre} " in relleno:
            encontrada = (nombre, {"busqueda": mostrar, "frase": mostrar, "tipos": None})
            break
    if not encontrada:
        opciones = [(len(n), n, c) for c in CATEGORIAS for n in c[0] if f" {n} " in relleno]
        if not opciones:
            return None
        _, nombre, c = max(opciones, key=lambda o: o[0])
        encontrada = (nombre, {"busqueda": c[1], "frase": c[2], "tipos": c[3]})
    nombre, datos = encontrada
    cerca = bool(_CERCA.search(t)) or pide_ubicacion(texto)
    lugar = None if cerca else extraer_lugar(texto)
    # "restaurantes en el parque": un sitio generico no es una ciudad
    if lugar and (set(normalizar(lugar).split()) & set(nombre.split()) or es_sitio_local(lugar)):
        lugar = None
    resto = [p for p in _sin_nombre(palabras, lugar) if p not in nombre.split()]
    if _sobra(resto, RELLENO_CERCA):
        return None
    # "como llego al parque de las iguanas" es una ruta a un sitio concreto
    if not cerca and {"como", "llegar", "llego", "ir"} & set(palabras):
        return None
    # "donde queda la iglesia": pregunta por un sitio concreto, no por los cercanos
    if not cerca and not lugar and {"el", "la"} & set(palabras) and datos["tipos"]:
        return None
    return {**datos, "lugar": lugar}


def responder_cercanos(datos, obtener_json, pais, obtener_ubicacion, **_):
    busqueda, lugar_n = datos["busqueda"], datos["lugar"]
    enlace = (f"Ver {busqueda} (Google Maps)",
              viajes.enlace_maps_buscar(f"{busqueda} en {lugar_n}" if lugar_n else f"{busqueda} cerca de mi"))
    donde = f"en {lugar_n}" if lugar_n else "cerca de ti"
    try:
        punto = clima.geocodificar(lugar_n, obtener_json, pais) if lugar_n else viajes._ubicacion(obtener_ubicacion, "")
        sitios = viajes.sitios_nominatim(punto["latitud"], punto["longitud"], [RADIO_CIUDAD] if lugar_n else RADIOS_CERCA,
                                         [datos["frase"]], datos["tipos"], obtener_json,
                                         suficientes=SITIOS_SUFICIENTES, maximo=SITIOS_MAXIMOS * 3)
    except (viajes.FaltaDato, clima.LugarNoEncontrado, *clima.ERRORES_DE_RED):
        return f"Aquí puedes ver {busqueda} {donde} en Google Maps:", [enlace]
    con_nombre = [s for s in sitios if s["nombre"]]
    # Los sitios sin nombre solo se muestran si hay pocos con nombre
    sitios = (con_nombre if len(con_nombre) >= SITIOS_SUFICIENTES else sitios)[:SITIOS_MAXIMOS]
    if not sitios:
        return f"No encontré {busqueda} {donde} en OpenStreetMap. Prueba en Google Maps:", [enlace]
    if lugar_n:
        donde = f"en {punto['nombre']}"
    lineas = [f"{busqueda[0].upper()}{busqueda[1:]} {donde} (OpenStreetMap):"]
    lineas += [f"- {s['nombre'] or 'Sin nombre'}, {viajes.texto_distancia(s['distancia'])}"
               + (" del centro" if lugar_n else "") for s in sitios]
    enlaces = [(s["nombre"] or f"Sitio {viajes.texto_distancia(s['distancia'])}",
                viajes.enlace_maps_buscar(f"{s['latitud']},{s['longitud']}")) for s in sitios[:viajes.ENLACES_PARADAS]]
    return "\n".join(lineas), enlaces + [enlace]


# ------------------------------------------------------------- distancia

_DISTANCIA = re.compile(r"\b(distancia|cuantos (km|kilometros)|que tan lejos|cuanto (se )?(demora|tarda|hay)|"
                        r"cuanto (me )?(demoro|tardo)|cuantas horas)\b")
_ENTRE = re.compile(r"\bentre\s+(.+?)\s+y\s+(.+)$", re.IGNORECASE)
# "que tan lejos esta Cuenca de Quito": el destino va antes que el origen
_LEJOS = re.compile(r"\b(?:lejos|distancia)\s+(?:est[aá]n?|queda)\s+(.+?)\s+(?:de|desde)\s+(.+)$", re.IGNORECASE)
RELLENO_DISTANCIA = {"que", "cual", "distancia", "hay", "es", "la", "el", "cuantos", "cuantas", "cuanto", "km",
                     "kilometros", "horas", "se", "demora", "demoro", "tarda", "tardo", "tan", "lejos", "esta", "de",
                     "desde", "hasta", "entre", "en", "carro", "auto", "coche", "son", "viaje", "tiempo", "ir", "llegar",
                     "del", "al", "manejando", "conduciendo", "queda", "a"}
_COLA_VIAJE = re.compile(r"\s+(en (carro|auto|coche)|manejando|conduciendo|por favor|porfa|hoy|ahora)\b.*$", re.IGNORECASE)


def _detectar_distancia(texto, t, palabras):
    if not _DISTANCIA.search(t):
        return None
    limpio = re.sub(r"[¿?¡!.;:\"]", " ", texto)
    limpio = _COLA_VIAJE.sub("", re.sub(r"\s+", " ", limpio).strip())
    limpio = unir_nombres(limpio)
    m, lejos = _ENTRE.search(limpio), _LEJOS.search(limpio)
    if m:
        origen, destino = m.groups()
    elif lejos:
        destino, origen = lejos.groups()
    else:
        origen, destino = extraer_ruta(limpio)
    if not destino or (not origen and not pide_ubicacion(texto)):
        return None
    if _sobra(_sin_nombre(_sin_nombre(palabras, origen), destino), RELLENO_DISTANCIA | {"aqui", "mi", "ubicacion"}):
        return None
    return {"origen": None if pide_ubicacion(texto) else origen, "destino": destino}


def responder_distancia(datos, obtener_json, pais, obtener_ubicacion, **_):
    destino = clima.geocodificar(datos["destino"], obtener_json, pais)
    origen = (clima.geocodificar(datos["origen"], obtener_json, pais) if datos["origen"]
              else viajes._ubicacion(obtener_ubicacion, "¿Desde dónde? Por ejemplo: 'distancia entre Quito y Cuenca'."))
    km = viajes.distancia_km(origen["latitud"], origen["longitud"], destino["latitud"], destino["longitud"])
    return (f"Entre {origen['nombre']} y {destino['nombre']} hay unos {numero(clima.redondear(km))} km en línea recta. "
            "Por carretera es más: Google Maps te da los kilómetros y el tiempo con el tráfico de ahora.",
            [("Ver la ruta en carro (Google Maps)",
              viajes.enlace_maps_ruta(f"{destino['latitud']},{destino['longitud']}",
                                      f"{origen['latitud']},{origen['longitud']}"))])


# ------------------------------------------------------------ emergencia

NUMEROS_EMERGENCIA = {
    "ecuador": "911", "espana": "112", "mexico": "911", "colombia": "123", "peru": "105 (policía), 106 (ambulancia) o 116 (bomberos)",
    "chile": "133 (policía), 131 (ambulancia) o 132 (bomberos)", "argentina": "911", "bolivia": "110 (policía)",
    "uruguay": "911", "paraguay": "911", "venezuela": "911", "guatemala": "110 (policía) o 122 (bomberos)",
    "costa rica": "911", "panama": "911", "republica dominicana": "911",
}
_EMERGENCIA = re.compile(r"\b(emergencias?|auxilio|(llama|llamar|llamen)( a)?( la| los| una)? (policia|ambulancia|bomberos)|"
                         r"necesito (una ambulancia|a la policia|la policia|a los bomberos)|"
                         r"numero de( la| los)? (policia|ambulancia|bomberos)|me estan robando|me robaron)\b")
_CRISIS = re.compile(r"\b(suicid\w*|me quiero morir|quiero morir(me)?|quitarme la vida|matarme|hacerme dano)\b")


def _pais_de(t, pais):
    return next((p for p in NUMEROS_EMERGENCIA if f" {p} " in f" {t} "), pais)


def responder_emergencia(datos, pais, **_):
    lugar = datos["pais"] or pais
    if lugar in NUMEROS_EMERGENCIA:
        numeros = f"En {contabilidad.NOMBRES_PAIS[lugar]} marca {NUMEROS_EMERGENCIA[lugar]}."
    else:
        numeros = "Marca el número de emergencias de tu país (112 en Europa, 911 en gran parte de América)."
    if datos["crisis"]:
        return ("Siento mucho que estés pasando por esto. No tienes que llevarlo a solas: habla ahora con alguien de "
                f"confianza. Si estás en peligro, pide ayuda ya. {numeros} Yo soy un programa y no puedo llamar por ti, "
                "pero en esta página encuentras líneas de ayuda gratuitas de tu país."), \
               [("Líneas de ayuda por país", "https://findahelpline.com/es")]
    return f"{numeros} Yo no puedo llamar por ti. Si hay peligro, llama ya desde tu teléfono.", []


# --------------------------------------------------------- charla y avisos

_IDENTIDAD = re.compile(r"^(hola |oye )?(y )?(quien eres|como te llamas|cual es tu nombre|que eres|tu nombre|eres un robot|"
                        r"eres una ia|eres humano|quien te creo|quien te hizo)( tu| orbi)?$")
_GRACIAS = re.compile(r"^(ok |bueno |muchas |mil )*gracias\b(?!.*\b(adios|chao|chau|luego|vemos|bye|pronto|manana|hasta)\b)")
IDENTIDAD = ("Soy Orbi, un asistente virtual gratuito y de código abierto. No soy una persona: un modelo pequeño que corre "
             "en tu navegador entiende tu pregunta y busco la respuesta en fuentes abiertas. Escribe 'ayuda' para ver qué sé hacer.")
# Saludos que preguntan y quejas: antes recibian la lista de temas, que no venia al caso
_ANIMO = re.compile(r"^(hola |oye |y )*(como estas|como te va|como andas|que tal estas|todo bien)( orbi| hoy| tu)*$")
_QUEJA = re.compile(r"^(eso |esto |orbi )?(no (me )?(sirve|sirves|ayuda|ayudas|entendiste|entiendes)|no es eso|no era eso|"
                    r"esta mal|te equivocaste|respuesta incorrecta)$")
ANIMO = "Todo bien, gracias por preguntar. ¿En qué te ayudo?"
PERDON = ("Perdona. Prueba a decírmelo con otras palabras, por ejemplo con el nombre de la ciudad, del equipo o del "
          "producto. Si la respuesta estaba mal, pulsa 'Incorrecto' debajo de ella para que se corrija.")
DE_NADA = "De nada. Aquí estoy si necesitas algo más."

# Frases que el modelo confunde y una regla resuelve: patron -> intencion del modelo
_HORA_SOL = re.compile(r"\b(amanece|anochece|atardece|oscurece|(sale|oculta|pone|mete|esconde) el sol|el sol se|"
                       r"(puesta|salida) del? sol|ocaso)\b")
_UV = re.compile(r"\b(bloqueador|protector solar|indice uv|rayos uv|radiacion solar|radiacion uv)\b")
_COMPRA = re.compile(r"\b(compr\w*|precios?|barat\w*|ofertas?|busco|vend\w*|cuesta|tienda)\b")
_NOTICIAS = re.compile(r"^(dame |dime |las |ultimas |que |hay )*noticias( de| del| en)?( hoy| mundo| dia| ecuador)*$")


# Temas sin datos que el modelo manda a la bolsa o al futbol, y el clima preguntado en ingles
_SIN_DATOS = re.compile(r"\b(formula (1|uno)|f1|motogp|ufc|boxeo)\b")
_CLIMA_INGLES = re.compile(r"\b(weather|forecast)\b")


def forzar(texto):
    """La intencion del modelo que corresponde seguro a la frase, o None si decide el modelo."""
    t = normalizar(texto)
    if _HORA_SOL.search(t):
        return "pronostico"
    if _CLIMA_INGLES.search(t):
        return "pronostico" if "tomorrow" in t or "forecast" in t else "clima_actual"
    if _SIN_DATOS.search(t) and not _COMPRA.search(t):
        return "otro"
    if _UV.search(t) and not _COMPRA.search(t):
        return "clima_actual"
    if _NOTICIAS.search(t):
        return "otro"
    return None


# ---------------------------------------------------------------- entrada

def detectar(texto, hoy=None, pais=contabilidad.PAIS_POR_DEFECTO):
    """(intencion, datos) si alguna regla reconoce la frase; None si decide el modelo."""
    hoy = hoy or date.today()
    t = normalizar(texto)
    palabras = t.split()
    if not palabras:
        return None
    if _CRISIS.search(t):
        return "emergencia", {"crisis": True, "pais": None}
    datos = _detectar_cercanos(texto, t, palabras)
    if datos:
        return "cercanos", datos
    if _EMERGENCIA.search(t) and len(palabras) <= 12:
        nombrado = _pais_de(t, None)
        return "emergencia", {"crisis": False, "pais": nombrado}
    if _IDENTIDAD.search(t):
        return "identidad", {}
    if _GRACIAS.search(t) and len(palabras) <= 5:
        return "gracias", {}
    if _ANIMO.search(t):
        return "saludo", {}
    if _QUEJA.search(t):
        return "queja", {}
    datos = _detectar_calculo(texto)
    if datos:
        return "calculo", datos
    monedas = _detectar_divisas(t, pais)
    cantidad = _cantidad(texto) if monedas else None
    if cantidad is not None and len(set(monedas)) == len(monedas):
        return "divisas", {"de": monedas[0], "a": monedas[1] if len(monedas) == 2 else None, "cantidad": cantidad}
    datos = _detectar_hora(texto, t, palabras)
    if datos:
        return "hora", datos
    datos = _detectar_fecha(texto, t, palabras, hoy)
    if datos:
        return "fecha", datos
    datos = _detectar_distancia(texto, t, palabras)
    if datos:
        return "distancia", datos
    return None


# Temas de este modulo que aceptan preguntas de seguimiento ("¿y en Madrid?", "¿y el euro?", "¿y farmacias?")
CON_SEGUIMIENTO = {"hora", "divisas", "cercanos"}


def seguir(resto, intencion, hoy=None, pais=contabilidad.PAIS_POR_DEFECTO, anterior=None):
    """
    La pregunta completa de un seguimiento ya sin la "y" del inicio, o None.
    Si el resto ya se entiende solo ("que hora es en Lima"), es el mismo.
    """
    if detectar(resto, hoy, pais):
        return resto
    # "20 euros a dolares" y luego "¿y a libras?": la misma cantidad en otra moneda
    previo = detectar(anterior, hoy, pais) if anterior and intencion == "divisas" else None
    if previo and previo[0] == "divisas" and re.match(r"(a|en) ", normalizar(resto)):
        datos = previo[1]
        frase = f"{numero(datos['cantidad'])} {MONEDAS[datos['de']][1]} {resto}"
        reconocido = detectar(frase, hoy, pais)
        if reconocido and reconocido[0] == "divisas" and reconocido[1]["a"]:
            return frase
    for intento in {"hora": ["que hora es {}", "que hora es en {}"], "divisas": ["a cuanto esta {}"],
                    "cercanos": ["{} cerca"]}.get(intencion, []):
        frase = intento.format(resto)
        reconocido = detectar(frase, hoy, pais)
        # "que hora es mañana" no es otra pregunta de hora: hace falta un lugar
        if reconocido and reconocido[0] == intencion and (intencion != "hora" or reconocido[1]["lugar"]):
            return frase
    return None


RESPONDEDORES = {
    "hora": responder_hora, "fecha": responder_fecha, "calculo": responder_calculo, "divisas": responder_divisas,
    "cercanos": responder_cercanos, "distancia": responder_distancia, "emergencia": responder_emergencia,
    "identidad": lambda datos, **_: (IDENTIDAD, []), "gracias": lambda datos, **_: (DE_NADA, []),
    "saludo": lambda datos, **_: (ANIMO, []), "queja": lambda datos, **_: (PERDON, []),
}


def responder(intencion, datos, obtener_json, hoy=None, ahora=None, obtener_ubicacion=None,
              pais=contabilidad.PAIS_POR_DEFECTO, copia=cargar_divisas):
    """(respuesta, enlaces) de una utilidad ya reconocida con detectar."""
    return RESPONDEDORES[intencion](datos, obtener_json=obtener_json, hoy=hoy or date.today(),
                                    ahora=ahora or datetime.now(timezone.utc),
                                    obtener_ubicacion=obtener_ubicacion, pais=pais, copia=copia)
