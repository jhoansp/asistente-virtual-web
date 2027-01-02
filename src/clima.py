"""
Cliente minimo de Open-Meteo (gratis, sin API key), con MET Norway de respaldo.

  - geocodificar("Quito")      -> nombre, pais, latitud, longitud, zona horaria
  - clima_actual(lugar)        -> temperatura, sensacion, viento, descripcion
  - pronostico(lugar, dias)    -> lista de dias con max/min, lluvia, descripcion

Si Open-Meteo falla (caida, limite de pedidos), el clima y el pronostico salen
de MET Norway (api.met.no, gratis, sin key, datos CC BY 4.0); esas respuestas
llevan "fuente": "MET Norway". MET no da amanecer ni atardecer, y en muchas
regiones tampoco probabilidad de lluvia: entonces se da la lluvia en mm.

Usa solo la libreria estandar. La funcion que hace la peticion HTTP se puede
reemplazar (parametro obtener_json) para probar sin red.
"""

import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python sin zoneinfo: se usa la hora aproximada por longitud
    ZoneInfo = None

from features import normalizar

URL_GEOCODIFICACION = "https://geocoding-api.open-meteo.com/v1/search"
URL_CLIMA = "https://api.open-meteo.com/v1/forecast"
# Alternativa para buscar lugares si Open-Meteo falla o no encuentra el nombre
# (OpenStreetMap; tambien encuentra barrios y direcciones). Sin API key.
URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Respaldo del clima: MET Norway (Instituto Meteorologico de Noruega), cobertura mundial
URL_MET = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
TIEMPO_ESPERA = 10  # segundos
# Nominatim y Overpass piden que cada programa se identifique (sin datos personales)
AGENTE = "asistente-virtual-web (+https://github.com/jhoansp/asistente-virtual-web)"
# Errores de red o de respuesta que hacen pasar a la siguiente alternativa
# (urllib.error.URLError y TimeoutError son OSError; un JSON roto es ValueError)
ERRORES_DE_RED = (OSError, ValueError)

# Codigos de tiempo WMO que usa Open-Meteo, traducidos al espanol
CODIGOS_WMO = {
    0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado",
    3: "nublado", 45: "niebla", 48: "niebla con escarcha",
    51: "llovizna ligera", 53: "llovizna", 55: "llovizna intensa",
    56: "llovizna helada", 57: "llovizna helada intensa",
    61: "lluvia ligera", 63: "lluvia", 65: "lluvia intensa",
    66: "lluvia helada", 67: "lluvia helada intensa",
    71: "nevada ligera", 73: "nevada", 75: "nevada intensa", 77: "granizo fino",
    80: "chubascos ligeros", 81: "chubascos", 82: "chubascos violentos",
    85: "chubascos de nieve", 86: "chubascos de nieve intensos",
    95: "tormenta", 96: "tormenta con granizo", 99: "tormenta con granizo fuerte",
}


# Simbolos de MET Norway (sin _day/_night) en espanol, del mas leve al mas fuerte.
# El orden sirve para el resumen del dia: gana el simbolo mas fuerte, como en Open-Meteo.
SIMBOLOS_MET = [
    ("clearsky", "despejado"), ("fair", "mayormente despejado"), ("partlycloudy", "parcialmente nublado"),
    ("cloudy", "nublado"), ("fog", "niebla"),
    ("lightrainshowers", "chubascos ligeros"), ("lightrain", "lluvia ligera"),
    ("rainshowers", "chubascos"), ("rain", "lluvia"),
    ("heavyrainshowers", "chubascos violentos"), ("heavyrain", "lluvia intensa"),
    ("lightsleetshowers", "chubascos de aguanieve"), ("lightsleet", "aguanieve ligera"),
    ("sleetshowers", "chubascos de aguanieve"), ("sleet", "aguanieve"),
    ("heavysleetshowers", "chubascos de aguanieve intensos"), ("heavysleet", "aguanieve intensa"),
    ("lightsnowshowers", "chubascos de nieve"), ("lightsnow", "nevada ligera"),
    ("snowshowers", "chubascos de nieve"), ("snow", "nevada"),
    ("heavysnowshowers", "chubascos de nieve intensos"), ("heavysnow", "nevada intensa"),
]
ORDEN_MET = {codigo: i for i, (codigo, _) in enumerate(SIMBOLOS_MET)}
TEXTO_MET = dict(SIMBOLOS_MET)

# Unidades: Open-Meteo convierte; aqui solo se guardan los parametros y simbolos
UNIDADES = {
    "celsius": {"temperature_unit": "celsius", "wind_speed_unit": "kmh", "temp": "°C", "viento": "km/h"},
    "fahrenheit": {"temperature_unit": "fahrenheit", "wind_speed_unit": "mph", "temp": "°F", "viento": "mph"},
}

# Niveles del indice UV segun la OMS: (limite inferior, nombre)
NIVELES_UV = [(11, "extremo"), (8, "muy alto"), (6, "alto"), (3, "moderado"), (0, "bajo")]


def redondear(x):
    """Redondeo .5 hacia arriba, igual que Math.round de JavaScript (round() de Python no)."""
    return math.floor(x + 0.5)


def nivel_uv(indice):
    """Nombre del nivel de un indice UV (se redondea como lo hace la OMS)."""
    valor = redondear(indice)
    return next(nombre for limite, nombre in NIVELES_UV if valor >= limite)


def parametros_unidad(unidad):
    """Parametros de Open-Meteo para la unidad pedida ('celsius' o 'fahrenheit')."""
    u = UNIDADES[unidad]
    return {"temperature_unit": u["temperature_unit"], "wind_speed_unit": u["wind_speed_unit"]}


class LugarNoEncontrado(Exception):
    """El geocodificador no encontro el lugar pedido."""


def obtener_json_http(url, parametros):
    """Hace un GET y devuelve el JSON de la respuesta."""
    consulta = url + "?" + urllib.parse.urlencode(parametros)
    pedido = urllib.request.Request(consulta, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(pedido, timeout=TIEMPO_ESPERA) as respuesta:
        return json.load(respuesta)


def con_alternativas(intentos):
    """
    Redundancia: prueba cada funcion (sin argumentos) en orden y devuelve el
    primer resultado. Si todas fallan por la red, relanza el ultimo error.
    """
    ultimo = None
    for intento in intentos:
        try:
            return intento()
        except ERRORES_DE_RED as error:
            ultimo = error
    raise ultimo or ValueError("sin alternativas")


def describir(codigo):
    """Traduce un codigo WMO a texto; si no se conoce, lo dice."""
    return CODIGOS_WMO.get(codigo, f"condicion {codigo}")


# Nombres de pais que Open-Meteo da de forma coloquial: se usa el oficial en espanol
PAISES_OFICIALES = {"Holanda": "Países Bajos"}


GRANDE = 500_000  # una ciudad asi de grande es la que casi todos buscan


def _mejor(resultados, buscado, pais=None):
    """
    El resultado mas probable. El orden de Open-Meteo casi siempre sirve, salvo cuando:
      - otro con el mismo nombre es una capital: "La Paz" es la de Bolivia, no la de Mexico;
      - el primero no es una gran ciudad y hay uno en el pais de la persona: en Ecuador,
        "Zamora", "Salinas" o "Tena" son las ecuatorianas;
      - otro con el mismo nombre es mucho mas grande: "Florencia" es la de Italia.
    """
    buscado, primero = normalizar(buscado), resultados[0]
    gente = lambda r: r.get("population") or 0  # noqa: E731
    exactos = [r for r in resultados if normalizar(r["name"]) == buscado]
    capital = next((r for r in exactos if r.get("feature_code") in ("PPLC", "PPLG") and gente(r) >= 100_000), None)
    if capital:
        return capital
    nombre = normalizar(primero["name"])
    parecido = nombre == buscado or nombre.startswith(buscado + " ")
    if gente(primero) >= GRANDE and parecido:
        return primero
    if pais:
        suyos = [r for r in exactos if normalizar(r.get("country", "")) == normalizar(pais)
                 and (not parecido or gente(r) >= 1000 or r.get("feature_code", "").startswith("PPLA"))
                 # un pueblo no gana a una ciudad mucho mayor: "Concepción" es la de Chile
                 and (not parecido or gente(primero) < 20_000 or gente(r) * 50 >= gente(primero))]
        if suyos:
            return max(suyos, key=gente)
    mayor = max(exactos, key=gente, default=primero)
    return mayor if nombre == buscado and gente(primero) < 200_000 and gente(mayor) >= 2 * max(gente(primero), 1) else primero


def _geocodificar_open_meteo(nombre, obtener_json, pais=None):
    """
    Busca en Open-Meteo. Si no aparece con el nombre completo, prueba quitando
    la ultima palabra ("Quito centro" -> "Quito"). None si no lo encuentra.
    """
    palabras = nombre.split()
    while palabras:
        datos = obtener_json(URL_GEOCODIFICACION, {
            "name": " ".join(palabras), "count": 20, "language": "es", "format": "json",
        })
        resultados = datos.get("results") or []
        if resultados:
            r = _mejor(resultados, " ".join(palabras), pais)
            return {
                "nombre": r["name"],
                "pais": PAISES_OFICIALES.get(r.get("country", ""), r.get("country", "")),
                "latitud": r["latitude"],
                "longitud": r["longitude"],
                "zona_horaria": r.get("timezone", "auto"),
            }
        palabras = palabras[:-1]
    return None


def _geocodificar_nominatim(nombre, obtener_json, pais=None):
    """Busca en Nominatim (OpenStreetMap). None si no lo encuentra."""
    datos = obtener_json(URL_NOMINATIM, {
        "q": nombre, "format": "jsonv2", "limit": 1, "addressdetails": 1, "accept-language": "es",
    })
    if not datos:
        return None
    r = datos[0]
    return {
        "nombre": r.get("name") or r["display_name"].split(",")[0],
        "pais": (r.get("address") or {}).get("country", ""),
        "latitud": float(r["lat"]),
        "longitud": float(r["lon"]),
        "zona_horaria": "auto",  # Open-Meteo la calcula con las coordenadas
    }


# Radio de busqueda de un sitio de la ciudad alrededor del usuario (grados, unos 30 km)
RADIO_CERCA = 0.3


def geocodificar_cerca(nombre, referencia, obtener_json=obtener_json_http):
    """
    Un sitio de la ciudad ('parque la Carolina') cerca de la referencia (el
    usuario o el origen), con Nominatim limitado a los alrededores. None si
    no aparece cerca: mejor eso que un parque del mismo nombre en otro pais.
    """
    lat, lon = referencia["latitud"], referencia["longitud"]
    datos = obtener_json(URL_NOMINATIM, {
        "q": nombre, "format": "jsonv2", "limit": 1, "accept-language": "es", "bounded": 1,
        "viewbox": f"{lon - RADIO_CERCA},{lat + RADIO_CERCA},{lon + RADIO_CERCA},{lat - RADIO_CERCA}",
    })
    if not datos:
        return None
    r = datos[0]
    return {"nombre": r.get("name") or r["display_name"].split(",")[0],
            "latitud": float(r["lat"]), "longitud": float(r["lon"])}


# Sitios y siglas que el geocodificador no conoce o confunde -> la poblacion donde estan
ALIAS_LUGARES = {"mitad del mundo": "San Antonio de Pichincha", "galapagos": "Puerto Baquerizo Moreno",
                 "islas galapagos": "Puerto Baquerizo Moreno", "cdmx": "Ciudad de México",
                 "banos": "Baños de Agua Santa", "kiev": "Kyiv", "el coca": "Puerto Francisco de Orellana",
                 "duran": "Eloy Alfaro", "playas": "General Villamil", "camberra": "Canberra"}
# De un pais se usa su capital: el centro geografico cae en medio de la nada, sin zona horaria
# ("mexico") o en un pueblo que se llama igual ("inglaterra" es un pueblo de Venezuela)
CAPITALES = {
    "mexico": "Ciudad de México", "espana": "Madrid", "argentina": "Buenos Aires", "peru": "Lima",
    "colombia": "Bogotá", "estados unidos": "Washington", "eeuu": "Washington", "ee uu": "Washington",
    "usa": "Washington", "chile": "Santiago de Chile", "japon": "Tokio", "ecuador": "Quito",
    "brasil": "Brasilia", "francia": "París", "italia": "Roma", "china": "Pekín", "rusia": "Moscú",
    "canada": "Ottawa", "australia": "Canberra", "alemania": "Berlín", "inglaterra": "Londres",
    "reino unido": "Londres", "escocia": "Edimburgo", "venezuela": "Caracas", "panama": "Ciudad de Panamá",
    "corea": "Seúl", "corea del sur": "Seúl", "india": "Nueva Delhi", "portugal": "Lisboa",
    "guatemala": "Ciudad de Guatemala", "cuba": "La Habana", "bolivia": "La Paz", "costa rica": "San José",
    "uruguay": "Montevideo", "paraguay": "Asunción", "honduras": "Tegucigalpa", "nicaragua": "Managua",
    "el salvador": "San Salvador", "republica dominicana": "Santo Domingo", "holanda": "Ámsterdam",
    "paises bajos": "Ámsterdam", "belgica": "Bruselas", "suiza": "Berna", "austria": "Viena",
    "grecia": "Atenas", "turquia": "Ankara", "egipto": "El Cairo", "sudafrica": "Pretoria",
    "nueva zelanda": "Wellington", "irlanda": "Dublín", "suecia": "Estocolmo", "noruega": "Oslo",
    "dinamarca": "Copenhague", "finlandia": "Helsinki", "polonia": "Varsovia", "ucrania": "Kyiv",
    "marruecos": "Rabat", "arabia saudita": "Riad", "israel": "Jerusalén", "indonesia": "Yakarta",
    "tailandia": "Bangkok", "vietnam": "Hanói", "filipinas": "Manila",
}


def geocodificar(nombre, obtener_json=obtener_json_http, pais=None):
    """
    Busca un lugar por nombre: primero en Open-Meteo y, si falla la red o no lo
    encuentra, en Nominatim. LugarNoEncontrado si ninguno lo tiene.
    pais: el de la persona ("ecuador"), para elegir entre lugares que se llaman igual.
    """
    original, nombre = nombre, (ALIAS_LUGARES | CAPITALES).get(normalizar(nombre), nombre)
    error_red = None
    sin_resultado = False
    for buscar in (_geocodificar_open_meteo, _geocodificar_nominatim):
        try:
            lugar = buscar(nombre, obtener_json, pais)
        except ERRORES_DE_RED as error:
            error_red = error
            continue
        if lugar:
            return lugar
        sin_resultado = True
    # Si una fuente respondio que no existe (y la otra fallo por la red), lo mas
    # probable es que el nombre este mal escrito. Solo si todas fallaron por la
    # red no se sabe si el lugar existe: entonces se informa el error
    if error_red and not sin_resultado:
        raise error_red
    raise LugarNoEncontrado(original)


# ---------------- Respaldo: MET Norway ----------------

def describir_met(simbolo):
    """'lightrainshowersandthunder_day' -> 'chubascos ligeros con tormenta'."""
    base = (simbolo or "").split("_")[0]
    tormenta = base.endswith("andthunder")
    base = base.removesuffix("andthunder")
    texto = TEXTO_MET.get(base, "condición desconocida")
    return f"{texto} con tormenta" if tormenta else texto


# Intensidad del resumen diario segun la lluvia total del dia (mm): un chaparron de
# una hora no hace "lluvia intensa" a todo el dia
MM_LIGERA = 2.0
MM_INTENSA = 10.0


def ajustar_intensidad(simbolo, mm):
    """'heavyrain_day' con 3 mm en el dia -> 'rain'; con 1 mm -> 'lightrain'. Sin precipitacion, igual."""
    base = (simbolo or "").split("_")[0]
    tormenta = "andthunder" if base.endswith("andthunder") else ""
    base = base.removesuffix("andthunder")
    raiz = base.removeprefix("light").removeprefix("heavy")
    if raiz not in ("rain", "rainshowers", "sleet", "sleetshowers", "snow", "snowshowers"):
        return simbolo
    prefijo = "light" if mm < MM_LIGERA else "heavy" if mm >= MM_INTENSA else ""
    return prefijo + raiz + tormenta


def _fuerza_met(simbolo):
    """Posicion del simbolo en la escala (la tormenta suma): para elegir el mas fuerte del dia."""
    base = (simbolo or "").split("_")[0]
    return ORDEN_MET.get(base.removesuffix("andthunder"), -1) + (100 if base.endswith("andthunder") else 0)


def sensacion_termica(temperatura, humedad, viento_ms):
    """Temperatura aparente (formula de Steadman que usa la oficina australiana BOM), en °C."""
    vapor = humedad / 100 * 6.105 * math.exp(17.27 * temperatura / (237.7 + temperatura))
    return temperatura + 0.33 * vapor - 0.70 * viento_ms - 4.00


def convertir(celsius, viento_ms, unidad):
    """MET da °C y m/s: se pasa a la unidad pedida (°C y km/h, o °F y mph)."""
    if unidad == "fahrenheit":
        return (None if celsius is None else celsius * 9 / 5 + 32), viento_ms * 2.23694
    return celsius, viento_ms * 3.6


def hora_local(lugar):
    """Funcion que pasa una hora UTC a la hora local del lugar."""
    zona = lugar.get("zona_horaria")
    if ZoneInfo and zona and zona != "auto":
        try:
            tz = ZoneInfo(zona)
            return lambda t: t.astimezone(tz)
        except (KeyError, ValueError, OSError):
            pass
    # Sin zona conocida: una hora por cada 15 grados de longitud (aproximado)
    desfase = timedelta(hours=round(lugar["longitud"] / 15))
    return lambda t: (t + desfase).replace(tzinfo=None)


def _pedir_met(lugar, obtener_json):
    """Serie horaria de MET (coordenadas con 4 decimales, como pide MET)."""
    datos = obtener_json(URL_MET, {"lat": round(lugar["latitud"], 4), "lon": round(lugar["longitud"], 4)})
    try:
        serie = datos["properties"]["timeseries"]
    except (KeyError, TypeError) as error:  # la respuesta cambio de forma
        raise ValueError("MET Norway respondio en otro formato") from error
    if not serie:
        raise ValueError("MET Norway sin datos")
    return serie


def _periodo(paso):
    """El bloque de pronostico del paso: el de 1 hora si existe, si no el de 6 o 12 horas."""
    datos = paso["data"]
    for clave in ("next_1_hours", "next_6_hours", "next_12_hours"):
        if clave in datos:
            return clave, datos[clave]
    return None, {}


def clima_actual_met(lugar, obtener_json=obtener_json_http, unidad="celsius"):
    """Condiciones de la hora mas cercana segun MET Norway."""
    paso = _pedir_met(lugar, obtener_json)[0]
    ahora = paso["data"]["instant"]["details"]
    _, bloque = _periodo(paso)
    viento_ms = ahora.get("wind_speed", 0)
    temperatura, viento = convertir(ahora["air_temperature"], viento_ms, unidad)
    sensacion, _ = convertir(sensacion_termica(ahora["air_temperature"], ahora.get("relative_humidity", 50),
                                               viento_ms), 0, unidad)
    return {
        "temperatura": temperatura,
        "sensacion": sensacion,
        "humedad": ahora.get("relative_humidity"),
        "viento": viento,
        "descripcion": describir_met(bloque.get("summary", {}).get("symbol_code")),
        # MET da el UV con cielo despejado (el maximo posible), no el real
        "uv": ahora.get("ultraviolet_index_clear_sky"),
        "fuente": "MET Norway",
    }


def pronostico_met(lugar, dias=7, obtener_json=obtener_json_http, unidad="celsius"):
    """Pronostico diario armado con la serie horaria de MET Norway, por dia local."""
    local = hora_local(lugar)
    por_dia = {}
    for paso in _pedir_met(lugar, obtener_json):
        cuando = local(datetime.fromisoformat(paso["time"].replace("Z", "+00:00")))
        d = por_dia.setdefault(cuando.date().isoformat(), {"temps": [], "simbolos": [], "probs": [], "mm": 0.0,
                                                           "uv": []})
        ahora = paso["data"]["instant"]["details"]
        d["temps"].append(ahora["air_temperature"])
        if ahora.get("ultraviolet_index_clear_sky") is not None:
            d["uv"].append(ahora["ultraviolet_index_clear_sky"])
        clave, bloque = _periodo(paso)
        if bloque.get("summary", {}).get("symbol_code"):
            d["simbolos"].append(bloque["summary"]["symbol_code"])
        detalles = bloque.get("details", {})
        if detalles.get("probability_of_precipitation") is not None:
            d["probs"].append(detalles["probability_of_precipitation"])
        # Cada paso cubre su propio bloque (1 h al principio, luego 6 h): se suman sin repetir
        if clave != "next_12_hours":
            d["mm"] += detalles.get("precipitation_amount", 0) or 0
    resultado = []
    for fecha, d in list(por_dia.items())[:dias]:
        maxima, _ = convertir(max(d["temps"]), 0, unidad)
        minima, _ = convertir(min(d["temps"]), 0, unidad)
        resultado.append({
            "fecha": fecha,
            "maxima": maxima,
            "minima": minima,
            # Sin probabilidad en la region: None, y se usa la lluvia en mm
            "prob_lluvia": max(d["probs"]) if d["probs"] else None,
            "lluvia_mm": math.floor(d["mm"] * 10 + 0.5) / 10,  # 1 decimal, .5 hacia arriba (como JS)
            "descripcion": (describir_met(ajustar_intensidad(max(d["simbolos"], key=_fuerza_met), d["mm"]))
                            if d["simbolos"] else "sin datos"),
            "uv_max": max(d["uv"]) if d["uv"] else None,
            "amanecer": None,
            "atardecer": None,
            "fuente": "MET Norway",
        })
    return resultado


# ---------------- Open-Meteo, con MET de respaldo ----------------

def clima_actual(lugar, obtener_json=obtener_json_http, unidad="celsius"):
    """Condiciones actuales: Open-Meteo y, si falla, MET Norway."""
    return con_alternativas([lambda: clima_actual_open_meteo(lugar, obtener_json, unidad),
                             lambda: clima_actual_met(lugar, obtener_json, unidad)])


def pronostico(lugar, dias=7, obtener_json=obtener_json_http, unidad="celsius"):
    """Pronostico diario (hoy incluido): Open-Meteo y, si falla, MET Norway."""
    return con_alternativas([lambda: pronostico_open_meteo(lugar, dias, obtener_json, unidad),
                             lambda: pronostico_met(lugar, dias, obtener_json, unidad)])


def clima_actual_open_meteo(lugar, obtener_json=obtener_json_http, unidad="celsius"):
    """Condiciones actuales del lugar geocodificado."""
    datos = obtener_json(URL_CLIMA, {
        "latitude": lugar["latitud"],
        "longitude": lugar["longitud"],
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                   "wind_speed_10m,weather_code,uv_index",
        "timezone": lugar["zona_horaria"],
        **parametros_unidad(unidad),
    })
    actual = datos["current"]
    return {
        "temperatura": actual["temperature_2m"],
        "sensacion": actual["apparent_temperature"],
        "humedad": actual["relative_humidity_2m"],
        "viento": actual["wind_speed_10m"],
        "descripcion": describir(actual["weather_code"]),
        "uv": actual.get("uv_index"),
    }


def pronostico_open_meteo(lugar, dias=7, obtener_json=obtener_json_http, unidad="celsius"):
    """Pronostico diario (hoy incluido) para los proximos `dias` dias."""
    datos = obtener_json(URL_CLIMA, {
        "latitude": lugar["latitud"],
        "longitude": lugar["longitud"],
        "daily": "temperature_2m_max,temperature_2m_min,"
                 "precipitation_probability_max,weather_code,uv_index_max,sunrise,sunset",
        "forecast_days": dias,
        "timezone": lugar["zona_horaria"],
        **parametros_unidad(unidad),
    })
    d = datos["daily"]
    return [
        {
            "fecha": d["time"][i],
            "maxima": d["temperature_2m_max"][i],
            "minima": d["temperature_2m_min"][i],
            "prob_lluvia": d["precipitation_probability_max"][i],
            "descripcion": describir(d["weather_code"][i]),
            "uv_max": d.get("uv_index_max", [None] * len(d["time"]))[i],
            # Open-Meteo da "AAAA-MM-DDTHH:MM" en hora local del lugar: se deja HH:MM
            "amanecer": (d.get("sunrise") or [None] * len(d["time"]))[i],
            "atardecer": (d.get("sunset") or [None] * len(d["time"]))[i],
        }
        for i in range(len(d["time"]))
    ]
