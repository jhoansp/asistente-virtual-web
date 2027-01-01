"""
Compras: buscar un producto en tiendas del pais y del exterior, y comparar
precios que da el usuario.

Ninguna tienda ofrece sus precios gratis y sin key (la API de MercadoLibre
responde 403 sin autenticacion), asi que Orbi NO inventa precios ni ofertas:
arma las busquedas listas y, si el usuario da los precios, calcula el ahorro
estimado con envio e IVA de su pais. web/compras.js es la copia en JavaScript.
"""

import re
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
CORTES = {"cuesta", "cuestan", "vale", "valen", "sale", "salen", "con"} | MARCAS_EXTERIOR | MARCAS_PAIS
# Palabras que se quitan al inicio y al final del nombre del producto
RELLENO = {
    "donde", "compro", "comprar", "compra", "precio", "precios", "oferta", "ofertas", "barato", "barata",
    "baratos", "baratas", "mas", "de", "del", "un", "una", "unos", "unas", "el", "la", "los", "las",
    "cuanto", "busca", "buscar", "buscame", "quiero", "tienda", "tiendas", "en", "para", "me", "mi",
    "puedo", "conseguir", "consigo", "encontrar", "encuentro", "venden", "vende", "hay", "descuento",
    "descuentos", "comparar", "compara", "comparame", "mejor", "oye", "hola", "por", "favor", "a", "al",
    "que", "se", "lo", "conviene", "internet", "online", "y", "o", "si", "es", "esta", "estan",
}
SEPARADORES = re.compile(r",\s|;|\s(?:y|pero|mientras|vs|versus|o|e)\s")


# Numeros seguidos de estas palabras son parte del producto ("55 pulgadas", "128 gb")
UNIDADES = {"pulgadas", "pulgada", "gb", "tb", "mb", "mp", "mah", "w", "hz", "cm", "mm", "kg", "litros",
            "ml", "pro", "max", "plus", "ultra", "mini", "series", "generacion"}


MONEDAS = {"dolares", "dolar", "usd", "euros", "euro", "pesos", "soles", "bolivares", "quetzales",
           "colones", "balboas", "guaranies"}
MULTIPLICADORES = {"mil": 1_000, "millon": 1_000_000, "millones": 1_000_000}


def _es_numero(token):
    return token[:1].isdigit()


def _clausulas(texto):
    """Partes de la frase separadas por comas o por 'y', 'pero'... (cada una con sus tokens)."""
    minusculas = f" {texto.lower()} "
    return [contabilidad._tokens(parte) for parte in SEPARADORES.split(minusculas)]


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


def extraer_producto(texto):
    """
    'donde compro un iphone 15 barato' -> 'iphone 15'. La frase se parte en
    tramos por las palabras de corte y los precios; el producto es el primer
    tramo que queda con algo despues de quitar el relleno de las puntas.
    """
    tokens = [t for t in contabilidad._tokens(texto) if t != "%"]
    tramos, actual = [], []
    for i, token in enumerate(tokens):
        es_precio = (_es_numero(token) and i > 0 and tokens[i - 1] in VERBOS_PRECIO | {"envio"}
                     and not (i + 1 < len(tokens) and tokens[i + 1] in UNIDADES))
        if token in CORTES or token == "envio" or token in MULTIPLICADORES or es_precio:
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
    relleno = " " + " ".join(contabilidad._tokens(texto)) + " "
    return next((p for p in contabilidad.IVA_POR_PAIS if f" {p} " in relleno), por_defecto)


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
