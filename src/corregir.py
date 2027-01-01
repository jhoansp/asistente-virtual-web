"""
Corrige errores de escritura: "Qutio" -> Quito, "emelek" -> Emelec.

Compara lo escrito con una lista de nombres usando la distancia de edicion
(letras que faltan, sobran, cambian o estan intercambiadas: "Qutio" esta a 1
de "Quito"). No corrige solo: devuelve una sugerencia para preguntar
"¿quisiste decir ...?" y que la persona confirme.

web/corregir.js es la copia en JavaScript (misma regla, mismo resultado).
"""

import json
import unicodedata
from pathlib import Path

RUTA_CIUDADES = Path(__file__).resolve().parent.parent / "web" / "datos" / "ciudades.json"
# Palabras bien escritas de las plantillas del entrenamiento (data/generar_dataset.py)
RUTA_PALABRAS = Path(__file__).resolve().parent.parent / "web" / "datos" / "palabras.json"


def normalizar(texto):
    """Minusculas, sin tildes y con espacios simples."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = "".join(c if c.isalnum() else " " for c in t)
    return " ".join(t.split())


def maximo_errores(largo):
    """Errores que se aceptan segun el largo: mas letras, mas margen (sin pasarse)."""
    if largo <= 3:
        return 0
    if largo <= 5:
        return 1
    if largo <= 9:
        return 2
    return 3


def distancia(a, b, tope):
    """
    Distancia de edicion con intercambio de letras vecinas (Damerau, version OSA).
    Devuelve tope + 1 en cuanto se sabe que la distancia supera el tope.
    """
    if abs(len(a) - len(b)) > tope:
        return tope + 1
    previa2, previa = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        actual = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            costo = 0 if a[i - 1] == b[j - 1] else 1
            actual[j] = min(previa[j] + 1, actual[j - 1] + 1, previa[j - 1] + costo)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                actual[j] = min(actual[j], previa2[j - 2] + 1)
        if min(actual) > tope:
            return tope + 1
        previa2, previa = previa, actual
    return previa[len(b)]


def mejor(escrito, candidatos):
    """
    El candidato mas parecido a 'escrito' (o None).
    candidatos: lista de (nombre_normalizado, valor, peso). Gana la menor
    distancia; si empatan, el mayor peso; luego el que va primero en la lista.
    """
    n = normalizar(escrito)
    tope = maximo_errores(len(n))
    if tope == 0:
        return None
    elegido = None
    for nombre, valor, peso in candidatos:
        # Filtro rapido: la primera letra casi nunca se escribe mal (salvo letras cambiadas)
        if nombre[:1] != n[:1] and nombre[:2] != n[1::-1]:
            continue
        d = distancia(n, nombre, tope)
        if d == 0:
            return None  # esta bien escrito: no hay nada que corregir
        if d <= tope and (elegido is None or (d, -peso) < elegido[0]):
            elegido = ((d, -peso), valor)
    return elegido[1] if elegido else None


# ------------------------------------------------------------------ lugares

_lugares = None


def cargar_lugares(ruta=RUTA_CIUDADES):
    """[(nombre normalizado, 'Nombre (Pais)' para mostrar, nombre, peso)] de web/datos/ciudades.json."""
    global _lugares
    if _lugares is None:
        datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
        paises = datos["paises"]
        _lugares = [(normalizar(nombre), (nombre, paises[i]), peso) for nombre, i, peso in datos["lugares"]]
    return _lugares


def sugerir_lugar(escrito, lugares=None):
    """
    (nombre, pais) del lugar mas parecido a 'escrito', o None.
    Un pais se sugiere solo con su nombre ("Ecuador"); una ciudad, con su pais.
    """
    lugares = cargar_lugares() if lugares is None else lugares
    return mejor(escrito, lugares)


def mostrar_lugar(sugerencia):
    nombre, pais = sugerencia
    return nombre if nombre == pais else f"{nombre} ({pais})"


def reemplazar(texto, escrito, correcto):
    """El texto con 'escrito' cambiado por 'correcto' (sin importar mayusculas)."""
    i = texto.lower().find(escrito.lower())
    if i < 0:
        return texto
    return texto[:i] + correcto + texto[i + len(escrito):]


# ------------------------------------------------------------ palabras sueltas

def palabras_conocidas(vocabulario):
    """Palabras que el clasificador conoce (claves 'w:' del vocabulario)."""
    return {clave[2:] for clave in vocabulario if clave.startswith("w:")}


_palabras = None


def cargar_palabras(ruta=RUTA_PALABRAS):
    """Diccionario de palabras bien escritas (lista ordenada)."""
    global _palabras
    if _palabras is None:
        _palabras = json.loads(Path(ruta).read_text(encoding="utf-8"))
    return _palabras


def corregir_frase(texto, conocidas, diccionario=None):
    """
    La frase con cada palabra desconocida para el clasificador cambiada por la
    palabra bien escrita mas parecida del diccionario ("qe clma hace en Quito"
    -> "qe clima hace en Quito"), o None si no cambia nada. Las demas palabras
    quedan tal como se escribieron.
    """
    diccionario = cargar_palabras() if diccionario is None else diccionario
    candidatos = [(p, p, 0) for p in diccionario]
    todo_mayusculas = texto.isupper()
    piezas, cambio = [], False
    for i, pieza in enumerate(texto.split()):
        n = normalizar(pieza)
        # Una palabra con mayuscula en medio de la frase suele ser un nombre
        # ("clima en Panama"): no se toca, salvo que todo este en mayusculas
        nombre_propio = i > 0 and pieza[:1].isupper() and not todo_mayusculas
        if n and n not in conocidas and n.isalpha() and not nombre_propio:
            arreglo = mejor(n, candidatos)
            if arreglo:
                piezas.append(arreglo.upper() if todo_mayusculas else arreglo)
                cambio = True
                continue
        piezas.append(pieza)
    return " ".join(piezas) if cambio else None


# ------------------------------------------------------- respuesta de si / no

SI = {"si", "sii", "sip", "claro", "eso", "correcto", "exacto", "dale", "ok", "okay", "vale", "afirmativo",
      "por supuesto", "asi es", "eso mismo", "si eso", "si por favor", "si porfa", "si claro", "ese", "esa",
      "si ese", "si esa", "yes", "sep", "aja"}
NO = {"no", "nop", "nel", "negativo", "no gracias", "para nada", "tampoco", "nope", "no no"}
# Palabras que se quitan al inicio de "no, es Quevedo" / "no, quise decir Quevedo"
ARRANQUE_NO = {"no", "es", "era", "quise", "decir", "perdon", "me", "equivoque", "sino", "en", "de", "el", "la", "quiero"}
PREGUNTA_NOMBRE = "Entendido. ¿Cómo se escribe el nombre correcto?"
PREGUNTA_FRASE = "Entendido. ¿Me lo puedes decir con otras palabras?"
HUECO = "{}"  # marca en la plantilla el lugar de la palabra que se va a corregir


def es_si(texto):
    return normalizar(texto) in SI


def es_no(texto):
    return normalizar(texto) in NO


def atender(texto, pendiente):
    """
    Resuelve la respuesta a un "¿quisiste decir ...?" pendiente.
    pendiente: {"corregido": frase corregida, "plantilla": frase con HUECO o None,
                "esperando": True si ya se pidio el nombre correcto}.
    Devuelve (accion, valor, nuevo_pendiente):
      ("preguntar", frase, None): responder esa frase como si la hubieran escrito.
      ("decir", mensaje, pendiente): contestar el mensaje y seguir esperando.
      (None, None, None): no tiene que ver con la sugerencia; se responde normal.
    """
    palabras = normalizar(texto).split()
    if not palabras:
        return None, None, None
    plantilla = pendiente.get("plantilla")
    if pendiente.get("esperando"):
        # Se pidio el nombre correcto: una respuesta corta es ese nombre
        if len(palabras) <= 4 and not es_si(texto) and not es_no(texto):
            return "preguntar", plantilla.replace(HUECO, texto.strip(" .,;!?¿¡")), None
        return None, None, None
    if es_si(texto):
        return "preguntar", pendiente["corregido"], None
    if palabras[0] in ("no", "nop", "nel") or es_no(texto):
        # "no, es Quevedo": el resto es el nombre correcto
        piezas = [p.strip(" .,;!?¿¡") for p in texto.split()]
        while piezas and normalizar(piezas[0]) in ARRANQUE_NO | NO | {""}:
            piezas.pop(0)
        resto = " ".join(piezas)
        if plantilla and resto and len(piezas) <= 4:
            return "preguntar", plantilla.replace(HUECO, resto), None
        if plantilla:
            return "decir", PREGUNTA_NOMBRE, {"plantilla": plantilla, "esperando": True}
        return "decir", PREGUNTA_FRASE, None
    return None, None, None
