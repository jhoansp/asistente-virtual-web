"""
Compras: buscar un producto en tiendas del pais y del exterior, y comparar
precios que da el usuario.

Ninguna tienda ofrece sus precios gratis y sin key (la API de MercadoLibre
responde 403 sin autenticacion), asi que Orbi NO inventa precios ni ofertas:
arma las busquedas listas y, si el usuario da los precios, calcula el ahorro
estimado con envio e IVA de su pais. web/compras.js es la copia en JavaScript.
"""

import re
import unicodedata
import urllib.parse

import contabilidad

# Dominio de MercadoLibre y codigo de pais (Google Shopping) por pais
TIENDAS_PAIS = {
    "ecuador": ("com.ec", "ec"), "mexico": ("com.mx", "mx"), "colombia": ("com.co", "co"),
    "peru": ("com.pe", "pe"), "chile": ("cl", "cl"), "argentina": ("com.ar", "ar"),
    "uruguay": ("com.uy", "uy"), "venezuela": ("com.ve", "ve"), "bolivia": ("com.bo", "bo"),
    "paraguay": ("com.py", "py"), "guatemala": ("com.gt", "gt"), "costa rica": ("co.cr", "cr"),
    "panama": ("com.pa", "pa"), "republica dominicana": ("com.do", "do"), "espana": (None, "es"),
}

# Palabras que marcan de donde es un precio
MARCAS_EXTERIOR = {"amazon", "ebay", "aliexpress", "temu", "shein", "afuera", "exterior", "internacional",
                   "importado", "importar", "eeuu", "usa", "miami", "china", "estados"}
MARCAS_PAIS = {"aqui", "aca", "local", "nacional", "pais", "mercadolibre", "ciudad"} | {
    palabra for pais in contabilidad.IVA_POR_PAIS for palabra in pais.split()}
VERBOS_PRECIO = {"cuesta", "cuestan", "vale", "valen", "precio", "sale", "salen", "a", "por", "pago", "pagar", "de"}
# El nombre del producto termina antes de estas palabras
# ("dime que...", "que no sea cara", "este fin de semana", "donde lo compro": lo que sigue ya no es el producto)
CORTES = {"cuesta", "cuestan", "vale", "valen", "sale", "salen", "con", "dime", "que", "donde", "este",
          "hoy", "ahora", "ahorita", "manana", "sobre"} | MARCAS_EXTERIOR | MARCAS_PAIS
# Palabras que se quitan al inicio y al final del nombre del producto
RELLENO = {
    "donde", "compro", "comprar", "compra", "precio", "precios", "oferta", "ofertas", "barato", "barata",
    "baratos", "baratas", "mas", "de", "del", "un", "una", "unos", "unas", "el", "la", "los", "las",
    "cuanto", "busca", "buscar", "buscame", "busco", "quiero", "tienda", "tiendas", "en", "para", "me", "mi",
    "puedo", "conseguir", "consigo", "encontrar", "encuentro", "venden", "vende", "hay", "descuento",
    "descuentos", "comparar", "compara", "comparame", "mejor", "oye", "hola", "por", "favor", "a", "al",
    "que", "se", "lo", "conviene", "internet", "online", "y", "o", "si", "es", "esta", "estan",
    # Verbos y muletillas de frases largas ("ok oye estoy buscando un ...", "investiga el precio de ...")
    "ok", "estoy", "ando", "buscando", "investiga", "investigame", "averigua", "averiguame", "necesito",
    "tienes", "tiene", "ver", "pensando", "regalar", "regalarle", "cual", "cuales", "ayudame", "recomiendas",
    "recomiendame", "traer", "saldria", "saldra", "alguna", "alguno", "algun", "encuentrame", "pena",
    "ahi", "bueno", "buena", "buenos", "buenas", "sabes", "podrias", "puedes", "porfa", "xfa", "gracias",
    "orbi", "disculpa", "pregunta", "consulta", "duda", "mira", "amigo", "tengo", "nuevo", "nueva",
    "viendo", "mirando", "planeando", "idea", "sea",
}
# "un regalo para mi mama": la persona no es parte del producto
PERSONAS = {"mama", "papa", "novia", "novio", "esposa", "esposo", "hijo", "hija", "hermano", "hermana",
            "amigo", "amiga", "abuela", "abuelo", "jefe", "sobrino", "sobrina", "primo", "prima"}
SEPARADORES = re.compile(r",\s|;|\s(?:y|pero|mientras|vs|versus|o|e)\s")


# Numeros seguidos de estas palabras son parte del producto ("55 pulgadas", "128 gb")
UNIDADES = {"pulgadas", "pulgada", "gb", "tb", "mb", "mp", "mah", "w", "hz", "cm", "mm", "kg", "litros",
            "ml", "pro", "max", "plus", "ultra", "mini", "series", "generacion"}


MONEDAS = {"dolares", "dolar", "usd", "euros", "euro", "pesos", "soles", "bolivares", "quetzales",
           "colones", "balboas", "guaranies"}
MULTIPLICADORES = {"mil": 1_000, "millon": 1_000_000, "millones": 1_000_000}


def _es_numero(token):
    return token[:1].isdigit()


# Palabras que pueden ir justo antes de un precio; despues de cualquier otra
# palabra ("iphone 13") el numero es de modelo, salvo que le siga una tienda o moneda
NO_MODELO = VERBOS_PRECIO | MARCAS_EXTERIOR | MARCAS_PAIS | MONEDAS | {
    "unos", "unas", "solo", "como", "apenas", "casi", "aprox", "aproximadamente", "mas", "menos", "en", "envio",
    "y", "o", "pero", "vs", "versus", "mientras", "me", "lo", "la", "los", "las", "esta", "estan", "paga", "pague"}


def _es_anio(tokens, i):
    """'macbook pro de 2020', 'modelo 2019': un ano del producto, no un precio."""
    token = tokens[i]
    return (token.isdigit() and len(token) == 4 and 1990 <= int(token) <= 2039
            and i > 0 and tokens[i - 1] in {"de", "del", "modelo", "ano", "version"})


def _tokens(texto):
    """
    Tokens como en contabilidad, pero con los modelos unidos: "a15", "ps4",
    "s23" van juntos (asi la "a" de "a15" no se lee como "a 15 dolares").
    """
    tokens = contabilidad._tokens(texto)
    original = unicodedata.normalize("NFD", texto.lower())
    original = "".join(c for c in original if unicodedata.category(c) != "Mn")
    pegados = set(re.findall(r"(?<![a-z0-9])([a-z]{1,4}\d+)(?![a-z0-9])", original))
    salida = []
    for token in tokens:
        if salida and token.isdigit() and salida[-1].isalpha() and salida[-1] + token in pegados \
                and salida[-1] not in MONEDAS:
            salida[-1] += token
        else:
            salida.append(token)
    return salida


def _clausulas(texto):
    """Partes de la frase separadas por comas o por 'y', 'pero'... (cada una con sus tokens)."""
    minusculas = f" {texto.lower()} "
    return [_tokens(parte) for parte in SEPARADORES.split(minusculas)]


def leer_precios(texto):
    """
    {'pais': x, 'exterior': y, 'envio': z, 'sin_marca': [..]} con los precios que
    aparecen. Cada clausula ("..., ..." o "... y ...") se marca por sus palabras;
    su precio es su ultimo numero que no sea envio ni una medida del producto.
    """
    precios = {"pais": None, "exterior": None, "envio": None, "sin_marca": []}
    for tokens in _clausulas(texto):
        palabras = set(tokens)
        lado = ("exterior" if palabras & MARCAS_EXTERIOR else
                "pais" if palabras & MARCAS_PAIS else None)
        candidatos = []
        for i, token in enumerate(tokens):
            if not _es_numero(token):
                continue
            antes, despues = tokens[max(0, i - 2):i], tokens[i + 1:i + 3]
            valor = contabilidad.leer_numero(token) * MULTIPLICADORES.get(despues[0] if despues else "", 1)
            # Envio: "envio de 60", "envio 90", "45,50 de envio", "60 envio"
            if "envio" in antes or despues[:1] == ["envio"] or despues == ["de", "envio"]:
                if precios["envio"] is None:
                    precios["envio"] = valor
                continue
            if despues[:1] and despues[0] in UNIDADES:
                continue  # "55 pulgadas": es del producto
            if _es_anio(tokens, i):
                continue  # "de 2020": es el ano del producto
            marca_despues = set(despues) & (MARCAS_EXTERIOR | MARCAS_PAIS | MONEDAS | set(MULTIPLICADORES))
            if i > 0 and tokens[i - 1] not in NO_MODELO and not _es_numero(tokens[i - 1]) and not marca_despues:
                continue  # "iphone 13 por ahi": numero de modelo pegado al nombre
            # Solo es precio si esta junto a un verbo, una tienda, un lugar o una moneda
            junto = set(antes) & (VERBOS_PRECIO | MARCAS_EXTERIOR | MARCAS_PAIS | MONEDAS) or \
                set(despues) & (MARCAS_EXTERIOR | MARCAS_PAIS | MONEDAS | set(MULTIPLICADORES))
            if junto:
                candidatos.append(valor)
        if not candidatos:
            continue
        if lado and precios[lado] is None:
            precios[lado] = candidatos[-1]
        elif not lado and palabras & VERBOS_PRECIO:
            precios["sin_marca"].append(candidatos[-1])
    # Un precio sin marca completa el que falta ("cuesta 1200 y en amazon 900")
    for lado in ("pais", "exterior"):
        if precios[lado] is None and precios["sin_marca"]:
            precios[lado] = precios["sin_marca"].pop(0)
    return precios


# Ciudades grandes de los paises con tienda: "tablet en Quito" -> Ecuador, y "en quito"
# no es parte del producto. Normalizadas (sin tildes, minusculas).
CIUDADES_PAIS = {
    "quito": "ecuador", "guayaquil": "ecuador", "cuenca": "ecuador", "ambato": "ecuador", "manta": "ecuador",
    "loja": "ecuador", "machala": "ecuador", "santo domingo de los tsachilas": "ecuador",
    "ciudad de mexico": "mexico", "cdmx": "mexico", "guadalajara": "mexico", "monterrey": "mexico",
    "puebla": "mexico", "tijuana": "mexico", "cancun": "mexico", "merida": "mexico",
    "bogota": "colombia", "medellin": "colombia", "cali": "colombia", "barranquilla": "colombia",
    "cartagena": "colombia", "bucaramanga": "colombia",
    "lima": "peru", "arequipa": "peru", "trujillo": "peru", "cusco": "peru",
    "santiago de chile": "chile", "valparaiso": "chile", "concepcion": "chile", "antofagasta": "chile",
    "buenos aires": "argentina", "cordoba": "argentina", "rosario": "argentina", "mendoza": "argentina",
    "montevideo": "uruguay", "caracas": "venezuela", "maracaibo": "venezuela", "valencia venezuela": "venezuela",
    "la paz": "bolivia", "santa cruz de la sierra": "bolivia", "cochabamba": "bolivia",
    "asuncion": "paraguay", "ciudad de guatemala": "guatemala", "san jose de costa rica": "costa rica",
    "ciudad de panama": "panama", "santo domingo": "republica dominicana", "santiago de los caballeros":
    "republica dominicana", "madrid": "espana", "barcelona": "espana", "valencia": "espana", "sevilla": "espana",
    "bilbao": "espana", "malaga": "espana", "zaragoza": "espana",
}
# Ciudades como listas de palabras, de la mas larga a la mas corta (gana "santo domingo de los tsachilas")
_CIUDADES = sorted((c.split() for c in CIUDADES_PAIS), key=len, reverse=True)
MARCA_LUGAR = "__lugar__"  # reemplaza "en <ciudad>" dentro de la frase: corta el producto


def _marcar_ciudades(tokens):
    """['tablet', 'en', 'quito'] -> ['tablet', '__lugar__']."""
    salida, i = [], 0
    while i < len(tokens):
        if tokens[i] in ("en", "de", "desde") and i + 1 < len(tokens):
            ciudad = next((c for c in _CIUDADES if tokens[i + 1:i + 1 + len(c)] == c), None)
            if ciudad:
                salida.append(MARCA_LUGAR)
                i += 1 + len(ciudad)
                continue
        salida.append(tokens[i])
        i += 1
    return salida


def ciudad_en(texto):
    """El pais de la primera ciudad conocida que nombra el texto, o None."""
    relleno = " " + " ".join(contabilidad._tokens(texto)) + " "
    for ciudad in _CIUDADES:
        if " " + " ".join(ciudad) + " " in relleno:
            return CIUDADES_PAIS[" ".join(ciudad)]
    return None


def extraer_producto(texto):
    """
    'donde compro un iphone 15 barato' -> 'iphone 15'. La frase se parte en
    tramos por las palabras de corte y los precios; el producto es el primer
    tramo que queda con algo despues de quitar el relleno de las puntas.
    """
    tokens = _marcar_ciudades([t for t in _tokens(texto) if t != "%"])
    tramos, actual = [], []
    for i, token in enumerate(tokens):
        if _es_anio(tokens, i):
            if actual and actual[-1] in {"de", "del"}:
                actual.pop()  # "macbook pro de 2020" -> "macbook pro 2020"
            actual.append(token)
            continue
        siguiente = tokens[i + 1] if i + 1 < len(tokens) else ""
        # Precio: despues de un verbo ("cuesta 800") o antes de un lugar o moneda ("laptop 800 aqui");
        # pegado a un nombre y menor que 100 es de modelo ("switch 2 aqui 600")
        es_precio = _es_numero(token) and siguiente not in UNIDADES and (
            (i > 0 and tokens[i - 1] in VERBOS_PRECIO | {"envio"})
            or (siguiente in MARCAS_EXTERIOR | MARCAS_PAIS | MONEDAS
                and (i == 0 or tokens[i - 1] in NO_MODELO or contabilidad.leer_numero(token) >= 100)))
        para_alguien = (token in {"a", "para"} and tokens[i + 1:i + 2] and tokens[i + 1] in {"mi", "mis", "su", "tu"}
                        and tokens[i + 2:i + 3] and tokens[i + 2] in PERSONAS)
        if token in CORTES or token == MARCA_LUGAR or token == "envio" or token in MULTIPLICADORES or es_precio or para_alguien:
            tramos.append(actual)
            actual = []
        else:
            actual.append(token)
    tramos.append(actual)
    for tramo in tramos:
        while tramo and tramo[0] in RELLENO:
            tramo.pop(0)
        while tramo and tramo[-1] in RELLENO:
            tramo.pop()
        # Un tramo de solo numeros no es un producto ("... y aqui 280")
        if any(not _es_numero(t) for t in tramo):
            return " ".join(tramo)
    return None


def detectar_pais(texto, por_defecto):
    """El pais que nombra la frase, o el de una ciudad que nombra ("en Quito"), o el de por defecto."""
    relleno = " " + " ".join(contabilidad._tokens(texto)) + " "
    return next((p for p in contabilidad.IVA_POR_PAIS if f" {p} " in relleno), None) or ciudad_en(texto) or por_defecto


def _codificar(texto):
    """Igual que encodeURIComponent de JS, con '+' en los espacios."""
    return urllib.parse.quote(texto, safe="").replace("%20", "+")


def enlaces(producto, pais):
    dominio, codigo = TIENDAS_PAIS.get(pais, (None, None))
    q = _codificar(producto)
    del_pais = []
    if dominio:
        del_pais.append((f"MercadoLibre {contabilidad.NOMBRES_PAIS[pais]}",
                         f"https://listado.mercadolibre.{dominio}/{producto.replace(' ', '-')}"))
    if pais == "espana":
        del_pais.append(("Amazon España", f"https://www.amazon.es/s?k={q}"))
    if codigo:
        del_pais.append(("Google Shopping", f"https://www.google.com/search?tbm=shop&hl=es&gl={codigo}&q={q}"))
    exterior = [("Amazon (EE. UU.)", f"https://www.amazon.com/s?k={q}"),
                ("eBay", f"https://www.ebay.com/sch/i.html?_nkw={q}"),
                ("AliExpress", f"https://es.aliexpress.com/wholesale?SearchText={q}")]
    return del_pais, exterior


def comparar(precios, pais):
    """Texto con el ahorro estimado de comprar afuera (precio + envio + IVA del pais)."""
    tasa = contabilidad.IVA_POR_PAIS[pais]
    nombre_pais = contabilidad.NOMBRES_PAIS[pais]
    envio = precios["envio"] or 0
    base = precios["exterior"] + envio
    iva = base * tasa / 100
    total = base + iva
    diferencia = precios["pais"] - total
    lineas = [f"En tu país: {contabilidad.dinero(precios['pais'])}.",
              f"Afuera: {contabilidad.dinero(precios['exterior'])} + envío {contabilidad.dinero(envio)} + "
              f"IVA de {nombre_pais} ({contabilidad.porcentaje(tasa)}) {contabilidad.dinero(iva)} = "
              f"{contabilidad.dinero(total)} estimado."]
    if abs(diferencia) < 0.005:
        lineas.append("Sale prácticamente igual.")
    elif diferencia > 0:
        lineas.append(f"Comprando afuera te ahorrarías unos {contabilidad.dinero(diferencia)} "
                      f"({contabilidad.porcentaje(diferencia / precios['pais'] * 100)} menos).")
    else:
        lineas.append(f"Te conviene comprar en tu país: afuera saldría {contabilidad.dinero(-diferencia)} más caro.")
    if precios["envio"] is None:
        lineas.append("No me dijiste el envío; lo tomé como 0.")
    lineas.append("Es un estimado: no incluye aranceles ni tasas de aduana o del courier, que dependen "
                  "del producto y de tu país; revísalos antes de comprar.")
    return lineas


def responder(texto, pais="ecuador"):
    """Devuelve (respuesta, enlaces) con enlaces = [(etiqueta, url)]."""
    pais = detectar_pais(texto, pais if pais in TIENDAS_PAIS else contabilidad.PAIS_POR_DEFECTO)
    producto = extraer_producto(texto)
    precios = leer_precios(texto)
    if precios["pais"] is not None and precios["exterior"] is not None:
        lineas = ([f"Comparación para {producto}:"] if producto else []) + comparar(precios, pais)
        if not producto:
            return "\n".join(lineas), []
        del_pais, exterior = enlaces(producto, pais)
        return "\n".join(lineas), del_pais + exterior
    if not producto:
        return ("¿Qué producto buscas? Por ejemplo: 'dónde compro un iPhone 15' o "
                "'el iPhone 15 cuesta 1200 aquí y 900 en Amazon con envío de 60'."), []
    del_pais, exterior = enlaces(producto, pais)
    nombre_pais = contabilidad.NOMBRES_PAIS[pais]
    lineas = [
        f"Busqué '{producto}' para {nombre_pais}. No tengo precios en vivo: las tiendas no los ofrecen "
        "gratis y sin key, así que no invento ofertas. Te dejo la búsqueda lista:",
        "En tu país: " + " y ".join(e for e, _ in del_pais) + ".",
        f"Tiendas internacionales que suelen enviar a {nombre_pais}: Amazon, eBay y AliExpress "
        "(revisa en cada producto si envía a tu país y cuánto cuesta).",
        "Si me das los precios ('cuesta 1200 aquí y 900 en Amazon con envío de 60') calculo cuánto "
        f"te ahorras con el IVA de {nombre_pais}.",
    ]
    return "\n".join(lineas), del_pais + exterior
