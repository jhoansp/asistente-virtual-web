"""
Extrae de una frase el lugar y el dia por el que se pregunta.

Funciona con reglas simples (sin modelo) para que sea facil de copiar a
JavaScript:
  - lugar: palabras que siguen a "en", "de", "para", "por" o "a", hasta una
    palabra de corte ("manana", "hoy", "el", "como", ...). Si hay varios
    candidatos gana el ultimo, prefiriendo los que empiezan con mayuscula.
  - dia:   desplazamiento en dias desde hoy (0 = hoy, 1 = manana, ...)
"""

import re
from datetime import date

from features import normalizar

# Preposiciones que suelen ir justo antes del lugar
PREPOSICIONES = {"en", "de", "del", "para", "por", "a"}

# Palabras que terminan el nombre del lugar (normalizadas, sin tildes).
# Si vienen con mayuscula no cortan: "Los Angeles", "La Paz", "El Cairo".
CORTES = {
    "hoy", "manana", "pasado", "ahora", "ahorita", "mismo", "esta", "este",
    "estos", "el", "la", "los", "las", "un", "una", "proxima", "proximo",
    "proximos", "siguientes", "fin", "favor", "porfa", "durante", "y", "o",
    "que", "como", "cual", "cuanto", "cuando", "donde", "hace", "hay", "va",
    "estara", "llueve", "lloviendo", "habra", "hara", "esta", "noche", "tarde",
    "lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo",
    "semana", "dias", "ahi", "alla", "aqui",
}

# Palabras que nunca son lugar aunque vayan tras una preposicion
NO_LUGAR = {"clima", "tiempo", "temperatura", "pronostico", "prevision",
            "viajar", "ir", "verdad", "nuevo", "grados"}

DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]

# Expresiones que piden el clima de donde esta el usuario (normalizadas)
EXPRESIONES_UBICACION = ["aqui", "aca", "por aqui", "por aca", "mi ubicacion", "donde estoy",
                         "mi zona", "mi ciudad", "mi localidad"]

# Signos que se quitan del texto original conservando mayusculas y tildes
_SIGNOS = re.compile(r"[¿?¡!.,;:\"]")


def _es_mayuscula(palabra):
    return palabra[:1].isupper()


def _es_corte(original, normalizada):
    """Una palabra corta el lugar si es de corte y no viene con mayuscula."""
    if normalizada in PREPOSICIONES or normalizada in NO_LUGAR:
        return True
    return normalizada in CORTES and not _es_mayuscula(original)


def extraer_lugar(texto):
    """Devuelve el nombre del lugar tal como lo escribio el usuario, o None."""
    originales = _SIGNOS.sub(" ", texto).split()
    normalizadas = [normalizar(p) for p in originales]
    candidatos = []

    i = 0
    while i < len(originales):
        if normalizadas[i] not in PREPOSICIONES:
            i += 1
            continue
        partes = []
        j = i + 1
        while j < len(originales):
            orig, norm = originales[j], normalizadas[j]
            siguiente = originales[j + 1] if j + 1 < len(originales) else ""
            # "de" dentro del nombre: "Rio de Janeiro", "Ciudad de Mexico"
            if norm == "de" and partes and _es_mayuscula(siguiente):
                partes.append(orig)
                j += 1
                continue
            if _es_corte(orig, norm):
                break
            # Si el nombre empezo con mayuscula, una minuscula lo termina
            if partes and _es_mayuscula(partes[0]) and not _es_mayuscula(orig):
                break
            partes.append(orig)
            j += 1
        if partes:
            candidatos.append(" ".join(partes))
        # Se sigue desde donde termino el candidato (o la siguiente palabra)
        i = max(j, i + 1)

    if not candidatos:
        return None
    con_mayuscula = [c for c in candidatos if _es_mayuscula(c)]
    return (con_mayuscula or candidatos)[-1]


def pide_ubicacion(texto):
    """True si la frase pide el clima de donde esta el usuario ("clima aqui")."""
    t = " " + normalizar(texto) + " "
    return any(f" {e} " in t for e in EXPRESIONES_UBICACION)


def extraer_dia(texto, hoy=None):
    """
    Devuelve cuantos dias desde hoy pide la frase (0 si no dice nada).
    Devuelve -1 para 'esta semana' / 'proximos dias': resumen de 7 dias.
    """
    hoy = hoy or date.today()
    t = " " + normalizar(texto) + " "
    if " pasado manana " in t:
        return 2
    if " fin de semana " in t:
        # Proximo sabado (si hoy es sabado, hoy mismo)
        return (5 - hoy.weekday()) % 7
    if any(f" {p} " in t for p in ("semana", "proximos dias", "siguientes dias", "extendido")):
        return -1
    for indice, dia in enumerate(DIAS_SEMANA):
        if f" {dia} " in t:
            # "el sabado" dicho un sabado se entiende como hoy (0)
            return (indice - hoy.weekday()) % 7
    if " manana " in t:
        return 1
    return 0
