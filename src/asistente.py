"""
Asistente de clima por consola: une el clasificador ONNX, la extraccion de
lugar/dia y Open-Meteo.

Uso:
    python src/asistente.py                       # modo conversacion
    python src/asistente.py "clima en Quito"      # una sola pregunta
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


def responder_actual(lugar, obtener_json):
    c = clima.clima_actual(lugar, obtener_json)
    return (f"En {nombre_completo(lugar)} ahora: {c['descripcion']}, {c['temperatura']:.0f} °C "
            f"(sensación de {c['sensacion']:.0f} °C), humedad {c['humedad']:.0f}% "
            f"y viento de {c['viento']:.0f} km/h.")


def responder_pronostico(lugar, texto, obtener_json):
    dias = clima.pronostico(lugar, DIAS_PRONOSTICO, obtener_json)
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
                          f"{d['minima']:.0f} a {d['maxima']:.0f} °C, "
                          f"lluvia {d['prob_lluvia']:.0f}%")
        return "\n".join(lineas)
    if dia >= len(dias):
        return f"Solo tengo pronóstico para los próximos {len(dias)} días."
    d = dias[dia]
    return (f"En {nombre_completo(lugar)} {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
            f"entre {d['minima']:.0f} y {d['maxima']:.0f} °C, "
            f"con {d['prob_lluvia']:.0f}% de probabilidad de lluvia.")


def responder(texto, clasificador, obtener_json=clima.obtener_json_http, hoy=None,
              obtener_ubicacion=None):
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
            respuesta = responder_actual(lugar, obtener_json)
        else:
            respuesta = responder_pronostico(lugar, texto, obtener_json)
    except clima.LugarNoEncontrado:
        respuesta = f"No encontré '{nombre}'. Revisa cómo está escrito."
    except (urllib.error.URLError, TimeoutError, KeyError) as error:
        respuesta = f"No pude consultar el clima en este momento ({error})."
    return respuesta, intencion, confianza


def main():
    clasificador = ClasificadorIntenciones()
    frases = sys.argv[1:]
    if frases:
        for frase in frases:
            respuesta, intencion, confianza = responder(frase, clasificador)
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
            print(responder(frase, clasificador)[0])


if __name__ == "__main__":
    main()
