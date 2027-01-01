"""
Descarga de Supabase las frases revisadas y las guarda en data/frases_revisadas.csv.

Solo baja filas con revisada = true e intencion_correcta llena: nunca se entrena
con frases que nadie reviso. Se quitan duplicados (misma frase normalizada).

Privacidad: el CSV NO se sube al repositorio (esta en .gitignore) porque el repo es
publico y contiene texto escrito por visitantes. Solo se guarda su huella SHA-256 en
modelo/revisadas_huella.txt para saber si hay frases nuevas desde el ultimo modelo.

Variables de entorno (en GitHub Actions vienen de Settings > Secrets and variables):
    SUPABASE_URL            ej. https://abcd1234.supabase.co
    SUPABASE_SERVICE_KEY    clave secreta (service_role o sb_secret_...), necesaria
                            porque la clave publica no puede leer la tabla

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
TAMANO_PAGINA = 1000


def obtener_json_supabase(url, clave):
    """GET a la API REST de Supabase con la clave secreta."""
    cabeceras = {"apikey": clave}
    # Las claves antiguas son JWT (empiezan con eyJ) y tambien van como Bearer
    if clave.startswith("eyJ"):
        cabeceras["Authorization"] = f"Bearer {clave}"
    peticion = urllib.request.Request(url, headers=cabeceras)
    with urllib.request.urlopen(peticion, timeout=30) as respuesta:
        return json.load(respuesta)


def descargar(url_base, clave, obtener_json=obtener_json_supabase):
    """Devuelve una lista de (texto, intencion) revisadas, sin duplicados."""
    filas, desde = [], 0
    while True:
        consulta = urllib.parse.urlencode({
            "select": "texto,intencion_correcta",
            "revisada": "eq.true",
            "intencion_correcta": "not.is.null",
            "order": "id",
            "limit": TAMANO_PAGINA,
            "offset": desde,
        })
        pagina = obtener_json(f"{url_base.rstrip('/')}/rest/v1/frases?{consulta}", clave)
        filas.extend(pagina)
        if len(pagina) < TAMANO_PAGINA:
            break
        desde += TAMANO_PAGINA

    vistas, salida = set(), []
    for fila in filas:
        texto = (fila.get("texto") or "").strip()
        intencion = fila.get("intencion_correcta")
        clave_norm = normalizar(texto)
        # Se descartan vacias, intenciones desconocidas y repetidas
        if not clave_norm or intencion not in INTENCIONES or clave_norm in vistas:
            continue
        vistas.add(clave_norm)
        salida.append((texto, intencion))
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
    url = os.environ.get("SUPABASE_URL", "").strip()
    clave = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
    if not url or not clave:
        print("Faltan SUPABASE_URL o SUPABASE_SERVICE_KEY", file=sys.stderr)
        sys.exit(1)
    filas = descargar(url, clave)
    cambio = guardar(filas)
    print(f"Frases revisadas: {len(filas)}")
    print(f"Archivo cambiado: {'si' if cambio else 'no'}")
    # Para GitHub Actions: deja el resultado como salida del paso
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"cambio={'true' if cambio else 'false'}\nfrases={len(filas)}\n")


if __name__ == "__main__":
    main()
