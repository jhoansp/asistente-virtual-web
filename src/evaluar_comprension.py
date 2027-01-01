"""
Prueba masiva de comprension: mide el modelo con frases escritas a mano que
NO salen de las plantillas de entrenamiento (data/prueba_masiva.csv) y con
variantes ruidosas de cada una, como escribe la gente desde el celular:

  - muletillas al inicio ("ok oye", "una pregunta", "orbi") y al final ("porfa")
  - errores de tipeo: letra vecina del teclado, letra que falta, letras cambiadas
  - todo en mayusculas o sin espacios dobles (lo limpia normalizar)

Una frase cuenta como bien entendida si la intencion es la correcta Y la
confianza pasa el umbral (si no, el asistente responde "no te entendi").

Uso: python src/evaluar_comprension.py [--detalle] [--ciega]
  --ciega: usa data/prueba_ciega.csv, escrita despues de ajustar el modelo
           (no se uso para decidir nada del entrenamiento)
Devuelve un dict con las metricas (lo usa control_calidad.py).
"""

import csv
import random
import sys
from pathlib import Path

from asistente import UMBRAL_CONFIANZA
from predecir import ClasificadorIntenciones as Clasificador

RAIZ = Path(__file__).resolve().parent.parent
RUTA = RAIZ / "data" / "prueba_masiva.csv"
VARIANTES_POR_FRASE = 6

# Distintas a las de data/generar_dataset.py para no medir lo que ya se entreno
INICIOS = ["ok oye", "una pregunta", "orbi", "oye amigo", "disculpa", "hey orbi", "bueno", "mira",
           "quisiera saber", "me ayudas"]
FINALES = ["porfa", "por favor", "gracias", "xfa", "rapido", "si puedes", "plis"]
# Teclas vecinas en un teclado QWERTY (para el error de letra vecina)
VECINAS = {
    "a": "qsz", "b": "vn", "c": "xv", "d": "sf", "e": "wr", "f": "dg", "g": "fh", "h": "gj", "i": "uo",
    "j": "hk", "k": "jl", "l": "k", "m": "n", "n": "bm", "o": "ip", "p": "o", "q": "wa", "r": "et",
    "s": "ad", "t": "ry", "u": "yi", "v": "cb", "w": "qe", "x": "zc", "y": "tu", "z": "xs",
}


def leer(ruta=RUTA):
    with open(ruta, newline="", encoding="utf-8") as f:
        return [(fila["texto"], fila["intencion"]) for fila in csv.DictReader(f)]


def con_error(texto, azar):
    """Mete un error de tipeo en una palabra de 4 o mas letras (si hay)."""
    palabras = texto.split(" ")
    largas = [i for i, p in enumerate(palabras) if len(p) >= 4 and p.isalpha()]
    if not largas:
        return texto
    i = azar.choice(largas)
    p = palabras[i]
    j = azar.randrange(1, len(p) - 1)  # la primera letra casi nunca se equivoca
    tipo = azar.choice(["vecina", "falta", "cambio"])
    if tipo == "vecina" and p[j].lower() in VECINAS:
        p = p[:j] + azar.choice(VECINAS[p[j].lower()]) + p[j + 1:]
    elif tipo == "cambio":
        p = p[:j - 1] + p[j] + p[j - 1] + p[j + 1:]
    else:
        p = p[:j] + p[j + 1:]
    palabras[i] = p
    return " ".join(palabras)


def variantes(texto, intencion, azar):
    """Versiones ruidosas de una frase (sin muletillas en saludos y despedidas, que cambian su sentido)."""
    salida = []
    corta = intencion in ("saludo", "despedida", "ayuda")
    for k in range(VARIANTES_POR_FRASE):
        v = texto
        if not corta and k % 2 == 0:
            v = f"{azar.choice(INICIOS)} {v}"
        if not corta and k % 3 == 0:
            v = f"{v} {azar.choice(FINALES)}"
        if k >= 1:
            v = con_error(v, azar)
        if k >= 4:
            v = con_error(v, azar)  # dos errores
        if k == 5:
            v = v.upper()
        salida.append(v)
    return salida


def evaluar(clasificador=None, detalle=False, ruta=RUTA):
    clasificador = clasificador or Clasificador()
    azar = random.Random(7)  # semilla fija: mismas variantes en cada corrida
    limpias, ruidosas = [], []
    for texto, intencion in leer(ruta):
        limpias.append((texto, intencion))
        ruidosas += [(v, intencion) for v in variantes(texto, intencion, azar)]

    def medir(frases):
        errores = []
        for texto, esperada in frases:
            predicha, confianza = clasificador.predecir(texto)
            if predicha != esperada or confianza < UMBRAL_CONFIANZA:
                errores.append((texto, esperada, predicha, confianza))
        return 1 - len(errores) / len(frases), errores

    acierto_limpias, errores_limpias = medir(limpias)
    acierto_ruidosas, errores_ruidosas = medir(ruidosas)
    # Resumen con valores calculados
    print(f"{Path(ruta).name}: {len(limpias)} frases a mano, {len(ruidosas)} variantes con ruido")
    print(f"  Bien entendidas (frases a mano):   {acierto_limpias:.1%}")
    print(f"  Bien entendidas (variantes ruido): {acierto_ruidosas:.1%}")
    por_intencion = {}
    for _, esperada, _, _ in errores_ruidosas:
        por_intencion[esperada] = por_intencion.get(esperada, 0) + 1
    if por_intencion:
        print("  Fallos con ruido por intencion:", dict(sorted(por_intencion.items(), key=lambda x: -x[1])))
    mostrar = errores_limpias + (errores_ruidosas if detalle else [])
    for texto, esperada, predicha, confianza in mostrar:
        print(f"    '{texto}' -> esperado {esperada}, predijo {predicha} ({confianza:.0%})")
    return {"masiva_limpias": round(acierto_limpias, 4), "masiva_ruido": round(acierto_ruidosas, 4),
            "masiva_errores": [{"texto": t, "esperado": e, "predijo": p} for t, e, p, _ in errores_limpias]}


if __name__ == "__main__":
    evaluar(detalle="--detalle" in sys.argv,
            ruta=RAIZ / "data" / "prueba_ciega.csv" if "--ciega" in sys.argv else RUTA)
