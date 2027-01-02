"""
Vuelos, taxis y transporte publico sin API keys.

En vez de consultar APIs de pago, el asistente arma enlaces con la ruta ya
puesta a servicios que cualquiera puede abrir:
  - Google Flights y Skyscanner (vuelos, con codigos IATA y fecha)
  - Uber (enlace universal documentado: abre la app con origen y destino
    y muestra el precio antes de pedir)
  - Google Maps (rutas en carro o transporte publico y busquedas cercanas)

Las paradas cercanas se listan en el chat con OpenStreetMap (Overpass API).
Hay tres servidores Overpass: si uno no responde se usa el siguiente, y si
ninguno responde queda el enlace de Google Maps.

El aeropuerto mas cercano sale de web/datos/aeropuertos.json (OurAirports,
dominio publico), generado con data/generar_aeropuertos.py.
"""

import json
import math
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

import clima
from clima import URL_NOMINATIM
from extraer import es_sitio_local, extraer_dia, extraer_ruta, pide_ubicacion, ruta_local
from features import normalizar

RUTA_AEROPUERTOS = Path(__file__).resolve().parent.parent / "web" / "datos" / "aeropuertos.json"
# Para buscar vuelos: si no hay aeropuerto a menos de KM_PROPIO (el de la
# ciudad), un aeropuerto grande hasta KM_PREFERIR_GRANDE gana a uno mediano
# mas cercano, porque tiene mas rutas. Cuenca usa su aeropuerto (2 km), no
# Guayaquil (128 km).
KM_PROPIO = 30
KM_PREFERIR_GRANDE = 150
RADIO_TIERRA_KM = 6371.0

PALABRAS_VUELO = {"vuelo", "vuelos", "volar", "avion", "pasaje", "pasajes", "boleto", "boletos"}
# Servidores publicos de Overpass (OpenStreetMap), en orden de preferencia
URLS_OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
# Las paradas se piden primero a Nominatim, que responde en menos de un segundo; Overpass
# es mas completo pero a ratos tarda o falla (504), asi que va de respaldo y una sola vuelta
VUELTAS_OVERPASS = 1
AMPLIAR_RADIO = 3
PARADAS_MAXIMAS = 5
ENLACES_PARADAS = 3  # cuantas paradas llevan boton a Google Maps

# Por medio: frases que Nominatim entiende (en ingles) y tipos de OpenStreetMap que se aceptan
TIPOS_BUS = ["bus_stop", "bus_station"]
TIPOS_TREN = ["station", "halt", "tram_stop", "subway_entrance", "stop"]
FRASES_MEDIO = {
    "estaciones de metro": (["metro station"], ["station", "subway_entrance"]),
    "estaciones de tren": (["train station"], ["station", "halt"]),
    "paradas de tranvía": (["tram stop"], ["tram_stop"]),
    "paradas de bus": (["bus stop"], TIPOS_BUS),
    "paradas de transporte público": (["bus stop", "metro station"], TIPOS_BUS + TIPOS_TREN),
}
# Palabras del medio -> (que buscar en Google Maps, radio en metros, filtros de Overpass)
MEDIOS = [
    ({"metro", "subte", "subterraneo"}, "estaciones de metro", 1500,
     ['nwr["station"="subway"]', 'nwr["railway"="station"]["subway"="yes"]']),
    ({"tren", "trenes"}, "estaciones de tren", 3000,
     ['nwr["railway"="station"]', 'nwr["railway"="halt"]']),
    ({"tranvia"}, "paradas de tranvía", 1000, ['nwr["railway"="tram_stop"]']),
    ({"bus", "buses", "autobus", "colectivo", "micro", "omnibus"}, "paradas de bus", 600,
     ['nwr["highway"="bus_stop"]', 'nwr["amenity"="bus_station"]']),
]
MEDIO_GENERAL = (set(), "paradas de transporte público", 800,
                 ['nwr["highway"="bus_stop"]', 'nwr["amenity"="bus_station"]',
                  'nwr["railway"~"^(station|halt|tram_stop)$"]'])
OTRAS_APPS = ("DiDi, Cabify o inDrive no permiten abrir la ruta desde otra página: "
              "ábrelas y escribe el destino allí.")


class FaltaDato(Exception):
    """Falta el origen o el destino y no se puede adivinar: se pide al usuario."""


# --------------------------------------------------------------- aeropuertos

@lru_cache(maxsize=1)
def cargar_aeropuertos(ruta=RUTA_AEROPUERTOS):
    """Lista de [iata, nombre, ciudad, pais, latitud, longitud, grande]."""
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


# OurAirports da los nombres en ingles: el tipo se pasa al espanol
TIPOS_AEROPUERTO = [("International Airport", "Aeropuerto Internacional"), ("Regional Airport", "Aeropuerto Regional"),
                    ("National Airport", "Aeropuerto Nacional"), ("Domestic Airport", "Aeropuerto Nacional"),
                    ("Municipal Airport", "Aeropuerto Municipal"), ("Air Base", "Base Aérea"), ("Airport", "Aeropuerto")]


def nombre_aeropuerto(nombre):
    """'Mariscal Sucre International Airport' -> 'Aeropuerto Internacional Mariscal Sucre'."""
    for ingles, espanol in TIPOS_AEROPUERTO:
        if nombre.endswith(" " + ingles):
            return f"{espanol} {nombre[:-len(ingles) - 1]}"
    return nombre


def distancia_km(lat1, lon1, lat2, lon2):
    """Distancia en linea recta (formula del haversine)."""
    f1, f2 = math.radians(lat1), math.radians(lat2)
    df, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
    return 2 * RADIO_TIERRA_KM * math.asin(math.sqrt(a))


def aeropuerto_cercano(latitud, longitud, preferir_grande=True, aeropuertos=None):
    """
    El aeropuerto mas cercano. Con preferir_grande (para vuelos), si el mas
    cercano esta lejos se prefiere uno grande dentro de KM_PREFERIR_GRANDE.
    """
    aeropuertos = aeropuertos if aeropuertos is not None else cargar_aeropuertos()
    con_distancia = sorted(
        (distancia_km(latitud, longitud, a[4], a[5]), a) for a in aeropuertos)
    d, a = con_distancia[0]
    if preferir_grande and d > KM_PROPIO:
        grandes = [(dg, ag) for dg, ag in con_distancia if ag[6] and dg <= KM_PREFERIR_GRANDE]
        if grandes:
            d, a = grandes[0]
    return {"iata": a[0], "nombre": nombre_aeropuerto(a[1]), "ciudad": a[2], "pais": a[3],
            "latitud": a[4], "longitud": a[5], "distancia": d}


# ------------------------------------------------------------------- enlaces

def enlace_google_flights(origen, destino, fecha=None):
    # Google Flights entiende la busqueda escrita en ingles; hl=es muestra la pagina en espanol
    consulta = f"Flights from {origen} to {destino}" + (f" on {fecha.isoformat()}" if fecha else "")
    return "https://www.google.com/travel/flights?" + urlencode({"q": consulta, "hl": "es"})


def enlace_skyscanner(origen, destino, fecha=None):
    ruta = f"https://www.skyscanner.net/transport/flights/{origen.lower()}/{destino.lower()}/"
    return ruta + (fecha.strftime("%y%m%d") + "/" if fecha else "")


def enlace_uber(origen=None, destino=None):
    """
    Enlace universal de Uber. Sin origen usa la ubicacion del telefono
    (pickup=my_location); sin destino la app lo pide.
    """
    parametros = {"action": "setPickup"}
    if origen:
        parametros.update({"pickup[latitude]": origen["latitud"],
                           "pickup[longitude]": origen["longitud"],
                           "pickup[nickname]": origen["nombre"]})
    else:
        parametros["pickup"] = "my_location"
    if destino:
        parametros.update({"dropoff[latitude]": destino["latitud"],
                           "dropoff[longitude]": destino["longitud"],
                           "dropoff[nickname]": destino["nombre"]})
    return "https://m.uber.com/ul/?" + urlencode(parametros)


def enlace_maps_ruta(destino, origen=None, modo="driving"):
    """Ruta en Google Maps; sin origen, Maps usa la ubicacion del usuario."""
    parametros = {"api": "1"}
    if origen:
        parametros["origin"] = origen
    parametros.update({"destination": destino, "travelmode": modo})
    return "https://www.google.com/maps/dir/?" + urlencode(parametros)


def enlace_maps_buscar(consulta):
    """Busqueda en Google Maps (cerca del usuario si la consulta no dice donde)."""
    return "https://www.google.com/maps/search/?" + urlencode({"api": "1", "query": consulta})


# ---------------------------------------------------------------- respuestas

def _coordenadas(lugar):
    return f"{lugar['latitud']},{lugar['longitud']}"


def _describir_aeropuerto(a):
    return f"{a['nombre']} ({a['iata']})"


def _ubicacion(obtener_ubicacion, falta):
    """Ubicacion del usuario, o FaltaDato con el mensaje si no se puede saber."""
    if obtener_ubicacion is None:
        raise FaltaDato(falta)
    return obtener_ubicacion()


def _par_suelto(texto):
    """'vuelo quito galapagos' -> ('quito', 'galapagos'): dos nombres sin preposicion."""
    piezas = [p.strip("¿?¡!.,;:") for p in texto.split()]
    piezas = [p for p in piezas if p and normalizar(p) not in PALABRAS_VUELO | {"barato", "baratos", "busco", "quiero", "un"}]
    return tuple(piezas) if len(piezas) == 2 and all(p.isalpha() for p in piezas) else (None, None)


def responder_vuelo(texto, obtener_json, hoy, obtener_ubicacion=None, pais=None):
    """Devuelve (respuesta, enlaces) con enlaces = [(etiqueta, url)]."""
    origen_n, destino_n = extraer_ruta(texto)
    palabras = set(normalizar(texto).split())
    # "aeropuerto mas cercano a Cuenca": solo se informa del aeropuerto
    if "aeropuerto" in palabras and not palabras & PALABRAS_VUELO:
        nombre = origen_n or destino_n
        lugar = (clima.geocodificar(nombre, obtener_json, pais) if nombre and not pide_ubicacion(texto)
                 else _ubicacion(obtener_ubicacion, "Dime la ciudad, por ejemplo "
                                 "'aeropuerto más cercano a Cuenca'."))
        a = aeropuerto_cercano(lugar["latitud"], lugar["longitud"], preferir_grande=False)
        ciudad = f", en {a['ciudad']}" if a["ciudad"] else ""
        return (f"El aeropuerto más cercano a {lugar['nombre']} es {_describir_aeropuerto(a)}{ciudad}, "
                f"a unos {clima.redondear(a['distancia'])} km en línea recta.",
                [("Cómo llegar (Google Maps)", enlace_maps_ruta(_coordenadas(a)))])

    if not destino_n and not origen_n:
        origen_n, destino_n = _par_suelto(texto)
    if not destino_n:
        raise FaltaDato("¿A dónde quieres volar? Por ejemplo: 'vuelo de Quito a Madrid'.")
    destino = clima.geocodificar(destino_n, obtener_json, pais)
    if origen_n and not pide_ubicacion(texto):
        origen = clima.geocodificar(origen_n, obtener_json, pais)
    else:
        origen = _ubicacion(obtener_ubicacion, "¿Desde dónde sales? Por ejemplo: "
                            f"'vuelo de Quito a {destino['nombre']}'.")
    ao = aeropuerto_cercano(origen["latitud"], origen["longitud"])
    ad = aeropuerto_cercano(destino["latitud"], destino["longitud"])
    if ao["iata"] == ad["iata"]:
        return (f"{origen['nombre']} y {destino['nombre']} usan el mismo aeropuerto, "
                f"{_describir_aeropuerto(ao)}: no hace falta volar.", [])
    # Fecha solo si la frase pide un dia concreto distinto de hoy
    dia = extraer_dia(texto, hoy)
    fecha = hoy + timedelta(days=dia) if dia > 0 else None
    cuando = f" el {fecha.strftime('%d/%m/%Y')}" if fecha else ""
    return (f"Vuelos de {origen['nombre']} a {destino['nombre']}{cuando}: sales de "
            f"{_describir_aeropuerto(ao)} y llegas a {_describir_aeropuerto(ad)}. "
            "No tengo precios ni descuentos en vivo (no hay una fuente gratis y sin key), así que no "
            "invento ofertas: en Google Flights activa 'Seguir precios' y te avisa cuando baje. "
            "Los precios y horarios están en estos buscadores:",
            [("Google Flights", enlace_google_flights(ao["iata"], ad["iata"], fecha)),
             ("Skyscanner", enlace_skyscanner(ao["iata"], ad["iata"], fecha))])


def _sitio_cerca(nombre, origen, obtener_ubicacion, obtener_json):
    """Un sitio de la ciudad cerca del origen o del usuario; None si no hay ubicacion o no aparece."""
    try:
        referencia = origen or _ubicacion(obtener_ubicacion, "")
        return clima.geocodificar_cerca(nombre, referencia, obtener_json)
    except (FaltaDato, *clima.ERRORES_DE_RED):
        return None


# Un viaje en taxi mas largo que esto casi siempre es un nombre confundido: "de la Carolina al
# Quicentro" son dos sitios de Quito, no Carolina del Norte
KM_TAXI_MAXIMO = 300
DESTINOS_PROPIOS = {"casa", "mi casa", "trabajo", "mi trabajo", "mi oficina"}


def _corregir_lejanos(origen, origen_n, destino, destino_n, obtener_ubicacion, obtener_json):
    """Si el viaje sale absurdamente largo, usa los sitios con esos nombres cerca de la persona (si existen)."""
    if not destino or obtener_ubicacion is None:
        return origen, destino
    if origen and distancia_km(origen["latitud"], origen["longitud"],
                               destino["latitud"], destino["longitud"]) <= KM_TAXI_MAXIMO:
        return origen, destino
    try:
        usuario = obtener_ubicacion()
        if not origen and distancia_km(usuario["latitud"], usuario["longitud"],
                                       destino["latitud"], destino["longitud"]) <= KM_TAXI_MAXIMO:
            return origen, destino
        cerca_destino = clima.geocodificar_cerca(destino_n, usuario, obtener_json)
        cerca_origen = clima.geocodificar_cerca(origen_n, usuario, obtener_json) if origen else None
    except clima.ERRORES_DE_RED:
        return origen, destino
    # Solo si aparecen todos: mezclar uno cercano con uno lejano no arregla nada
    if cerca_destino and (cerca_origen or not origen):
        return cerca_origen, cerca_destino
    return origen, destino


def responder_taxi(texto, obtener_json, hoy, obtener_ubicacion=None, pais=None):
    origen_n, destino_n = ruta_local(texto)
    if destino_n and normalizar(destino_n) in DESTINOS_PROPIOS:
        # Orbi no sabe (ni guarda) donde vive la persona; Uber si tiene sus sitios guardados
        return (f"No sé dónde queda tu {normalizar(destino_n).split()[-1]} porque no guardo direcciones: abre Uber y elige "
                "tu sitio guardado o escribe la dirección. " + OTRAS_APPS, [("Pedir en Uber", enlace_uber())])
    origen = (clima.geocodificar(origen_n, obtener_json, pais)
              if origen_n and not pide_ubicacion(texto) else None)
    destino = None
    if destino_n and "aeropuerto" in normalizar(destino_n).split():
        # "taxi al aeropuerto": el mas cercano al origen (o al usuario)
        referencia = origen or _ubicacion(obtener_ubicacion, "¿Desde qué ciudad? Por ejemplo: "
                                          "'taxi de Quito al aeropuerto'.")
        a = aeropuerto_cercano(referencia["latitud"], referencia["longitud"], preferir_grande=False)
        destino = {"nombre": a["nombre"], "latitud": a["latitud"], "longitud": a["longitud"]}
    elif destino_n and es_sitio_local(destino_n):
        # "taxi al parque la Carolina": se busca cerca, no en todo el mundo
        destino = _sitio_cerca(destino_n, origen, obtener_ubicacion, obtener_json)
    elif destino_n:
        try:
            destino = clima.geocodificar(destino_n, obtener_json, pais)
        except clima.LugarNoEncontrado:
            destino = None  # Google Maps puede encontrar direcciones que el geocodificador no
    origen, destino = _corregir_lejanos(origen, origen_n, destino, destino_n, obtener_ubicacion, obtener_json)

    desde = f" desde {origen['nombre']}" if origen else " desde donde estás"
    if destino:
        respuesta = (f"Abre Uber con el viaje{desde} hasta {destino['nombre']} ya cargado: "
                     "la app te muestra el precio y el tiempo antes de confirmar.")
        if origen:
            km = distancia_km(origen["latitud"], origen["longitud"],
                              destino["latitud"], destino["longitud"])
            respuesta += f" Son unos {clima.redondear(km)} km en línea recta."
    elif destino_n:
        respuesta = (f"No encontré '{destino_n}' en el mapa abierto: abre Uber y escribe el destino en la app. "
                     "Google Maps suele encontrarlo aunque tenga un error de escritura.")
    else:
        respuesta = "Abre Uber (usa tu ubicación como origen) y escribe el destino en la app."
    enlaces = [("Pedir en Uber", enlace_uber(origen, destino))]
    if destino or destino_n:
        hasta = _coordenadas(destino) if destino else destino_n
        enlaces.append(("Ver la ruta (Google Maps)",
                        enlace_maps_ruta(hasta, _coordenadas(origen) if origen else None)))
    return respuesta + " " + OTRAS_APPS, enlaces


def sitios_nominatim(latitud, longitud, radios, frases, tipos, obtener_json, suficientes=1, maximo=PARADAS_MAXIMAS):
    """
    Sitios de un tipo cerca de un punto, con Nominatim (OpenStreetMap). Prueba cada radio
    (metros) hasta juntar 'suficientes'. tipos=None acepta todo (busqueda por nombre).
    Lista de {nombre, latitud, longitud, distancia (m)}, del mas cercano al mas lejano.
    """
    encontrados = []
    for radio in radios:
        # Un grado de latitud son unos 111 km; el de longitud se encoge lejos del ecuador
        dlat = radio / 111000
        dlon = dlat / max(math.cos(math.radians(latitud)), 0.01)
        encontrados = []
        for frase in frases:
            for r in obtener_json(URL_NOMINATIM, {
                    "q": frase, "format": "jsonv2", "limit": 40, "accept-language": "es", "bounded": 1,
                    "viewbox": f"{longitud - dlon:.5f},{latitud + dlat:.5f},{longitud + dlon:.5f},{latitud - dlat:.5f}"}):
                if tipos and r.get("type") not in tipos:
                    continue
                lat, lon = float(r["lat"]), float(r["lon"])
                metros = distancia_km(latitud, longitud, lat, lon) * 1000
                if metros <= radio:  # el recuadro tiene esquinas mas lejanas que el radio
                    encontrados.append({"nombre": r.get("name") or "", "latitud": lat, "longitud": lon,
                                        "distancia": metros})
        if len(encontrados) >= suficientes:
            break
    return _sin_repetir(encontrados, maximo)


def _sin_repetir(sitios, maximo):
    """Por distancia y sin nombres repetidos (una parada a cada lado de la calle cuenta una vez)."""
    vistos, unicos = set(), []
    for sitio in sorted(sitios, key=lambda s: s["distancia"]):
        clave = normalizar(sitio["nombre"])  # sin tildes: "Benalcázar" y "Benalcazár" son la misma parada
        if clave in vistos and sitio["nombre"] not in ("", SIN_NOMBRE):
            continue
        vistos.add(clave)
        unicos.append(sitio)
    return unicos[:maximo]


SIN_NOMBRE = "Parada sin nombre"


def consulta_overpass(latitud, longitud, radio, filtros):
    """Consulta Overpass QL: elementos con esos filtros dentro del radio."""
    partes = "".join(f"{f}(around:{radio},{latitud},{longitud});" for f in filtros)
    return f"[out:json][timeout:15];({partes});out center 80;"


def paradas_cercanas(latitud, longitud, radio, filtros, obtener_json, busqueda=None):
    """
    Las paradas mas cercanas segun OpenStreetMap: primero con Nominatim y, si
    falla, probando cada servidor de Overpass. Lista de {nombre, latitud, longitud, distancia (m)}; las paradas
    con el mismo nombre (una a cada lado de la calle) cuentan una vez.
    """
    if busqueda in FRASES_MEDIO:
        frases, tipos = FRASES_MEDIO[busqueda]
        try:
            # Si no hay ninguna en el radio normal se mira mas lejos: se muestra la distancia
            sitios = sitios_nominatim(latitud, longitud, [radio, radio * AMPLIAR_RADIO], frases, tipos, obtener_json)
            return [{**s, "nombre": s["nombre"] or SIN_NOMBRE} for s in sitios]
        except clima.ERRORES_DE_RED + (KeyError, TypeError):
            pass
    return _paradas_overpass(latitud, longitud, radio, filtros, obtener_json)


def _paradas_overpass(latitud, longitud, radio, filtros, obtener_json):
    consulta = consulta_overpass(latitud, longitud, radio, filtros)
    datos = clima.con_alternativas(
        [lambda url=url: obtener_json(url, {"data": consulta})
         for url in URLS_OVERPASS * VUELTAS_OVERPASS])
    paradas = []
    for e in datos.get("elements", []):
        # Nodos traen lat/lon; vias y relaciones traen el centro
        lat, lon = e.get("lat", e.get("center", {}).get("lat")), e.get("lon", e.get("center", {}).get("lon"))
        if lat is None or lon is None:
            continue
        etiquetas = e.get("tags", {})
        nombre = etiquetas.get("name") or (f"Parada {etiquetas['ref']}" if etiquetas.get("ref") else SIN_NOMBRE)
        paradas.append({"nombre": nombre, "latitud": lat, "longitud": lon,
                        "distancia": distancia_km(latitud, longitud, lat, lon) * 1000})
    return _sin_repetir(paradas, PARADAS_MAXIMAS)


def texto_distancia(metros):
    """'a 120 m' o 'a 1,4 km'."""
    if metros < 1000:
        return f"a {clima.redondear(metros)} m"
    return f"a {clima.redondear(metros / 100) / 10:.1f} km".replace(".", ",")


def responder_transporte(texto, obtener_json=clima.obtener_json_http, hoy=None, obtener_ubicacion=None,
                         pais=None):
    """Ruta en Google Maps, o las paradas cercanas con OpenStreetMap."""
    origen_n, destino_n = ruta_local(texto)
    palabras = set(normalizar(texto).split())
    _, busqueda, radio, filtros = next((m for m in MEDIOS if palabras & m[0]), MEDIO_GENERAL)
    if pide_ubicacion(texto):
        origen_n = None
    if destino_n:
        desde = f" desde {origen_n}" if origen_n else " desde donde estás"
        return (f"Ruta en transporte público{desde} hasta {destino_n} en Google Maps, "
                "con horarios y transbordos:",
                [("Ver la ruta (Google Maps)", enlace_maps_ruta(destino_n, origen_n, "transit"))])

    # Paradas cercanas: hace falta un punto (la ciudad nombrada o el usuario)
    consulta_maps = f"{busqueda} en {origen_n}" if origen_n else busqueda
    enlace_maps = (f"Ver {busqueda} (Google Maps)", enlace_maps_buscar(consulta_maps))
    donde = f"en {origen_n}" if origen_n else "cerca de ti"
    cercanas = f"en {origen_n}" if origen_n else "a ti"
    try:
        lugar = (clima.geocodificar(origen_n, obtener_json, pais) if origen_n
                 else _ubicacion(obtener_ubicacion, ""))
        paradas = paradas_cercanas(lugar["latitud"], lugar["longitud"], radio, filtros, obtener_json, busqueda)
    except (FaltaDato, clima.LugarNoEncontrado, *clima.ERRORES_DE_RED):
        # Sin ubicacion o sin OpenStreetMap, Google Maps sigue sirviendo
        return (f"Estas son las {busqueda} {donde} según Google Maps:", [enlace_maps])
    if not paradas:
        return (f"OpenStreetMap no tiene {busqueda} en los {texto_distancia(radio * AMPLIAR_RADIO).removeprefix('a ')} a la redonda. "
                "Prueba en Google Maps:", [enlace_maps])
    lineas = [f"{busqueda.capitalize()} más cercanas {cercanas} (OpenStreetMap):"]
    lineas += [f"- {p['nombre']}, {texto_distancia(p['distancia'])}" for p in paradas]
    enlaces = [(p["nombre"], enlace_maps_buscar(f"{p['latitud']},{p['longitud']}"))
               for p in paradas[:ENLACES_PARADAS]]
    return "\n".join(lineas), enlaces + [enlace_maps]


# Intencion -> funcion que la responde
RESPONDEDORES = {"vuelo": responder_vuelo, "taxi": responder_taxi,
                 "transporte": responder_transporte}
