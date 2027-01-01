"""
Genera web/datos/ciudades.json: nombres de ciudades y paises para sugerir
"¿quisiste decir ...?" cuando alguien escribe mal un lugar ("Qutio" -> Quito).

Fuentes (sin key):
  - world-cities (https://github.com/datasets/world-cities): ciudades de mas de
    15 000 habitantes, datos de GeoNames (CC BY 4.0).
  - Nombres en espanol de paises y de ciudades que se dicen distinto
    ("Londres", "Nueva York"), escritos aqui.
  - web/datos/aeropuertos.json: una ciudad con aeropuerto grande pesa mas, asi
    entre dos nombres igual de parecidos se sugiere la ciudad mas conocida.

Formato: {"paises": [...], "lugares": [[nombre, indice_pais, peso], ...]}
peso: 3 = nombre en espanol o pais, 2 = aeropuerto grande, 1 = aeropuerto, 0 = resto.

Uso: python data/generar_ciudades.py
"""

import csv
import io
import json
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
URL = "https://raw.githubusercontent.com/datasets/world-cities/main/data/world-cities.csv"
# Codigo ISO de cada pais, para cruzar con el pais de cada aeropuerto
URL_PAISES = "https://raw.githubusercontent.com/datasets/country-list/main/data.csv"
# Nombres que world-cities escribe distinto que country-list
ISO_EXTRA = {"South Korea": "KR", "North Korea": "KP", "Russia": "RU", "Vietnam": "VN", "Iran": "IR",
             "Syria": "SY", "Venezuela": "VE", "Bolivia": "BO", "Tanzania": "TZ", "Taiwan": "TW",
             "Laos": "LA", "Moldova": "MD", "Czechia": "CZ", "Turkey": "TR"}
SALIDA = RAIZ / "web" / "datos" / "ciudades.json"
AGENTE = "asistente-virtual-web (+https://github.com/jhoansp/asistente-virtual-web)"

# Paises en espanol (se sugieren como lugar: "Ecaudor" -> Ecuador)
PAISES_ES = [
    "Ecuador", "Colombia", "Perú", "Bolivia", "Chile", "Argentina", "Uruguay", "Paraguay", "Venezuela",
    "Brasil", "México", "Guatemala", "Honduras", "El Salvador", "Nicaragua", "Costa Rica", "Panamá",
    "Cuba", "República Dominicana", "Puerto Rico", "Estados Unidos", "Canadá", "España", "Portugal",
    "Francia", "Italia", "Alemania", "Reino Unido", "Inglaterra", "Irlanda", "Países Bajos", "Holanda",
    "Bélgica", "Suiza", "Austria", "Suecia", "Noruega", "Dinamarca", "Finlandia", "Polonia", "Grecia",
    "Turquía", "Rusia", "Ucrania", "China", "Japón", "Corea del Sur", "India", "Tailandia", "Vietnam",
    "Indonesia", "Filipinas", "Australia", "Nueva Zelanda", "Egipto", "Marruecos", "Sudáfrica",
    "Nigeria", "Kenia", "Israel", "Emiratos Árabes Unidos", "Arabia Saudita", "Qatar", "Islandia",
]
# Ciudades que en espanol se escriben distinto que en GeoNames: (nombre, pais)
CIUDADES_ES = [
    ("Londres", "Reino Unido"), ("Nueva York", "Estados Unidos"), ("Nueva Delhi", "India"),
    ("Pekín", "China"), ("Moscú", "Rusia"), ("Tokio", "Japón"), ("Seúl", "Corea del Sur"),
    ("Ciudad de México", "México"), ("Ciudad de Panamá", "Panamá"), ("Ciudad de Guatemala", "Guatemala"),
    ("Lisboa", "Portugal"), ("Roma", "Italia"), ("Milán", "Italia"), ("Nápoles", "Italia"),
    ("Florencia", "Italia"), ("Venecia", "Italia"), ("Turín", "Italia"), ("Múnich", "Alemania"),
    ("Colonia", "Alemania"), ("Berlín", "Alemania"), ("Fráncfort", "Alemania"), ("Viena", "Austria"),
    ("Ginebra", "Suiza"), ("Zúrich", "Suiza"), ("Bruselas", "Bélgica"), ("Ámsterdam", "Países Bajos"),
    ("Estocolmo", "Suecia"), ("Copenhague", "Dinamarca"), ("Atenas", "Grecia"), ("Estambul", "Turquía"),
    ("Varsovia", "Polonia"), ("Praga", "República Checa"), ("Budapest", "Hungría"), ("Edimburgo", "Reino Unido"),
    ("El Cairo", "Egipto"), ("Ciudad del Cabo", "Sudáfrica"), ("Jerusalén", "Israel"), ("Dubái", "Emiratos Árabes Unidos"),
    ("Singapur", "Singapur"), ("Sídney", "Australia"), ("Filadelfia", "Estados Unidos"),
    ("Nueva Orleans", "Estados Unidos"), ("Los Ángeles", "Estados Unidos"), ("San Francisco", "Estados Unidos"),
    ("Montreal", "Canadá"), ("La Habana", "Cuba"), ("Santo Domingo", "República Dominicana"),
    ("San Juan", "Puerto Rico"), ("Bogotá", "Colombia"), ("Asunción", "Paraguay"), ("Brasilia", "Brasil"),
    ("San Pablo", "Brasil"), ("Río de Janeiro", "Brasil"), ("Galápagos", "Ecuador"), ("Santiago de Chile", "Chile"),
]
# Nombre en ingles (world-cities) -> espanol, para mostrar el pais
PAIS_INGLES = {
    "Ecuador": "Ecuador", "Colombia": "Colombia", "Peru": "Perú", "Bolivia": "Bolivia", "Chile": "Chile",
    "Argentina": "Argentina", "Uruguay": "Uruguay", "Paraguay": "Paraguay", "Venezuela": "Venezuela",
    "Brazil": "Brasil", "Mexico": "México", "Guatemala": "Guatemala", "Honduras": "Honduras",
    "El Salvador": "El Salvador", "Nicaragua": "Nicaragua", "Costa Rica": "Costa Rica", "Panama": "Panamá",
    "Cuba": "Cuba", "Dominican Republic": "República Dominicana", "Puerto Rico": "Puerto Rico",
    "United States": "Estados Unidos", "Canada": "Canadá", "Spain": "España", "Portugal": "Portugal",
    "France": "Francia", "Italy": "Italia", "Germany": "Alemania", "United Kingdom": "Reino Unido",
    "Ireland": "Irlanda", "Netherlands": "Países Bajos", "Belgium": "Bélgica", "Switzerland": "Suiza",
    "Austria": "Austria", "Sweden": "Suecia", "Norway": "Noruega", "Denmark": "Dinamarca", "Finland": "Finlandia",
    "Poland": "Polonia", "Greece": "Grecia", "Turkey": "Turquía", "Russia": "Rusia", "Ukraine": "Ucrania",
    "China": "China", "Japan": "Japón", "South Korea": "Corea del Sur", "India": "India", "Thailand": "Tailandia",
    "Vietnam": "Vietnam", "Indonesia": "Indonesia", "Philippines": "Filipinas", "Australia": "Australia",
    "New Zealand": "Nueva Zelanda", "Egypt": "Egipto", "Morocco": "Marruecos", "South Africa": "Sudáfrica",
    "Nigeria": "Nigeria", "Kenya": "Kenia", "Israel": "Israel", "United Arab Emirates": "Emiratos Árabes Unidos",
    "Saudi Arabia": "Arabia Saudita", "Qatar": "Qatar", "Iceland": "Islandia", "Czechia": "República Checa",
    "Hungary": "Hungría", "Singapore": "Singapur",
}


def descargar(url=URL):
    peticion = urllib.request.Request(url, headers={"User-Agent": AGENTE})
    with urllib.request.urlopen(peticion, timeout=60) as r:
        return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))


def main():
    filas = descargar()
    if len(filas) < 20000:
        sys.exit(f"world-cities trajo solo {len(filas)} filas: no se escribe nada")
    iso = {f["Name"]: f["Code"] for f in descargar(URL_PAISES)} | ISO_EXTRA
    # Peso por aeropuerto: (ciudad, pais ISO) -> 2 si tiene uno grande, 1 si tiene alguno.
    # Con el pais, "Madrid" de Espana (aeropuerto grande) gana a "Madrid" de Colombia.
    aeropuertos = json.loads((RAIZ / "web" / "datos" / "aeropuertos.json").read_text(encoding="utf-8"))
    peso_aeropuerto = {}
    for a in aeropuertos:
        clave = (a[2].lower(), a[3])
        peso_aeropuerto[clave] = max(peso_aeropuerto.get(clave, 0), 2 if a[6] else 1)

    paises, indice_pais = [], {}

    def pais(nombre):
        if nombre not in indice_pais:
            indice_pais[nombre] = len(paises)
            paises.append(nombre)
        return indice_pais[nombre]

    lugares, vistos = [], set()

    def agregar(nombre, nombre_pais, peso):
        clave = (nombre.lower(), nombre_pais)
        if clave not in vistos and nombre.isprintable() and any(c.isalpha() for c in nombre):
            vistos.add(clave)
            lugares.append([nombre, pais(nombre_pais), peso])

    for p in PAISES_ES:
        agregar(p, p, 3)
    for nombre, p in CIUDADES_ES:
        agregar(nombre, p, 3)
    for f in filas:
        # Solo nombres en alfabeto latino (los demas no se pueden escribir mal en un teclado latino)
        if not all(ord(c) < 0x250 or c in " -'" for c in f["name"]):
            continue
        peso = peso_aeropuerto.get((f["name"].lower(), iso.get(f["country"], "")), 0)
        agregar(f["name"], PAIS_INGLES.get(f["country"], f["country"]), peso)

    SALIDA.write_text(json.dumps({"paises": paises, "lugares": lugares}, ensure_ascii=False, separators=(",", ":")),
                      encoding="utf-8")
    print(f"ciudades.json: {len(lugares)} lugares de {len(paises)} paises, {SALIDA.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
