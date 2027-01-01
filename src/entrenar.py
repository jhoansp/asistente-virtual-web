"""
Entrena el clasificador de intenciones y mide su precision.

Entrada:  data/intenciones.csv   (generado por data/generar_dataset.py)
Prueba:   data/prueba_manual.csv (frases escritas a mano, nunca vistas)
Salida:   modelo/vocabulario.json, modelo/clases.json,
          modelo/clasificador.joblib, modelo/metricas.json
"""

import csv
import json
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report

from asistente import UMBRAL_CONFIANZA
from features import normalizar, rasgos, vectorizar

RAIZ = Path(__file__).resolve().parent.parent
DIR_MODELO = RAIZ / "modelo"

# Un rasgo entra al vocabulario si aparece al menos en esta cantidad de frases
MIN_APARICIONES = 2


def leer_csv(ruta):
    """Lee un CSV texto,intencion y devuelve dos listas."""
    with ruta.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    return [r["texto"] for r in filas], [r["intencion"] for r in filas]


def construir_vocabulario(textos):
    """Asigna un indice a cada rasgo frecuente del conjunto de entrenamiento."""
    conteo = Counter()
    for t in textos:
        conteo.update(rasgos(normalizar(t)))
    elegidos = sorted(r for r, n in conteo.items() if n >= MIN_APARICIONES)
    return {r: i for i, r in enumerate(elegidos)}


def main():
    textos, etiquetas = leer_csv(RAIZ / "data" / "intenciones.csv")
    # Frases reales revisadas en los reportes de GitHub (src/descargar_revisadas.py).
    # Solo se usan para entrenar; la prueba manual queda igual para comparar.
    n_revisadas = 0
    ruta_revisadas = RAIZ / "data" / "frases_revisadas.csv"
    if ruta_revisadas.exists():
        textos_rev, etiquetas_rev = leer_csv(ruta_revisadas)
        textos += textos_rev
        etiquetas += etiquetas_rev
        n_revisadas = len(textos_rev)
    textos_prueba, etiquetas_prueba = leer_csv(RAIZ / "data" / "prueba_manual.csv")

    vocabulario = construir_vocabulario(textos)
    clases = sorted(set(etiquetas))

    X = np.array([vectorizar(t, vocabulario) for t in textos], dtype=np.float32)
    X_prueba = np.array([vectorizar(t, vocabulario) for t in textos_prueba], dtype=np.float32)

    # Regresion logistica: pequena, rapida en CPU y facil de exportar a ONNX
    # alpha = 1/C; un alpha bajo regulariza poco porque el dataset es pequeno.
    # Con 8 intenciones, alpha=0.1 repartia demasiado la probabilidad y frases
    # bien clasificadas quedaban bajo el umbral de confianza; 0.02 lo corrige.
    # Con la prueba masiva (src/evaluar_comprension.py) 0.005 entiende mejor las
    # frases con errores de tipeo (barrido 0.005-0.04).
    modelo = LogisticRegression(max_iter=4000, alpha=0.005)
    modelo.fit(X, etiquetas)

    pred_entreno = modelo.predict(X)
    pred_prueba = modelo.predict(X_prueba)
    acc_entreno = accuracy_score(etiquetas, pred_entreno)
    acc_prueba = accuracy_score(etiquetas_prueba, pred_prueba)
    # Fraccion de frases de prueba con confianza bajo el umbral: el asistente
    # no las responde aunque la intencion sea correcta
    confianzas = modelo.predict_proba(X_prueba).max(axis=1)
    dudosas = float((confianzas < UMBRAL_CONFIANZA).mean())

    # Resumen con valores calculados, no fijos
    print(f"Ejemplos de entrenamiento: {len(textos)} ({n_revisadas} revisadas de los reportes)")
    print(f"Frases de prueba manual:   {len(textos_prueba)}")
    print(f"Tamano del vocabulario:    {len(vocabulario)}")
    print(f"Precision entrenamiento:   {acc_entreno:.1%}")
    print(f"Precision prueba manual:   {acc_prueba:.1%}")
    print(f"Bajo el umbral ({UMBRAL_CONFIANZA:.0%}):      {dudosas:.1%} de la prueba manual\n")
    print(classification_report(etiquetas_prueba, pred_prueba, zero_division=0))

    # Muestra los errores para saber que mejorar en el dataset
    errores = [
        (t, e, p) for t, e, p in zip(textos_prueba, etiquetas_prueba, pred_prueba) if e != p
    ]
    if errores:
        print("Errores en la prueba manual:")
        for t, e, p in errores:
            print(f"  '{t}' -> esperado {e}, predijo {p}")

    # Guarda todo lo necesario para exportar a ONNX en el paso 2
    DIR_MODELO.mkdir(exist_ok=True)
    (DIR_MODELO / "vocabulario.json").write_text(
        json.dumps(vocabulario, ensure_ascii=False), encoding="utf-8")
    (DIR_MODELO / "clases.json").write_text(
        json.dumps(list(modelo.classes_)), encoding="utf-8")
    joblib.dump(modelo, DIR_MODELO / "clasificador.joblib")
    (DIR_MODELO / "metricas.json").write_text(json.dumps({
        "ejemplos_entrenamiento": len(textos),
        "frases_revisadas": n_revisadas,
        "frases_prueba": len(textos_prueba),
        "vocabulario": len(vocabulario),
        "precision_entrenamiento": round(acc_entreno, 4),
        "precision_prueba_manual": round(acc_prueba, 4),
        "dudosas_prueba_manual": round(dudosas, 4),
        "errores": [{"texto": t, "esperado": e, "predijo": p} for t, e, p in errores],
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
