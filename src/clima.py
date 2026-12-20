"""
Cliente minimo de Open-Meteo (gratis, sin API key).

  - geocodificar("Quito")      -> nombre, pais, latitud, longitud, zona horaria
  - clima_actual(lugar)        -> temperatura, sensacion, viento, descripcion
  - pronostico(lugar, dias)    -> lista de dias con max/min, lluvia, descripcion

Usa solo la libreria estandar. La funcion que hace la peticion HTTP se puede
reemplazar (parametro obtener_json) para probar sin red.
"""

import json
import math
import urllib.parse
import urllib.request

URL_GEOCODIFICACION = "https://geocoding-api.open-meteo.com/v1/search"
URL_CLIMA = "https://api.open-meteo.com/v1/forecast"
TIEMPO_ESPERA = 10  # segundos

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
    with urllib.request.urlopen(consulta, timeout=TIEMPO_ESPERA) as respuesta:
        return json.load(respuesta)


def describir(codigo):
    """Traduce un codigo WMO a texto; si no se conoce, lo dice."""
    return CODIGOS_WMO.get(codigo, f"condicion {codigo}")


def geocodificar(nombre, obtener_json=obtener_json_http):
    """
    Busca un lugar por nombre. Si no aparece con el nombre completo, prueba
    quitando la ultima palabra ("Quito centro" -> "Quito").
    """
    palabras = nombre.split()
    while palabras:
        datos = obtener_json(URL_GEOCODIFICACION, {
            "name": " ".join(palabras), "count": 1, "language": "es", "format": "json",
        })
        resultados = datos.get("results") or []
        if resultados:
            r = resultados[0]
            return {
                "nombre": r["name"],
                "pais": r.get("country", ""),
                "latitud": r["latitude"],
                "longitud": r["longitude"],
                "zona_horaria": r.get("timezone", "auto"),
            }
        palabras = palabras[:-1]
    raise LugarNoEncontrado(nombre)


def clima_actual(lugar, obtener_json=obtener_json_http, unidad="celsius"):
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


def pronostico(lugar, dias=7, obtener_json=obtener_json_http, unidad="celsius"):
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
