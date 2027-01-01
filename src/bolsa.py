"""
Bolsa y criptomonedas sin API key.

- Acciones, ETF e indices: web/datos/bolsa.json, que actualiza cada dia habil
  src/actualizar_bolsa.py (Yahoo Finance con Stooq de respaldo).
- Criptomonedas: CoinGecko en vivo; si no responde, la copia diaria de bolsa.json.

Toda respuesta lleva el AVISO: es un analisis estadistico superficial, no
asesoria financiera. web/bolsa.js es la copia en JavaScript.
"""

import json
import math
import re
import unicodedata
from pathlib import Path

import clima

RUTA = Path(__file__).resolve().parent.parent / "web" / "datos" / "bolsa.json"
COINGECKO = "https://api.coingecko.com/api/v3/simple/price"
CANTIDAD = 5
CANTIDAD_DIA = 3

AVISO = ("Aviso: es un análisis estadístico superficial con datos que pueden tener errores o retrasos; "
         "no es 100% certero ni asesoría financiera. Lo que pasó antes no garantiza lo que pasará.")

PALABRAS_MEJORES = {"mejores", "mejor", "invertir", "inversion", "inversiones", "recomiendas",
                    "recomienda", "recomiendame", "conviene", "comprar", "rentables", "rentable"}
PALABRAS_CRIPTO = {"cripto", "criptos", "criptomoneda", "criptomonedas", "crypto", "criptoactivos"}
TIPOS_INVERTIBLES = {"accion", "etf"}


def normalizar(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9&]+", " ", t).split())


def cargar(ruta=RUTA):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


# ------------------------------------------------------------- formato

def _redondear(x, decimales):
    """Redondeo .5 hacia arriba, igual en Python y JavaScript."""
    factor = 10 ** decimales
    return math.floor(abs(x) * factor + 0.5) / factor * (1 if x >= 0 else -1)


def numero(x, decimales=2):
    """1234.5 -> '1.234,50'."""
    valor = _redondear(x, decimales)
    entero, _, fraccion = f"{abs(valor):.{decimales}f}".partition(".")
    grupos = []
    while entero:
        grupos.insert(0, entero[-3:])
        entero = entero[:-3]
    texto = ".".join(grupos) + ("," + fraccion if fraccion else "")
    return ("-" if valor < 0 else "") + texto


def precio(x):
    """Precios menores a 1 (algunas criptos) con 4 decimales."""
    return numero(x, 4 if abs(x) < 1 else 2)


def cambio(x):
    """+1,20% / -3,06% / s. d."""
    if x is None:
        return "s. d."
    return ("+" if _redondear(x, 2) > 0 else "") + numero(x) + "%"


def fecha_corta(iso):
    """'2026-12-31' -> '31/12/2026'."""
    a, m, d = iso[:10].split("-")
    return f"{d}/{m}/{a}"


# ------------------------------------------------------------- busqueda

def buscar_activo(texto, datos):
    """El activo nombrado en el texto (gana el alias mas largo)."""
    t = f" {normalizar(texto)} "
    mejor = None
    for a in datos["activos"]:
        for alias in a["alias"] + [a["simbolo"].lower()]:
            n = normalizar(alias)
            if n and f" {n} " in t and (mejor is None or len(n) > mejor[0]):
                mejor = (len(n), a)
    return mejor[1] if mejor else None


def _de_tipo(datos, tipos):
    return [a for a in datos["activos"] if a["tipo"] in tipos]


# ----------------------------------------------------------- respuestas

def detalle(a):
    """Ficha de un activo con los datos de la copia diaria."""
    lineas = [f"{a['nombre']} ({a['simbolo']}): {precio(a['cierre'])}"
              f"{'' if a['tipo'] == 'indice' else ' USD'} al cierre del {fecha_corta(a['fecha'])}.",
              f"Día: {cambio(a['dia'])}. Mes: {cambio(a['mes'])}. Año: {cambio(a['ano'])}."]
    extra = []
    if a.get("volatilidad") is not None:
        extra.append(f"Volatilidad anual: {numero(a['volatilidad'], 1)}%")
    if a.get("tendencia"):
        lado = "sobre" if a["tendencia"] == "alcista" else "bajo"
        extra.append(f"tendencia {a['tendencia']} (precio {lado} su media de 200 días)")
    if a.get("caida_max") is not None:
        extra.append(f"caída máxima en el año: {numero(a['caida_max'], 1)}%")
    if extra:
        lineas.append("; ".join(extra) + ".")
    lineas.append(f"Fuente: {a.get('fuente', 'copia diaria')}.")
    return lineas


def resumen_mercado(datos):
    """Indices del dia y lo que mas subio y bajo."""
    lineas = [f"Bolsa al cierre del {fecha_corta(_fecha_bolsa(datos))}:"]
    indices = _de_tipo(datos, {"indice"})
    if indices:
        lineas.append("Índices: " + ", ".join(f"{a['nombre']} {cambio(a['dia'])}" for a in indices) + ".")
    con_dia = [a for a in _de_tipo(datos, TIPOS_INVERTIBLES) if a.get("dia") is not None]
    # Orden estable: por cambio y luego por simbolo, para que Python y JS coincidan
    subidas = sorted(con_dia, key=lambda a: (-a["dia"], a["simbolo"]))
    bajadas = sorted(con_dia, key=lambda a: (a["dia"], a["simbolo"]))
    suben = [a for a in subidas if a["dia"] > 0][:CANTIDAD_DIA]
    bajan = [a for a in bajadas if a["dia"] < 0][:CANTIDAD_DIA]
    lineas.append("Más subieron: " + (", ".join(f"{a['nombre']} {cambio(a['dia'])}" for a in suben) or "ninguna") + ".")
    lineas.append("Más bajaron: " + (", ".join(f"{a['nombre']} {cambio(a['dia'])}" for a in bajan) or "ninguna") + ".")
    return lineas


def _fecha_bolsa(datos):
    """La fecha de cierre mas comun entre acciones e indices (las criptos cotizan a diario)."""
    fechas = [a["fecha"] for a in datos["activos"] if a["tipo"] != "cripto"] or [datos["actualizado"]]
    return max(set(fechas), key=lambda f: (fechas.count(f), f))


def mejores(datos):
    """Ranking por rendimiento del año dividido por su volatilidad (retorno por unidad de riesgo)."""
    candidatos = [a for a in _de_tipo(datos, TIPOS_INVERTIBLES)
                  if a.get("ano") is not None and a.get("volatilidad")]
    ranking = sorted(candidatos, key=lambda a: (-a["ano"] / a["volatilidad"], a["simbolo"]))[:CANTIDAD]
    if not ranking:
        return ["No tengo suficientes datos del último año para comparar."]
    lineas = [f"Mejor relación rendimiento/riesgo del último año (al {fecha_corta(_fecha_bolsa(datos))}):"]
    for i, a in enumerate(ranking, 1):
        lineas.append(f"{i}. {a['nombre']}: {cambio(a['ano'])} en el año, volatilidad {numero(a['volatilidad'], 1)}%"
                      f"{', tendencia ' + a['tendencia'] if a.get('tendencia') else ''}.")
    lineas.append("Método: rendimiento del año dividido por su volatilidad, entre las "
                  f"{len(candidatos)} acciones y ETF que sigo. Diversificar suele reducir el riesgo.")
    return lineas


def cripto_en_vivo(activos, obtener_json):
    """Lineas con el precio en vivo de CoinGecko; lanza error de red si no responde."""
    ids = [a["coingecko"] for a in activos]
    datos = obtener_json(COINGECKO, {"ids": ",".join(ids), "vs_currencies": "usd",
                                     "include_24hr_change": "true"})
    lineas = []
    for a in activos:
        p = datos.get(a["coingecko"]) or {}
        if p.get("usd") is None:
            raise ValueError(f"CoinGecko sin precio de {a['nombre']}")
        lineas.append(f"{a['nombre']}: {precio(p['usd'])} USD (24 h: {cambio(p.get('usd_24h_change'))}).")
    lineas.append("Fuente: CoinGecko, en vivo.")
    return lineas


def cripto(activos, obtener_json):
    try:
        return cripto_en_vivo(activos, obtener_json)
    except clima.ERRORES_DE_RED + (KeyError,):
        # Respaldo: la copia diaria
        lineas = [f"{a['nombre']}: {precio(a['cierre'])} USD el {fecha_corta(a['fecha'])} "
                  f"(día: {cambio(a['dia'])})." for a in activos]
        return lineas + ["Fuente: copia diaria (CoinGecko no respondió ahora)."]


def responder(texto, obtener_json, datos=None):
    """Devuelve (respuesta, enlaces) con enlaces = [(etiqueta, url)]."""
    datos = cargar() if datos is None else datos
    palabras = set(normalizar(texto).split())
    activo = buscar_activo(texto, datos)
    if activo and activo["tipo"] == "cripto":
        lineas = cripto([activo], obtener_json)
        enlaces = [(f"{activo['nombre']} en CoinGecko", f"https://www.coingecko.com/es/monedas/{activo['coingecko']}")]
    elif activo:
        lineas = detalle(activo)
        enlaces = [(f"{activo['nombre']} en Yahoo Finanzas",
                    f"https://finance.yahoo.com/quote/{activo['simbolo'].replace('^', '%5E')}")]
    elif palabras & PALABRAS_CRIPTO:
        lineas = cripto(_de_tipo(datos, {"cripto"}), obtener_json)
        enlaces = [("Criptomonedas en CoinGecko", "https://www.coingecko.com/es")]
    elif palabras & PALABRAS_MEJORES:
        lineas = mejores(datos)
        enlaces = []
    else:
        lineas = resumen_mercado(datos)
        enlaces = [("Mercados en Yahoo Finanzas", "https://finance.yahoo.com/markets/")]
    return "\n".join(lineas + [AVISO]), enlaces
