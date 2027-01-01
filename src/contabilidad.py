"""
Calculos de contabilidad y finanzas personales, sin ninguna API.

Entiende frases como:
  - "cuanto es el IVA de 100", "112 con IVA incluido", "IVA en Espana de 250"
  - "20% de 150", "descuento del 15% en 200"
  - "interes simple de 1000 al 5% por 3 anos", "interes compuesto de 1000 al 5% por 10 anos"
  - "cuota de un prestamo de 10000 al 12% a 24 meses"
  - "depreciacion de 5000 en 5 anos con valor residual 500"
  - "margen si compro a 80 y vendo a 100"

Los numeros aceptan "1.500", "1,500.50", "1.500,50", "2,5%", "10 mil" y "2 millones".
Los importes se escriben como 1.234,56 (punto de miles y coma decimal).
web/contabilidad.js es una copia exacta; tests/test_paridad.py lo comprueba.
"""

import math
import re
import unicodedata

# Tarifa general del IVA (o su equivalente) por pais, en %. Cambian con el
# tiempo: la respuesta recuerda confirmarla. Sin pais se usa la de Ecuador.
IVA_POR_PAIS = {
    "ecuador": 15, "espana": 21, "mexico": 16, "colombia": 19, "peru": 18,
    "chile": 19, "argentina": 21, "bolivia": 13, "uruguay": 22, "paraguay": 10,
    "venezuela": 16, "guatemala": 12, "costa rica": 13, "panama": 7,
    "republica dominicana": 18,
}
NOMBRES_PAIS = {
    "ecuador": "Ecuador", "espana": "España", "mexico": "México", "colombia": "Colombia",
    "peru": "Perú", "chile": "Chile", "argentina": "Argentina", "bolivia": "Bolivia",
    "uruguay": "Uruguay", "paraguay": "Paraguay", "venezuela": "Venezuela",
    "guatemala": "Guatemala", "costa rica": "Costa Rica", "panama": "Panamá",
    "republica dominicana": "República Dominicana",
}
PAIS_POR_DEFECTO = "ecuador"

# Veces por ano que se capitalizan los intereses compuestos
CAPITALIZACION = [("diaria", 365), ("mensual", 12), ("trimestral", 4), ("semestral", 2)]

# Palabras que deciden el calculo (texto normalizado, sin tildes)
PALABRAS_MARGEN = {"margen", "ganancia", "utilidad", "markup", "rentabilidad"}
PALABRAS_DEPRECIACION = {"depreciacion", "depreciar", "deprecia", "depreciado"}
PALABRAS_PRESTAMO = {"cuota", "cuotas", "prestamo", "credito", "hipoteca", "amortizacion"}
PALABRAS_INTERES = {"interes", "intereses", "ahorro", "ahorrar", "invierto", "invertir",
                    "inversion", "plazo"}
PALABRAS_IVA = {"iva", "igv", "itbms", "impuesto"}
PALABRAS_SIN_IVA = {"sin", "incluido", "incluye", "quitar", "quita", "quitale", "desglosa",
                    "desglosar", "base"}
PALABRAS_DESCUENTO = {"descuento", "rebaja", "descontar", "oferta"}
PALABRAS_COSTO = {"compro", "compre", "comprar", "compra", "costo", "cuesta", "costaria", "pague"}
PALABRAS_VENTA = {"vendo", "vendi", "vender", "venta", "vende", "precio"}
PALABRAS_RESIDUAL = {"residual", "salvamento", "rescate"}

_TOKENS = re.compile(r"\d+(?:[.,]\d+)*|[a-z]+|%")

AYUDA = ("Puedo calcular: IVA ('IVA de 100' o '112 con IVA incluido'), porcentajes y "
         "descuentos ('descuento del 15% en 200'), interés simple o compuesto "
         "('interés compuesto de 1000 al 5% por 10 años'), cuotas de préstamo "
         "('préstamo de 10000 al 12% a 24 meses'), depreciación ('depreciación de 5000 en "
         "5 años') y margen ('compro a 80 y vendo a 100').")


# --------------------------------------------------------------- lectura

def _tokens(texto):
    """Minusculas sin tildes, separado en numeros, palabras y '%'."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return _TOKENS.findall(t)


def leer_numero(token):
    """
    '1.500' -> 1500, '2,5' -> 2.5, '1.500,50' -> 1500.5, '1,500.50' -> 1500.5.
    Con un solo separador seguido de exactamente 3 cifras se toma como miles.
    """
    if "." in token and "," in token:
        decimal = "." if token.rfind(".") > token.rfind(",") else ","
        miles = "," if decimal == "." else "."
        return float(token.replace(miles, "").replace(decimal, "."))
    for sep in (".", ","):
        if sep in token:
            partes = token.split(sep)
            if len(partes) > 2 or len(partes[1]) == 3:
                return float(token.replace(sep, ""))
            return float(token.replace(sep, "."))
    return float(token)


def extraer_datos(texto):
    """
    Clasifica los numeros de la frase por lo que los rodea:
    tasa (seguido de %), meses/anos, costo, venta, residual y montos (el resto).
    """
    tokens = _tokens(texto)
    datos = {"tasa": None, "meses": None, "anos": None, "costo": None, "venta": None,
             "residual": None, "montos": []}
    i = 0
    while i < len(tokens):
        if not tokens[i][0].isdigit():
            i += 1
            continue
        valor = leer_numero(tokens[i])
        siguiente = tokens[i + 1] if i + 1 < len(tokens) else ""
        # "10 mil", "2 millones"
        if siguiente == "mil":
            valor *= 1000
            i += 1
        elif siguiente in ("millon", "millones"):
            valor *= 1_000_000
            i += 1
        siguiente = tokens[i + 1] if i + 1 < len(tokens) else ""
        despues = tokens[i + 2] if i + 2 < len(tokens) else ""
        antes = set(tokens[max(0, i - 3):i])
        if siguiente == "%" or (siguiente == "por" and despues == "ciento"):
            datos["tasa"] = valor
        elif siguiente in ("ano", "anos"):
            datos["anos"] = valor
        elif siguiente in ("mes", "meses"):
            datos["meses"] = valor
        elif antes & PALABRAS_RESIDUAL:
            datos["residual"] = valor
        elif antes & PALABRAS_COSTO:
            datos["costo"] = valor
        elif antes & PALABRAS_VENTA:
            datos["venta"] = valor
        else:
            datos["montos"].append(valor)
        i += 1
    return datos


# ------------------------------------------------------------ formato

def dinero(x):
    """1234.5 -> '1.234,50' (redondeo .5 hacia arriba, igual que en JS)."""
    centavos = math.floor(abs(x) * 100 + 0.5)
    entero, resto = divmod(centavos, 100)
    grupos = f"{entero:,}".replace(",", ".")
    return ("-" if x < 0 and centavos else "") + f"{grupos},{resto:02d}"


def porcentaje(x):
    """12.5 -> '12,5%', 15.0 -> '15%' (hasta 2 decimales)."""
    valor = math.floor(abs(x) * 100 + 0.5) / 100
    texto = str(int(valor)) if valor == int(valor) else repr(valor)
    return ("-" if x < 0 and valor else "") + texto.replace(".", ",") + "%"


def _monto(datos):
    """El monto principal: el primer numero suelto, o el que se leyo como precio o costo."""
    if datos["montos"]:
        return datos["montos"][0]
    return datos["venta"] if datos["venta"] is not None else datos["costo"]


def _plazo_en_anos(datos):
    if datos["anos"] is not None:
        return datos["anos"]
    if datos["meses"] is not None:
        return datos["meses"] / 12
    return None


def _texto_plazo(datos):
    if datos["anos"] is not None:
        n = datos["anos"]
        return f"{porcentaje(n)[:-1]} año{'' if n == 1 else 's'}"
    n = datos["meses"]
    return f"{porcentaje(n)[:-1]} mes{'' if n == 1 else 'es'}"


# ----------------------------------------------------------- calculos

def calcular_iva(texto, palabras, datos):
    monto = _monto(datos)
    if monto is None:
        return "¿De qué valor? Por ejemplo: 'IVA de 100' o '112 con IVA incluido'."
    # Con las palabras en orden, para paises de dos palabras ("costa rica")
    relleno = " " + " ".join(_tokens(texto)) + " "
    pais = next((p for p in IVA_POR_PAIS if f" {p} " in relleno), None)
    if datos["tasa"] is not None:
        tasa, origen = datos["tasa"], ""
    else:
        clave = pais or PAIS_POR_DEFECTO
        tasa = IVA_POR_PAIS[clave]
        origen = f" (tarifa de {NOMBRES_PAIS[clave]}"
        origen += "; confírmala, las tarifas cambian)" if pais else (
            "; para otra escribe 'IVA 21% de 100' o 'IVA en España de 100')")
    if palabras & PALABRAS_SIN_IVA:
        base = monto / (1 + tasa / 100)
        return (f"De {dinero(monto)} con IVA incluido ({porcentaje(tasa)}): base sin IVA "
                f"{dinero(base)} e IVA {dinero(monto - base)}.{origen}")
    iva = monto * tasa / 100
    return (f"IVA ({porcentaje(tasa)}) de {dinero(monto)}: {dinero(iva)}. "
            f"Total con IVA: {dinero(monto + iva)}.{origen}")


def calcular_interes(texto, palabras, datos):
    anos = _plazo_en_anos(datos)
    capital, tasa = _monto(datos), datos["tasa"]
    if capital is None or tasa is None or anos is None:
        return ("Necesito el monto, la tasa anual y el plazo. Por ejemplo: "
                "'interés compuesto de 1000 al 5% por 10 años'.")
    if "simple" in palabras:
        interes = capital * tasa / 100 * anos
        return (f"Interés simple de {dinero(capital)} al {porcentaje(tasa)} anual durante "
                f"{_texto_plazo(datos)}: {dinero(interes)}. Total: {dinero(capital + interes)}.")
    nombre, veces = next(((n, v) for n, v in CAPITALIZACION if n in palabras), ("anual", 1))
    final = capital * (1 + tasa / 100 / veces) ** (veces * anos)
    return (f"Interés compuesto de {dinero(capital)} al {porcentaje(tasa)} anual durante "
            f"{_texto_plazo(datos)}, con capitalización {nombre}: monto final {dinero(final)} "
            f"(intereses {dinero(final - capital)}). Si es interés simple, escribe 'interés simple'.")


def calcular_prestamo(texto, palabras, datos):
    anos = _plazo_en_anos(datos)
    monto, tasa = _monto(datos), datos["tasa"]
    if monto is None or tasa is None or anos is None:
        return ("Necesito el monto, la tasa anual y el plazo. Por ejemplo: "
                "'cuota de un préstamo de 10000 al 12% a 24 meses'.")
    meses = math.floor(anos * 12 + 0.5)  # redondeo .5 hacia arriba, igual que en JS
    if meses <= 0:
        return "El plazo debe ser de al menos un mes."
    i = tasa / 100 / 12
    # Sistema frances: cuota fija. Con tasa 0 es el monto dividido en partes iguales.
    cuota = monto / meses if i == 0 else monto * i / (1 - (1 + i) ** -meses)
    total = cuota * meses
    return (f"Préstamo de {dinero(monto)} al {porcentaje(tasa)} anual a {meses} meses: cuota "
            f"mensual {dinero(cuota)} (sistema francés, cuota fija). Pagas {dinero(total)} en "
            f"total, {dinero(total - monto)} de intereses. El banco puede sumar seguros y comisiones.")


def calcular_depreciacion(texto, palabras, datos):
    anos = _plazo_en_anos(datos)
    costo = _monto(datos)
    if costo is None or anos is None or anos <= 0:
        return ("Necesito el costo y la vida útil. Por ejemplo: "
                "'depreciación de 5000 en 5 años con valor residual 500'.")
    residual = datos["residual"] or 0
    anual = (costo - residual) / anos
    con_residual = f" (valor residual {dinero(residual)})" if residual else ""
    return (f"Depreciación lineal de {dinero(costo)} en {_texto_plazo(datos)}{con_residual}: "
            f"{dinero(anual)} por año ({dinero(anual / 12)} por mes).")


def calcular_margen(texto, palabras, datos):
    costo, venta = datos["costo"], datos["venta"]
    # "margen de 80 a 100": el primer monto es el costo y el segundo la venta
    montos = list(datos["montos"])
    if costo is None and montos:
        costo = montos.pop(0)
    if venta is None and montos:
        venta = montos.pop(0)
    if costo is None or venta is None:
        return "Dime el costo y el precio de venta. Por ejemplo: 'margen si compro a 80 y vendo a 100'."
    ganancia = venta - costo
    palabra = "ganancia" if ganancia >= 0 else "pérdida"
    margen = f"{porcentaje(ganancia / venta * 100)}" if venta else "no se puede calcular"
    recargo = f"{porcentaje(ganancia / costo * 100)}" if costo else "no se puede calcular"
    return (f"Compras a {dinero(costo)} y vendes a {dinero(venta)}: {palabra} de "
            f"{dinero(abs(ganancia))}. Margen sobre la venta: {margen}; recargo sobre el costo: {recargo}.")


def calcular_porcentaje(texto, palabras, datos):
    tasa, monto = datos["tasa"], _monto(datos)
    if tasa is None or monto is None:
        return AYUDA
    parte = monto * tasa / 100
    if palabras & PALABRAS_DESCUENTO:
        return (f"Descuento del {porcentaje(tasa)} sobre {dinero(monto)}: ahorras {dinero(parte)} "
                f"y pagas {dinero(monto - parte)}.")
    return f"El {porcentaje(tasa)} de {dinero(monto)} es {dinero(parte)}."


def calcular_decimo(texto, palabras, datos):
    """
    Decimos de Ecuador. Decimo tercero: lo ganado en el ano dividido para 12
    (con sueldo fijo, un sueldo por ano completo). Decimo cuarto: un salario
    basico unificado, cuyo valor fija el Ministerio del Trabajo cada ano; no se
    pone una cifra fija para no dar un dato viejo.
    """
    meses = datos["meses"] if datos["meses"] is not None else 12
    if "cuarto" in palabras or "14" in palabras:
        return ("El décimo cuarto sueldo (Ecuador) es un salario básico unificado por año completo, "
                f"proporcional a los meses trabajados ({porcentaje(meses)[:-1]} de 12 = {porcentaje(meses / 12 * 100)} del SBU). "
                "El valor del SBU lo fija el Ministerio del Trabajo cada año.")
    sueldo = datos["montos"][0] if datos["montos"] else None
    if sueldo is None:
        return "Dime tu sueldo mensual, por ejemplo: 'décimo tercero si gano 800 al mes'."
    return (f"Décimo tercero con sueldo de {dinero(sueldo)} al mes y {porcentaje(meses)[:-1]} meses trabajados: "
            f"{dinero(sueldo * meses / 12)} (lo ganado en el año dividido para 12; si el sueldo cambió, "
            "suma lo ganado en esos meses y divide para 12).")


def responder(texto):
    """Elige el calculo segun las palabras de la frase y lo hace."""
    palabras = set(_tokens(texto))
    datos = extraer_datos(texto)
    if "decimo" in palabras or "decimotercero" in palabras or "decimocuarto" in palabras or "aguinaldo" in palabras:
        return calcular_decimo(texto, palabras | ({"cuarto"} if "decimocuarto" in palabras else set()), datos)
    if palabras & PALABRAS_MARGEN or (datos["costo"] is not None and datos["venta"] is not None):
        return calcular_margen(texto, palabras, datos)
    if palabras & PALABRAS_DEPRECIACION:
        return calcular_depreciacion(texto, palabras, datos)
    if palabras & PALABRAS_PRESTAMO:
        return calcular_prestamo(texto, palabras, datos)
    if palabras & PALABRAS_INTERES or "compuesto" in palabras:
        return calcular_interes(texto, palabras, datos)
    if palabras & PALABRAS_IVA:
        return calcular_iva(texto, palabras, datos)
    return calcular_porcentaje(texto, palabras, datos)
