"""
Asistente de clima por consola: une el clasificador ONNX, la extraccion de
lugar/dia y Open-Meteo.

Uso:
    python src/asistente.py                       # modo conversacion
    python src/asistente.py "clima en Quito"      # una sola pregunta
    python src/asistente.py --fahrenheit "clima en Miami"   # en °F y mph
"""

import sys
import urllib.error
from datetime import date, timedelta

import anime
import bolsa
import clima
import compras
import contabilidad
import corregir
import deportes
import seguimiento
import utilidades
import viajes
import wikipedia
from extraer import extraer_dia, extraer_lugar, pide_ubicacion
from features import normalizar
from predecir import ClasificadorIntenciones

# Por debajo de esta confianza el asistente pide que reformulen
UMBRAL_CONFIANZA = 0.45
DIAS_PRONOSTICO = 7
NOMBRES_DIA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

RESPUESTAS_FIJAS = {
    "saludo": "Hola, soy Orbi. Te ayudo con el clima, la hora, lugares cercanos, vuelos, taxis, transporte, fútbol y "
              "otros deportes, divisas, bolsa y criptomonedas, compras, cálculos, anime y cultura general. Por ejemplo: 'qué clima "
              "hace en Quito', 'farmacia cerca de mí' o 'cómo quedó el Barcelona'.",
    "despedida": "Hasta luego.",
    "ayuda": "Pregúntame por el clima actual ('temperatura en Lima'), por un día concreto ('el sábado en "
             "Tokio'), por la semana ('pronóstico de esta semana en París'), si necesitas paraguas "
             "('¿llevo paraguas mañana en Quito?') o qué ropa ponerte ('¿qué me pongo hoy en Madrid?'). "
             "También busco vuelos ('vuelo de Quito a Madrid'), te abro Uber con la ruta ('taxi al "
             "aeropuerto') o la ruta en bus o metro ('cómo llego en metro a Sol'). Y hago cálculos: IVA, "
             "descuentos, intereses, cuotas de préstamo, depreciación y margen ('préstamo de 10000 al "
             "12% a 24 meses'). También sé de anime ('de qué trata Frieren', 'top anime'), de deportes "
             "('cómo quedó el Barcelona', 'tabla de LaLiga'), de bolsa y criptomonedas ('cómo está la "
             "bolsa hoy', 'precio del bitcoin') y te ayudo a comprar ('dónde compro un iPhone 15'). Además te digo "
             "la hora ('qué hora es en Tokio'), fechas ('cuántos días faltan para Navidad'), divisas ('100 dólares "
             "en euros'), cuentas ('25 por 4'), sitios ('restaurantes cerca') y distancias ('distancia entre Quito "
             "y Cuenca') y cultura general con Wikipedia ('capital de Francia', 'quién fue Simón Bolívar').",
    "otro": "Por ahora sé de clima, hora y fechas, lugares cercanos, vuelos, taxis, transporte público, divisas, "
            "contabilidad, anime, deportes, bolsa, compras y cultura general. Prueba con 'qué clima hace en Bogotá' o 'cómo quedó el Real Madrid'.",
}


def nombre_completo(lugar):
    """'Quito, Ecuador' (o solo el nombre si no hay pais)."""
    return f"{lugar['nombre']}, {lugar['pais']}" if lugar["pais"] else lugar["nombre"]


def nombre_del_dia(fecha_iso, hoy):
    """'hoy', 'manana' o el nombre del dia de la semana."""
    fecha = date.fromisoformat(fecha_iso)
    if fecha == hoy:
        return "hoy"
    if fecha == hoy + timedelta(days=1):
        return "mañana"
    return f"el {NOMBRES_DIA[fecha.weekday()]} {fecha.day}"


def texto_uv(indice, etiqueta):
    """' Indice UV 7 (alto).' o '' si Open-Meteo no lo dio."""
    if indice is None:
        return ""
    return f" {etiqueta} {clima.redondear(indice)} ({clima.nivel_uv(indice)})."


def texto_sol(d):
    """' Sale el sol a las 06:12 y se pone a las 18:20.' o '' si no hay datos."""
    if not d.get("amanecer") or not d.get("atardecer"):
        return ""
    # "AAAA-MM-DDTHH:MM" -> "HH:MM" (ya viene en hora local del lugar)
    return f" Sale el sol a las {d['amanecer'][-5:]} y se pone a las {d['atardecer'][-5:]}."


# Sin probabilidad de lluvia (respaldo MET Norway en muchas regiones), se decide con los mm del dia
LLUVIA_SEGURA_MM = 2.0
LLUVIA_POSIBLE_MM = 0.5


def texto_fuente(d):
    """' Fuente: MET Norway (respaldo).' cuando Open-Meteo fallo; si no, ''."""
    return f" Fuente: {d['fuente']} (respaldo)." if d.get("fuente") else ""


def texto_lluvia(d, corto=False):
    """'con 40% de probabilidad de lluvia' / 'lluvia 40%', o en mm si no hay probabilidad."""
    if d.get("prob_lluvia") is None:
        mm = f"{d.get('lluvia_mm', 0):g}".replace(".", ",")
        return f"lluvia {mm} mm" if corto else f"con {mm} mm de lluvia prevista"
    p = clima.redondear(d["prob_lluvia"])
    return f"lluvia {p}%" if corto else f"con {p}% de probabilidad de lluvia"


def nivel_lluvia(d):
    """'segura', 'posible' o 'no', por probabilidad o, si no la hay, por mm."""
    if d.get("prob_lluvia") is None:
        mm = d.get("lluvia_mm", 0)
        return "segura" if mm >= LLUVIA_SEGURA_MM else "posible" if mm >= LLUVIA_POSIBLE_MM else "no"
    p = clima.redondear(d["prob_lluvia"])
    return "segura" if p >= LLUVIA_SEGURA else "posible" if p >= LLUVIA_POSIBLE else "no"


def responder_actual(lugar, obtener_json, unidad="celsius"):
    c = clima.clima_actual(lugar, obtener_json, unidad)
    u = clima.UNIDADES[unidad]
    r = clima.redondear
    return (f"En {nombre_completo(lugar)} ahora: {c['descripcion']}, {r(c['temperatura'])} {u['temp']} "
            f"(sensación de {r(c['sensacion'])} {u['temp']}), humedad {r(c['humedad'])}% "
            f"y viento de {r(c['viento'])} {u['viento']}."
            + texto_uv(c["uv"], "Índice UV") + texto_fuente(c))


def responder_pronostico(lugar, texto, obtener_json, unidad="celsius"):
    dias = clima.pronostico(lugar, DIAS_PRONOSTICO, obtener_json, unidad)
    u = clima.UNIDADES[unidad]
    r = clima.redondear
    # Las fechas vienen en la hora local del lugar: el primer dia es "hoy alli".
    # "manana" o "el lunes" se calculan desde esa fecha y no desde la del usuario
    # (en Tokio puede ser ya el dia siguiente).
    hoy = date.fromisoformat(dias[0]["fecha"])
    dia = extraer_dia(texto, hoy)
    finde = " fin de semana " in f" {normalizar(texto)} " and dia < len(dias) - 1
    if dia == -1 or finde:
        # Resumen de la semana (o sabado y domingo): una linea por dia
        if finde:
            dias = dias[dia:dia + 2]
        lineas = [f"Pronóstico para {nombre_completo(lugar)}:"]
        for d in dias:
            lineas.append(f"  {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
                          f"{r(d['minima'])} a {r(d['maxima'])} {u['temp']}, "
                          f"{texto_lluvia(d, corto=True)}")
        if dias[0].get("fuente"):
            lineas.append(f"Fuente: {dias[0]['fuente']} (respaldo).")
        return "\n".join(lineas)
    if dia >= len(dias):
        return f"Solo tengo pronóstico para los próximos {len(dias)} días."
    d = dias[dia]
    return (f"En {nombre_completo(lugar)} {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
            f"entre {r(d['minima'])} y {r(d['maxima'])} {u['temp']}, "
            f"{texto_lluvia(d)}."
            + texto_uv(d["uv_max"], "UV máximo") + texto_sol(d) + texto_fuente(d))


# Umbrales de los consejos (probabilidad de lluvia en %, temperaturas en °C)
LLUVIA_SEGURA = 50
LLUVIA_POSIBLE = 20
UV_PROTECCION = 6  # desde "alto"
ROPA = [  # (maxima por debajo de la cual aplica, consejo)
    (10, "ropa de abrigo: chaqueta gruesa, bufanda y guantes"),
    (18, "un abrigo o chaqueta y ropa de manga larga"),
    (25, "ropa ligera"),
    (float("inf"), "ropa fresca, de manga corta"),
]
NOCHE_FRESCA = 15  # minima por debajo de la cual se sugiere algo para la noche


def a_celsius(valor, unidad):
    """Los umbrales estan en °C: convierte si el pronostico vino en °F."""
    return (valor - 32) * 5 / 9 if unidad == "fahrenheit" else valor


def dia_pedido(lugar, texto, obtener_json, unidad):
    """
    Devuelve (dia, etiqueta) con el pronostico del dia que pide la frase,
    o (None, mensaje) si esta fuera de rango. Sin dia (o "esta semana") es hoy.
    """
    dias = clima.pronostico(lugar, DIAS_PRONOSTICO, obtener_json, unidad)
    hoy = date.fromisoformat(dias[0]["fecha"])  # hoy en la hora local del lugar
    indice = max(extraer_dia(texto, hoy), 0)
    if indice >= len(dias):
        return None, f"Solo tengo pronóstico para los próximos {len(dias)} días."
    d = dias[indice]
    return d, nombre_del_dia(d["fecha"], hoy)


def responder_paraguas(lugar, texto, obtener_json, unidad="celsius"):
    d, etiqueta = dia_pedido(lugar, texto, obtener_json, unidad)
    if d is None:
        return etiqueta
    inicio = {"segura": "Sí, lleva paraguas", "posible": "Por si acaso, lleva paraguas",
              "no": "No hace falta paraguas"}[nivel_lluvia(d)]
    if d.get("prob_lluvia") is None:
        detalle = f"se esperan {texto_lluvia(d, corto=True).removeprefix('lluvia ')} de lluvia"
    else:
        detalle = f"hay {clima.redondear(d['prob_lluvia'])}% de probabilidad de lluvia"
    return (f"{inicio}: en {nombre_completo(lugar)} {etiqueta} {detalle} ({d['descripcion']})."
            + texto_fuente(d))


def responder_ropa(lugar, texto, obtener_json, unidad="celsius"):
    d, etiqueta = dia_pedido(lugar, texto, obtener_json, unidad)
    if d is None:
        return etiqueta
    r = clima.redondear
    u = clima.UNIDADES[unidad]
    maxima = a_celsius(d["maxima"], unidad)
    consejo = next(texto_ropa for limite, texto_ropa in ROPA if maxima < limite)
    # Dia templado pero noche fria: algo de abrigo para la manana y la noche
    if maxima >= 18 and a_celsius(d["minima"], unidad) < NOCHE_FRESCA:
        consejo += " y una chaqueta para la mañana y la noche"
    respuesta = (f"En {nombre_completo(lugar)} {etiqueta} habrá entre {r(d['minima'])} y "
                 f"{r(d['maxima'])} {u['temp']} ({d['descripcion']}): te recomiendo {consejo}.")
    if nivel_lluvia(d) == "segura":
        respuesta += f" Lleva paraguas o impermeable ({texto_lluvia(d, corto=True).removeprefix('lluvia ')} de lluvia)."
    uv = d.get("uv_max")
    if uv is not None and r(uv) >= UV_PROTECCION:
        respuesta += f" Usa gorra y protector solar (UV máximo\u00a0{r(uv)}, {clima.nivel_uv(uv)})."
    return respuesta + texto_fuente(d)


# Intenciones que se responden con un consejo sobre el pronostico
CONSEJOS = {"paraguas": responder_paraguas, "ropa": responder_ropa}


SIN_PENDIENTE = "No tengo ninguna pregunta pendiente. ¿En qué te ayudo?"
SIN_PRONOSTICO = (f"Solo tengo pronóstico para los próximos {DIAS_PRONOSTICO} días: más allá no es fiable. "
                  "Pregúntame de nuevo cuando falte menos.")
NO_ENTENDI = "No estoy seguro de haberte entendido. Prueba con algo como 'qué clima hace en Quito'."


def sugerencia_lugar(texto, nombre):
    """
    Si 'nombre' parece un lugar mal escrito: (respuesta, pendiente) con la
    pregunta "¿quisiste decir ...?"; si no se parece a ninguno, None.
    pendiente guarda la frase corregida y la plantilla para otro nombre.
    """
    sugerido = corregir.sugerir_lugar(nombre)
    if not sugerido:
        return None
    plantilla = corregir.reemplazar(texto, nombre, corregir.HUECO)
    pendiente = {"corregido": corregir.reemplazar(texto, nombre, sugerido[0]),
                 "plantilla": plantilla if corregir.HUECO in plantilla else None}
    return (f"Perdona, no encontré '{nombre}'. ¿Quisiste decir {corregir.mostrar_lugar(sugerido)}?", pendiente)


def responder_completo(texto, clasificador, obtener_json=clima.obtener_json_http, hoy=None,
                       obtener_ubicacion=None, unidad="celsius"):
    """
    Como responder, pero devuelve (respuesta, intencion, confianza, pendiente).
    pendiente no es None cuando la respuesta pregunta "¿quisiste decir ...?":
    {"corregido": frase corregida, "plantilla": frase con corregir.HUECO o None}.
    """
    extra = {}
    respuesta, intencion, confianza = _responder(texto, clasificador, obtener_json, hoy, obtener_ubicacion,
                                                 unidad, extra)
    return respuesta, intencion, confianza, extra.get("pendiente")


def responder(texto, clasificador, obtener_json=clima.obtener_json_http, hoy=None,
              obtener_ubicacion=None, unidad="celsius"):
    """
    Devuelve (respuesta, intencion, confianza) para una frase.
    obtener_ubicacion: funcion sin argumentos que devuelve un lugar (como el de
    clima.geocodificar) para "clima aqui". En la consola no hay, asi que es None.
    """
    return _responder(texto, clasificador, obtener_json, hoy, obtener_ubicacion, unidad, {})


def _responder(texto, clasificador, obtener_json, hoy, obtener_ubicacion, unidad, extra):
    """extra: dict donde se deja el "pendiente" si se pregunta "¿quisiste decir ...?"."""
    hoy = hoy or date.today()
    if corregir.es_si(texto) or corregir.es_no(texto):
        # Un "si" o "no" suelto responde a una pregunta; si no hay ninguna pendiente se dice
        return SIN_PENDIENTE, "confirmacion", 1.0
    # Hora, cuentas, divisas, sitios cercanos...: reglas estrictas, antes del modelo
    directo = utilidades.detectar(texto, hoy)
    if directo:
        return responder_utilidad(*directo, texto, obtener_json, hoy, obtener_ubicacion, extra), directo[0], 1.0
    # Datos exactos y personas ("capital de Francia", "quien es Messi"): tambien antes del modelo
    consulta = wikipedia.detectar_dato(texto)
    if consulta:
        return responder_saber(consulta, obtener_json, hoy), "saber", 1.0
    forzada = utilidades.forzar(texto)
    intencion, confianza = (forzada, 1.0) if forzada else clasificador.predecir(texto)

    # Lo que el modelo no conoce pero es una pregunta de cultura general
    consulta = wikipedia.detectar(texto) if not forzada and (
        intencion == "otro" or confianza < UMBRAL_CONFIANZA) else None
    if consulta:
        return responder_saber(consulta, obtener_json, hoy), "saber", 1.0
    if confianza < UMBRAL_CONFIANZA:
        # Quizas es un error de tipeo: se corrigen las palabras desconocidas y,
        # si asi se entiende, se pregunta antes de responder
        corregida = corregir.corregir_frase(texto, corregir.palabras_conocidas(clasificador.vocabulario))
        if corregida and clasificador.predecir(corregida)[1] >= UMBRAL_CONFIANZA:
            extra["pendiente"] = {"corregido": corregida, "plantilla": None}
            return f"Perdona, no te entendí bien. ¿Quisiste decir '{corregida}'?", intencion, confianza
        return NO_ENTENDI, intencion, confianza
    if intencion in RESPUESTAS_FIJAS:
        return RESPUESTAS_FIJAS[intencion], intencion, confianza
    if intencion == "contabilidad":
        # Calculos locales: no hace falta lugar ni red
        return contabilidad.responder(texto), intencion, confianza
    if intencion == "anime":
        return responder_anime(texto, obtener_json, hoy), intencion, confianza
    if intencion == "compras":
        # Sin red: busquedas listas y, si hay precios, el calculo del ahorro
        return con_enlaces(*compras.responder(texto)), intencion, confianza
    if intencion == "deportes":
        respuesta = responder_en_linea(intencion, texto, obtener_json)
        if respuesta == deportes.AYUDA:
            # No encontro equipo ni liga: quizas esta mal escrito ("emelek")
            sugerido = deportes.sugerir_equipo(texto, deportes.cargar_equipos(),
                                               corregir.palabras_conocidas(clasificador.vocabulario))
            if sugerido:
                escrito, nombre = sugerido
                plantilla = corregir.normalizar(texto).replace(escrito, corregir.HUECO, 1)
                extra["pendiente"] = {"corregido": plantilla.replace(corregir.HUECO, nombre), "plantilla": plantilla}
                respuesta = f"Perdona, no reconocí '{escrito}'. ¿Quisiste decir {nombre}?"
        return respuesta, intencion, confianza
    if intencion == "bolsa":
        return responder_en_linea(intencion, texto, obtener_json), intencion, confianza
    if intencion in viajes.RESPONDEDORES:
        return responder_viaje(intencion, texto, obtener_json, hoy, obtener_ubicacion, extra), intencion, confianza

    # clima_actual, pronostico, paraguas o ropa: hace falta un lugar.
    # "aqui"/"mi ubicacion" se revisa antes: "en mi ubicacion" no es una ciudad
    usar_ubicacion = pide_ubicacion(texto)
    nombre = None if usar_ubicacion else extraer_lugar(texto)
    if usar_ubicacion and obtener_ubicacion is None:
        return ("Aquí no puedo saber tu ubicación. Dime la ciudad, por ejemplo "
                "'qué clima hace en Quito'.", intencion, confianza)
    if not usar_ubicacion and not nombre:
        return "¿De qué ciudad o país quieres saber el clima?", intencion, confianza
    dia = extraer_dia(texto, hoy)
    if dia >= DIAS_PRONOSTICO:
        return SIN_PRONOSTICO, intencion, confianza

    try:
        lugar = obtener_ubicacion() if usar_ubicacion else clima.geocodificar(nombre, obtener_json,
                                                                                          contabilidad.PAIS_POR_DEFECTO)
        # Si pide un dia distinto de hoy se responde con pronostico aunque
        # el modelo haya dicho clima_actual (ej. "temperatura el lunes")
        if intencion in CONSEJOS:
            respuesta = CONSEJOS[intencion](lugar, texto, obtener_json, unidad)
        elif intencion == "clima_actual" and dia == 0:
            respuesta = responder_actual(lugar, obtener_json, unidad)
        else:
            respuesta = responder_pronostico(lugar, texto, obtener_json, unidad)
    except clima.LugarNoEncontrado:
        sugerencia = sugerencia_lugar(texto, nombre)
        if sugerencia:
            respuesta, extra["pendiente"] = sugerencia
        else:
            respuesta = f"No encontré '{nombre}'. Revisa cómo está escrito."
    except (urllib.error.URLError, TimeoutError, KeyError) as error:
        respuesta = f"No pude consultar el clima en este momento ({error})."
    return respuesta, intencion, confianza


def responder_utilidad(intencion, datos, texto, obtener_json, hoy, obtener_ubicacion, extra):
    """Hora, fecha, cuentas, divisas, sitios cercanos, distancia o emergencia (src/utilidades.py)."""
    try:
        return con_enlaces(*utilidades.responder(intencion, datos, obtener_json, hoy,
                                                 obtener_ubicacion=obtener_ubicacion))
    except viajes.FaltaDato as error:
        return str(error)
    except clima.LugarNoEncontrado as error:
        sugerencia = sugerencia_lugar(texto, str(error))
        if sugerencia:
            extra["pendiente"] = sugerencia[1]
            return sugerencia[0]
        return f"No encontré '{error}'. Revisa cómo está escrito."
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as error:
        return f"No pude consultar eso en este momento ({error})."


def responder_saber(consulta, obtener_json, hoy):
    """Cultura general con Wikipedia y Wikidata (src/wikipedia.py)."""
    try:
        return con_enlaces(*wikipedia.responder(consulta, obtener_json, hoy))
    except (KeyError, *clima.ERRORES_DE_RED) as error:
        return f"No pude consultar Wikipedia en este momento ({error})."


def responder_viaje(intencion, texto, obtener_json, hoy, obtener_ubicacion, extra=None):
    """Vuelo, taxi o transporte: el texto seguido de los enlaces, uno por linea."""
    try:
        respuesta, enlaces = viajes.RESPONDEDORES[intencion](texto, obtener_json, hoy, obtener_ubicacion,
                                                                  contabilidad.PAIS_POR_DEFECTO)
    except viajes.FaltaDato as error:
        return str(error)
    except clima.LugarNoEncontrado as error:
        sugerencia = sugerencia_lugar(texto, str(error))
        if sugerencia and extra is not None:
            extra["pendiente"] = sugerencia[1]
            return sugerencia[0]
        return f"No encontré '{error}'. Revisa cómo está escrito."
    except (urllib.error.URLError, TimeoutError, KeyError) as error:
        return f"No pude consultar el lugar en este momento ({error})."
    return "\n".join([respuesta] + [f"  {etiqueta}: {url}" for etiqueta, url in enlaces])


def con_enlaces(respuesta, enlaces):
    """El texto seguido de los enlaces, uno por linea (asi se ven en la consola)."""
    return "\n".join([respuesta] + [f"  {etiqueta}: {url}" for etiqueta, url in enlaces])


def responder_en_linea(intencion, texto, obtener_json):
    """Deportes o bolsa: consultan fuentes en linea (con respaldo entre ellas)."""
    modulo = deportes if intencion == "deportes" else bolsa
    tema = "los deportes" if intencion == "deportes" else "la bolsa"
    try:
        # En la consola no se sabe el pais: se usa el de por defecto ("la seleccion" es la suya)
        opciones = {"pais": contabilidad.PAIS_POR_DEFECTO} if intencion == "deportes" else {}
        return con_enlaces(*modulo.responder(texto, obtener_json, **opciones))
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as error:
        return f"No pude consultar {tema} en este momento ({error})."


def responder_anime(texto, obtener_json, hoy):
    """Anime: el texto seguido de los enlaces, uno por linea."""
    try:
        respuesta, enlaces = anime.responder(texto, obtener_json, hoy)
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as error:
        return f"No pude consultar el anime en este momento ({error})."
    return "\n".join([respuesta] + [f"  {etiqueta}: {url}" for etiqueta, url in enlaces])


class Conversacion:
    """
    Recuerda la ultima sugerencia "¿quisiste decir ...?" para entender la
    respuesta: "si" responde la frase corregida, "no" pide el nombre correcto
    y "no, es Quevedo" lo usa directamente.
    Tambien recuerda el tema de la ultima respuesta para las preguntas de
    seguimiento: "¿y mañana?", "¿y en Lima?", "¿y Emelec?" (src/seguimiento.py).
    """

    def __init__(self, clasificador, **opciones):
        self.clasificador = clasificador
        self.opciones = opciones  # obtener_json, hoy, obtener_ubicacion, unidad
        self.pendiente = None
        self.contexto = None        # tema de la ultima respuesta
        self.contexto_clima = None  # ultima pregunta de clima (para "¿y mañana?" tras otro tema)

    def completar(self, texto):
        """La pregunta completa si 'texto' es un seguimiento del tema anterior; si no, el mismo texto."""
        if not self.contexto or not seguimiento.es_seguimiento(texto):
            return texto
        contexto = self.contexto
        # Hora, divisas y sitios cercanos tienen sus propios seguimientos ("¿y en Madrid?", "¿y el euro?")
        seguida = utilidades.seguir(seguimiento.sin_arranque(texto), contexto["intencion"], anterior=contexto.get("texto"))
        if seguida:
            return seguida
        if contexto["intencion"] == "saber":
            seguida = wikipedia.seguir(seguimiento.sin_arranque(texto), contexto["texto"])
            if seguida:
                return seguida
        intencion = None
        if seguimiento.solo_dia_o_lugar(texto):
            # Un dia o un lugar solo tienen sentido para el clima: se usa la ultima de clima
            contexto = self.contexto_clima
        else:
            # Si el resto ya es una pregunta clara de otro tema ("y cuando juega Emelec"
            # despues del clima), es una pregunta nueva: no se mezcla con el contexto.
            # "otro" no cuenta: un nombre suelto ("tesla") no dice de que tema es
            intencion, confianza = self.clasificador.predecir(seguimiento.sin_arranque(texto))
            if confianza >= UMBRAL_CONFIANZA and intencion != "otro" and seguimiento.grupo(
                    intencion) != seguimiento.grupo(contexto["intencion"]):
                return texto
            if confianza < UMBRAL_CONFIANZA:
                intencion = None  # el seguimiento solo no se entiende: no cambia el consejo
        completa = seguimiento.resolver(
            texto, contexto,
            buscar_equipo=lambda t: deportes.buscar_equipo(t, deportes.cargar_equipos()),
            buscar_liga=deportes.buscar_liga,
            buscar_activo=lambda t: bolsa.buscar_activo(t, bolsa.cargar()),
            producto=compras.extraer_producto, intencion_nueva=intencion)
        return completa or texto

    def decir(self, texto):
        """Devuelve (respuesta, intencion, confianza) teniendo en cuenta la sugerencia pendiente."""
        if self.pendiente:
            accion, valor, nuevo = corregir.atender(texto, self.pendiente)
            self.pendiente = nuevo
            if accion == "decir":
                return valor, "confirmacion", 1.0
            if accion == "preguntar":
                texto = valor
        else:
            texto = self.completar(texto)
        respuesta, intencion, confianza, self.pendiente = responder_completo(
            texto, self.clasificador, **self.opciones)
        # El tema se recuerda solo si se entendio (y no queda una sugerencia por confirmar)
        if confianza >= UMBRAL_CONFIANZA and not self.pendiente:
            if intencion in utilidades.CON_SEGUIMIENTO or intencion == "saber":
                self.contexto = {"intencion": intencion, "texto": texto}
            else:
                self.contexto = seguimiento.contexto_de(texto, intencion) or self.contexto
            if intencion in seguimiento.CLIMA:
                self.contexto_clima = self.contexto
        return respuesta, intencion, confianza


def main():
    clasificador = ClasificadorIntenciones()
    argumentos = sys.argv[1:]
    unidad = "fahrenheit" if "--fahrenheit" in argumentos else "celsius"
    frases = [a for a in argumentos if a != "--fahrenheit"]
    if frases:
        for frase in frases:
            respuesta, intencion, confianza = responder(frase, clasificador, unidad=unidad)
            print(f"> {frase}\n[{intencion} {confianza:.0%}] {respuesta}\n")
        return
    print(RESPUESTAS_FIJAS["saludo"] + " (escribe 'salir' para terminar)")
    conversacion = Conversacion(clasificador, unidad=unidad)
    while True:
        try:
            frase = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if frase.lower() in {"salir", "exit", "quit"}:
            break
        if frase:
            print(conversacion.decir(frase)[0])


if __name__ == "__main__":
    main()
