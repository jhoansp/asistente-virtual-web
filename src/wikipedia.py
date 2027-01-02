"""
Cultura general con Wikipedia y Wikidata, sin API key.

Tipos de pregunta, de mas a menos segura:
  dato     "capital de Francia", "presidente de Ecuador", "cuando nacio Messi":
           un valor exacto de Wikidata.
  palabra  "que significa efimero": el articulo si se llama asi; si no, el enlace al diccionario.
  resumen  "quien fue Simon Bolivar", "que es la fotosintesis": el comienzo del
           articulo de Wikipedia.
  abierta  "por que el cielo es azul": solo el enlace a la busqueda, sin inventar.
  buscar   cualquier otra pregunta que el modelo no conoce ("cuanto pesa un
           elefante"): el articulo mas cercano, diciendo que no es la respuesta exacta.

Solo se consulta Wikimedia cuando la persona pregunta. Si Wikipedia no responde
se usa la descripcion corta de Wikidata. El texto de Wikipedia es CC BY-SA 4.0
(se cita y se enlaza el articulo); los datos de Wikidata son CC0.
"""

import re
import urllib.parse
from datetime import date

import clima
import contabilidad
import seguimiento
from features import normalizar
from utilidades import NOMBRES_MES, numero

URL_WIKIPEDIA = "https://es.wikipedia.org/w/api.php"
URL_WIKIDATA = "https://www.wikidata.org/w/api.php"
LARGO_RESUMEN = 420  # letras del resumen: dos o tres frases

# Saludos y muletillas que rodean la pregunta
_INICIO = re.compile(r"^(?:(?:oye|orbi|hola|buenas|ey|a ver|por favor|porfa|perdon|una consulta|una cosa|una pregunta|dime|"
                     r"sabes|quiero saber|quisiera saber|necesito saber|me puedes decir|puedes decirme|me podrias decir|y)\s+)+")
_FINAL = re.compile(r"(?:\s+(?:por favor|porfa|porfis|gracias|de antemano|ya|hoy|ahora|actual|actualmente|orbi))+$")

# clave -> (patron con el nombre en el grupo 1, propiedades de Wikidata, frase para Wikipedia si falta el dato)
_ART = r"(?:el |la |los |las |un |una )?"
DATOS = [(clave, re.compile(patron), propiedades, frase) for clave, patron, propiedades, frase in [
    ("capital", rf"^(?:(?:cual|que ciudad|que) es )?(?:la )?capital (?:de|del) {_ART}(.+)$", ["P36"], "capital de {}"),
    ("presidente", r"^(?:(?:quien es|como se llama) )?(?:el |la )?(?:actual )?president[ea](?: actual)?(?: (?:de|del) "
                   rf"{_ART}(.+))?$", ["P35", "P488"], "presidente de {}"),
    ("gobierno", r"^(?:(?:quien es|como se llama) )?(?:el |la )?(?:actual )?(?:primer ministro|primera ministra|jefe de gobierno)"
                 rf"(?: (?:de|del) {_ART}(.+))$", ["P6"], "primer ministro de {}"),
    ("alcalde", rf"^(?:(?:quien es|como se llama) )?(?:el |la )?(?:actual )?alcald(?:e|esa) (?:de|del) {_ART}(.+)$", ["P6"],
     "alcalde de {}"),
    ("poblacion", r"^(?:(?:cuantos habitantes|cuanta gente|cuantas personas|que poblacion) (?:hay|tiene|viven?)(?: en)?|"
                  rf"(?:cual es )?(?:la )?poblacion (?:de|del)) {_ART}(.+)$", ["P1082"], "población de {}"),
    ("moneda", rf"^(?:(?:cual es|que) )?(?:la )?moneda (?:oficial )?(?:de|del|usan en|se usa en|hay en|tiene) {_ART}(.+)$",
     ["P38"], "moneda de {}"),
    ("idioma", r"^(?:en )?(?:(?:cual es|cuales son|que) )?(?:el |los )?idiomas? (?:oficial(?:es)? )?(?:se hablan? |hablan |oficial(?:es)? )?"
               rf"(?:en|de|del) {_ART}(.+)$", ["P37"], "idioma de {}"),
    ("superficie", rf"^(?:cual es )?(?:la )?(?:superficie|extension) (?:de|del) {_ART}(.+)$", ["P2046"], "superficie de {}"),
    ("nacimiento", r"^(?:cuando|en que ano|en que fecha|que dia) nacio (.+)$", ["P569"], "{}"),
    ("lugar", r"^(?:en )?(?:donde|que ciudad|que pais) nacio (.+)$", ["P19"], "{}"),
    ("muerte", r"^(?:cuando|en que ano|en que fecha|que dia) (?:murio|fallecio) (.+)$", ["P570"], "{}"),
    ("edad", rf"^(?:cuantos anos|que edad) tiene {_ART}(.+)$", ["P569", "P570"], "edad de {}"),
    ("altura", rf"^(?:cuanto mide|que altura tiene|(?:cual es )?(?:la )?(?:altura|altitud) (?:de|del)) {_ART}(.+)$",
     ["P2044", "P2048"], "{}"),
    ("autor", r"^(?:quien escribio|(?:quien es )?(?:el |la )?autora? (?:de|del)) (.+)$", ["P50", "P170"], "{}"),
    ("director", r"^(?:quien dirigio|(?:quien es )?(?:el |la )?directora? de la pelicula) (.+)$", ["P57"], "{} película"),
    ("pintor", r"^quien pinto (.+)$", ["P170"], "{}"),
    ("inventor", rf"^quien (?:invento|descubrio) {_ART}(.+)$", ["P61"], "{}"),
]]
# Nombre en la frase -> como buscarlo (los que Wikidata no pone primero)
ALIAS = {"eeuu": "estados unidos", "ee uu": "estados unidos", "usa": "estados unidos", "inglaterra": "reino unido",
         "holanda": "países bajos", "mona lisa": "la gioconda", "la mona lisa": "la gioconda", "bombilla": "lámpara incandescente", "bombillo": "lámpara incandescente"}
# Jefe del gobierno y no del Estado: en España el jefe del Estado es el rey
PRESIDENTE_GOBIERNO = {"espana"}

_RESUMEN = re.compile(rf"^(?:quien(?:es)? (?:es|fue|era|son|fueron)|que (?:es|son|fue|era|significa)|que quiere decir|definicion de|"
                      r"hablame (?:de|del|sobre)|cuentame (?:de|del|sobre)|informacion (?:de|del|sobre)|"
                      r"busca(?:r)? en wikipedia|wikipedia)(?: la palabra)? (?:el |la |los |las |un |una |unos |unas )?(.+)$")
# Se reconocen antes que el modelo: una persona con nombre ("quien es messi", que toma por un equipo) y una
# definicion corta ("que es el bitcoin", que toma por el precio)
_PERSONA = re.compile(r"^(?:quien (?:es|fue|era) (?!(?:el|la|los|las|un|una|mas)\b)|que (?:es|son) (?:el|la|los|las|un|una) "
                      r"(?=\S+(?: (?:de )?\S+)?$))(.+)$")
_PALABRA = re.compile(r"^(?:que significa|que quiere decir|definicion de|significado de)(?: la palabra)? (?:el |la )?(\S+)$")
# Lo que no es un tema de enciclopedia: pronombres, comparaciones y frases dirigidas a Orbi
_SIN_TEMA = re.compile(r"^(?:mi|tu|su|mejor|peor|quien|que|lo|ese|esa|eso|este|esta|esto|ella|ellos|ellas|usted|hoy)\b|^el$|"
                       r"\b(?:me|te|tu|mi|yo|orbi)\b")
_PREGUNTA = re.compile(r"^(?:quien(?:es)?|cuando|cuantos?|cuantas?|donde|en donde|cual(?:es)?|como funcionan?|en que) .+")
_POR_QUE = re.compile(r"^por que .+")  # un articulo casi nunca lo responde: se da la busqueda
# "El rio mas largo", "el primero en...": el titulo debe decirlo tambien, o seria un rio largo cualquiera
_EN_TITULO = {"mas", "menos", "mayor", "menor", "mejor", "peor", "primer", "primero", "primera"}
# Palabras sin contenido: no cuentan para saber si el articulo habla de lo que se pregunto
_VACIAS = set("""a al ante cual cuales cuando cuanta cuantas cuanto cuantos como de del donde el en es esta este fue funciona
    funcionan ha hay la las lo los mi o para por que quien quienes se son su sus tiene un una y pesa mide""".split())


def _limpiar(texto):
    return _FINAL.sub("", _INICIO.sub("", normalizar(texto)))


def _como_se_escribio(texto, nombre):
    """El nombre con sus tildes y eñes ("montana" -> "montaña"), que el buscador distingue."""
    palabras = re.findall(r"[^\W_]+", texto.lower())
    planas, buscadas = [normalizar(p) for p in palabras], nombre.split()
    for i in range(len(planas) - len(buscadas) + 1):
        if planas[i:i + len(buscadas)] == buscadas:
            return " ".join(palabras[i:i + len(buscadas)])
    return nombre


def detectar_dato(texto, pais=contabilidad.PAIS_POR_DEFECTO):
    """{"tipo": "dato", ...} si pide un dato exacto o pregunta por una persona con nombre; si no, None."""
    t = _limpiar(texto)
    for clave, patron, _, _ in DATOS:
        m = patron.match(t)
        if m:
            # "quien es el presidente": el del pais de la persona
            nombre = m.group(1) and _como_se_escribio(texto, m.group(1)) or contabilidad.NOMBRES_PAIS.get(pais, pais)
            return {"tipo": "dato", "clave": clave, "nombre": nombre} if nombre else None
    m = _PERSONA.match(t)
    return {"tipo": "resumen", "nombre": _como_se_escribio(texto, m.group(1))} if m and not _SIN_TEMA.search(m.group(1)) else None


def detectar(texto, pais=contabilidad.PAIS_POR_DEFECTO):
    """Como detectar_dato, y ademas resumenes y preguntas abiertas: para cuando el modelo no sabe de que se habla."""
    dato = detectar_dato(texto, pais)
    if dato:
        return dato
    t = _limpiar(texto)
    m = _PALABRA.match(t) or _RESUMEN.match(t)
    if m:
        tipo = "palabra" if _PALABRA.match(t) else "resumen"
        return {"tipo": tipo, "nombre": _como_se_escribio(texto, m.group(1))} if not _SIN_TEMA.search(m.group(1)) else None
    # A la busqueda van solo las palabras con contenido: exige que esten todas
    if _POR_QUE.match(t):
        return {"tipo": "abierta", "nombre": _como_se_escribio(texto, t)} if not _SIN_TEMA.search(t[8:]) else None
    contenido = " ".join(_contenido(_como_se_escribio(texto, t))) if _PREGUNTA.match(t) else ""
    return {"tipo": "buscar", "nombre": contenido} if contenido and not _SIN_TEMA.search(contenido) else None


def _contenido(t):
    return [p for p in t.split() if normalizar(p) not in _VACIAS]


# --------------------------------------------------------------- Wikipedia

def recortar(extracto, largo=LARGO_RESUMEN):
    """El primer parrafo sin pronunciaciones, hasta 'largo' letras y terminado en frase completa."""
    t = re.sub("[\u200b\u200e\u200f\u00ad]", "", extracto).replace("\u00a0", " ").strip().split("\n")[0]
    # "(pronunciacion en aleman: /.../ ();": solo estorba; lo demas del parentesis se queda
    t = re.sub(r"\((?:pronunciaci[oó]n|en [a-záéíóúñ]+,? pronunciado|pronunciado|AFI)[^();]*(?:\([^()]*\))?\s*;?\s*", "(", t)
    # Espacios que se pierden al quitar las notas: "Unidas(NN. UU.)", "mayúsculas)es", "Hispanoamérica,es", "Sul )"
    t = re.sub(r"(?<=[a-záéíóúñ])\(", " (", t)
    t = re.sub(r"([),])(?=[a-záéíóúñ])", r"\1 ", t)
    t = re.sub(r"\s+\)", ")", t)
    # Escritura japonesa o china: "Son Goku (孫 悟空, Son Goku?)"
    t = re.sub(r"\s*\([^()]*[\u3040-\u30ff\u4e00-\u9fff][^()]*\)", "", t)
    t = re.sub(r"/[^/\s][^/]{0,60}/\s*;?\s*", "", t)
    t = re.sub(r"\(\s*[;,]?\s*", "(", t)
    t = re.sub(r"\s*\(\)", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    corte = 0
    # Fin de frase: punto tras una palabra de 3 letras o mas (no "n. 1879" ni "Washington D. C.") y mayuscula despues
    for m in re.finditer(r"[a-záéíóúñü0-9)»\"\]]{3}\.(?= [A-ZÁÉÍÓÚÑ¿¡«\"]|$)", t):
        if m.end() > largo:
            break
        corte = m.end()
    if corte:
        return t[:corte]
    return t if len(t) <= largo else t[:t.rfind(" ", 0, largo)].rstrip(" ,;:") + "…"


def enlace_articulo(titulo):
    return "https://es.wikipedia.org/wiki/" + urllib.parse.quote(titulo.replace(" ", "_"), safe="()_,.-'!*~")


def enlace_busqueda(nombre):
    return "https://es.wikipedia.org/w/index.php?" + urllib.parse.urlencode({"search": nombre})


def _pedir(url, parametros, obtener_json):
    """Las APIs de Wikimedia avisan de algunos errores con 200 y un campo "error" ("search is too busy")."""
    datos = obtener_json(url, {"format": "json", "origin": "*", **parametros})
    if "error" in datos:
        raise OSError("Wikimedia devolvió un error")
    return datos


def titulos(nombre):
    """Como puede llamarse el articulo: "simon bolivar" -> ["Simon bolivar", "Simon Bolivar"]; "iva" -> ["Iva", "IVA"]."""
    primera = nombre[:1].upper() + nombre[1:]
    todas = " ".join(p[:1].upper() + p[1:] for p in nombre.split(" "))
    return list(dict.fromkeys([primera, todas] + ([nombre.upper()] if len(nombre) <= 5 else [])))


_EXTRACTO = {"action": "query", "formatversion": 2, "prop": "extracts|pageprops", "exintro": 1, "explaintext": 1,
             "exlimit": 5, "ppprop": "disambiguation|wikibase_item", "redirects": 1}


def _articulo(pagina):
    return {"titulo": pagina["title"], "texto": recortar(pagina["extract"]),
            "id": pagina.get("pageprops", {}).get("wikibase_item")}


def _ambigua(pagina):
    return "disambiguation" in pagina.get("pageprops", {})


def por_titulo(nombre, obtener_json):
    """
    El articulo que se llama asi, siguiendo las redirecciones de Wikipedia ("Messi" -> "Lionel Messi").
    "ambiguo" si es una lista de significados ("Mercurio"); None si no hay.
    """
    consulta = _pedir(URL_WIKIPEDIA, {**_EXTRACTO, "titles": "|".join(titulos(nombre))}, obtener_json).get("query") or {}
    cambios = {c["from"]: c["to"] for c in consulta.get("normalized", []) + consulta.get("redirects", [])}
    paginas = {p["title"]: p for p in consulta.get("pages", []) if p.get("extract")}
    ambigua = False
    for titulo in titulos(nombre):
        for _ in range(3):  # una redireccion puede llevar a otra
            titulo = cambios.get(titulo, titulo)
        p = paginas.get(titulo)
        if p and not _ambigua(p):
            return _articulo(p)
        ambigua = ambigua or bool(p)
    return "ambiguo" if ambigua else None


def _raiz(palabra):
    """Comienzo de la palabra sin su terminacion: "altas" y "alto" -> "alt", "planetas" -> "plane"."""
    p = normalizar(palabra)[:5]
    return re.sub(r"[aeos]+$", "", p) if len(p) > 3 else p


def por_busqueda(nombre, obtener_json):
    """Los articulos que encuentra el buscador y que de verdad hablan de lo buscado, en su orden."""
    datos = _pedir(URL_WIKIPEDIA, {**_EXTRACTO, "generator": "search", "gsrsearch": nombre, "gsrlimit": 5}, obtener_json)
    buscadas = [_raiz(b) for b in _contenido(nombre) or nombre.split()]
    hallados = []
    for p in sorted((datos.get("query") or {}).get("pages", []), key=lambda p: p.get("index", 99)):
        if _ambigua(p) or not p.get("extract"):
            continue
        # El buscador siempre devuelve algo, aunque no tenga que ver: deben estar todas las palabras
        palabras = normalizar(p["title"] + " " + p["extract"]).split()
        if all(any(x.startswith(b) for x in palabras) for b in buscadas):
            hallados.append(_articulo(p))
    return hallados


def articulo(nombre, obtener_json):
    """{titulo, texto, id} del articulo sobre ese nombre, {opciones: [titulos]} si es ambiguo o None si no hay."""
    exacto = por_titulo(nombre, obtener_json)
    if exacto and exacto != "ambiguo":
        return exacto
    hallados = por_busqueda(nombre, obtener_json)
    if exacto == "ambiguo":
        # Solo los que llevan el nombre en el titulo: "Mercurio (planeta)", "Mercurio (elemento)"
        opciones = [a["titulo"] for a in hallados if normalizar(nombre) in normalizar(a["titulo"])]
        # Primero los que empiezan por el nombre
        opciones.sort(key=lambda o: not normalizar(o).startswith(normalizar(nombre)))
        return {"opciones": opciones[:4]}
    return hallados[0] if hallados else None


# ---------------------------------------------------------------- Wikidata

def entidades(nombre, obtener_json):
    """[{id, nombre, descripcion}] que se llaman asi en Wikidata: para cuando Wikipedia no responde o es ambigua."""
    datos = _pedir(URL_WIKIDATA, {"action": "wbsearchentities", "search": nombre, "language": "es", "uselang": "es",
                                  "type": "item", "limit": 5}, obtener_json)
    # El nombre debe estar en la etiqueta: por alias "messi" tambien encuentra la ciudad de Mesina
    return [{"id": e["id"], "nombre": e["label"], "descripcion": e.get("description", "")}
            for e in datos.get("search", []) if e.get("label") and "desambiguación" not in e.get("description", "")
            and set(normalizar(nombre).split()) <= set(normalizar(e["label"]).split())]


def _tiempo(calificadores, propiedad):
    """La fecha de un calificador como texto comparable, o ''."""
    for c in calificadores.get(propiedad, []):
        if c.get("datavalue"):
            return c["datavalue"]["value"]["time"]
    return ""


def vigentes(afirmaciones):
    """[(valor, fecha del dato)] validos hoy: los preferidos o, si no hay, los que no terminaron; el mas reciente primero."""
    con_valor = [a for a in afirmaciones if a["rank"] != "deprecated" and a["mainsnak"].get("datavalue")]
    preferidas = [a for a in con_valor if a["rank"] == "preferred"]
    # P582: fecha de fin. Un presidente que ya termino no se da aunque sea el unico
    elegidas = [a for a in preferidas or con_valor if "P582" not in a.get("qualifiers", {})]
    fechas = [(a["mainsnak"]["datavalue"]["value"],
               _tiempo(a.get("qualifiers", {}), "P585") or _tiempo(a.get("qualifiers", {}), "P580")) for a in elegidas]
    return sorted(fechas, key=lambda x: x[1], reverse=True)


def _afirmaciones(entidad, propiedad, obtener_json):
    datos = _pedir(URL_WIKIDATA, {"action": "wbgetclaims", "entity": entidad, "property": propiedad}, obtener_json)
    return vigentes((datos.get("claims") or {}).get(propiedad, []))


def _nombres(ids, obtener_json):
    """Los nombres en español de unos elementos de Wikidata ("Q2900" -> "Quito")."""
    datos = _pedir(URL_WIKIDATA, {"action": "wbgetentities", "ids": "|".join(ids), "props": "labels",
                                  "languages": "es", "languagefallback": 1}, obtener_json)
    nombres = [datos["entities"][i].get("labels", {}).get("es", {}).get("value") for i in ids]
    return [n for n in nombres if n]


def fecha_texto(valor):
    """Fecha de Wikidata -> '14 de marzo de 1879', 'marzo de 1879' o '1879' segun lo que se sepa; None si es menos precisa."""
    m = re.match(r"([+-])(\d+)-(\d\d)-(\d\d)T", valor["time"])
    if not m or valor["precision"] < 9:
        return None
    signo, anio, mes, dia = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
    texto = f"{anio} a. C." if signo == "-" else str(anio)
    if valor["precision"] >= 10:
        texto = f"{NOMBRES_MES[mes - 1]} de {texto}"
    return f"{dia} de {texto}" if valor["precision"] >= 11 else texto


def _partes(valor):
    """(anio, mes, dia) de una fecha exacta despues de Cristo, o None."""
    m = re.match(r"\+(\d+)-(\d\d)-(\d\d)T", valor["time"])
    return tuple(int(x) for x in m.groups()) if m and valor["precision"] >= 11 else None


def _anios(desde, hasta):
    return hasta[0] - desde[0] - (hasta[1:] < desde[1:])


# Unidad de Wikidata -> (factor, unidad en que se muestra)
UNIDADES = {"Q11573": (1, "m"), "Q174728": (0.01, "m"), "Q828224": (1000, "m"), "Q712226": (1, "km²"),
            "Q35852": (0.01, "km²"), "Q25343": (0.000001, "km²")}


def _medida(valor):
    unidad = UNIDADES.get(valor["unit"].rsplit("/", 1)[-1])
    if not unidad:
        return None
    return f"{numero(float(valor['amount']) * unidad[0], 2)} {unidad[1]}"


def _unir(nombres):
    return nombres[0] if len(nombres) == 1 else ", ".join(nombres[:-1]) + " y " + nombres[-1]


_CON_NOMBRES = {
    "capital": "La capital de {} es {}.", "presidente": "{1} ocupa la presidencia de {0}.",
    "gobierno": "{1} encabeza el gobierno de {0}.", "alcalde": "{1} está al frente de la alcaldía de {0}.",
    "moneda": "En {} se usa: {}.", "idioma": "Idioma oficial de {}: {}.", "lugar": "{} nació en {}.",
    "autor": "Autoría de {}: {}.", "director": "Dirección de {}: {}.", "pintor": "{} es obra de {}.",
    "inventor": "{}: su invención o descubrimiento se atribuye a {}.",
}
VARIOS = {"moneda", "idioma", "autor", "director", "inventor"}  # los demas datos tienen un solo valor


def _escribir(plantilla, a, b):
    return plantilla.replace("{0}", a).replace("{1}", b) if "{0}" in plantilla else (
        plantilla.replace("{}", a, 1).replace("{}", b, 1))


def _peliculas(nombre, obtener_json):
    """Como articulo, para una pelicula: {opciones} si hay varias con ese nombre ("Titanic")."""
    hallados = por_busqueda(f"{nombre} película", obtener_json)
    iguales = [a for a in hallados if re.match(re.escape(normalizar(nombre)) + r"(?: pelicula\b.*)?$", normalizar(a["titulo"]))]
    if len(iguales) > 1:
        return {"opciones": [a["titulo"] for a in iguales][:4]}
    return (iguales or hallados or [None])[0]


def _tema(clave, nombre, obtener_json):
    """{id, nombre, titulo} de lo que se pregunta; titulo es None si no se sabe su articulo. None si no hay."""
    buscado = ALIAS.get(normalizar(nombre), nombre)
    try:
        a = _peliculas(nombre, obtener_json) if clave == "director" else articulo(buscado, obtener_json)
    except clima.ERRORES_DE_RED:
        a = None
    if a and a.get("id"):
        # "Titanic (película de 1997)" -> "Titanic"
        return {"id": a["id"], "nombre": re.sub(r" \([^()]*\)$", "", a["titulo"]), "titulo": a["titulo"]}
    if clave == "director" and a and a.get("opciones"):
        return a
    parecidas = entidades(buscado, obtener_json) if clave != "director" else []
    return {**parecidas[0], "titulo": None} if parecidas else None


def dato(clave, nombre, obtener_json, hoy):
    """(texto, tema) del dato pedido, (None, {opciones}) si hay que elegir o None si Wikidata no lo tiene."""
    propiedades = next(d[2] for d in DATOS if d[0] == clave)
    if clave == "presidente" and normalizar(nombre) in PRESIDENTE_GOBIERNO:
        propiedades = ["P6"]
    tema = _tema(clave, nombre, obtener_json)
    if not tema:
        return None
    if "opciones" in tema:
        return None, tema
    valores = [_afirmaciones(tema["id"], p, obtener_json) for p in propiedades]
    texto = _texto_dato(clave, tema["nombre"][:1].upper() + tema["nombre"][1:], valores, obtener_json, hoy)
    return (texto, tema) if texto else None


def _texto_dato(clave, nombre, valores, obtener_json, hoy):
    if clave in ("presidente", "autor"):
        # Jefe de Estado o, en una organizacion ("la FIFA"), quien la preside; autor o creador
        valores = [next((v for v in valores if v), [])]
    primero = valores[0][0] if valores[0] else None
    if clave == "altura":
        medidas = [_medida(v[0][0]) for v in valores if v]
        medida = next((m for m in medidas if m), None)
        return f"{nombre} mide {medida}." if medida else None
    if not primero:
        return None
    valor, cuando = primero
    if clave in _CON_NOMBRES:
        ids = [v["id"] for v, _ in (valores[0][:5] if clave in VARIOS else valores[0][:1]) if "id" in v]
        nombres = _nombres(ids, obtener_json) if ids else []
        return _escribir(_CON_NOMBRES[clave], nombre, _unir(nombres)).replace("..", ".") if nombres else None
    if clave == "poblacion":
        anio = f" ({cuando[1:5]})" if cuando else ""
        return f"{nombre} tiene {numero(float(valor['amount']), 0)} habitantes{anio}."
    if clave == "superficie":
        medida = _medida(valor)
        return f"La superficie de {nombre} es de {medida}." if medida else None
    fecha = fecha_texto(valor)
    if not fecha:
        return None
    exacta = "el " if valor["precision"] >= 11 else "en "
    if clave == "nacimiento":
        return f"{nombre} nació {exacta}{fecha}."
    if clave == "muerte":
        return f"{nombre} murió {exacta}{fecha}."
    # Edad: la de hoy o la que tenia al morir
    nacio = _partes(valor)
    fin = valores[1][0][0] if valores[1] else None
    murio = _partes(fin) if fin else None
    if not nacio or (fin and not murio):
        return None
    if murio:
        return f"{nombre} vivió {_anios(nacio, murio)} años: nació el {fecha} y murió el {fecha_texto(fin)}."
    edad = _anios(nacio, (hoy.year, hoy.month, hoy.day))
    return f"{nombre} tiene {edad} años: nació el {fecha}." if edad < 120 else None


# ---------------------------------------------------------------- entrada

CAMBIAN = {"presidente", "gobierno", "alcalde"}


def _elegir(nombre, opciones):
    """Respuesta cuando un nombre es varias cosas: un enlace por cada una."""
    return (f"'{nombre[:1].upper() + nombre[1:]}' puede ser varias cosas. Elige una o pregúntame con más detalle:",
            [(t, enlace_articulo(t)) for t in opciones] + [("Buscar en Wikipedia", enlace_busqueda(nombre))])


def _sin_respuesta(nombre):
    return ("No encontré una respuesta segura a eso. Prueba con el nombre de la persona, el lugar o el tema, o búscalo aquí:",
            [("Buscar en Wikipedia", enlace_busqueda(nombre))])


def _resumen(nombre, obtener_json, prefijo=""):
    """El articulo de Wikipedia; si Wikipedia falla, la descripcion de Wikidata. Con prefijo, es una busqueda."""
    buscado = ALIAS.get(normalizar(nombre), nombre)
    busqueda = [("Buscar en Wikipedia", enlace_busqueda(buscado))]
    try:
        # Una pregunta entera no es el titulo de un articulo: directo al buscador
        if prefijo:
            exigidas = [_raiz(p) for p in normalizar(buscado).split() if p in _EN_TITULO]
            a = next((x for x in por_busqueda(buscado, obtener_json)
                      if all(any(t.startswith(e) for t in normalizar(x["titulo"]).split()) for e in exigidas)), None)
        else:
            a = articulo(buscado, obtener_json)
    except clima.ERRORES_DE_RED:
        parecidas = [] if prefijo else [e for e in entidades(buscado, obtener_json) if e["descripcion"]]
        if not parecidas:
            raise
        e = parecidas[0]
        return f"{e['nombre']}: {e['descripcion']}.\nFuente: Wikidata (Wikipedia no respondió ahora).", busqueda
    if not a and prefijo:
        return _sin_respuesta(nombre)
    if not a:
        return f"No encontré nada sobre '{nombre}' en Wikipedia. Revisa cómo está escrito o búscalo aquí:", busqueda
    if "opciones" in a:
        return _elegir(nombre, a["opciones"])
    return (f"{prefijo.format(a['titulo'])}{a['texto']}\nFuente: Wikipedia (CC BY-SA 4.0).",
            [(f"Leer '{a['titulo']}' en Wikipedia", enlace_articulo(a["titulo"]))])


def _palabra(palabra, obtener_json):
    """El significado de una palabra: el articulo que se llama asi o, si no hay, el enlace al diccionario."""
    diccionario = [(f"Ver '{palabra}' en el diccionario de la RAE", "https://dle.rae.es/" + urllib.parse.quote(palabra))]
    try:
        a = por_titulo(palabra, obtener_json)
    except clima.ERRORES_DE_RED:
        a = None
    if not a or a == "ambiguo":
        return f"No tengo un diccionario, pero aquí puedes ver qué significa '{palabra}':", diccionario
    return (f"{a['texto']}\nFuente: Wikipedia (CC BY-SA 4.0).",
            [(f"Leer '{a['titulo']}' en Wikipedia", enlace_articulo(a["titulo"]))] + diccionario)


def responder(datos, obtener_json=clima.obtener_json_http, hoy=None):
    """(respuesta, enlaces) de una pregunta ya reconocida con detectar."""
    nombre = datos["nombre"]
    if datos["tipo"] == "resumen":
        return _resumen(nombre, obtener_json)
    if datos["tipo"] == "palabra":
        return _palabra(nombre, obtener_json)
    if datos["tipo"] == "abierta":
        return _sin_respuesta(nombre)
    if datos["tipo"] == "buscar":
        return _resumen(nombre, obtener_json, "No tengo la respuesta exacta. Lo más cercano en Wikipedia es «{}»:\n")
    falta = "No tengo ese dato exacto"
    try:
        encontrado = dato(datos["clave"], nombre, obtener_json, hoy or date.today())
    except clima.ERRORES_DE_RED:
        # Sin Wikidata: lo que diga Wikipedia, avisando de que el dato no se pudo mirar
        encontrado, falta = None, "No pude consultar el dato exacto ahora"
    if encontrado:
        texto, tema = encontrado
        if not texto:
            return _elegir(nombre, tema["opciones"])
        nota = ", que puede tardar en recoger un cambio reciente" if datos["clave"] in CAMBIAN else ""
        # Sin el titulo se usa la direccion oficial que lleva al articulo en español de ese elemento
        url = enlace_articulo(tema["titulo"]) if tema["titulo"] else (
            f"https://www.wikidata.org/wiki/Special:GoToLinkedPage/eswiki/{tema['id']}")
        return f"{texto}\nFuente: Wikidata{nota}.", [("Leer más en Wikipedia", url)]
    frase = next(d[3] for d in DATOS if d[0] == datos["clave"]).format(nombre)
    if datos["clave"] in CAMBIAN:
        # Un articulo parecido podria hablar del cargo de otra institucion
        return f"{falta}. Puedes buscarlo aquí:", [("Buscar en Wikipedia", enlace_busqueda(frase))]
    return _resumen(frase, obtener_json, falta + ". Lo más cercano en Wikipedia es «{}»:\n")


_NOMBRE_SEGUIDO = re.compile(r"^(?:de |del |en |a )?(?:el |la |los |las )?(.+)$")


def seguir(resto, anterior, pais=contabilidad.PAIS_POR_DEFECTO):
    """"¿y la de Peru?" tras "capital de Francia" -> la misma pregunta con otro nombre; None si no aplica."""
    if detectar_dato(resto, pais):
        return resto
    t = re.sub(r"^(?:el|la|los|las) (?=(?:de|del) )", "", _limpiar(resto))
    previo = detectar(anterior, pais) if anterior else None
    # Un nombre corto: una frase larga es otra pregunta
    if not previo or previo["tipo"] in ("buscar", "abierta") or not t or len(t.split()) > 5 or _PREGUNTA.match(t) or _RESUMEN.match(t):
        return None
    frase = _limpiar(anterior)
    # "¿y mañana?" o "¿y en Lima?" tras una capital son del clima; "¿y en Brasil?" si vale tras "idioma ... en Suiza"
    if seguimiento.expresion_dia(t) or (t.startswith("en ") and " en " not in f" {frase} "):
        return None
    nombre = _como_se_escribio(resto, _NOMBRE_SEGUIDO.match(t).group(1))
    viejo = normalizar(previo["nombre"])
    # "quien es el presidente" (sin pais) y luego "¿y el de Peru?"
    return frase[:-len(viejo)] + nombre if frase.endswith(viejo) else f"{frase} de {nombre}"
