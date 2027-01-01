"""
Convierte texto en un vector numerico para el modelo.

Esta logica se va a copiar tal cual a JavaScript para el navegador, por eso
usa solo operaciones simples (sin librerias de NLP):
  1. normalizar: minusculas, sin tildes, solo letras/numeros/espacios
  2. extraer rasgos: palabras, pares de palabras, trigramas de letras y
     letras ordenadas de cada palabra (iguala letras cambiadas: hloa = hola)
  3. vectorizar: 1.0 si el rasgo esta en el vocabulario, luego norma L2
"""

import math
import re
import unicodedata

# Cualquier cosa que no sea letra a-z, digito o espacio se reemplaza
_NO_ALFANUM = re.compile(r"[^a-z0-9 ]+")
_ESPACIOS = re.compile(r"\s+")


def normalizar(texto):
    """Pasa a minusculas, quita tildes y signos, y colapsa espacios."""
    texto = texto.lower()
    # NFD separa la letra de su tilde; luego se descartan las marcas (Mn)
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    texto = _NO_ALFANUM.sub(" ", texto)
    return _ESPACIOS.sub(" ", texto).strip()


def rasgos(texto):
    """Devuelve el conjunto de rasgos de un texto ya normalizado."""
    palabras = texto.split(" ") if texto else []
    salida = set()
    # Palabras sueltas (w:) y pares de palabras seguidas (b:)
    for i, p in enumerate(palabras):
        salida.add("w:" + p)
        if i + 1 < len(palabras):
            salida.add("b:" + p + "_" + palabras[i + 1])
    # Trigramas de letras (c:) con bordes, ayudan con errores de tipeo
    for p in palabras:
        marcada = "#" + p + "#"
        for i in range(len(marcada) - 2):
            salida.add("c:" + marcada[i:i + 3])
    # Letras de la palabra ordenadas (s:): "hloa" y "hola" dan "ahlo", asi dos
    # letras cambiadas de lugar no cambian el rasgo. Solo palabras de 3+ letras.
    for p in palabras:
        if len(p) >= 3:
            salida.add("s:" + "".join(sorted(p)))
    return salida


def vectorizar(texto, vocabulario):
    """Vector float de largo len(vocabulario) con norma L2 = 1."""
    vector = [0.0] * len(vocabulario)
    for r in rasgos(normalizar(texto)):
        indice = vocabulario.get(r)
        if indice is not None:
            vector[indice] = 1.0
    norma = math.sqrt(sum(v * v for v in vector))
    if norma > 0:
        vector = [v / norma for v in vector]
    return vector
