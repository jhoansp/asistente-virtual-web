"""
Actualiza web/datos/bolsa.json con cierres y estadisticas del ultimo año.

Lo corre cada dia habil el workflow .github/workflows/bolsa.yml (los precios
de bolsa no se pueden pedir desde el navegador: Yahoo no envia CORS).

Fuentes por activo, en orden (sin API key):
  acciones, ETF e indices: Yahoo Finance -> Stooq
  criptomonedas:           Yahoo Finance -> CoinGecko

Validaciones antes de escribir:
  - cada serie: al menos MINIMO_PUNTOS cierres positivos y finitos, y el
    ultimo con menos de MAX_DIAS_VIEJO dias;
  - si falla menos del 20% de los activos, los que fallaron conservan su dato
    anterior (con su fecha) y se anotan en "fallidos";
  - si falla el 20% o mas, no se escribe nada y el script termina con error.

Uso: python src/actualizar_bolsa.py
"""

import csv
import io
import json
import math
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

RUTA = Path(__file__).resolve().parent.parent / "web" / "datos" / "bolsa.json"
AGENTE = "Mozilla/5.0 (compatible; asistente-virtual-web; +https://github.com/jhoansp/asistente-virtual-web)"
MINIMO_PUNTOS = 30
MAX_DIAS_VIEJO = 10
MAX_FALLIDOS = 0.2
DIAS_MES = 21  # dias habiles
MEDIA_LARGA = 200

# (simbolo Yahoo, nombre, tipo, alias para reconocerlo en una frase, id de CoinGecko)
ACTIVOS = [
    ("^GSPC", "S&P 500", "indice", ["s&p 500", "sp500", "s&p", "s p 500"], None),
    ("^IXIC", "Nasdaq", "indice", ["nasdaq"], None),
    ("^DJI", "Dow Jones", "indice", ["dow jones", "dow"], None),
    ("AAPL", "Apple", "accion", ["apple", "aapl"], None),
    ("MSFT", "Microsoft", "accion", ["microsoft", "msft"], None),
    ("NVDA", "Nvidia", "accion", ["nvidia", "nvda"], None),
    ("AMZN", "Amazon", "accion", ["amazon", "amzn"], None),
    ("GOOGL", "Alphabet (Google)", "accion", ["google", "alphabet", "googl"], None),
    ("META", "Meta (Facebook)", "accion", ["meta", "facebook"], None),
    ("TSLA", "Tesla", "accion", ["tesla", "tsla"], None),
    ("NFLX", "Netflix", "accion", ["netflix", "nflx"], None),
    ("BRK-B", "Berkshire Hathaway", "accion", ["berkshire"], None),
    ("JPM", "JPMorgan", "accion", ["jpmorgan", "jp morgan"], None),
    ("V", "Visa", "accion", ["visa"], None),
    ("KO", "Coca-Cola", "accion", ["coca cola", "cocacola"], None),
    ("MCD", "McDonald's", "accion", ["mcdonalds", "mcdonald s", "mcdonald"], None),
    ("DIS", "Disney", "accion", ["disney"], None),
    ("WMT", "Walmart", "accion", ["walmart"], None),
    ("AMD", "AMD", "accion", ["amd"], None),
    ("INTC", "Intel", "accion", ["intel"], None),
    ("PFE", "Pfizer", "accion", ["pfizer"], None),
    ("XOM", "ExxonMobil", "accion", ["exxon", "exxonmobil"], None),
    ("NKE", "Nike", "accion", ["nike"], None),
    ("JNJ", "Johnson & Johnson", "accion", ["johnson"], None),
    ("MELI", "MercadoLibre", "accion", ["mercadolibre", "mercado libre"], None),
    ("SPY", "ETF S&P 500", "etf", ["spy"], None),
    ("QQQ", "ETF Nasdaq 100", "etf", ["qqq", "nasdaq 100"], None),
    ("VT", "ETF de acciones de todo el mundo", "etf", ["vt", "etf mundial"], None),
    ("GLD", "ETF de oro", "etf", ["oro", "gld"], None),
    ("TLT", "ETF de bonos largos del Tesoro de EE. UU.", "etf", ["bonos", "tlt"], None),
    ("BTC-USD", "Bitcoin", "cripto", ["bitcoin", "btc"], "bitcoin"),
    ("ETH-USD", "Ethereum", "cripto", ["ethereum", "eth", "ether"], "ethereum"),
    ("SOL-USD", "Solana", "cripto", ["solana"], "solana"),
    ("XRP-USD", "XRP", "cripto", ["xrp", "ripple"], "ripple"),
    ("BNB-USD", "BNB", "cripto", ["bnb", "binance coin"], "binancecoin"),
    ("DOGE-USD", "Dogecoin", "cripto", ["dogecoin", "doge"], "dogecoin"),
    ("ADA-USD", "Cardano", "cripto", ["cardano", "ada"], "cardano"),
]
# Simbolos de Stooq para los indices (el resto: simbolo en minusculas + ".us")
STOOQ_INDICES = {"^GSPC": "^spx", "^IXIC": "^ndq", "^DJI": "^dji"}


class SerieInvalida(ValueError):
    """La fuente respondio, pero sin datos utilizables."""


def _get(url, parametros=None, como_json=True):
    if parametros:
        url += "?" + urllib.parse.urlencode(parametros)
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        cuerpo = r.read().decode("utf-8")
    return json.loads(cuerpo) if como_json else cuerpo


def serie_yahoo(simbolo, obtener=_get):
    datos = obtener(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(simbolo)}",
                    {"range": "1y", "interval": "1d"})
    resultado = datos["chart"]["result"][0]
    cierres = resultado["indicators"]["quote"][0]["close"]
    return [(datetime.fromtimestamp(t, timezone.utc).date(), c)
            for t, c in zip(resultado["timestamp"], cierres) if c is not None]


def serie_stooq(simbolo, obtener=_get):
    codigo = STOOQ_INDICES.get(simbolo, simbolo.lower() + ".us")
    texto = obtener("https://stooq.com/q/d/l/", {"s": codigo, "i": "d"}, como_json=False)
    filas = list(csv.DictReader(io.StringIO(texto)))
    if not filas or "Close" not in filas[0]:
        raise SerieInvalida(f"Stooq sin datos para {codigo}")
    return [(date.fromisoformat(f["Date"]), float(f["Close"])) for f in filas[-260:]]


def serie_coingecko(id_coingecko, obtener=_get):
    datos = obtener(f"https://api.coingecko.com/api/v3/coins/{id_coingecko}/market_chart",
                    {"vs_currency": "usd", "days": "365", "interval": "daily"})
    return [(datetime.fromtimestamp(ms / 1000, timezone.utc).date(), precio) for ms, precio in datos["prices"]]


def validar(serie, hoy):
    """Lanza SerieInvalida si la serie no sirve; devuelve la serie ordenada y sin fechas repetidas."""
    por_fecha = {}
    for fecha, cierre in serie:
        if not isinstance(cierre, (int, float)) or not math.isfinite(cierre) or cierre <= 0:
            raise SerieInvalida(f"cierre invalido {cierre!r} el {fecha}")
        por_fecha[fecha] = float(cierre)
    limpia = sorted(por_fecha.items())
    if len(limpia) < MINIMO_PUNTOS:
        raise SerieInvalida(f"solo {len(limpia)} cierres")
    if (hoy - limpia[-1][0]).days > MAX_DIAS_VIEJO:
        raise SerieInvalida(f"ultimo cierre viejo ({limpia[-1][0]})")
    return limpia


def _cambio(actual, anterior):
    return (actual / anterior - 1) * 100


def estadisticas(serie, tipo):
    """Cambios, volatilidad anual, tendencia y caida maxima de una serie validada."""
    cierres = [c for _, c in serie]
    dias_ano = 365 if tipo == "cripto" else 252
    rendimientos = [math.log(b / a) for a, b in zip(cierres, cierres[1:])]
    pico, caida_max = cierres[0], 0.0
    for c in cierres:
        pico = max(pico, c)
        caida_max = min(caida_max, _cambio(c, pico))
    con_ano = len(cierres) >= MEDIA_LARGA
    dias_mes = 30 if tipo == "cripto" else DIAS_MES
    media = statistics.fmean(cierres[-MEDIA_LARGA:]) if con_ano else None
    r = lambda x: None if x is None else round(x, 2)  # noqa: E731
    return {
        "fecha": serie[-1][0].isoformat(),
        "cierre": round(cierres[-1], 6),
        "dia": r(_cambio(cierres[-1], cierres[-2])),
        "mes": r(_cambio(cierres[-1], cierres[-1 - dias_mes])) if len(cierres) > dias_mes else None,
        "ano": r(_cambio(cierres[-1], cierres[0])) if con_ano else None,
        "volatilidad": r(statistics.stdev(rendimientos) * math.sqrt(dias_ano) * 100),
        "tendencia": None if media is None else ("alcista" if cierres[-1] >= media else "bajista"),
        "caida_max": r(caida_max),
    }


def obtener_activo(activo, hoy, obtener=_get):
    """(estadisticas, fuente) probando las fuentes en orden."""
    simbolo, _, tipo, _, id_coingecko = activo
    fuentes = [("Yahoo Finance", lambda: serie_yahoo(simbolo, obtener))]
    if tipo == "cripto":
        fuentes.append(("CoinGecko", lambda: serie_coingecko(id_coingecko, obtener)))
    else:
        fuentes.append(("Stooq", lambda: serie_stooq(simbolo, obtener)))
    errores = []
    for nombre, pedir in fuentes:
        try:
            return estadisticas(validar(pedir(), hoy), tipo), nombre
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            errores.append(f"{nombre}: {error}")
    raise SerieInvalida("; ".join(errores))


def actualizar(hoy=None, obtener=_get, anterior=None):
    """Devuelve el contenido nuevo de bolsa.json (o lanza SystemExit si fallan demasiados)."""
    hoy = hoy or datetime.now(timezone.utc).date()
    previos = {a["simbolo"]: a for a in (anterior or {}).get("activos", [])}
    activos, fallidos = [], []
    for activo in ACTIVOS:
        simbolo, nombre, tipo, alias, id_coingecko = activo
        base = {"simbolo": simbolo, "nombre": nombre, "tipo": tipo, "alias": alias, "coingecko": id_coingecko}
        try:
            datos, fuente = obtener_activo(activo, hoy, obtener)
            activos.append({**base, **datos, "fuente": fuente})
        except SerieInvalida as error:
            print(f"  FALLO {simbolo}: {error}", file=sys.stderr)
            fallidos.append(simbolo)
            if simbolo in previos:  # se conserva el dato anterior con su fecha
                activos.append({**previos[simbolo], **base})
    if len(fallidos) >= MAX_FALLIDOS * len(ACTIVOS):
        raise SystemExit(f"Fallaron {len(fallidos)} de {len(ACTIVOS)} activos: no se actualiza bolsa.json")
    return {"actualizado": hoy.isoformat(), "activos": activos, "fallidos": fallidos}


def main():
    anterior = json.loads(RUTA.read_text(encoding="utf-8")) if RUTA.exists() else None
    nuevo = actualizar(anterior=anterior)
    RUTA.parent.mkdir(parents=True, exist_ok=True)
    RUTA.write_text(json.dumps(nuevo, ensure_ascii=False, indent=1), encoding="utf-8")
    fuentes = {}
    for a in nuevo["activos"]:
        fuentes[a.get("fuente")] = fuentes.get(a.get("fuente"), 0) + 1
    print(f"bolsa.json: {len(nuevo['activos'])} activos al {nuevo['actualizado']}, fuentes {fuentes}, "
          f"fallidos {nuevo['fallidos'] or 'ninguno'}")


if __name__ == "__main__":
    main()
