"""
Compara las metricas del modelo nuevo con las del anterior y falla si empeora.

Uso: python src/control_calidad.py metricas_anteriores.json modelo/metricas.json

El workflow de reentrenamiento lo corre antes de hacer commit: si la precision
en la prueba manual baja, o sube la fraccion de frases con confianza bajo el
umbral (el asistente no las responde), el modelo nuevo no se publica.

Ademas corre la prueba masiva (src/evaluar_comprension.py: frases escritas a
mano y sus variantes con errores de tipeo) con el modelo ONNX ya exportado,
guarda el resultado en metricas.json y rechaza el modelo si entiende menos.
"""

import json
import sys
from pathlib import Path

# Margen permitido de caida en la precision de la prueba manual (0 = no puede bajar)
CAIDA_MAXIMA = 0.0
# Margen permitido de subida en la fraccion de frases dudosas (bajo el umbral)
SUBIDA_DUDOSAS = 0.0
# Prueba masiva: caida maxima permitida frente al modelo anterior (las frases
# revisadas de los reportes pueden mover un poco las variantes con ruido) y piso fijo
CAIDA_MASIVA = 0.005
MINIMO_MASIVA_LIMPIAS = 0.97
MINIMO_MASIVA_RUIDO = 0.92


def comparar(anterior, nueva):
    """Devuelve (aprobado, mensaje)."""
    p_ant = anterior["precision_prueba_manual"]
    p_nue = nueva["precision_prueba_manual"]
    mensaje = (f"Prueba manual: antes {p_ant:.1%}, ahora {p_nue:.1%} | "
               f"ejemplos: antes {anterior['ejemplos_entrenamiento']}, "
               f"ahora {nueva['ejemplos_entrenamiento']}")
    aprobado = p_nue >= p_ant - CAIDA_MAXIMA
    # Metricas antiguas pueden no traer este campo: entonces no se compara
    if "dudosas_prueba_manual" in anterior and "dudosas_prueba_manual" in nueva:
        d_ant, d_nue = anterior["dudosas_prueba_manual"], nueva["dudosas_prueba_manual"]
        mensaje += f" | dudosas: antes {d_ant:.1%}, ahora {d_nue:.1%}"
        aprobado = aprobado and d_nue <= d_ant + SUBIDA_DUDOSAS
    if "masiva_limpias" in nueva:
        for clave, minimo, nombre in (("masiva_limpias", MINIMO_MASIVA_LIMPIAS, "masiva"),
                                      ("masiva_ruido", MINIMO_MASIVA_RUIDO, "masiva con ruido")):
            valor = nueva[clave]
            mensaje += f" | {nombre}: ahora {valor:.1%}"
            aprobado = aprobado and valor >= minimo
            if clave in anterior:
                mensaje += f" (antes {anterior[clave]:.1%})"
                aprobado = aprobado and valor >= anterior[clave] - CAIDA_MASIVA
    return aprobado, mensaje


def main():
    anterior = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    ruta_nueva = Path(sys.argv[2])
    nueva = json.loads(ruta_nueva.read_text(encoding="utf-8"))
    # Prueba masiva con el modelo ONNX recien exportado; se guarda con las metricas
    from evaluar_comprension import evaluar
    nueva.update(evaluar())
    ruta_nueva.write_text(json.dumps(nueva, ensure_ascii=False, indent=2), encoding="utf-8")
    aprobado, mensaje = comparar(anterior, nueva)
    print(mensaje)
    if not aprobado:
        print("RECHAZADO: el modelo nuevo entiende peor (prueba manual o prueba masiva). No se publica.")
        for e in nueva.get("errores", []) + nueva.get("masiva_errores", []):
            print(f"  '{e['texto']}' -> esperado {e['esperado']}, predijo {e['predijo']}")
        sys.exit(1)
    print("APROBADO: el modelo nuevo no empeora.")


if __name__ == "__main__":
    main()
