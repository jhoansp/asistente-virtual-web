"""
Actualiza web/datos/deportes.json: copia de las tablas y jornadas de ESPN.

Es el respaldo de deportes en el navegador: desde algunos navegadores o redes
ESPN puede negar el acceso (su CDN filtra robots), y una copia publicada junto
al sitio siempre se puede leer. La corre .github/workflows/datos.yml.

Se guarda solo lo que usa src/deportes.py, con la misma forma que las
respuestas de ESPN, para que el mismo codigo lea la copia y lo que llega en vivo.

Validacion: si falla el 20% o mas de los pedidos, no se escribe nada y el
script termina con error (se conserva la copia anterior).

Uso: python src/actualizar_deportes.py
"""

import json
import sys
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

import clima
import deportes

RUTA = deportes.RUTA_COPIA
MAX_FALLIDOS = 0.2
# Calendario de cada liga: partidos desde DIAS_ATRAS hasta DIAS_ADELANTE (para
# el ultimo y el proximo partido de un equipo si ESPN y TheSportsDB fallan)
DIAS_ATRAS = 21
DIAS_ADELANTE = 30
# Las selecciones juegan pocas veces al ano: su ventana es mas larga
DIAS_SELECCIONES = 90
ESTADISTICAS = ("rank", "playoffSeed", "points", "gamesPlayed", "wins", "losses", "winPercent")


def recortar_eventos(datos):
    """Partidos con solo fecha, estado, equipos y marcador."""
    eventos = []
    for e in datos.get("events", []):
        comp = e["competitions"][0]
        estado = (comp.get("status") or e.get("status") or {}).get("type", {})
        eventos.append({"date": e["date"], "competitions": [{
            "status": {"type": {"state": estado.get("state"), "shortDetail": estado.get("shortDetail")}},
            "competitors": [{"homeAway": c.get("homeAway"), "score": c.get("score"),
                             "team": {"displayName": c["team"]["displayName"]}} for c in comp["competitors"]],
        }]})
    return {"events": eventos}


def recortar_tabla(datos):
    """Grupos con equipo y las estadisticas que se muestran."""
    grupos = datos.get("children") or [datos]
    return {"children": [{"name": g.get("name", ""), "standings": {"entries": [
        {"team": {"displayName": en["team"]["displayName"]},
         "stats": [{"name": s["name"], "displayValue": s.get("displayValue")}
                   for s in en.get("stats", []) if s.get("name") in ESTADISTICAS]}
        for en in (g.get("standings") or {}).get("entries", [])]}} for g in grupos]}


def _meses(ahora):
    """'AAAAMM' del mes anterior, el actual y el siguiente."""
    primero = ahora.replace(day=1)
    anterior = primero - timedelta(days=1)
    siguiente = (primero + timedelta(days=32)).replace(day=1)
    return [f"{f.year}{f.month:02d}" for f in (anterior, primero, siguiente)]


def calendario(url_jornada, obtener_json, ahora, extra=None):
    """Partidos de la liga en la ventana de dias, sin repetidos y en orden."""
    desde, hasta = ahora - timedelta(days=DIAS_ATRAS), ahora + timedelta(days=DIAS_ADELANTE)
    vistos, eventos = set(), []
    for mes in _meses(ahora):
        for e in obtener_json(url_jornada, {"dates": mes, **(extra or {})}).get("events", []):
            fecha = deportes.leer_fecha(e["date"])
            if e.get("id") not in vistos and desde <= fecha <= hasta:
                vistos.add(e.get("id"))
                eventos.append(e)
    return recortar_eventos({"events": sorted(eventos, key=lambda e: e["date"])})


def _meses_entre(desde, hasta):
    """'AAAAMM' de cada mes entre dos fechas (ambas incluidas)."""
    meses, f = [], desde.replace(day=1)
    while f <= hasta:
        meses.append(f"{f.year}{f.month:02d}")
        f = (f + timedelta(days=32)).replace(day=1)
    return meses


def calendario_selecciones(obtener_json, ahora):
    """
    Partidos de selecciones (Mundial, amistosos, eliminatorias y copas) en una
    ventana larga, con los nombres en espanol. Sirve de respaldo cuando ESPN no
    responde desde el navegador. URLError si no respondio ningun torneo.
    """
    desde, hasta = ahora - timedelta(days=DIAS_SELECCIONES), ahora + timedelta(days=DIAS_SELECCIONES)
    torneos = list(dict.fromkeys(t for lista in deportes.COMPETICIONES_SELECCION.values() for t in lista))
    vistos, eventos, error, respondio = set(), [], None, False
    for torneo in torneos:
        for mes in _meses_entre(desde, hasta):
            try:
                datos = obtener_json(f"{deportes.ESPN}/soccer/{torneo}/scoreboard",
                                     {"dates": mes, **deportes.EN_ESPANOL})
            except clima.ERRORES_DE_RED as e:
                error = e
                continue
            respondio = True
            for e in datos.get("events", []):
                fecha = deportes.leer_fecha(e["date"])
                if e.get("id") not in vistos and desde <= fecha <= hasta:
                    vistos.add(e.get("id"))
                    eventos.append(e)
    if not respondio:
        raise error or urllib.error.URLError("sin respuesta")
    return recortar_eventos({"events": sorted(eventos, key=lambda e: e["date"])})


def actualizar(obtener_json=clima.obtener_json_http, ahora=None, anterior=None):
    """Devuelve el contenido nuevo de deportes.json (o SystemExit si fallan demasiados pedidos)."""
    ahora = ahora or datetime.now(timezone.utc)
    previas = (anterior or {}).get("ligas", {})
    ligas, fallidos, pedidos = {}, [], 0
    for liga, info in deportes.LIGAS.items():
        deporte = info["deporte"]
        extra = deportes.parametros_liga(liga)
        url_tabla = f"{deportes.ESPN_TABLAS}/{deporte}/{liga}/standings"
        url_jornada = f"{deportes.ESPN}/{deporte}/{liga}/scoreboard"
        if info.get("solo_equipos"):
            # Las selecciones no tienen tabla ni jornada propias: solo su calendario
            pedidos_liga = (("calendario", lambda: calendario_selecciones(obtener_json, ahora)),)
        else:
            pedidos_liga = (
                ("tabla", lambda: recortar_tabla(obtener_json(url_tabla, extra))),
                ("jornada", lambda: recortar_eventos(obtener_json(url_jornada, extra))),
                ("calendario", lambda: calendario(url_jornada, obtener_json, ahora, extra)))
        for tipo, pedir in pedidos_liga:
            clave = f"{liga}/{tipo}"
            pedidos += 1
            try:
                ligas[clave] = pedir()
            except clima.ERRORES_DE_RED + (KeyError, IndexError, TypeError) as error:
                print(f"  FALLO {clave}: {error}", file=sys.stderr)
                fallidos.append(clave)
                if clave in previas:  # se conserva la copia anterior
                    ligas[clave] = previas[clave]
    if len(fallidos) >= MAX_FALLIDOS * pedidos:
        raise SystemExit(f"Fallaron {len(fallidos)} de {pedidos} pedidos a ESPN: no se actualiza deportes.json")
    return {"actualizado": ahora.strftime("%Y-%m-%dT%H:%MZ"), "ligas": ligas, "fallidos": fallidos}


def main():
    anterior = json.loads(RUTA.read_text(encoding="utf-8")) if RUTA.exists() else None
    nuevo = actualizar(anterior=anterior)
    RUTA.write_text(json.dumps(nuevo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"deportes.json: {len(nuevo['ligas'])} tablas, jornadas y calendarios al {nuevo['actualizado']}, "
          f"{RUTA.stat().st_size // 1024} KB, fallidos {nuevo['fallidos'] or 'ninguno'}")


if __name__ == "__main__":
    main()
