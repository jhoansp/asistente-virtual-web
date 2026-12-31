"""
Compara las metricas del modelo nuevo con las del anterior y falla si empeora.

Uso: python src/control_calidad.py metricas_anteriores.json modelo/metricas.json

El workflow de reentrenamiento lo corre antes de hacer commit: si la precision
en la prueba manual baja, o sube la fraccion de frases con confianza bajo el
umbral (el asistente no las responde), el modelo nuevo no se publica.
"""

import json
import sys
from pathlib import Path

# Margen permitido de caida en la precision de la prueba manual (0 = no puede bajar)
CAIDA_MAXIMA = 0.0
# Margen permitido de subida en la fraccion de frases dudosas (bajo el umbral)
SUBIDA_DUDOSAS = 0.0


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
    return aprobado, mensaje


def main():
    anterior = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    nueva = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    aprobado, mensaje = comparar(anterior, nueva)
    print(mensaje)
    if not aprobado:
        print("RECHAZADO: el modelo nuevo es peor en la prueba manual (precision o confianza). No se publica.")
        for e in nueva.get("errores", []):
            print(f"  '{e['texto']}' -> esperado {e['esperado']}, predijo {e['predijo']}")
        sys.exit(1)
    print("APROBADO: el modelo nuevo no empeora.")


if __name__ == "__main__":
    main()
