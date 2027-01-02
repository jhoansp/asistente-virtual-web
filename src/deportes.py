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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import clima
import corregir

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
    # Mundial: tabla por grupos y partidos; las selecciones van aparte (abajo)
    "fifa.world": {"deporte": "soccer", "nombre": "Mundial", "de": "del Mundial", "con_equipos": False,
                   "alias": ["mundial", "copa del mundo", "copa mundial"]},
    # No es un torneo: agrupa a las selecciones nacionales de equipos.json
    # (sin tabla ni jornada: "solo_equipos")
    "selecciones": {"deporte": "soccer", "nombre": "Selección nacional", "con_equipos": False, "alias": [],
                    "solo_equipos": True},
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
# Torneos donde juega una seleccion segun su confederacion ("todas": los de todos).
# Se piden en espanol (lang=es) para que los rivales salgan como "Países Bajos".
COMPETICIONES_SELECCION = {
    "todas": ["fifa.world", "fifa.friendly"],
    "conmebol": ["fifa.worldq.conmebol", "conmebol.america"],
    "uefa": ["fifa.worldq.uefa", "uefa.nations", "uefa.euro"],
    "concacaf": ["fifa.worldq.concacaf", "concacaf.gold", "concacaf.nations.league"],
    "afc": ["fifa.worldq.afc", "afc.asian.cup"],
    "caf": ["fifa.worldq.caf", "caf.nations"],
    "ofc": ["fifa.worldq.ofc"],
}
# Torneos que se piden en espanol: sus equipos son paises ("Países Bajos", no "Netherlands")
EN_ESPANOL = {"lang": "es", "region": "us"}
# Meses hacia adelante en que se buscan amistosos (ESPN no los pone en el calendario de la seleccion)
MESES_AMISTOSOS = 3
# Nombres de ESPN en espanol que se corrigen
NOMBRES_SELECCION = {"Bolívia": "Bolivia", "Belize": "Belice", "Benin": "Benín", "Bermuda": "Bermudas"}
# Apodos de selecciones -> su nombre en equipos.json
ALIAS_SELECCIONES = {
    "la tri": "Ecuador", "albiceleste": "Argentina", "la albiceleste": "Argentina",
    "canarinha": "Brasil", "la canarinha": "Brasil", "verdeamarela": "Brasil", "la vinotinto": "Venezuela",
    "vinotinto": "Venezuela", "la celeste": "Uruguay", "el tri": "México", "la bicolor": "Perú",
    "la furia roja": "España", "la albirroja": "Paraguay", "la verde": "Bolivia", "los cafeteros": "Colombia",
    "la sele": "Costa Rica",
}
# "la seleccion colombiana", "la seleccion espanola"
GENTILICIOS = {
    "ecuatoriana": "Ecuador", "colombiana": "Colombia", "argentina": "Argentina", "brasilena": "Brasil",
    "peruana": "Perú", "chilena": "Chile", "uruguaya": "Uruguay", "paraguaya": "Paraguay",
    "venezolana": "Venezuela", "boliviana": "Bolivia", "mexicana": "México", "espanola": "España",
    "francesa": "Francia", "alemana": "Alemania", "italiana": "Italia", "inglesa": "Inglaterra",
    "portuguesa": "Portugal", "holandesa": "Países Bajos", "estadounidense": "Estados Unidos",
    "japonesa": "Japón", "marroqui": "Marruecos", "costarricense": "Costa Rica", "panamena": "Panamá",
}
ALIAS_SELECCIONES.update({f"seleccion {g}": pais for g, pais in GENTILICIOS.items()})
# Palabras que piden una seleccion aunque el nombre del pais este en otra parte
PALABRAS_SELECCION = {"seleccion", "selecciones", "tri", "combinado"}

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
         "por una selección ('cuándo juega Ecuador'), "
         "por una tabla ('tabla de LaLiga') o por los partidos de una liga ('resultados de la Premier'). "
         "Conozco " + ", ".join(info["nombre"] for liga, info in LIGAS.items() if liga != "selecciones")
         + " y las selecciones nacionales.")


HISTORIAL = ("Solo tengo resultados recientes, partidos próximos y tablas de la temporada actual; "
             "no tengo el historial de años anteriores.")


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
    # Apodos de selecciones ("la tri"): solo apuntan a selecciones, nunca a clubes
    selecciones = {e[2]: e for e in equipos if e[0] == "selecciones"}
    for alias, nombre in ALIAS_SELECCIONES.items():
        if nombre in selecciones:
            indice.append((normalizar(alias), selecciones[nombre]))
    return indice


def buscar_equipo(texto, equipos):
    """
    El equipo nombrado en el texto; gana el nombre mas largo y luego la liga de
    mas prioridad. Un club gana a una seleccion ("Emelec de Ecuador" es Emelec),
    salvo que se pida la seleccion ("la seleccion de Ecuador", "la tri"). Tampoco
    se toma el pais como seleccion si nombra una liga ("tabla de la liga de
    Espana"), salvo el Mundial ("cuando juega Ecuador en el mundial").
    """
    t = normalizar(texto)
    orden = list(LIGAS)
    club = seleccion = None
    for nombre, e in _indice_nombres(equipos):
        if _contiene(t, nombre):
            clave = (len(nombre), -orden.index(e[0]))
            if e[0] == "selecciones":
                if seleccion is None or clave > seleccion[0]:
                    seleccion = (clave, e, nombre)
            elif club is None or clave > club[0]:
                club = (clave, e)
    if seleccion:
        pedida = set(t.split()) & PALABRAS_SELECCION or normalizar(seleccion[2]) in {
            normalizar(a) for a in ALIAS_SELECCIONES}
        if pedida:
            return seleccion[1]
        liga = buscar_liga(texto)
        if club is None and liga in (None, "fifa.world"):
            return seleccion[1]
    return club[1] if club else None


def sugerir_equipo(texto, equipos, conocidas):
    """
    (lo_escrito, nombre_del_equipo) si el texto trae un equipo mal escrito
    ("emelek" -> Emelec), o None. Solo se miran trozos con alguna palabra que el
    clasificador no conoce, para no "corregir" palabras normales en equipos.
    """
    palabras = normalizar(texto).split()
    candidatos = [(n, e[2], 0) for n, e in _indice_nombres(equipos)]
    for largo in (3, 2, 1):  # primero los trozos largos: "barselona de guayakil"
        for i in range(len(palabras) - largo + 1):
            trozo = palabras[i:i + largo]
            if all(p in conocidas for p in trozo) or len(" ".join(trozo)) < 4:
                continue
            nombre = corregir.mejor(" ".join(trozo), candidatos)
            if nombre:
                return " ".join(trozo), nombre
    return None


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


def _de(info):
    """'de LaLiga', 'del Mundial': para titulos como 'Tabla del Mundial'."""
    return info.get("de") or f"de {info['nombre']}"


def parametros_liga(liga):
    """Parametros extra para pedir una liga a ESPN (el Mundial, en espanol)."""
    return dict(EN_ESPANOL) if liga == "fifa.world" else {}


def _nombre_pais(nombre):
    return NOMBRES_SELECCION.get(nombre, nombre)


def _en_espanol(partidos, equipos=None):
    """
    Nombres de pais corregidos ("Bolívia" -> Bolivia); con la lista de equipos,
    los nombres en ingles de TheSportsDB pasan al espanol ("Brazil" -> Brasil).
    """
    ingles = {e[5]: e[2] for e in equipos or [] if e[0] == "selecciones"}
    for p in partidos:
        for lado in ("local", "visita"):
            p[lado] = _nombre_pais(ingles.get(p[lado], p[lado]))
    return partidos


def _meses_siguientes(hoy, cuantos):
    """['202701', '202702', ...]: este mes y los 'cuantos' siguientes."""
    meses = []
    anio, mes = hoy.year, hoy.month
    for _ in range(cuantos + 1):
        meses.append(f"{anio}{mes:02d}")
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return meses


def _partidos_seleccion_espn(equipo, obtener_json, hoy=None):
    """
    Partidos de una seleccion: ESPN los separa por torneo (Mundial, amistosos,
    eliminatoria, copa continental), asi que se piden todos y se juntan.
    """
    torneos = COMPETICIONES_SELECCION["todas"] + COMPETICIONES_SELECCION.get(equipo[4], [])
    partidos, vistos, error, respondio = [], set(), None, False
    for torneo in torneos:
        url = f"{ESPN}/soccer/{torneo}/teams/{equipo[1]}/schedule"
        try:
            eventos = obtener_json(url, dict(EN_ESPANOL)).get("events", [])
        except clima.ERRORES_DE_RED as e:
            error = e
            continue
        respondio = True
        for evento in eventos:
            p = _partido_espn(evento)
            clave = (p["fecha"], p["local"], p["visita"])
            if clave not in vistos:  # un partido puede salir en dos torneos
                vistos.add(clave)
                partidos.append(p)
    # Amistosos que vienen: estan en la jornada de cada mes, no en el calendario del equipo
    for mes in _meses_siguientes(hoy or date.today(), MESES_AMISTOSOS):
        try:
            datos = obtener_json(f"{ESPN}/soccer/fifa.friendly/scoreboard", {"dates": mes, **EN_ESPANOL})
        except clima.ERRORES_DE_RED:
            continue
        for evento in datos.get("events", []):
            ids = {c.get("team", {}).get("id") for c in evento["competitions"][0]["competitors"]}
            p = _partido_espn(evento)
            clave = (p["fecha"], p["local"], p["visita"])
            if equipo[1] in ids and clave not in vistos:
                vistos.add(clave)
                partidos.append(p)
    if not respondio and error:
        raise error
    return sorted(_en_espanol(partidos), key=lambda p: p["fecha"])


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
    if equipo[0] == "selecciones":
        partidos = _en_espanol(partidos)
    return [p for p in partidos if equipo[2] in (p["local"], p["visita"])]


def partidos_equipo(equipo, obtener_json, copia=None, equipos=None):
    """
    (partidos, fuente). ESPN primero; si falla o no trae nada, TheSportsDB; si
    tambien falla, el calendario de la liga en la copia (copia: funcion sin argumentos).
    Para una seleccion la copia va antes que TheSportsDB (ver abajo).
    equipos: la lista completa, para traducir los rivales que TheSportsDB da en ingles.
    """
    error = None
    es_seleccion = equipo[0] == "selecciones"
    try:
        if es_seleccion:
            partidos = _partidos_seleccion_espn(equipo, obtener_json)
        else:
            partidos = _partidos_equipo_espn(equipo, obtener_json)
        if partidos:
            return partidos, "ESPN"
    except clima.ERRORES_DE_RED + (KeyError, IndexError) as e:
        error = e
    contenido = None
    if es_seleccion and copia:
        # Para selecciones la copia (de hace horas) es mejor que TheSportsDB, que
        # gratis solo da su ultimo partido registrado, a veces de meses atras
        contenido = copia()
        partidos = _partidos_equipo_copia(equipo, contenido)
        if partidos:
            return partidos, _fuente(contenido["actualizado"])[len("Fuente: "):-1]
    try:
        # TheSportsDB busca por el nombre en ingles (las selecciones lo guardan aparte)
        partidos = _partidos_equipo_tsdb(equipo[5] if es_seleccion else equipo[2], obtener_json)
        if es_seleccion:
            partidos = _en_espanol(partidos, equipos or [equipo])
        if partidos:
            return partidos, "TheSportsDB"
    except clima.ERRORES_DE_RED + (KeyError,) as e:
        error = error or e
    if contenido is None:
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


def responder_equipo(equipo, obtener_json, zona, copia=None, equipos=None):
    partidos, fuente = partidos_equipo(equipo, obtener_json, copia, equipos)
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
    elif equipo[0] == "selecciones":
        # Las selecciones juegan pocas veces al ano: se dice en vez de callarlo
        lineas.append("Próximo: todavía no hay partidos anunciados.")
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
        f"{liga}/tabla", lambda: obtener_json(f"{ESPN_TABLAS}/{info['deporte']}/{liga}/standings",
                                              parametros_liga(liga)), copia)
    grupos = datos.get("children") or [datos]
    lineas = [f"Tabla {_de(info)}:"]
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
        return f"No encontré la tabla {_de(info)} ahora (puede estar fuera de temporada).", \
               [(f"Tabla {_de(info)} en ESPN", enlace_tabla(liga))]
    if resaltar:
        if posicion_resaltada:
            puesto, fila, grupo_es, mostrado = posicion_resaltada
            lineas.insert(1, f"{resaltar} va en el puesto {puesto}" + (f" ({grupo_es})." if grupo_es else "."))
            if puesto > FILAS_TABLA or not mostrado:
                lineas.append(f"... {fila}")
        else:
            lineas.insert(1, f"{resaltar} no aparece en esta tabla.")
    lineas.append(_fuente(fecha_copia))
    return "\n".join(lineas), [(f"Tabla {_de(info)} en ESPN", enlace_tabla(liga))]


def responder_jornada(liga, obtener_json, zona, copia=None):
    info = LIGAS[liga]
    datos, fecha_copia = _con_copia(
        f"{liga}/jornada", lambda: obtener_json(f"{ESPN}/{info['deporte']}/{liga}/scoreboard",
                                                parametros_liga(liga)), copia)
    eventos = datos.get("events", [])
    if not eventos:
        return f"No hay partidos {_de(info)} en esta jornada.", \
               [(f"Tabla {_de(info)} en ESPN", enlace_tabla(liga))]
    partidos = sorted((_partido_espn(e) for e in eventos), key=lambda p: p["fecha"])
    lineas = [f"Partidos {_de(info)}:"]
    for p in partidos[:PARTIDOS_JORNADA]:
        if p["estado"] == "post":
            lineas.append(f"- {texto_partido(p)} (final)")
        elif p["estado"] == "in":
            lineas.append(f"- {texto_partido(p)} ({p['detalle'] or 'en vivo'})")
        else:
            lineas.append(f"- {texto_partido(p)}, {texto_fecha(p['fecha'], zona)}")
    lineas.append(_fuente(fecha_copia))
    return "\n".join(lineas), [(f"Tabla {_de(info)} en ESPN", enlace_tabla(liga))]


# Numero de liga de ESPN (viene en el "uid" de cada partido) -> clave de LIGAS
IDS_ESPN = {"740": "esp.1", "700": "eng.1", "730": "ita.1", "720": "ger.1", "710": "fra.1", "660": "ecu.1",
            "650": "col.1", "745": "arg.1", "760": "mex.1", "630": "bra.1", "670": "per.1", "640": "chi.1",
            "715": "por.1", "725": "ned.1", "770": "usa.1", "775": "uefa.champions", "783": "conmebol.libertadores",
            "606": "fifa.world"}
PARTIDOS_DIA = 15
# "partidos de hoy", "quien gano ayer": frases que no nombran equipo ni liga
PALABRAS_DIA = {"partidos", "partido", "resultados", "marcadores", "juegan", "juega", "gano", "ganaron"}
RELLENO_DIA = {"que", "quien", "quienes", "de", "del", "los", "las", "la", "el", "hay", "hoy", "ayer", "manana", "para",
               "futbol", "dame", "dime", "cuales", "son", "fueron", "hubo", "a", "hora", "como", "quedaron", "en", "vivo",
               "por", "favor", "oye", "orbi", "pasado", "noche", "anoche", "tarde", "juegos", "ver"} | PALABRAS_DIA
GOLEADORES = {"goleador", "goleadores", "goleadora", "pichichi", "maximo artillero"}


def pide_dia(texto):
    """Desfase en dias (-1 ayer, 0 hoy, 1 manana) si se piden los partidos de un dia; si no, None."""
    palabras = set(normalizar(texto).split())
    if not palabras & PALABRAS_DIA or palabras - RELLENO_DIA:
        return None
    if palabras & {"ayer", "anoche"}:
        return -1
    if "manana" in palabras:
        return 2 if "pasado" in palabras else 1
    # Sin dia, solo en plural: "partidos" son los de hoy, pero "quien gano" no dice que partido
    return 0 if palabras & {"hoy", "partidos", "resultados", "marcadores", "juegan"} else None


def responder_dia(desfase, obtener_json, zona, copia=None, hoy=None):
    """Los partidos de futbol de un dia en las ligas conocidas, agrupados por liga."""
    dia = (hoy or datetime.now(ZoneInfo(zona) if zona else timezone.utc).date()) + timedelta(days=desfase)
    cuando = {-1: "ayer", 0: "hoy", 1: "mañana", 2: "pasado mañana"}[desfase]
    titulo = f"{cuando} ({DIAS[dia.weekday()]} {dia.day} {MESES[dia.month - 1]})"
    fecha_copia, por_liga = None, {}
    try:
        datos = obtener_json(f"{ESPN}/soccer/all/scoreboard", {"dates": dia.strftime("%Y%m%d"), "limit": 300})
        for evento in datos["events"]:
            m = re.search(r"~l:(\d+)", evento.get("uid") or "")
            liga = IDS_ESPN.get(m.group(1)) if m else None
            if liga:
                por_liga.setdefault(liga, []).append(_partido_espn(evento))
    except clima.ERRORES_DE_RED + (KeyError, TypeError) as error:
        # Sin ESPN: lo que haya de ese dia en la copia diaria de las jornadas
        contenido = copia() if copia else None
        if not contenido:
            raise error
        fecha_copia = contenido["actualizado"]
        for clave, jornada in contenido.get("ligas", {}).items():
            liga, _, tipo = clave.partition("/")
            if tipo != "jornada" or liga not in IDS_ESPN.values():
                continue
            partidos = [_partido_espn(e) for e in jornada.get("events", [])]
            tz = ZoneInfo(zona) if zona else timezone.utc
            del_dia = [p for p in partidos if p["fecha"].astimezone(tz).date() == dia]
            if del_dia:
                por_liga[liga] = del_dia
    enlace = [("Todos los partidos en ESPN", f"https://www.espn.com/soccer/scoreboard/_/date/{dia:%Y%m%d}")]
    if not por_liga:
        return f"No encontré partidos de fútbol para {titulo} en las ligas que conozco.", enlace
    lineas, mostrados, total = [f"Partidos de fútbol de {titulo}:"], 0, sum(len(p) for p in por_liga.values())
    for liga in LIGAS:
        partidos = sorted(por_liga.get(liga, []), key=lambda p: p["fecha"])[:PARTIDOS_DIA - mostrados]
        if not partidos:
            continue
        lineas.append(f"{LIGAS[liga]['nombre']}:")
        mostrados += len(partidos)
        for p in partidos:
            estado = {"post": " (final)", "in": f" ({p['detalle'] or 'en vivo'})"}.get(p["estado"])
            lineas.append(f"- {texto_partido(p)}{estado or ', ' + texto_fecha(p['fecha'], zona)}")
    if total > mostrados:
        lineas.append(f"Y {total - mostrados} más en ESPN.")
    lineas.append(_fuente(fecha_copia))
    return "\n".join(lineas), enlace


def _equipo_local(palabras, equipos, pais):
    """"la seleccion" es la del pais de la persona; en Ecuador, "liga" es Liga de Quito."""
    if palabras & PALABRAS_SELECCION:
        return next((e for e in equipos if e[0] == "selecciones" and normalizar(e[2]) == pais), None)
    if pais == "ecuador" and "liga" in palabras:
        return next((e for e in equipos if e[0] == "ecu.1" and e[2] == "Liga de Quito"), None)
    return None


def responder(texto, obtener_json, equipos=None, zona=None, copia=cargar_copia, pais=None, hoy=None):
    """Devuelve (respuesta, enlaces) con enlaces = [(etiqueta, url)]. pais: el de la persona ("ecuador")."""
    equipos = cargar_equipos() if equipos is None else equipos
    palabras = set(normalizar(texto).split())
    # Solo hay resultados recientes y proximos: un ano pasado no se contesta con datos de hoy
    if any(p.isdigit() and 1900 <= int(p) < date.today().year for p in palabras):
        return HISTORIAL, []
    equipo = buscar_equipo(texto, equipos)
    liga = buscar_liga(texto)
    if not equipo and not liga:
        equipo = _equipo_local(palabras, equipos, pais)
    if liga and palabras & GOLEADORES and LIGAS[liga]["deporte"] == "soccer":
        return (f"No tengo la tabla de goleadores {_de(LIGAS[liga])}, pero ESPN la publica aquí:",
                [(f"Goleadores {_de(LIGAS[liga])} en ESPN", f"https://www.espn.com/soccer/stats/_/league/{liga}")])
    if palabras & PALABRAS_TABLA:
        if liga:
            return responder_tabla(liga, obtener_json, copia=copia)
        if equipo and equipo[0] != "selecciones":  # una seleccion no tiene tabla propia
            return responder_tabla(equipo[0], obtener_json, resaltar=equipo[2], copia=copia)
    if equipo:
        return responder_equipo(equipo, obtener_json, zona, copia, equipos)
    if liga:
        return responder_jornada(liga, obtener_json, zona, copia)
    desfase = pide_dia(texto)
    if desfase is not None:
        return responder_dia(desfase, obtener_json, zona, copia, hoy)
    return AYUDA, []
