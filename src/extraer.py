"""
Extrae de una frase el lugar y el dia por el que se pregunta.

Funciona con reglas simples (sin modelo) para que sea facil de copiar a
JavaScript:
  - lugar: palabras que siguen a "en", "de", "para", "por" o "a", hasta una
    palabra de corte ("manana", "hoy", "el", "como", ...). Si hay varios
    candidatos gana el ultimo, prefiriendo los que empiezan con mayuscula.
  - dia:   desplazamiento en dias desde hoy (0 = hoy, 1 = manana, ...)
  - ruta:  origen ("de", "desde", "en") y destino ("a", "al", "hasta", "hacia",
    "para") de un viaje, con las mismas reglas que el lugar.
"""

import re
from datetime import date

from features import normalizar

# Preposiciones que suelen ir justo antes del lugar
PREPOSICIONES = {"en", "de", "del", "para", "por", "a"}

# Articulos que se saltan entre la preposicion y el nombre
ARTICULOS = {"el", "la", "los", "las"}

# Para rutas: que marca el origen y que el destino ("de Quito a Madrid")
MARCAS_ORIGEN = {"de", "del", "desde", "en"}
MARCAS_DESTINO = {"a", "al", "hasta", "hacia", "para"}
# Preposiciones de ruta que tambien terminan un nombre ("de quito hasta lima")
PREPOSICIONES_RUTA = {"desde", "hasta", "hacia", "al"}

# Palabras que terminan el nombre del lugar (normalizadas, sin tildes).
# Si vienen con mayuscula no cortan: "Los Angeles", "La Paz", "El Cairo".
CORTES = {
    "hoy", "manana", "pasado", "ahora", "ahorita", "mismo", "esta", "este",
    "estos", "el", "la", "los", "las", "un", "una", "proxima", "proximo",
    "proximos", "siguientes", "fin", "favor", "porfa", "durante", "y", "o",
    "que", "como", "cual", "cuanto", "cuando", "donde", "hace", "hay", "va",
    "estara", "llueve", "lloviendo", "habra", "hara", "esta", "noche", "tarde",
    "lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo",
    "semana", "dias", "ahi", "alla", "aqui", "cerca", "cercano", "cercana",
}

# Palabras que nunca son lugar aunque vayan tras una preposicion
NO_LUGAR = {"clima", "tiempo", "temperatura", "pronostico", "prevision",
            "viajar", "ir", "verdad", "nuevo", "grados",
            # Medios de transporte: "paradas de bus" no es un viaje desde "bus"
            "vuelo", "vuelos", "avion", "taxi", "taxis", "uber", "bus", "buses",
            "metro", "tren", "trenes", "tranvia", "transporte", "parada", "paradas",
            "estacion", "estaciones", "ida", "vuelta", "precio", "pasaje", "pasajes", "trole", "trolebus", "ecovia", "metrovia", "metrobus"}

# Palabras que no son lugar cuando van en minuscula; con mayuscula si pueden
# serlo ("Playa del Carmen", la estacion "Sol" de Madrid)
GENERICAS = {
            # Verbos que siguen a "a" ("me voy a mojar", "para pedir taxi")
            "mojar", "mojarme", "salir", "llover", "granizar", "nevar", "comer", "trabajar", "estudiar",
            "correr", "caminar", "pedir", "usar", "ponerme", "vestir", "vestirme", "volar", "llegar",
            "dormir", "jugar", "pasear", "hacer",
            # Lugares genericos: no son una ciudad ("a casa", "a la playa")
            "casa", "playa", "montana", "trabajo", "oficina", "universidad", "colegio", "escuela",
            "fiesta", "boda", "cine", "parque", "gimnasio", "calle",
            # Palabras del clima y de otros temas ("para el frio de Ambato")
            "frio", "calor", "lluvia", "sol", "viento", "nieve", "humedad", "granizo", "sombrilla",
            "paraguas", "impermeable", "abrigo", "ropa", "chaqueta", "codigo", "app", "aplicacion"}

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
    if normalizada in PREPOSICIONES or normalizada in PREPOSICIONES_RUTA or normalizada in NO_LUGAR:
        return True
    return (normalizada in CORTES or normalizada in GENERICAS) and not _es_mayuscula(original)


def _candidatos(texto, marcas):
    """
    Lista de (marca, nombre) con cada nombre que sigue a una de las marcas.
    Un nombre ya leido no se vuelve a mirar: en "a Ciudad de Mexico" el "de"
    es parte del nombre y no marca otro candidato.
    """
    originales = _SIGNOS.sub(" ", texto).split()
    normalizadas = [normalizar(p) for p in originales]
    candidatos = []

    i = 0
    while i < len(originales):
        if normalizadas[i] not in marcas:
            i += 1
            continue
        partes = []
        j = i + 1
        while j < len(originales):
            orig, norm = originales[j], normalizadas[j]
            siguiente = originales[j + 1] if j + 1 < len(originales) else ""
            # "de"/"del" dentro del nombre: "Rio de Janeiro", "Playa del Carmen" (no "aeropuerto de Quito")
            if norm in ("de", "del") and partes and _es_mayuscula(partes[0]) and _es_mayuscula(siguiente):
                partes.append(orig)
                j += 1
                continue
            # Articulo justo tras la preposicion: "a la Ciudad de Mexico"
            if not partes and norm in ARTICULOS and not _es_mayuscula(orig):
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
            candidatos.append((normalizadas[i], " ".join(partes)))
        # Se sigue desde donde termino el candidato (o la siguiente palabra)
        i = max(j, i + 1)
    return candidatos


def _elegir(nombres):
    """El ultimo nombre, prefiriendo los que empiezan con mayuscula."""
    if not nombres:
        return None
    con_mayuscula = [n for n in nombres if _es_mayuscula(n)]
    return (con_mayuscula or nombres)[-1]


def extraer_lugar(texto):
    """Devuelve el nombre del lugar tal como lo escribio el usuario, o None."""
    return _elegir([nombre for _, nombre in _candidatos(texto, PREPOSICIONES)]) or _mayusculas_al_final(texto)


def _mayusculas_al_final(texto):
    """
    Sin preposicion ("cuantos grados marca Quito"): las palabras con mayuscula
    del final, si no son la primera palabra de la frase (que va con mayuscula
    por ser la primera) ni el nombre del asistente.
    """
    palabras = _SIGNOS.sub(" ", texto).split()
    partes = []
    for i in range(len(palabras) - 1, 0, -1):
        if not _es_mayuscula(palabras[i]) or normalizar(palabras[i]) in CORTES | {"orbi"}:
            break
        partes.insert(0, palabras[i])
    return " ".join(partes) or None


def extraer_ruta(texto):
    """
    Devuelve (origen, destino) de un viaje; cualquiera puede ser None.
    "aqui" o "mi ubicacion" no cuentan como nombre: eso lo revisa pide_ubicacion.
    """
    candidatos = [(m, n) for m, n in _candidatos(texto, MARCAS_ORIGEN | MARCAS_DESTINO)
                  if normalizar(n) not in EXPRESIONES_UBICACION]
    origen = _elegir([n for m, n in candidatos if m in MARCAS_ORIGEN])
    destino = _elegir([n for m, n in candidatos if m in MARCAS_DESTINO])
    return origen, destino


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
    # "Santo Domingo" es un lugar, no el dia domingo
    t = (" " + normalizar(texto) + " ").replace(" santo domingo ", " santo_domingo ")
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


# ---------------- Destinos dentro de la ciudad ----------------
# "quiero llegar al mercado de la Ofelia", "taxi al parque la Carolina": el destino
# es todo lo que sigue a "a/al/hasta/hacia" (con sus "de" y articulos internos)
# hasta una palabra que ya no es parte del nombre.
MARCAS_IR = {"a", "al", "hasta", "hacia"}
# Verbos tras "a" que no son destino ("ayudame a llegar al ...")
VERBOS_TRAS_A = {"llegar", "ir", "irme", "ver", "buscar", "encontrar", "pedir", "comprar", "saber", "conocer"}
# Palabras que terminan el destino
FIN_DESTINO = {"desde", "dame", "dime", "damelo", "por", "porfa", "porfis", "porfavor", "favor", "con", "y",
               "que", "como", "ahora", "hoy", "manana", "rapido", "urgente", "en", "gracias", "ya", "ahorita",
               "para", "pls", "please", "o", "mas", "cuanto", "cuesta", "cobra", "sale"}
# Primeras palabras de un sitio de la ciudad (no una ciudad): se busca cerca del usuario
SITIOS_LOCALES = {"parque", "mercado", "centro", "hospital", "clinica", "universidad", "colegio", "escuela",
                  "estadio", "museo", "iglesia", "basilica", "catedral", "terminal", "plaza", "hotel", "restaurante",
                  "mall", "calle", "avenida", "av", "barrio", "zoologico", "teatro", "banco", "farmacia",
                  "supermercado", "gasolinera", "cine", "biblioteca", "embajada", "consulado", "ministerio",
                  "municipio", "edificio", "torre", "conjunto", "urbanizacion", "mitad", "mirador", "cerro",
                  "laguna", "volcan", "estacion", "parada", "coliseo", "polideportivo", "cementerio", "feria",
                  "casa", "oficina", "aeropuerto", "panecillo", "comisariato", "megamaxi", "supermaxi"}
ARTICULOS_DESTINO = {"el", "la", "los", "las", "un", "una", "mi", "tu"}


def extraer_destino(texto):
    """'quiero llegar al mercado de la ofelia dame ...' -> 'mercado de la ofelia' (o None)."""
    originales = _SIGNOS.sub(" ", texto).split()
    normalizadas = [normalizar(p) for p in originales]
    for i, marca in enumerate(normalizadas):
        if marca not in MARCAS_IR or i + 1 >= len(normalizadas) or normalizadas[i + 1] in VERBOS_TRAS_A:
            continue
        partes = []
        for orig, norm in zip(originales[i + 1:], normalizadas[i + 1:]):
            if norm in FIN_DESTINO or norm in MARCAS_IR:
                break
            partes.append((orig, norm))
        # Sin articulos ni "de" sueltos en las puntas ("a la mitad del mundo" -> "mitad del mundo")
        while partes and partes[0][1] in ARTICULOS_DESTINO - {"mi", "tu"}:
            partes.pop(0)
        while partes and partes[-1][1] in ARTICULOS_DESTINO | {"de", "del"}:
            partes.pop()
        nombre = " ".join(o for o, _ in partes)
        if nombre and normalizar(nombre) not in EXPRESIONES_UBICACION and partes[0][1] not in NO_LUGAR:
            return nombre
    return None


def es_sitio_local(destino):
    """True si el destino es un sitio de la ciudad ('parque la Carolina'), no una ciudad."""
    palabras = normalizar(destino or "").split()
    return bool(palabras) and (palabras[0] in SITIOS_LOCALES or palabras[0] in ("mi", "tu"))


def ruta_local(texto):
    """
    (origen, destino) de un viaje, con el destino completo de extraer_destino.
    Un origen que es parte del destino ("de la Ofelia" en "mercado de la Ofelia") se descarta.
    """
    origen, destino = extraer_ruta(texto)
    completo = extraer_destino(texto)
    if completo and (not destino or normalizar(destino) in normalizar(completo)):
        destino = completo
    # El origen empieza dentro del nombre del destino: era un "de" del nombre
    if origen and destino and normalizar(origen).split()[0] in normalizar(destino).split():
        origen = None
    return origen, destino
