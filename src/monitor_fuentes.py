"""
Monitor diario de fuentes: hace una consulta pequena a cada servicio que usa
Orbi, comprueba que la respuesta tenga la forma esperada y revisa que las
copias diarias (bolsa.json, deportes.json) no esten viejas. Sin API keys.

Escribe un informe en Markdown (salida estandar y, si se pasa, un archivo) y
termina con codigo 1 si falla una fuente critica: una que no tiene respaldo,
o todas las de un mismo grupo. .github/workflows/monitor.yml lo corre cada dia
y abre (o cierra) un issue con el informe.

Uso: python src/monitor_fuentes.py [informe.md]
"""

import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
AGENTE = "asistente-virtual-web (+https://github.com/jhoansp/asistente-virtual-web)"
TIEMPO_ESPERA = 20
DIAS_MAXIMOS_COPIA = 2  # la copia se actualiza dos veces al dia; 2 dias ya es un fallo
INTENTOS = 2           # un fallo pasajero (servidor ocupado) se reintenta una vez
PAUSA = 10             # segundos entre intentos (Overpass pide esperar 10 s)
URL_DIVISAS = "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.min.json"
# La misma forma de consulta que usa la web: paradas de bus cerca de un punto de Quito
OVERPASS = {"data": "[out:json][timeout:15];node(around:300,-0.2,-78.5)[highway=bus_stop];out 1;"}


def _tiene(*claves):
    """Comprobador: el JSON tiene un valor no vacio en la ruta de claves dada."""
    def comprobar(datos):
        for clave in claves:
            datos = datos[clave]
        return bool(datos)
    return comprobar


# (grupo, nombre, url, parametros, comprobador). Dentro de un grupo, las fuentes
# son respaldo unas de otras: el grupo solo falla si fallan todas.
FUENTES = [
    ("Clima", "Open-Meteo pronóstico", "https://api.open-meteo.com/v1/forecast",
     {"latitude": -0.22, "longitude": -78.51, "current": "temperature_2m"}, _tiene("current", "temperature_2m")),
    ("Clima", "MET Norway (respaldo)", "https://api.met.no/weatherapi/locationforecast/2.0/complete",
     {"lat": -0.22, "lon": -78.51}, _tiene("properties", "timeseries")),
    ("Geocodificación", "Open-Meteo geocoding", "https://geocoding-api.open-meteo.com/v1/search",
     {"name": "Quito", "count": 1, "language": "es"}, _tiene("results")),
    ("Geocodificación", "Nominatim (OpenStreetMap)", "https://nominatim.openstreetmap.org/search",
     {"q": "Quito", "format": "json", "limit": 1}, _tiene(0, "lat")),
    ("Paradas y sitios cercanos", "Nominatim (paradas)", "https://nominatim.openstreetmap.org/search",
     {"q": "bus stop", "format": "jsonv2", "limit": 1, "bounded": 1, "viewbox": "-78.50,-0.16,-78.45,-0.21"},
     _tiene(0, "lat")),
    ("Cultura general", "Wikipedia", "https://es.wikipedia.org/w/api.php",
     {"action": "query", "format": "json", "formatversion": 2, "titles": "Ecuador", "prop": "extracts", "exintro": 1,
      "explaintext": 1, "exsentences": 1}, _tiene("query", "pages", 0, "extract")),
    ("Cultura general", "Wikidata", "https://www.wikidata.org/w/api.php",
     {"action": "wbgetclaims", "format": "json", "entity": "Q736", "property": "P36"}, _tiene("claims", "P36")),
    ("Divisas", "currency-api (jsDelivr)", URL_DIVISAS, {}, _tiene("usd", "eur")),
    ("Paradas y sitios cercanos", "Overpass principal", "https://overpass-api.de/api/interpreter",
     OVERPASS, _tiene("elements")),
    ("Paradas y sitios cercanos", "Overpass private.coffee", "https://overpass.private.coffee/api/interpreter",
     OVERPASS, _tiene("elements")),
    ("Paradas y sitios cercanos", "Overpass kumi.systems", "https://overpass.kumi.systems/api/interpreter",
     OVERPASS, _tiene("elements")),
    ("Deportes", "ESPN", "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard",
     {}, _tiene("leagues")),
    ("Deportes", "TheSportsDB", "https://www.thesportsdb.com/api/v1/json/123/searchteams.php",
     {"t": "Barcelona"}, _tiene("teams")),
    ("Criptomonedas", "CoinGecko", "https://api.coingecko.com/api/v3/simple/price",
     {"ids": "bitcoin", "vs_currencies": "usd"}, _tiene("bitcoin", "usd")),
    ("Anime", "Kitsu (kitsu.app)", "https://kitsu.app/api/edge/anime",
     {"filter[text]": "frieren", "page[limit]": 1}, _tiene("data")),
    ("Anime", "Jikan (MyAnimeList)", "https://api.jikan.moe/v4/anime", {"q": "frieren", "limit": 1}, _tiene("data")),
    ("Anime", "Kitsu (kitsu.io)", "https://kitsu.io/api/edge/anime",
     {"filter[text]": "frieren", "page[limit]": 1}, _tiene("data")),
]
# Copias diarias publicadas con el sitio: (nombre, archivo, clave de fecha)
COPIAS = [("Copia de bolsa", "web/datos/bolsa.json", "actualizado"),
          ("Copia de deportes", "web/datos/deportes.json", "actualizado"),
          ("Copia de divisas", "web/datos/divisas.json", "actualizado")]


def obtener_json(url, parametros):
    """GET con el User-Agent generico del proyecto; devuelve el JSON."""
    consulta = url + ("?" + urllib.parse.urlencode(parametros) if parametros else "")
    pedido = urllib.request.Request(consulta, headers={"User-Agent": AGENTE, "Accept": "*/*"})
    with urllib.request.urlopen(pedido, timeout=TIEMPO_ESPERA) as respuesta:
        return json.load(respuesta)


def revisar_fuente(url, parametros, comprobar, obtener=obtener_json, intentos=INTENTOS, pausa=PAUSA):
    """(ok, detalle, milisegundos) de una fuente; reintenta si falla."""
    for intento in range(intentos):
        ok, detalle, ms = _una_vez(url, parametros, comprobar, obtener)
        if ok:
            return ok, detalle if intento == 0 else "ok al reintentar", ms
        if intento < intentos - 1:
            time.sleep(pausa)
    return ok, detalle, ms


def _una_vez(url, parametros, comprobar, obtener):
    """Un solo pedido: (ok, detalle, milisegundos)."""
    inicio = time.monotonic()
    try:
        datos = obtener(url, parametros)
        ms = round((time.monotonic() - inicio) * 1000)
        if comprobar(datos):
            return True, "ok", ms
        return False, "respuesta sin los datos esperados", ms
    except (KeyError, IndexError, TypeError):
        return False, "la respuesta cambió de forma", round((time.monotonic() - inicio) * 1000)
    except Exception as error:  # red, HTTP, JSON invalido: todo cuenta como caida
        return False, f"{type(error).__name__}: {error}"[:120], round((time.monotonic() - inicio) * 1000)


def revisar_copia(archivo, clave, ahora):
    """(ok, detalle) segun la antiguedad de una copia diaria."""
    try:
        texto = json.loads((RAIZ / archivo).read_text(encoding="utf-8"))[clave]
        fecha = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=timezone.utc)
    except (OSError, KeyError, ValueError) as error:
        return False, f"no se pudo leer la fecha ({type(error).__name__})"
    dias = (ahora - fecha).total_seconds() / 86400
    detalle = f"actualizada el {texto} (hace {dias:.1f} días)"
    return dias <= DIAS_MAXIMOS_COPIA, detalle


def revisar(obtener=obtener_json, ahora=None, fuentes=FUENTES, copias=COPIAS, pausa=PAUSA):
    """Revisa todo. Devuelve (filas, grupos_caidos, informe_markdown)."""
    ahora = ahora or datetime.now(timezone.utc)
    filas = []
    for grupo, nombre, url, parametros, comprobar in fuentes:
        ok, detalle, ms = revisar_fuente(url, parametros, comprobar, obtener, pausa=pausa)
        filas.append({"grupo": grupo, "nombre": nombre, "ok": ok, "detalle": detalle, "ms": ms})
    for nombre, archivo, clave in copias:
        ok, detalle = revisar_copia(archivo, clave, ahora)
        filas.append({"grupo": nombre, "nombre": archivo, "ok": ok, "detalle": detalle, "ms": None})
    # Un grupo cae si ninguna de sus fuentes responde bien
    grupos = {}
    for f in filas:
        grupos.setdefault(f["grupo"], []).append(f["ok"])
    caidos = [g for g, estados in grupos.items() if not any(estados)]
    fallas = [f for f in filas if not f["ok"]]

    lineas = [f"# Estado de las fuentes de Orbi ({ahora:%Y-%m-%d %H:%M} UTC)", ""]
    if caidos:
        lineas.append(f"Sin servicio: {', '.join(caidos)}. Orbi no puede responder esos temas.")
    elif fallas:
        lineas.append(f"Todo responde, pero {len(fallas)} de {len(filas)} fuentes fallaron y se usa su respaldo.")
    else:
        lineas.append(f"Las {len(filas)} fuentes responden bien.")
    lineas += ["", "| Grupo | Fuente | Estado | Tiempo | Detalle |", "|---|---|---|---|---|"]
    for f in filas:
        tiempo = f"{f['ms']} ms" if f["ms"] is not None else "-"
        lineas.append(f"| {f['grupo']} | {f['nombre']} | {'OK' if f['ok'] else 'FALLA'} | {tiempo} | "
                      f"{f['detalle'].replace('|', '/')} |")
    return filas, caidos, "\n".join(lineas) + "\n"


def main():
    _, caidos, informe = revisar()
    print(informe)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(informe, encoding="utf-8")
    sys.exit(1 if caidos else 0)


if __name__ == "__main__":
    main()
