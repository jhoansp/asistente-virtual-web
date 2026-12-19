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
from extraer import extraer_dia, extraer_lugar
from predecir import ClasificadorIntenciones

# Por debajo de esta confianza el asistente pide que reformulen
UMBRAL_CONFIANZA = 0.45
DIAS_PRONOSTICO = 7
NOMBRES_DIA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]

RESPUESTAS_FIJAS = {
    "saludo": "Hola. Puedo decirte el clima de cualquier ciudad o pais. Por ejemplo: "
              "'que clima hace en Quito' o 'va a llover manana en Madrid'.",
    "despedida": "Hasta luego.",
    "ayuda": "Preguntame por el clima actual ('temperatura en Lima'), por un dia concreto "
             "('el sabado en Tokio') o por la semana ('pronostico de esta semana en Paris').",
    "otro": "Solo se responder sobre el clima. Prueba con 'que clima hace en Bogota'.",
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
        return "manana"
    return f"el {NOMBRES_DIA[fecha.weekday()]} {fecha.day}"


def responder_actual(lugar, obtener_json):
    c = clima.clima_actual(lugar, obtener_json)
    return (f"En {nombre_completo(lugar)} ahora: {c['descripcion']}, {c['temperatura']:.0f} °C "
            f"(sensacion de {c['sensacion']:.0f} °C), humedad {c['humedad']:.0f}% "
            f"y viento de {c['viento']:.0f} km/h.")


def responder_pronostico(lugar, dia, obtener_json, hoy):
    dias = clima.pronostico(lugar, DIAS_PRONOSTICO, obtener_json)
    if dia == -1:
        # Resumen de la semana: una linea por dia
        lineas = [f"Pronostico para {nombre_completo(lugar)}:"]
        for d in dias:
            lineas.append(f"  {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
                          f"{d['minima']:.0f} a {d['maxima']:.0f} °C, "
                          f"lluvia {d['prob_lluvia']:.0f}%")
        return "\n".join(lineas)
    if dia >= len(dias):
        return f"Solo tengo pronostico para los proximos {len(dias)} dias."
    d = dias[dia]
    return (f"En {nombre_completo(lugar)} {nombre_del_dia(d['fecha'], hoy)}: {d['descripcion']}, "
            f"entre {d['minima']:.0f} y {d['maxima']:.0f} °C, "
            f"con {d['prob_lluvia']:.0f}% de probabilidad de lluvia.")


def responder(texto, clasificador, obtener_json=clima.obtener_json_http, hoy=None):
    """Devuelve (respuesta, intencion, confianza) para una frase."""
    hoy = hoy or date.today()
    intencion, confianza = clasificador.predecir(texto)

    if confianza < UMBRAL_CONFIANZA:
        return ("No estoy seguro de haberte entendido. Prueba con algo como "
                "'que clima hace en Quito'.", intencion, confianza)
    if intencion in RESPUESTAS_FIJAS:
        return RESPUESTAS_FIJAS[intencion], intencion, confianza

    # clima_actual o pronostico: hace falta un lugar
    nombre = extraer_lugar(texto)
    if not nombre:
        return "De que ciudad o pais quieres saber el clima?", intencion, confianza
    dia = extraer_dia(texto, hoy)

    try:
        lugar = clima.geocodificar(nombre, obtener_json)
        # Si pide un dia distinto de hoy se responde con pronostico aunque
        # el modelo haya dicho clima_actual (ej. "temperatura el lunes")
        if intencion == "clima_actual" and dia == 0:
            respuesta = responder_actual(lugar, obtener_json)
        else:
            respuesta = responder_pronostico(lugar, dia, obtener_json, hoy)
    except clima.LugarNoEncontrado:
        respuesta = f"No encontre '{nombre}'. Revisa como esta escrito."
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
