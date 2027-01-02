"""
Cultura general con Wikipedia y Wikidata, sin API key.

Tres tipos de pregunta, de mas a menos segura:
  dato     "capital de Francia", "presidente de Ecuador", "cuando nacio Messi":
           un valor exacto de Wikidata.
  resumen  "quien fue Simon Bolivar", "que es la fotosintesis": el comienzo del
           articulo de Wikipedia.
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
    ("autor", r"^(?:quien escribio|(?:quien es )?(?:el |la )?autora? (?:de|del)) (.+)$", ["P50"], "{}"),
    ("director", r"^(?:quien dirigio|(?:quien es )?(?:el |la )?directora? de la pelicula) (.+)$", ["P57"], "{} película"),
    ("pintor", r"^quien pinto (.+)$", ["P170"], "{}"),
    ("inventor", rf"^quien (?:invento|descubrio) {_ART}(.+)$", ["P61"], "{}"),
]]
# Nombre en la frase -> como buscarlo (los que Wikidata no pone primero)
ALIAS = {"eeuu": "estados unidos", "ee uu": "estados unidos", "usa": "estados unidos", "inglaterra": "reino unido",
         "holanda": "países bajos", "mona lisa": "la gioconda", "la mona lisa": "la gioconda"}
# Jefe del gobierno y no del Estado: en España el jefe del Estado es el rey
PRESIDENTE_GOBIERNO = {"espana"}

_RESUMEN = re.compile(rf"^(?:quien(?:es)? (?:es|fue|era|son|fueron)|que (?:es|son|fue|era|significa)|que quiere decir|definicion de|"
                      r"hablame (?:de|del|sobre)|cuentame (?:de|del|sobre)|informacion (?:de|del|sobre)|"
                      r"busca(?:r)? en wikipedia|wikipedia)(?: la palabra)? (?:el |la |los |las |un |una |unos |unas )?(.+)$")
# Se reconocen antes que el modelo: una persona con nombre ("quien es messi", que toma por un equipo) y una
# definicion corta ("que es el bitcoin", que toma por el precio)
_PERSONA = re.compile(r"^(?:quien (?:es|fue|era) (?!(?:el|la|los|las|un|una|mas)\b)|que (?:es|son) (?:el|la|los|las|un|una) "
                      r"(?=\S+(?: (?:de )?\S+)?$))(.+)$")
# Lo que no es un tema de enciclopedia: pronombres, comparaciones y frases dirigidas a Orbi
_SIN_TEMA = re.compile(r"^(?:mi|tu|su|mejor|peor|quien|que|lo|ese|esa|eso|este|esta|esto|ella|ellos|ellas|usted|hoy)\b|^el$|"
                       r"\b(?:me|te|tu|mi|yo|orbi)\b")
_PREGUNTA = re.compile(r"^(?:quien(?:es)?|cuando|cuantos?|cuantas?|donde|en donde|cual(?:es)?|por que|como funcionan?|en que) .+")
# Palabras sin contenido: no cuentan para saber si el articulo habla de lo que se pregunto
_VACIAS = set("""a al ante cual cuales cuando cuanta cuantas cuanto cuantos como de del donde el en es esta este fue funciona
    funcionan ha hay la las lo los mas mi o para por que quien quienes se son su sus tiene un una y pesa mide llego gano hizo
    primero primera mundo""".split())


def _limpiar(texto):
    return _FINAL.sub("", _INICIO.sub("", normalizar(texto)))


def detectar_dato(texto, pais=contabilidad.PAIS_POR_DEFECTO):
    """{"tipo": "dato", ...} si pide un dato exacto o pregunta por una persona con nombre; si no, None."""
    t = _limpiar(texto)
    for clave, patron, _, _ in DATOS:
        m = patron.match(t)
        if m:
            # "quien es el presidente": el del pais de la persona
            nombre = m.group(1) or contabilidad.NOMBRES_PAIS.get(pais, pais)
            return {"tipo": "dato", "clave": clave, "nombre": nombre} if nombre else None
    m = _PERSONA.match(t)
    return {"tipo": "resumen", "nombre": m.group(1)} if m and not _SIN_TEMA.search(m.group(1)) else None


def detectar(texto, pais=contabilidad.PAIS_POR_DEFECTO):
    """Como detectar_dato, y ademas resumenes y preguntas abiertas: para cuando el modelo no sabe de que se habla."""
    dato = detectar_dato(texto, pais)
    if dato:
        return dato
    t = _limpiar(texto)
    m = _RESUMEN.match(t)
    if m:
        return {"tipo": "resumen", "nombre": m.group(1)} if not _SIN_TEMA.search(m.group(1)) else None
    # A la busqueda van solo las palabras con contenido: exige que esten todas
    contenido = " ".join(_contenido(t)) if _PREGUNTA.match(t) else ""
    return {"tipo": "buscar", "nombre": contenido} if contenido and not _SIN_TEMA.search(contenido) else None


def _contenido(t):
    return [p for p in normalizar(t).split() if p not in _VACIAS]


# --------------------------------------------------------------- Wikipedia

def recortar(extracto, largo=LARGO_RESUMEN):
    """El primer parrafo sin pronunciaciones, hasta 'largo' letras y terminado en frase completa."""
    t = re.sub("[\u200b\u200e\u200f\u00ad]", "", extracto).replace("\u00a0", " ").strip().split("\n")[0]
    # "(pronunciacion en aleman: /.../ ();": solo estorba; lo demas del parentesis se queda
    t = re.sub(r"\((?:pronunciaci[oó]n|en [a-záéíóúñ]+,? pronunciado|pronunciado|AFI)[^();]*(?:\([^()]*\))?\s*;?\s*", "(", t)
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
    """Como puede llamarse el articulo: "simon bolivar" -> ["Simon bolivar", "Simon Bolivar"]."""
    primera = nombre[:1].upper() + nombre[1:]
    todas = " ".join(p[:1].upper() + p[1:] for p in nombre.split(" "))
    return list(dict.fromkeys([primera, todas]))


def articulo(nombre, obtener_json):
    """{titulo, texto} del articulo que mejor responde a la busqueda, o None si ninguno habla de eso."""
    comunes = {"action": "query", "formatversion": 2, "prop": "extracts|pageprops", "exintro": 1, "explaintext": 1,
               "exlimit": 3, "ppprop": "disambiguation", "redirects": 1}
    try:
        datos = _pedir(URL_WIKIPEDIA, {**comunes, "generator": "search", "gsrsearch": nombre, "gsrlimit": 3},
                       obtener_json)
    except clima.ERRORES_DE_RED as error:
        # El buscador falla mas que el resto: se intenta por titulo exacto, que no lo usa
        datos = _pedir(URL_WIKIPEDIA, {**comunes, "titles": "|".join(titulos(nombre))}, obtener_json)
        if not any(p.get("extract") for p in (datos.get("query") or {}).get("pages", [])):
            raise error
    paginas = sorted((datos.get("query") or {}).get("pages", []), key=lambda p: p.get("index", 99))
    buscadas = _contenido(nombre) or normalizar(nombre).split()
    candidatas = []
    for p in paginas:
        # "Mercurio" a secas es una lista de significados, no una respuesta
        if "disambiguation" in p.get("pageprops", {}) or not p.get("extract"):
            continue
        titulo, texto = normalizar(p["title"]), normalizar(p["extract"])
        if normalizar(p["title"]) == normalizar(nombre):
            return {"titulo": p["title"], "texto": recortar(p["extract"])}
        # Al menos la mitad de las palabras deben estar: la busqueda siempre devuelve algo
        # aunque no tenga que ver. Se compara el comienzo por los plurales ("agujeros negros")
        presentes = sum(1 for b in buscadas if b[:5] in titulo or b[:5] in texto)
        if presentes * 2 >= len(buscadas):
            candidatas.append(p)
    if not candidatas:
        return None
    return {"titulo": candidatas[0]["title"], "texto": recortar(candidatas[0]["extract"])}


# ---------------------------------------------------------------- Wikidata

def entidades(nombre, obtener_json):
    """[{id, nombre, descripcion}] que se llaman asi en Wikidata, de mas a menos conocida."""
    buscado = ALIAS.get(nombre, nombre)
    try:
        datos = _pedir(URL_WIKIDATA, {"action": "wbsearchentities", "search": buscado, "language": "es",
                                      "uselang": "es", "type": "item", "limit": 5}, obtener_json)
    except clima.ERRORES_DE_RED as error:
        # Sin el buscador: el elemento del articulo que se llama exactamente asi
        datos = _pedir(URL_WIKIDATA, {"action": "wbgetentities", "sites": "eswiki", "titles": "|".join(titulos(buscado)),
                                      "props": "labels|descriptions", "languages": "es"}, obtener_json)
        hallados = [e for e in datos.get("entities", {}).values() if "missing" not in e]
        if not hallados:
            raise error
        datos = {"search": [{"id": e["id"], "label": e.get("labels", {}).get("es", {}).get("value"),
                             "description": e.get("descriptions", {}).get("es", {}).get("value", "")} for e in hallados]}
    return [{"id": e["id"], "nombre": e.get("label") or nombre, "descripcion": e.get("description", "")}
            for e in datos.get("search", []) if "desambiguación" not in e.get("description", "")]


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
    "inventor": "{}: se atribuye a {}.",
}
VARIOS = {"moneda", "idioma", "autor", "director", "inventor"}  # los demas datos tienen un solo valor


def _escribir(plantilla, a, b):
    return plantilla.replace("{0}", a).replace("{1}", b) if "{0}" in plantilla else (
        plantilla.replace("{}", a, 1).replace("{}", b, 1))


def dato(clave, nombre, obtener_json, hoy):
    """(texto, id de la entidad) del dato pedido, o None si Wikidata no lo tiene."""
    propiedades = next(d[2] for d in DATOS if d[0] == clave)
    if clave == "presidente" and nombre in PRESIDENTE_GOBIERNO:
        propiedades = ["P6"]
    # Solo las dos primeras: las siguientes ya son asteroides o canciones con ese nombre
    for e in entidades(nombre, obtener_json)[:2]:
        valores = [_afirmaciones(e["id"], p, obtener_json) for p in propiedades]
        texto = _texto_dato(clave, e["nombre"], valores, obtener_json, hoy)
        if texto:
            return texto, e["id"]
    return None


def _texto_dato(clave, nombre, valores, obtener_json, hoy):
    if clave == "presidente":
        # Jefe de Estado o, en una organizacion ("la FIFA"), quien la preside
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
        return _escribir(_CON_NOMBRES[clave], nombre, _unir(nombres)) if nombres else None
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


def _resumen(nombre, obtener_json, prefijo=""):
    """El articulo de Wikipedia; si Wikipedia falla, la descripcion de Wikidata."""
    buscado = ALIAS.get(nombre, nombre)
    try:
        a = articulo(buscado, obtener_json)
    except clima.ERRORES_DE_RED:
        parecidas = [e for e in entidades(nombre, obtener_json) if e["descripcion"]]
        if not parecidas or prefijo:
            raise
        e = parecidas[0]
        return (f"{e['nombre']}: {e['descripcion']}.\nFuente: Wikidata (Wikipedia no respondió ahora).",
                [("Buscar en Wikipedia", enlace_busqueda(buscado))])
    if not a:
        return (f"No encontré nada sobre '{nombre}' en Wikipedia. Revisa cómo está escrito o búscalo aquí:",
                [("Buscar en Wikipedia", enlace_busqueda(buscado))])
    return (f"{prefijo.format(a['titulo'])}{a['texto']}\nFuente: Wikipedia (CC BY-SA 4.0).",
            [(f"Leer '{a['titulo']}' en Wikipedia", enlace_articulo(a["titulo"]))])


def responder(datos, obtener_json=clima.obtener_json_http, hoy=None):
    """(respuesta, enlaces) de una pregunta ya reconocida con detectar."""
    nombre = datos["nombre"]
    if datos["tipo"] == "resumen":
        return _resumen(nombre, obtener_json)
    if datos["tipo"] == "buscar":
        return _resumen(nombre, obtener_json, "No tengo la respuesta exacta. Lo más cercano en Wikipedia es «{}»:\n")
    falta = "No tengo ese dato exacto"
    try:
        encontrado = dato(datos["clave"], normalizar(nombre), obtener_json, hoy or date.today())
    except clima.ERRORES_DE_RED:
        # Sin Wikidata: lo que diga Wikipedia, avisando de que el dato no se pudo mirar
        encontrado, falta = None, "No pude consultar el dato exacto ahora"
    if encontrado:
        texto, entidad = encontrado
        nota = ", que puede tardar en recoger un cambio reciente" if datos["clave"] in CAMBIAN else ""
        # Direccion oficial que lleva al articulo en español de ese elemento
        return (f"{texto}\nFuente: Wikidata{nota}.",
                [("Leer más en Wikipedia", f"https://www.wikidata.org/wiki/Special:GoToLinkedPage/eswiki/{entidad}")])
    frase = next(d[3] for d in DATOS if d[0] == datos["clave"]).format(nombre)
    return _resumen(frase, obtener_json, falta + ". Lo más cercano en Wikipedia es «{}»:\n")


_NOMBRE_SEGUIDO = re.compile(r"^(?:de |del |en |a )?(?:el |la |los |las )?(.+)$")


def seguir(resto, anterior, pais=contabilidad.PAIS_POR_DEFECTO):
    """"¿y la de Peru?" tras "capital de Francia" -> la misma pregunta con otro nombre; None si no aplica."""
    if detectar_dato(resto, pais):
        return resto
    t = re.sub(r"^(?:el|la|los|las) (?=(?:de|del) )", "", _limpiar(resto))
    previo = detectar(anterior, pais) if anterior else None
    # Un nombre corto: una frase larga es otra pregunta
    if not previo or previo["tipo"] == "buscar" or not t or len(t.split()) > 5 or _PREGUNTA.match(t) or _RESUMEN.match(t):
        return None
    frase = _limpiar(anterior)
    # "¿y mañana?" o "¿y en Lima?" tras una capital son del clima; "¿y en Brasil?" si vale tras "idioma ... en Suiza"
    if seguimiento.expresion_dia(t) or (t.startswith("en ") and " en " not in f" {frase} "):
        return None
    nombre = _NOMBRE_SEGUIDO.match(t).group(1)
    viejo = normalizar(previo["nombre"])
    # "quien es el presidente" (sin pais) y luego "¿y el de Peru?"
    return frase[:-len(viejo)] + nombre if frase.endswith(viejo) else f"{frase} de {nombre}"
