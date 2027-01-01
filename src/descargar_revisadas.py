"""
Descarga de los reportes de GitHub (issues) las frases revisadas y las guarda en
data/frases_revisadas.csv para reentrenar.

Sin keys ni servicios externos: la pagina arma un enlace a "New issue" con la
frase y la intencion correcta, y la persona lo envia con su propia cuenta de
GitHub (ve lo que se publica antes de enviarlo). Aqui solo se leen los reportes
con la etiqueta "revisada", que solo puede poner el dueno del repositorio (o
quien tenga permiso de triage): nunca se entrena con frases que nadie reviso.

Cada reporte trae en su cuerpo lineas como:
    frase: que clima hace en Qutio
    entendi: otro
    correcta: clima_actual

En GitHub Actions se usa el token que el workflow ya trae (GITHUB_TOKEN), con
permiso de solo lectura de issues: no hay que crear ningun secreto.

Privacidad: el CSV no se sube (esta en .gitignore); solo su huella SHA-256 en
modelo/revisadas_huella.txt, para saber si hay frases nuevas desde el ultimo modelo.

Salida: imprime cuantas frases hay y si el archivo cambio (para el workflow).
"""

import csv
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from features import normalizar

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "data" / "frases_revisadas.csv"
HUELLA = RAIZ / "modelo" / "revisadas_huella.txt"
INTENCIONES = {"saludo", "despedida", "clima_actual", "pronostico", "paraguas", "ropa",
               "vuelo", "taxi", "transporte", "contabilidad", "anime", "deportes", "bolsa", "compras", "ayuda", "otro"}
API = "https://api.github.com"
ETIQUETA = "revisada"
POR_PAGINA = 100
LARGO_MAXIMO = 200  # lo mismo que acepta la pagina


def obtener_json_github(url, token):
    """GET a la API de GitHub; el token es opcional (sin el, el limite es mas bajo)."""
    cabeceras = {"Accept": "application/vnd.github+json", "User-Agent": "asistente-virtual-web"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=cabeceras), timeout=30) as respuesta:
        return json.load(respuesta)


def leer_reporte(cuerpo):
    """(frase, intencion_correcta) del cuerpo de un reporte, o None si no tiene el formato."""
    campos = {}
    for linea in (cuerpo or "").splitlines():
        clave, separador, valor = linea.partition(":")
        if separador:
            campos.setdefault(clave.strip().lower(), valor.strip())
    frase, correcta = campos.get("frase", ""), campos.get("correcta", "")
    if not frase or correcta not in INTENCIONES or len(frase) > LARGO_MAXIMO:
        return None
    return frase, correcta


def descargar(repositorio, token, obtener_json=obtener_json_github):
    """Lista de (texto, intencion) de los reportes con la etiqueta 'revisada', sin duplicados."""
    reportes, pagina = [], 1
    while True:
        consulta = urllib.parse.urlencode({"labels": ETIQUETA, "state": "all",
                                           "per_page": POR_PAGINA, "page": pagina})
        lote = obtener_json(f"{API}/repos/{repositorio}/issues?{consulta}", token)
        # La API de issues tambien devuelve pull requests: se descartan
        reportes.extend(r for r in lote if "pull_request" not in r)
        if len(lote) < POR_PAGINA:
            break
        pagina += 1

    vistas, salida = set(), []
    # Del mas antiguo al mas nuevo, para que el orden del CSV (y su huella) sea estable
    for reporte in sorted(reportes, key=lambda r: r.get("number", 0)):
        fila = leer_reporte(reporte.get("body"))
        if not fila or normalizar(fila[0]) in vistas or not normalizar(fila[0]):
            continue
        vistas.add(normalizar(fila[0]))
        salida.append(fila)
    return salida


def guardar(filas, ruta=SALIDA, ruta_huella=HUELLA):
    """
    Escribe el CSV y la huella SHA-256 de su contenido.
    Devuelve True si la huella cambio respecto a la del ultimo modelo.
    """
    ruta.parent.mkdir(exist_ok=True)
    with ruta.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(["texto", "intencion"])
        escritor.writerows(filas)
    huella = hashlib.sha256(ruta.read_bytes()).hexdigest()
    anterior = ruta_huella.read_text(encoding="utf-8").strip() if ruta_huella.exists() else ""
    ruta_huella.write_text(huella + "\n", encoding="utf-8")
    return huella != anterior


def main():
    repositorio = os.environ.get("GITHUB_REPOSITORY", "jhoansp/asistente-virtual-web")
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    try:
        filas = descargar(repositorio, token)
    except OSError as error:
        print(f"No se pudieron leer los reportes de GitHub: {error}", file=sys.stderr)
        sys.exit(1)
    cambio = guardar(filas)
    print(f"Frases revisadas: {len(filas)}")
    print(f"Archivo cambiado: {'si' if cambio else 'no'}")
    # Para GitHub Actions: deja el resultado como salida del paso
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"cambio={'true' if cambio else 'false'}\nfrases={len(filas)}\n")


if __name__ == "__main__":
    main()
