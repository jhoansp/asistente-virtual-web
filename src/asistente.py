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

import clima
from extraer import extraer_dia, extraer_lugar, pide_ubicacion
from predecir import ClasificadorIntenciones

# Por debajo de esta confianza el asistente pide que reformulen
UMBRAL_CONFIANZA = 0.45
DIAS_PRONOSTICO = 7
NOMBRES_DIA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

RESPUESTAS_FIJAS = {
    "saludo": "Hola. Puedo decirte el clima de cualquier ciudad o país. Por ejemplo: "
              "'qué clima hace en Quito' o 'va a llover mañana en Madrid'.",
    "despedida": "Hasta luego.",
    "ayuda": "Pregúntame por el clima actual ('temperatura en Lima'), por un día concreto "
             "('el sábado en Tokio') o por la semana ('pronóstico de esta semana en París').",
    "otro": "Solo sé responder sobre el clima. Prueba con 'qué clima hace en Bogotá'.",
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


def responder_actual(lugar, obtener_json, unidad="celsius"):
    c = clima.clima_actual(lugar, obtener_json, unidad)
    u = clima.UNIDADES[unidad]
    r = clima.redondear
    return (f"En {nombre_completo(lugar)} ahora: {c['descripcion']}, {r(c['temperatura'])} {u['temp']} "
            f"(sensación de {r(c['sensacion'])} {u['temp']}), humedad {r(c['humedad'])}% "
            f"y viento de {r(c['viento'])} {u['viento']}."
            + texto_uv(c["uv"], "Índice UV"))


def responder_pronostico(lugar, texto, obtener_json, unidad="celsius"):
    dias = clima.pronostico(lugar, DIAS_PRONOSTICO, obtener_json, unidad)
    u = clima.UNIDADES[unidad]
    r = clima.redondear
    # Las fechas vienen en la hora local del lugar: el primer dia es "hoy alli".
    # "manana" o "el lunes" se calculan desde esa fecha y no desde la del usuario
    # (en Tokio puede ser ya el dia siguiente).
    hoy = date.fromisoformat(dias[0]["fecha"])
    dia = extraer_dia(texto, hoy)
    if dia == -1:
        # Resumen de la semana: una linea por dia
        lineas = [f"Pronóstico para {nombre_completo(lugar)}:"]
        for d in dias:
            lineas.append(f"  {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
                          f"{r(d['minima'])} a {r(d['maxima'])} {u['temp']}, "
                          f"lluvia {r(d['prob_lluvia'])}%")
        return "\n".join(lineas)
    if dia >= len(dias):
        return f"Solo tengo pronóstico para los próximos {len(dias)} días."
    d = dias[dia]
    return (f"En {nombre_completo(lugar)} {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
            f"entre {r(d['minima'])} y {r(d['maxima'])} {u['temp']}, "
            f"con {r(d['prob_lluvia'])}% de probabilidad de lluvia."
            + texto_uv(d["uv_max"], "UV máximo") + texto_sol(d))


def responder(texto, clasificador, obtener_json=clima.obtener_json_http, hoy=None,
              obtener_ubicacion=None, unidad="celsius"):
    """
    Devuelve (respuesta, intencion, confianza) para una frase.
    obtener_ubicacion: funcion sin argumentos que devuelve un lugar (como el de
    clima.geocodificar) para "clima aqui". En la consola no hay, asi que es None.
    """
    hoy = hoy or date.today()
    intencion, confianza = clasificador.predecir(texto)

    if confianza < UMBRAL_CONFIANZA:
        return ("No estoy seguro de haberte entendido. Prueba con algo como "
                "'qué clima hace en Quito'.", intencion, confianza)
    if intencion in RESPUESTAS_FIJAS:
        return RESPUESTAS_FIJAS[intencion], intencion, confianza

    # clima_actual o pronostico: hace falta un lugar.
    # "aqui"/"mi ubicacion" se revisa antes: "en mi ubicacion" no es una ciudad
    usar_ubicacion = pide_ubicacion(texto)
    nombre = None if usar_ubicacion else extraer_lugar(texto)
    if usar_ubicacion and obtener_ubicacion is None:
        return ("Aquí no puedo saber tu ubicación. Dime la ciudad, por ejemplo "
                "'qué clima hace en Quito'.", intencion, confianza)
    if not usar_ubicacion and not nombre:
        return "¿De qué ciudad o país quieres saber el clima?", intencion, confianza
    dia = extraer_dia(texto, hoy)

    try:
        lugar = obtener_ubicacion() if usar_ubicacion else clima.geocodificar(nombre, obtener_json)
        # Si pide un dia distinto de hoy se responde con pronostico aunque
        # el modelo haya dicho clima_actual (ej. "temperatura el lunes")
        if intencion == "clima_actual" and dia == 0:
            respuesta = responder_actual(lugar, obtener_json, unidad)
        else:
            respuesta = responder_pronostico(lugar, texto, obtener_json, unidad)
    except clima.LugarNoEncontrado:
        respuesta = f"No encontré '{nombre}'. Revisa cómo está escrito."
    except (urllib.error.URLError, TimeoutError, KeyError) as error:
        respuesta = f"No pude consultar el clima en este momento ({error})."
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
    while True:
        try:
            frase = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if frase.lower() in {"salir", "exit", "quit"}:
            break
        if frase:
            print(responder(frase, clasificador, unidad=unidad)[0])


if __name__ == "__main__":
    main()
