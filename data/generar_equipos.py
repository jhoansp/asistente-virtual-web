"""
Genera web/datos/equipos.json con los equipos de las ligas que conoce Orbi.

La lista de equipos de ESPN no se puede pedir desde el navegador (no envia
cabeceras CORS), por eso se guarda como archivo del sitio. Los resultados,
calendarios y tablas si se piden en vivo.

Formato: [liga, id, nombre, nombre_corto] por equipo. Las selecciones nacionales
van con liga "selecciones" y dos datos mas: [.., confederacion, nombre_en_ingles]
(la confederacion dice en que torneos buscar sus partidos; el nombre en ingles
sirve para el respaldo de TheSportsDB). El nombre principal va en espanol.
Uso: python data/generar_equipos.py
"""

import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import deportes  # noqa: E402

SALIDA = Path(__file__).resolve().parent.parent / "web" / "datos" / "equipos.json"
AGENTE = "asistente-virtual-web (+https://github.com/jhoansp/asistente-virtual-web)"


def equipos_de(liga):
    deporte = deportes.LIGAS[liga]["deporte"]
    url = f"{deportes.ESPN}/{deporte}/{liga}/teams?limit=500"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE}), timeout=30) as r:
        datos = json.load(r)
    for grupo in datos["sports"][0]["leagues"]:
        for item in grupo.get("teams", []):
            t = item["team"]
            yield [liga, t["id"], t["displayName"], t.get("shortDisplayName") or t["displayName"]]


def _equipos_espn(liga, idioma=None):
    """{id: (nombre, nombre_corto)} de los equipos de un torneo de futbol en ESPN."""
    url = f"{deportes.ESPN}/soccer/{liga}/teams?limit=500" + (f"&lang={idioma}&region=us" if idioma else "")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE}), timeout=30) as r:
        datos = json.load(r)
    return {item["team"]["id"]: (item["team"]["displayName"], item["team"].get("shortDisplayName"))
            for grupo in datos["sports"][0]["leagues"] for item in grupo.get("teams", [])}


def selecciones():
    """Selecciones nacionales (las que juegan amistosos FIFA), con nombre en espanol."""
    espanol = _equipos_espn("fifa.friendly", "es")
    ingles = _equipos_espn("fifa.friendly")
    # La confederacion sale de en que eliminatoria juega cada seleccion
    confederacion = {}
    # (o en su copa continental: los anfitriones del Mundial no juegan eliminatoria)
    for conf, torneos in deportes.COMPETICIONES_SELECCION.items():
        if conf == "todas":
            continue
        for id_equipo in _equipos_espn(torneos[0]):
            confederacion.setdefault(id_equipo, conf)
    # Segunda pasada con las copas: solo para quien no jugo eliminatoria (la Copa
    # America invita a selecciones de otras confederaciones, por eso va al final)
    for conf, torneos in sorted(deportes.COMPETICIONES_SELECCION.items(), key=lambda par: par[0] == "conmebol"):
        if conf == "todas":
            continue
        for torneo in torneos[1:]:
            for id_equipo in _equipos_espn(torneo):
                confederacion.setdefault(id_equipo, conf)
    lista = []
    for id_equipo, (nombre, corto) in espanol.items():
        nombre = deportes.NOMBRES_SELECCION.get(nombre, nombre)  # algunas tildes de ESPN no son del espanol
        en = ingles.get(id_equipo, (nombre, None))[0]
        lista.append(["selecciones", id_equipo, nombre, nombre, confederacion.get(id_equipo, ""), en])
    if len(lista) < 150:
        raise SystemExit(f"ESPN devolvio solo {len(lista)} selecciones")
    return lista


def main():
    todos, vistos = [], set()
    for liga, info in deportes.LIGAS.items():
        if not info.get("con_equipos", True):
            continue  # torneos internacionales: los equipos ya estan en sus ligas
        lista = list(equipos_de(liga))
        if not lista:
            raise SystemExit(f"ESPN no devolvio equipos para {liga}")
        for e in lista:
            if (e[0], e[1]) not in vistos:
                vistos.add((e[0], e[1]))
                todos.append(e)
        print(f"{liga:22} {len(lista):3} equipos")
    lista = selecciones()
    todos += lista
    print(f"{'selecciones':22} {len(lista):3} equipos")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(todos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(todos)} equipos en {SALIDA} ({SALIDA.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
