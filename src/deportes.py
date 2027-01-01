"""
Deportes sin API key propia: ultimo resultado y proximo partido de un equipo,
tabla de posiciones y partidos de la jornada de una liga.

Fuentes, en orden:
  1. ESPN (site.api.espn.com): resultados, calendario y tablas en vivo.
  2. TheSportsDB con su key publica de pruebas ("123", la publica la propia
     pagina para todos): ultimo y proximo partido si ESPN falla.

Tablas y jornadas: ESPN en vivo; si no responde (desde algunos navegadores su
CDN niega el acceso), la copia web/datos/deportes.json, que se actualiza dos
veces al dia (src/actualizar_deportes.py).

Los equipos salen de web/datos/equipos.json (data/generar_equipos.py), porque
ESPN no deja pedir su lista desde el navegador. web/deportes.js es la copia
en JavaScript.
"""

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import clima

ESPN = "https://site.api.espn.com/apis/site/v2/sports"
ESPN_TABLAS = "https://site.api.espn.com/apis/v2/sports"
TSDB = "https://www.thesportsdb.com/api/v1/json/123"
RUTA_EQUIPOS = Path(__file__).resolve().parent.parent / "web" / "datos" / "equipos.json"
# Copia de tablas y jornadas (src/actualizar_deportes.py), por si ESPN no responde
RUTA_COPIA = Path(__file__).resolve().parent.parent / "web" / "datos" / "deportes.json"
FILAS_TABLA = 5
GRUPOS_TABLA = 2
PARTIDOS_JORNADA = 8

# Ligas en orden de prioridad (si dos equipos se llaman igual gana la primera).
# alias: formas de nombrar la liga; con_equipos=False: torneo sin equipos propios.
LIGAS = {
    "esp.1": {"deporte": "soccer", "nombre": "LaLiga", "alias": ["laliga", "la liga", "liga espanola", "liga de espana", "futbol espanol"]},
    "eng.1": {"deporte": "soccer", "nombre": "Premier League", "alias": ["premier", "premier league", "liga inglesa", "futbol ingles"]},
    "ita.1": {"deporte": "soccer", "nombre": "Serie A", "alias": ["serie a", "liga italiana", "calcio", "futbol italiano"]},
    "ger.1": {"deporte": "soccer", "nombre": "Bundesliga", "alias": ["bundesliga", "liga alemana", "futbol aleman"]},
    "fra.1": {"deporte": "soccer", "nombre": "Ligue 1", "alias": ["ligue 1", "liga francesa", "futbol frances"]},
    "ecu.1": {"deporte": "soccer", "nombre": "LigaPro Ecuador", "alias": ["ligapro", "liga pro", "liga ecuatoriana", "futbol ecuatoriano", "serie a de ecuador"]},
    "col.1": {"deporte": "soccer", "nombre": "Liga BetPlay", "alias": ["liga colombiana", "betplay", "liga betplay", "futbol colombiano"]},
    "arg.1": {"deporte": "soccer", "nombre": "Liga Profesional Argentina", "alias": ["liga argentina", "futbol argentino", "liga profesional argentina"]},
    "mex.1": {"deporte": "soccer", "nombre": "Liga MX", "alias": ["liga mx", "la liga mx", "liga mexicana", "futbol mexicano"]},
    "bra.1": {"deporte": "soccer", "nombre": "Brasileirão", "alias": ["brasileirao", "liga brasilena", "futbol brasileno"]},
    "per.1": {"deporte": "soccer", "nombre": "Liga 1 Perú", "alias": ["liga peruana", "futbol peruano", "liga 1 peru"]},
    "chi.1": {"deporte": "soccer", "nombre": "Primera División de Chile", "alias": ["liga chilena", "futbol chileno"]},
    "por.1": {"deporte": "soccer", "nombre": "Primeira Liga", "alias": ["liga portuguesa", "primeira liga", "futbol portugues"]},
    "ned.1": {"deporte": "soccer", "nombre": "Eredivisie", "alias": ["eredivisie", "liga holandesa", "liga neerlandesa"]},
    "usa.1": {"deporte": "soccer", "nombre": "MLS", "alias": ["mls", "liga estadounidense de futbol"]},
    "uefa.champions": {"deporte": "soccer", "nombre": "Champions League", "con_equipos": False,
                       "alias": ["champions", "champions league", "liga de campeones"]},
    "conmebol.libertadores": {"deporte": "soccer", "nombre": "Copa Libertadores", "con_equipos": False,
                              "alias": ["libertadores", "copa libertadores"]},
    "nba": {"deporte": "basketball", "nombre": "NBA", "alias": ["nba", "basquet", "baloncesto"]},
    "nfl": {"deporte": "football", "nombre": "NFL", "alias": ["nfl", "futbol americano"]},
    "mlb": {"deporte": "baseball", "nombre": "MLB", "alias": ["mlb", "beisbol", "grandes ligas"]},
}

# Otras formas de llamar a un equipo -> su nombre en equipos.json
ALIAS_EQUIPOS = {
    "barca": "Barcelona", "fc barcelona": "Barcelona", "atleti": "Atlético Madrid",
    "el real madrid": "Real Madrid", "merengues": "Real Madrid", "man united": "Manchester United",
    "man utd": "Manchester United", "man city": "Manchester City", "psg": "Paris Saint-Germain",
    "juve": "Juventus", "inter de milan": "Internazionale", "inter": "Internazionale",
    "bayern": "Bayern Munich", "bayern munich": "Bayern Munich", "ldu quito": "Liga de Quito",
    "boca": "Boca Juniors", "river": "River Plate", "idv": "Independiente del Valle",
    "barcelona de guayaquil": "Barcelona SC", "barcelona sc": "Barcelona SC", "bsc": "Barcelona SC",
    # Con articulo ("a que hora juega el madrid", "contra quien juega el city")
    "el madrid": "Real Madrid", "al madrid": "Real Madrid", "del madrid": "Real Madrid",
    "el city": "Manchester City", "al city": "Manchester City", "del city": "Manchester City",
    "el united": "Manchester United", "al united": "Manchester United", "del united": "Manchester United",
}
# Nombres cortos que tambien son palabras comunes: no bastan solos para elegir equipo
NOMBRES_GENERICOS = {
    "liga", "real", "club", "deportivo", "nacional", "universidad", "independiente", "america",
    "union", "sporting", "atletico", "city", "united", "central", "sol", "ca", "fc", "sc",
    "cultural", "aurora", "mineiro", "racing", "internacional", "san", "santos", "the",
    # "Como" (Serie A) es tambien la palabra "como": "la champions como va"
    "como",
}

PALABRAS_TABLA = {"tabla", "posiciones", "posicion", "clasificacion", "puesto", "lider", "lideres", "standings",
                  "primero", "primeros", "lidera", "punta"}

# Nombres de grupos y conferencias que ESPN manda en ingles
GRUPOS_ES = [("Eastern Conference", "Conferencia Este"), ("Western Conference", "Conferencia Oeste"),
             ("American Football Conference", "AFC"), ("National Football Conference", "NFC"),
             ("American League", "Liga Americana"), ("National League", "Liga Nacional"), ("Group", "Grupo")]

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

AYUDA = ("Pregúntame por un equipo ('cómo quedó el Barcelona', 'cuándo juega Liga de Quito'), "
         "por una tabla ('tabla de LaLiga') o por los partidos de una liga ('resultados de la Premier'). "
         "Conozco " + ", ".join(info["nombre"] for info in LIGAS.values()) + ".")


def normalizar(texto):
    """Minusculas, sin tildes ni signos: 'Atlético-Madrid' -> 'atletico madrid'."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def _contiene(texto_norm, nombre_norm):
    return bool(nombre_norm) and f" {nombre_norm} " in f" {texto_norm} "


# ---------------------------------------------------------------- equipos

_equipos = None


def cargar_equipos(ruta=RUTA_EQUIPOS):
    global _equipos
    if _equipos is None:
        _equipos = json.loads(Path(ruta).read_text(encoding="utf-8"))
    return _equipos


def _indice_nombres(equipos):
    """[(nombre normalizado, equipo)] con nombres, nombres cortos y alias."""
    por_nombre = {}
    for e in equipos:
        por_nombre.setdefault(e[2], e)  # el primero (liga de mas prioridad) gana
    indice = []
    for e in equipos:
        for nombre in {e[2], e[3]}:
            n = normalizar(nombre)
            if len(n) > 2 and n not in NOMBRES_GENERICOS:
                indice.append((n, e))
    for alias, nombre in ALIAS_EQUIPOS.items():
        if nombre in por_nombre:
            indice.append((normalizar(alias), por_nombre[nombre]))
    return indice


def buscar_equipo(texto, equipos):
    """El equipo nombrado en el texto; gana el nombre mas largo y luego la liga de mas prioridad."""
    t = normalizar(texto)
    orden = list(LIGAS)
    mejor = None
    for nombre, e in _indice_nombres(equipos):
        if _contiene(t, nombre):
            clave = (len(nombre), -orden.index(e[0]))
            if mejor is None or clave > mejor[0]:
                mejor = (clave, e)
    return mejor[1] if mejor else None


def buscar_liga(texto):
    """La liga nombrada en el texto (gana el alias mas largo)."""
    t = normalizar(texto)
    mejor = None
    for liga, info in LIGAS.items():
        for alias in info["alias"]:
            if _contiene(t, alias) and (mejor is None or len(alias) > mejor[0]):
                mejor = (len(alias), liga)
    return mejor[1] if mejor else None


def cargar_copia(ruta=RUTA_COPIA):
    """La copia de tablas y jornadas, o None si no existe."""
    ruta = Path(ruta)
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def _con_copia(clave, pedir, copia):
    """
    (datos, fecha de la copia o None). Primero ESPN en vivo; si falla, la copia.
    copia: funcion sin argumentos que devuelve el contenido de deportes.json.
    """
    try:
        return pedir(), None
    except clima.ERRORES_DE_RED + (KeyError,) as error:
        contenido = copia() if copia else None
        datos = (contenido or {}).get("ligas", {}).get(clave)
        if datos is None:
            raise error
        return datos, contenido["actualizado"]


def _fuente(fecha_copia):
    if not fecha_copia:
        return "Fuente: ESPN."
    a, m, d = fecha_copia[:10].split("-")
    return f"Fuente: copia de ESPN del {d}/{m}/{a} (ESPN no respondió ahora)."


# ------------------------------------------------------------------ fechas

def leer_fecha(iso):
    """'2027-01-02T20:00Z' o '2027-01-02T20:00:00' (UTC) -> datetime con zona."""
    iso = iso.strip().replace("Z", "+00:00").replace(" ", "T")
    if len(iso) == 10:
        iso += "T00:00"
    fecha = datetime.fromisoformat(iso)
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=timezone.utc)


def texto_fecha(fecha, zona=None, con_hora=True):
    """'sáb 2 ene 15:00' en la zona pedida (UTC si no hay, y lo dice)."""
    local = fecha.astimezone(ZoneInfo(zona) if zona else timezone.utc)
    texto = f"{DIAS[local.weekday()]} {local.day} {MESES[local.month - 1]}"
    if con_hora:
        texto += f" {local.hour:02d}:{local.minute:02d}"
    return texto + ("" if zona or not con_hora else " (UTC)")


# ------------------------------------------------------------------- ESPN

def _marcador(competidor):
    """El marcador viene como texto en la jornada y como objeto en el calendario."""
    m = competidor.get("score")
    if isinstance(m, dict):
        m = m.get("displayValue")
    return None if m in (None, "") else str(m)


def _partido_espn(evento):
    comp = evento["competitions"][0]
    equipos = {c.get("homeAway"): c for c in comp["competitors"]}
    local, visita = equipos.get("home"), equipos.get("away")
    if not local or not visita:
        local, visita = comp["competitors"][0], comp["competitors"][1]
    estado = (comp.get("status") or evento.get("status") or {}).get("type", {})
    return {
        "fecha": leer_fecha(evento["date"]),
        "local": local["team"]["displayName"], "visita": visita["team"]["displayName"],
        "goles_local": _marcador(local), "goles_visita": _marcador(visita),
        "estado": estado.get("state", "pre"),  # pre, in, post
        "detalle": estado.get("shortDetail") or "",
    }


def _partidos_equipo_espn(equipo, obtener_json):
    liga, id_equipo = equipo[0], equipo[1]
    deporte = LIGAS[liga]["deporte"]
    url = f"{ESPN}/{deporte}/{liga}/teams/{id_equipo}/schedule"
    partidos = [_partido_espn(e) for e in obtener_json(url, {}).get("events", [])]
    if deporte == "soccer":
        # En futbol el calendario solo trae lo jugado; lo que viene esta en fixture
        try:
            partidos += [_partido_espn(e) for e in obtener_json(url, {"fixture": "true"}).get("events", [])]
        except clima.ERRORES_DE_RED:
            pass
    return sorted(partidos, key=lambda p: p["fecha"])


def _partido_tsdb(e):
    instante = e.get("strTimestamp") or (e.get("dateEvent") or "") + ("T" + e["strTime"] if e.get("strTime") else "")
    jugado = e.get("intHomeScore") not in (None, "")
    return {
        "fecha": leer_fecha(instante), "local": e.get("strHomeTeam") or "", "visita": e.get("strAwayTeam") or "",
        "goles_local": e.get("intHomeScore") if jugado else None,
        "goles_visita": e.get("intAwayScore") if jugado else None,
        "estado": "post" if jugado else "pre", "detalle": "",
    }


def _partidos_equipo_tsdb(nombre, obtener_json):
    equipos = obtener_json(f"{TSDB}/searchteams.php", {"t": nombre}).get("teams") or []
    if not equipos:
        return []
    id_equipo = equipos[0]["idTeam"]
    pasados = obtener_json(f"{TSDB}/eventslast.php", {"id": id_equipo}).get("results") or []
    futuros = obtener_json(f"{TSDB}/eventsnext.php", {"id": id_equipo}).get("events") or []
    return sorted((_partido_tsdb(e) for e in pasados + futuros), key=lambda p: p["fecha"])


def _partidos_equipo_copia(equipo, contenido):
    """Partidos del equipo en el calendario de su liga guardado en la copia."""
    datos = (contenido or {}).get("ligas", {}).get(f"{equipo[0]}/calendario")
    if datos is None:
        return None
    partidos = [_partido_espn(e) for e in datos.get("events", [])]
    return [p for p in partidos if equipo[2] in (p["local"], p["visita"])]


def partidos_equipo(equipo, obtener_json, copia=None):
    """
    (partidos, fuente). ESPN primero; si falla o no trae nada, TheSportsDB; si
    tambien falla, el calendario de la liga en la copia (copia: funcion sin argumentos).
    """
    error = None
    try:
        partidos = _partidos_equipo_espn(equipo, obtener_json)
        if partidos:
            return partidos, "ESPN"
    except clima.ERRORES_DE_RED + (KeyError, IndexError) as e:
        error = e
    try:
        partidos = _partidos_equipo_tsdb(equipo[2], obtener_json)
        if partidos:
            return partidos, "TheSportsDB"
    except clima.ERRORES_DE_RED + (KeyError,) as e:
        error = error or e
    contenido = copia() if copia else None
    partidos = _partidos_equipo_copia(equipo, contenido)
    if partidos is not None:
        return partidos, _fuente(contenido["actualizado"])[len("Fuente: "):-1]
    if error:
        raise error
    return [], "TheSportsDB"


# -------------------------------------------------------------- respuestas

def texto_partido(p):
    # Antes de empezar ESPN manda marcador 0: no se muestra
    if p["estado"] == "pre" or p["goles_local"] is None:
        return f"{p['local']} vs {p['visita']}"
    return f"{p['local']} {p['goles_local']}-{p['goles_visita']} {p['visita']}"


def _ganador(p):
    try:
        gl, gv = float(p["goles_local"]), float(p["goles_visita"])
    except (TypeError, ValueError):
        return ""
    if gl == gv:
        return "empate"
    return f"ganó {p['local'] if gl > gv else p['visita']}"


def enlace_tabla(liga):
    deporte = LIGAS[liga]["deporte"]
    if deporte == "soccer":
        return f"https://www.espn.com/soccer/standings/_/league/{liga}"
    return f"https://www.espn.com/{liga}/standings"


def enlace_equipo(equipo):
    liga, id_equipo = equipo[0], equipo[1]
    if LIGAS[liga]["deporte"] == "soccer":
        return f"https://www.espn.com/soccer/team/_/id/{id_equipo}"
    return f"https://www.espn.com/{liga}/team/_/id/{id_equipo}"


def responder_equipo(equipo, obtener_json, zona, copia=None):
    partidos, fuente = partidos_equipo(equipo, obtener_json, copia)
    if not partidos:
        return f"No encontré partidos recientes ni próximos de {equipo[2]}.", []
    lineas = [f"{equipo[2]} ({LIGAS[equipo[0]]['nombre']}):"]
    en_juego = [p for p in partidos if p["estado"] == "in"]
    jugados = [p for p in partidos if p["estado"] == "post"]
    proximos = [p for p in partidos if p["estado"] == "pre"]
    if en_juego:
        p = en_juego[0]
        lineas.append(f"En juego ahora: {texto_partido(p)} ({p['detalle'] or 'en vivo'}).")
    if jugados:
        p = jugados[-1]
        ganador = _ganador(p)
        lineas.append(f"Último partido ({texto_fecha(p['fecha'], zona, con_hora=False)}): "
                      f"{texto_partido(p)}" + (f", {ganador}." if ganador else "."))
    if proximos:
        p = proximos[0]
        lineas.append(f"Próximo: {texto_partido(p)}, {texto_fecha(p['fecha'], zona)}.")
    lineas.append(f"Fuente: {fuente}.")
    return "\n".join(lineas), [(f"{equipo[2]} en ESPN", enlace_equipo(equipo))]


def _estadisticas(entrada):
    return {s.get("name"): s for s in entrada.get("stats", [])}


def _valor(stats, nombre):
    s = stats.get(nombre) or {}
    if "value" in s and s["value"] is not None:
        return s["value"]
    try:
        return float(str(s.get("displayValue", "")).replace("+", ""))
    except ValueError:
        return None


def nombre_grupo(nombre):
    for ingles, espanol in GRUPOS_ES:
        nombre = nombre.replace(ingles, espanol)
    return nombre


def responder_tabla(liga, obtener_json, resaltar=None, copia=None):
    """Tabla de posiciones (los primeros de cada grupo); resaltar: nombre de un equipo."""
    info = LIGAS[liga]
    datos, fecha_copia = _con_copia(
        f"{liga}/tabla", lambda: obtener_json(f"{ESPN_TABLAS}/{info['deporte']}/{liga}/standings", {}), copia)
    grupos = datos.get("children") or [datos]
    lineas = [f"Tabla de {info['nombre']}:"]
    posicion_resaltada = None
    # Se recorren todos los grupos (para hallar al equipo), pero solo se muestran los primeros
    for numero, grupo in enumerate(grupos):
        mostrar = numero < GRUPOS_TABLA
        entradas = (grupo.get("standings") or {}).get("entries") or []
        if not entradas:
            continue

        def orden(e):
            st = _estadisticas(e)
            puesto = _valor(st, "rank") or _valor(st, "playoffSeed")
            return (puesto if puesto is not None else 999, -(_valor(st, "winPercent") or 0))

        entradas = sorted(entradas, key=orden)
        grupo_es = nombre_grupo(grupo.get("name", "")) if len(grupos) > 1 else ""
        if grupo_es and mostrar:
            lineas.append(f"{grupo_es}:")
        for i, e in enumerate(entradas, 1):
            st = _estadisticas(e)
            nombre = e["team"]["displayName"]
            if info["deporte"] == "soccer":
                puntos, jugados = _valor(st, "points"), _valor(st, "gamesPlayed")
                fila = f"{i}. {nombre}, {int(puntos or 0)} pts ({int(jugados or 0)} PJ)"
            else:
                fila = f"{i}. {nombre}, {int(_valor(st, 'wins') or 0)}-{int(_valor(st, 'losses') or 0)}"
            if resaltar and nombre == resaltar:
                posicion_resaltada = (i, fila, grupo_es, mostrar)
            if i <= FILAS_TABLA and mostrar:
                lineas.append(fila)
    if len(lineas) == 1:
        return f"No encontré la tabla de {info['nombre']} ahora (puede estar fuera de temporada).", \
               [(f"Tabla de {info['nombre']} en ESPN", enlace_tabla(liga))]
    if resaltar:
        if posicion_resaltada:
            puesto, fila, grupo_es, mostrado = posicion_resaltada
            lineas.insert(1, f"{resaltar} va en el puesto {puesto}" + (f" ({grupo_es})." if grupo_es else "."))
            if puesto > FILAS_TABLA or not mostrado:
                lineas.append(f"... {fila}")
        else:
            lineas.insert(1, f"{resaltar} no aparece en esta tabla.")
    lineas.append(_fuente(fecha_copia))
    return "\n".join(lineas), [(f"Tabla de {info['nombre']} en ESPN", enlace_tabla(liga))]


def responder_jornada(liga, obtener_json, zona, copia=None):
    info = LIGAS[liga]
    datos, fecha_copia = _con_copia(
        f"{liga}/jornada", lambda: obtener_json(f"{ESPN}/{info['deporte']}/{liga}/scoreboard", {}), copia)
    eventos = datos.get("events", [])
    if not eventos:
        return f"No hay partidos de {info['nombre']} en esta jornada.", \
               [(f"Tabla de {info['nombre']} en ESPN", enlace_tabla(liga))]
    partidos = sorted((_partido_espn(e) for e in eventos), key=lambda p: p["fecha"])
    lineas = [f"Partidos de {info['nombre']}:"]
    for p in partidos[:PARTIDOS_JORNADA]:
        if p["estado"] == "post":
            lineas.append(f"- {texto_partido(p)} (final)")
        elif p["estado"] == "in":
            lineas.append(f"- {texto_partido(p)} ({p['detalle'] or 'en vivo'})")
        else:
            lineas.append(f"- {texto_partido(p)}, {texto_fecha(p['fecha'], zona)}")
    lineas.append(_fuente(fecha_copia))
    return "\n".join(lineas), [(f"Tabla de {info['nombre']} en ESPN", enlace_tabla(liga))]


def responder(texto, obtener_json, equipos=None, zona=None, copia=cargar_copia):
    """Devuelve (respuesta, enlaces) con enlaces = [(etiqueta, url)]."""
    equipos = cargar_equipos() if equipos is None else equipos
    palabras = set(normalizar(texto).split())
    equipo = buscar_equipo(texto, equipos)
    liga = buscar_liga(texto)
    if palabras & PALABRAS_TABLA:
        if liga:
            return responder_tabla(liga, obtener_json, copia=copia)
        if equipo:
            return responder_tabla(equipo[0], obtener_json, resaltar=equipo[2], copia=copia)
    if equipo:
        return responder_equipo(equipo, obtener_json, zona, copia)
    if liga:
        return responder_jornada(liga, obtener_json, zona, copia)
    return AYUDA, []
