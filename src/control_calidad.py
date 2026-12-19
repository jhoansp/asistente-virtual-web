"""
Compara las metricas del modelo nuevo con las del anterior y falla si empeora.

Uso: python src/control_calidad.py metricas_anteriores.json modelo/metricas.json

El workflow de reentrenamiento lo corre antes de hacer commit: si la precision
en la prueba manual baja, el modelo nuevo no se publica.
"""

import json
import sys
from pathlib import Path

# Margen permitido de caida en la precision de la prueba manual (0 = no puede bajar)
CAIDA_MAXIMA = 0.0


def comparar(anterior, nueva):
    """Devuelve (aprobado, mensaje)."""
    p_ant = anterior["precision_prueba_manual"]
    p_nue = nueva["precision_prueba_manual"]
    mensaje = (f"Prueba manual: antes {p_ant:.1%}, ahora {p_nue:.1%} | "
               f"ejemplos: antes {anterior['ejemplos_entrenamiento']}, "
               f"ahora {nueva['ejemplos_entrenamiento']}")
    return p_nue >= p_ant - CAIDA_MAXIMA, mensaje


def main():
    anterior = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    nueva = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    aprobado, mensaje = comparar(anterior, nueva)
    print(mensaje)
    if not aprobado:
        print("RECHAZADO: el modelo nuevo es peor en la prueba manual. No se publica.")
        for e in nueva.get("errores", []):
            print(f"  '{e['texto']}' -> esperado {e['esperado']}, predijo {e['predijo']}")
        sys.exit(1)
    print("APROBADO: el modelo nuevo no empeora.")


if __name__ == "__main__":
    main()
