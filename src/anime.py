"""
Anime sin API keys: buscar una serie, el ranking y los estrenos de la temporada.

Fuentes, en orden (si una falla o no encuentra nada se usa la siguiente):
  1. Kitsu (kitsu.app)
  2. Jikan (datos de MyAnimeList)
  3. Kitsu por su dominio antiguo (kitsu.io)

web/anime.js es la copia en JavaScript; la extraccion del titulo se compara
en tests/test_paridad.py.
"""

import re
import unicodedata

import clima

KITSU = "https://kitsu.app/api/edge"
KITSU_ANTIGUO = "https://kitsu.io/api/edge"
JIKAN = "https://api.jikan.moe/v4"
CANTIDAD_LISTA = 5
LARGO_SINOPSIS = 300

# Palabras que no son parte del titulo ("de que trata Naruto" -> "Naruto")
VACIAS = {
    "que", "de", "del", "trata", "tratan", "sobre", "informacion", "info", "dime", "dame",
    "el", "la", "los", "las", "lo", "anime", "animes", "serie", "series", "cuantos",
    "cuantas", "episodios", "capitulos", "caps", "tiene", "tienen", "puntuacion",
    "calificacion", "nota", "rating", "es", "bueno", "buena", "recomiendas", "me", "un",
    "una", "quiero", "saber", "busca", "buscar", "acerca", "cuentame", "como", "va", "cual",
    "temporadas", "temporada", "hay", "esta", "emision", "sinopsis", "resumen", "datos",
    "ver", "vale", "pena", "y", "o", "por", "favor", "oye", "hola", "en", "a", "al",
    "cuando", "salio", "sale", "estreno", "ano", "genero", "generos", "puedes", "podrias",
    "decir", "decirme", "sabes", "conoces", "the", "mal", "myanimelist", "kitsu",
}
# Palabras cortas que pueden ir dentro de un titulo ("El viaje de Chihiro", "Attack on Titan")
CONECTORES = {"de", "del", "la", "el", "no", "of", "the", "y", "on", "to", "wa", "ga"}

PALABRAS_TOP = {"mejores", "mejor", "top", "ranking", "recomiendame", "recomienda",
                "recomendacion", "recomendaciones", "populares", "recomiendas"}
PALABRAS_TEMPORADA = {"temporada", "estrenos", "estreno", "estrenan", "emision", "nuevos",
                      "nuevo", "actual", "ahora", "salen", "estrenando", "moda", "tendencia", "tendencias", "saliendo"}

# Como se pide un genero -> categoria de Kitsu (las frases de dos palabras van primero)
GENEROS = {
    "ciencia ficcion": "science-fiction", "vida cotidiana": "slice-of-life", "artes marciales": "martial-arts",
    "accion": "action", "romance": "romance", "romantico": "romance", "romanticos": "romance", "amor": "romance",
    "comedia": "comedy", "gracioso": "comedy", "graciosos": "comedy", "terror": "horror", "miedo": "horror",
    "aventura": "adventure", "aventuras": "adventure", "fantasia": "fantasy", "deportes": "sports",
    "deporte": "sports", "misterio": "mystery", "drama": "drama", "psicologico": "psychological", "magia": "magic",
    "musica": "music", "mecha": "mecha", "robots": "mecha", "isekai": "isekai", "escolar": "school-life",
}
NOMBRES_GENERO = {"accion": "acción", "romantico": "romance", "romanticos": "romance", "gracioso": "comedia",
                  "graciosos": "comedia", "miedo": "terror", "fantasia": "fantasía", "psicologico": "tipo psicológico",
                  "musica": "música", "ciencia ficcion": "ciencia ficción", "escolar": "tipo escolar",
                  "deporte": "deportes"}
# Con estas palabras un genero es una recomendacion ("un anime de accion"), no un titulo
PARECIDO = {"parecido", "parecidos", "parecida", "similar", "similares"}
VACIAS |= PARECIDO | {"puedo", "podria", "ver", "veo", "algun", "alguno", "algo", "otro", "otros", "a", "al", "con"}

# Las palabras de ranking y temporada nunca son titulo ("estrenos de anime")
VACIAS |= PALABRAS_TOP | PALABRAS_TEMPORADA | {"estan", "esta", "hay"}

ESTADOS = {
    # Kitsu
    "finished": "terminado", "current": "en emisión", "upcoming": "por estrenar",
    "tba": "por anunciar", "unreleased": "sin estrenar",
    # Jikan
    "Finished Airing": "terminado", "Currently Airing": "en emisión", "Not yet aired": "por estrenar",
}
# Estaciones de Kitsu por mes (invierno = enero a marzo)
ESTACIONES = ["winter"] * 3 + ["spring"] * 3 + ["summer"] * 3 + ["fall"] * 3

AYUDA = ("Pregúntame por un anime ('de qué trata Frieren', 'cuántos episodios tiene One Piece'), "
         "por los mejores ('top anime') o por los estrenos ('animes de esta temporada').")


def _sin_tildes(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _palabras(texto):
    """Palabras originales (sin signos) y su forma normalizada."""
    originales = re.findall(r"[^\s¿?¡!.,;:\"]+", texto)
    return originales, [_sin_tildes(p) for p in originales]


def extraer_titulo(texto):
    """
    El titulo es el ultimo tramo de palabras que no son vacias; los
    conectores cortos se aceptan entre dos palabras del titulo.
    """
    originales, normalizadas = _palabras(texto)
    fin = len(normalizadas) - 1
    while fin >= 0 and normalizadas[fin] in VACIAS:
        fin -= 1
    if fin < 0:
        return None
    inicio = fin
    while inicio > 0:
        anterior = normalizadas[inicio - 1]
        if anterior not in VACIAS:
            inicio -= 1
        elif (anterior in CONECTORES and inicio >= 2 and normalizadas[inicio - 2] not in VACIAS):
            inicio -= 2
        else:
            break
    return " ".join(originales[inicio:fin + 1])


# ------------------------------------------------------------- fuentes

def _kitsu_a_dict(item, base):
    a = item["attributes"]
    nota = a.get("averageRating")
    return {
        "titulo": a.get("canonicalTitle") or "",
        "titulo_ingles": (a.get("titles") or {}).get("en") or "",
        "ano": (a.get("startDate") or "")[:4] or None,
        "episodios": a.get("episodeCount"),
        "nota": float(nota) / 10 if nota else None,  # Kitsu puntua sobre 100
        "estado": ESTADOS.get(a.get("status"), a.get("status") or ""),
        "sinopsis": a.get("synopsis") or "",
        "url": f"{base.replace('/api/edge', '')}/anime/{a.get('slug')}",
        "fuente": "Kitsu",
    }


def _jikan_a_dict(a):
    ano = a.get("year") or ((a.get("aired") or {}).get("prop", {}).get("from", {}).get("year"))
    return {
        "titulo": a.get("title") or "",
        "titulo_ingles": a.get("title_english") or "",
        "ano": str(ano) if ano else None,
        "episodios": a.get("episodes"),
        "nota": a.get("score"),
        "estado": ESTADOS.get(a.get("status"), a.get("status") or ""),
        "sinopsis": a.get("synopsis") or "",
        "url": a.get("url") or "",
        "fuente": "MyAnimeList",
    }


def _kitsu(base, parametros, obtener_json):
    datos = obtener_json(f"{base}/anime", parametros)
    return [_kitsu_a_dict(item, base) for item in datos.get("data", [])]


def _jikan(ruta, parametros, obtener_json):
    datos = obtener_json(f"{JIKAN}{ruta}", parametros)
    return [_jikan_a_dict(a) for a in datos.get("data", [])]


def _primera_con_datos(intentos):
    """
    Redundancia: la primera fuente que responda con algo. [] si alguna respondio
    sin datos (no existe); el error de red solo si todas fallaron.
    """
    error_red, alguna_respondio = None, False
    for intento in intentos:
        try:
            resultado = intento()
        except clima.ERRORES_DE_RED as error:
            error_red = error
            continue
        if resultado:
            return resultado
        alguna_respondio = True
    if error_red and not alguna_respondio:
        raise error_red
    return []


def buscar(titulo, obtener_json):
    return _primera_con_datos([
        lambda: _kitsu(KITSU, {"filter[text]": titulo, "page[limit]": 1}, obtener_json),
        lambda: _jikan("/anime", {"q": titulo, "limit": 1, "sfw": "true"}, obtener_json),
        lambda: _kitsu(KITSU_ANTIGUO, {"filter[text]": titulo, "page[limit]": 1}, obtener_json),
    ])


def genero_de(texto):
    """(nombre, categoria de Kitsu) del genero que pide la frase, si no queda nada mas que pueda ser un titulo."""
    t = " ".join(_palabras(texto)[1])
    for nombre, categoria in GENEROS.items():
        if f" {nombre} " in f" {t} ":
            resto = [p for p in t.replace(nombre, " ").split() if p not in VACIAS]
            return None if resto else (nombre, categoria)
    return None


def por_genero(categorias, obtener_json, cantidad=CANTIDAD_LISTA):
    """Los mejor puntuados que tienen todas esas categorias (solo Kitsu los clasifica asi)."""
    parametros = {"filter[categories]": ",".join(categorias), "filter[subtype]": "TV", "sort": "-averageRating",
                  "page[limit]": cantidad}
    return _primera_con_datos([lambda: _kitsu(KITSU, parametros, obtener_json),
                               lambda: _kitsu(KITSU_ANTIGUO, parametros, obtener_json)])


def parecidos(titulo, obtener_json):
    """(titulo encontrado, lista) de animes que comparten los generos principales; (None, []) si no existe."""
    parametros = {"filter[text]": titulo, "page[limit]": 1, "include": "categories"}
    datos = _primera_con_datos([lambda base=base: [obtener_json(f"{base}/anime", parametros)]
                                for base in (KITSU, KITSU_ANTIGUO)])
    if not datos or not datos[0].get("data"):
        return None, []
    hallado = datos[0]["data"][0]["attributes"].get("canonicalTitle") or titulo
    conocidos = set(GENEROS.values())
    categorias = [c["attributes"]["slug"] for c in datos[0].get("included", [])
                  if c.get("type") == "categories" and c["attributes"]["slug"] in conocidos][:2]
    if not categorias:
        return hallado, []
    # Se piden de mas para quitar las temporadas del mismo anime
    clave = _sin_tildes(titulo)
    lista = [a for a in por_genero(categorias, obtener_json, CANTIDAD_LISTA * 2)
             if clave not in _sin_tildes(a["titulo"] + " " + a["titulo_ingles"])]
    return hallado, lista[:CANTIDAD_LISTA]


def mejores(obtener_json):
    kitsu = {"filter[subtype]": "TV", "sort": "-averageRating", "page[limit]": CANTIDAD_LISTA}
    return _primera_con_datos([
        lambda: _kitsu(KITSU, kitsu, obtener_json),
        lambda: _jikan("/top/anime", {"type": "tv", "limit": CANTIDAD_LISTA, "sfw": "true"}, obtener_json),
        lambda: _kitsu(KITSU_ANTIGUO, kitsu, obtener_json),
    ])


def de_temporada(hoy, obtener_json):
    kitsu = {"filter[season]": ESTACIONES[hoy.month - 1], "filter[seasonYear]": hoy.year,
             "sort": "-userCount", "page[limit]": CANTIDAD_LISTA}
    return _primera_con_datos([
        lambda: _kitsu(KITSU, kitsu, obtener_json),
        lambda: _jikan("/seasons/now", {"limit": CANTIDAD_LISTA, "sfw": "true"}, obtener_json),
        lambda: _kitsu(KITSU_ANTIGUO, kitsu, obtener_json),
    ])


# ----------------------------------------------------------- respuestas

def _nota(a):
    """8.888 -> '8,9/10' (redondeo .5 hacia arriba, igual que en JS)."""
    if not a["nota"]:
        return "sin puntuación"
    decimas = int(clima.redondear(a["nota"] * 10))
    return f"{decimas // 10},{decimas % 10}/10"


def _recortar(texto, largo=LARGO_SINOPSIS):
    """Corta en la ultima palabra completa antes del largo."""
    texto = " ".join(texto.split())
    if len(texto) <= largo:
        return texto
    return texto[:largo].rsplit(" ", 1)[0] + "..."


def _linea_lista(i, a):
    ano = f" ({a['ano']})" if a["ano"] else ""
    return f"{i}. {a['titulo']}{ano}, {_nota(a)}"


def responder(texto, obtener_json, hoy):
    """Devuelve (respuesta, enlaces) con enlaces = [(etiqueta, url)]."""
    palabras = set(_palabras(texto)[1])
    genero = genero_de(texto)
    if palabras & PARECIDO and not genero and extraer_titulo(texto):
        hallado, lista = parecidos(extraer_titulo(texto), obtener_json)
        if not hallado:
            return f"No encontré un anime llamado '{extraer_titulo(texto)}'. Revisa cómo está escrito.", []
        encabezado = f"Animes del mismo género que {hallado}, los mejor puntuados"
    elif genero:
        lista = por_genero([genero[1]], obtener_json)
        encabezado = f"Animes de {NOMBRES_GENERO.get(genero[0], genero[0])} mejor puntuados"
    elif palabras & PALABRAS_TEMPORADA and not extraer_titulo(texto):
        lista = de_temporada(hoy, obtener_json)
        encabezado = "Animes más populares de esta temporada"
    elif palabras & PALABRAS_TOP or not extraer_titulo(texto) and palabras & {"ver", "veo"}:
        lista = mejores(obtener_json)
        encabezado = "Animes mejor puntuados"
    else:
        titulo = extraer_titulo(texto)
        if not titulo:
            return AYUDA, []
        resultados = buscar(titulo, obtener_json)
        if not resultados:
            return f"No encontré un anime llamado '{titulo}'. Revisa cómo está escrito.", []
        a = resultados[0]
        nombre = a["titulo"] + (f" ({a['titulo_ingles']})" if a["titulo_ingles"]
                                and a["titulo_ingles"] != a["titulo"] else "")
        datos = [a["ano"], f"{a['episodios']} episodios" if a["episodios"] else None, a["estado"]]
        respuesta = (f"{nombre}: {', '.join(d for d in datos if d)}. "
                     f"Puntuación: {_nota(a)} en {a['fuente']}.")
        if a["sinopsis"]:
            respuesta += f"\nSinopsis (en inglés): {_recortar(a['sinopsis'])}"
        return respuesta, [(f"Ver en {a['fuente']}", a["url"])]
    if not lista:
        return "No pude obtener la lista de animes ahora. Prueba más tarde.", []
    lineas = [f"{encabezado} ({lista[0]['fuente']}):"]
    lineas += [_linea_lista(i, a) for i, a in enumerate(lista, 1)]
    return "\n".join(lineas), [(a["titulo"], a["url"]) for a in lista[:3]]
