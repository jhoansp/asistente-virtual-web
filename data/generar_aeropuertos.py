"""
Genera web/datos/aeropuertos.json a partir de OurAirports (dominio publico).

Solo guarda aeropuertos con vuelos regulares y codigo IATA (de cualquier tamano:
OurAirports marca como pequenos algunos con vuelos, como el de Loja),
en un formato compacto para que la pagina lo descargue rapido:
    [iata, nombre, ciudad, pais (ISO), latitud, longitud, grande (1/0)]

Uso:
    python data/generar_aeropuertos.py                 # descarga de GitHub
    python data/generar_aeropuertos.py airports.csv    # usa un CSV ya descargado
"""

import csv
import io
import json
import sys
import urllib.request
from pathlib import Path

# Espejo oficial de OurAirports en GitHub (se actualiza a diario)
URL = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv"
SALIDA = Path(__file__).resolve().parent.parent / "web" / "datos" / "aeropuertos.json"
# Tipo de OurAirports -> marca "grande" (los grandes tienen mas rutas)
TIPOS = {"large_airport": 1, "medium_airport": 0, "small_airport": 0}
DECIMALES = 3  # ~100 m: de sobra para buscar el aeropuerto mas cercano


def leer_csv(origen):
    """Devuelve las filas del CSV, desde un archivo local o descargandolo."""
    if origen:
        texto = Path(origen).read_text(encoding="utf-8")
    else:
        with urllib.request.urlopen(URL, timeout=60) as r:
            texto = r.read().decode("utf-8")
    return list(csv.DictReader(io.StringIO(texto)))


def filtrar(filas):
    """Aeropuertos utiles para buscar vuelos, ordenados por codigo IATA."""
    salida = []
    for r in filas:
        if r["type"] not in TIPOS or r["scheduled_service"] != "yes" or not r["iata_code"]:
            continue
        salida.append([
            r["iata_code"], r["name"], r["municipality"], r["iso_country"],
            round(float(r["latitude_deg"]), DECIMALES), round(float(r["longitude_deg"]), DECIMALES),
            TIPOS[r["type"]],
        ])
    return sorted(salida)


if __name__ == "__main__":
    aeropuertos = filtrar(leer_csv(sys.argv[1] if len(sys.argv) > 1 else None))
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps(aeropuertos, ensure_ascii=False, separators=(",", ":")),
                      encoding="utf-8")
    grandes = sum(a[6] for a in aeropuertos)
    print(f"{len(aeropuertos)} aeropuertos ({grandes} grandes) guardados en {SALIDA} "
          f"({SALIDA.stat().st_size / 1024:.0f} KB)")
