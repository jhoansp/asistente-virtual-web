"""
Genera web/datos/equipos.json con los equipos de las ligas que conoce Orbi.

La lista de equipos de ESPN no se puede pedir desde el navegador (no envia
cabeceras CORS), por eso se guarda como archivo del sitio. Los resultados,
calendarios y tablas si se piden en vivo.

Formato: [liga, id, nombre, nombre_corto] por equipo.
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
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    SALIDA.write_text(json.dumps(todos, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(todos)} equipos en {SALIDA} ({SALIDA.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
