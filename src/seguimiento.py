"""
Preguntas de seguimiento: "¿y mañana?", "¿y en Lima?", "¿y Emelec?", "¿y la tabla?".

Despues de cada respuesta se guarda un contexto (intencion, lugar, dia). Si el
mensaje siguiente es un seguimiento corto, se reescribe como pregunta completa
("¿y mañana?" tras "clima en Quito" -> "como estara el clima manana en Quito")
y se responde como si la persona la hubiera escrito. Sin red: solo texto.

web/seguimiento.js es la copia en JavaScript (misma regla, mismo resultado).
"""

import re

from corregir import normalizar
from extraer import extraer_lugar, pide_ubicacion

CLIMA = {"clima_actual", "pronostico", "paraguas", "ropa"}
# Pregunta completa por intencion; {dia} y {lugar} llevan su espacio delante
PLANTILLAS = {
    "clima_actual": "que clima hace{dia}{lugar}",
    "pronostico": "como estara el clima{dia}{lugar}",
    "paraguas": "necesito paraguas{dia}{lugar}",
    "ropa": "que ropa me pongo{dia}{lugar}",
}
# Expresiones de dia que entiende extraer_dia, de la mas larga a la mas corta
_DIA = re.compile(r"\b(pasado manana|(?:este |el )?fin de semana|(?:esta |la )?semana|proximos dias|"
                  r"(?:el )?(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)|manana|hoy)\b")
PALABRAS_TABLA = {"tabla", "posiciones", "posicion", "clasificacion", "puesto"}
MAX_PALABRAS = 6  # un seguimiento es corto; lo largo es una pregunta nueva


def grupo(intencion):
    """Clima, pronostico, paraguas y ropa son un mismo tema."""
    return "clima" if intencion in CLIMA else intencion


def expresion_dia(texto):
    """El dia que pide el texto ('manana', 'el sabado', 'esta semana'...), normalizado, o None."""
    # "Santo Domingo" es un lugar, no el dia domingo
    t = normalizar(texto).replace("santo domingo", "santo_domingo")
    m = _DIA.search(t)
    return m.group(1) if m else None


def contexto_de(texto, intencion):
    """Lo que se recuerda de una pregunta ya respondida (o None si su tema no tiene seguimiento)."""
    if intencion in CLIMA:
        # "aqui" se recuerda como tal: el seguimiento vuelve a usar la ubicacion
        lugar = "aqui" if pide_ubicacion(texto) else extraer_lugar(texto)
        return {"intencion": intencion, "texto": texto, "lugar": lugar, "dia": expresion_dia(texto)}
    if intencion in ("deportes", "bolsa", "compras", "anime"):
        return {"intencion": intencion, "texto": texto}
    return None


def sin_arranque(texto):
    """'¿y en Lima?' -> 'en Lima': sin la 'y' del inicio ni signos."""
    piezas = [p.strip("¿?¡!.,;:") for p in texto.split()]
    piezas = [p for p in piezas if p]
    if piezas and normalizar(piezas[0]) in ("y", "e"):
        piezas.pop(0)
    return " ".join(piezas)


def solo_dia_o_lugar(texto):
    """'mañana', 'el sabado', 'en Lima', 'aqui': seguimientos que solo pueden ser de clima."""
    palabras = normalizar(sin_arranque(texto)).split()
    if not palabras:
        return False
    resto = " ".join(palabras)
    return (expresion_dia(resto) == resto or (palabras[0] in ("en", "para") and len(palabras) <= 4)
            or (len(palabras) <= 3 and pide_ubicacion(resto)))


def es_seguimiento(texto):
    """Empieza con 'y' ('¿y mañana?') o es muy corto y solo dice un dia o 'en/para ...'."""
    palabras = normalizar(texto).split()
    if not palabras or len(palabras) > MAX_PALABRAS:
        return False
    if palabras[0] == "y" and len(palabras) > 1:
        return True
    resto = " ".join(palabras)
    return len(palabras) <= 3 and (palabras[0] in ("en", "para") or expresion_dia(resto) == resto)


def resolver(texto, contexto, buscar_equipo=None, buscar_liga=None, buscar_activo=None, producto=None,
             intencion_nueva=None):
    """
    La pregunta completa para un seguimiento, o None si no se puede completar.
    Los buscadores (de deportes, bolsa y compras) se pasan como funciones del texto.
    intencion_nueva: lo que el clasificador ve en el seguimiento solo ("y que ropa
    me pongo" -> ropa), para cambiar de consejo conservando el lugar y el dia.
    """
    resto = sin_arranque(texto)
    if not resto or not contexto:
        return None
    intencion = contexto["intencion"]
    if intencion in CLIMA:
        dia = expresion_dia(resto)
        aqui = pide_ubicacion(resto)
        # Lugar nuevo: "en Lima", "para Cuenca" o solo "Lima"
        palabras = normalizar(resto).split()
        if aqui:
            lugar = None
        elif palabras[0] in ("en", "para", "de"):
            lugar = extraer_lugar("clima " + resto)
        else:
            # Solo el nombre ("y Lima"): solo en seguimientos cortos, sin contar el dia,
            # para no tomar como lugar una palabra de una frase larga
            sin_dia = normalizar(resto).replace(dia, "").split() if dia else palabras
            lugar = extraer_lugar("clima en " + resto) if len(sin_dia) <= 3 else None
        if not dia and not lugar and not aqui:
            if intencion_nueva not in CLIMA or intencion_nueva == intencion:
                return None
            intencion = intencion_nueva  # otro consejo del clima, mismo lugar y dia
        # Un dia distinto de hoy es pronostico; "hoy" vuelve al clima de ahora
        if intencion == "clima_actual" and dia and dia != "hoy":
            intencion = "pronostico"
        elif intencion == "pronostico" and dia == "hoy":
            intencion = "clima_actual"
        lugar_final = "aqui" if aqui else (lugar or contexto.get("lugar"))
        # Cambiar de lugar conserva el dia ("clima el sabado en Quito" -> "¿y en Lima?")
        dia_final = dia or contexto.get("dia")
        return PLANTILLAS[intencion].format(
            dia=f" {dia_final}" if dia_final else "",
            lugar=(" aqui" if lugar_final == "aqui" else f" en {lugar_final}") if lugar_final else "")
    palabras = set(normalizar(resto).split())
    if intencion == "deportes":
        if buscar_equipo and buscar_equipo(resto) or buscar_liga and buscar_liga(resto):
            return f"cuando juega {resto}"
        if palabras & PALABRAS_TABLA:
            return f"tabla de posiciones {sin_arranque(contexto['texto'])}"
        return None
    if intencion == "bolsa" and buscar_activo and buscar_activo(resto):
        return f"como va {resto}"
    if intencion == "compras" and producto and producto(resto):
        return f"cuanto cuesta {resto}"
    if intencion == "anime" and len(palabras) <= 4:
        return f"de que trata {resto}"
    return None
