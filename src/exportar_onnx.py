"""
Exporta el clasificador entrenado a ONNX y verifica que da lo mismo que scikit-learn.

El grafo se arma a mano con operaciones estandar (MatMul, Add, Softmax) en
lugar de usar skl2onnx: asi no depende del dominio ai.onnx.ml ni de salidas de
texto, que onnxruntime-web (navegador) no siempre soporta.

    entrada  "features":      float32 [N, tamano_vocabulario]
    salida   "probabilidades": float32 [N, numero_de_clases]

El orden de las clases es el de modelo/clases.json.

Entrada: modelo/clasificador.joblib, modelo/vocabulario.json, modelo/clases.json
Salida:  modelo/clasificador.onnx
"""

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper

from entrenar import leer_csv
from features import vectorizar

RAIZ = Path(__file__).resolve().parent.parent
DIR_MODELO = RAIZ / "modelo"
RUTA_ONNX = DIR_MODELO / "clasificador.onnx"

# Opset 13 es antiguo y estable: lo soportan onnxruntime y onnxruntime-web
OPSET = 13
# IR version 7 es la que corresponde a opset 13 (ONNX 1.8)
IR_VERSION = 7
# Diferencia maxima de probabilidad aceptada entre scikit-learn y ONNX
TOLERANCIA = 1e-5


def construir_grafo(modelo, n_rasgos):
    """Arma el grafo ONNX: probabilidades = softmax(features @ W + b)."""
    # coef_ tiene forma [clases, rasgos]; se transpone para MatMul
    pesos = modelo.coef_.T.astype(np.float32)
    sesgo = modelo.intercept_.astype(np.float32)
    n_clases = pesos.shape[1]

    nodos = [
        helper.make_node("MatMul", ["features", "W"], ["logits_sin_sesgo"]),
        helper.make_node("Add", ["logits_sin_sesgo", "b"], ["logits"]),
        helper.make_node("Softmax", ["logits"], ["probabilidades"], axis=1),
    ]
    grafo = helper.make_graph(
        nodos,
        "clasificador_intenciones",
        inputs=[helper.make_tensor_value_info("features", TensorProto.FLOAT, ["N", n_rasgos])],
        outputs=[helper.make_tensor_value_info("probabilidades", TensorProto.FLOAT, ["N", n_clases])],
        initializer=[numpy_helper.from_array(pesos, "W"), numpy_helper.from_array(sesgo, "b")],
    )
    # IR fija: si no, la libreria onnx usa la mas nueva y runtimes antiguos no la leen
    modelo_onnx = helper.make_model(
        grafo, opset_imports=[helper.make_opsetid("", OPSET)], ir_version=IR_VERSION)
    onnx.checker.check_model(modelo_onnx)
    return modelo_onnx


def main():
    modelo = joblib.load(DIR_MODELO / "clasificador.joblib")
    vocabulario = json.loads((DIR_MODELO / "vocabulario.json").read_text(encoding="utf-8"))
    clases = json.loads((DIR_MODELO / "clases.json").read_text(encoding="utf-8"))

    onnx.save(construir_grafo(modelo, len(vocabulario)), RUTA_ONNX)

    # Verificacion: mismas frases por scikit-learn y por onnxruntime
    textos_entreno, _ = leer_csv(RAIZ / "data" / "intenciones.csv")
    textos_prueba, _ = leer_csv(RAIZ / "data" / "prueba_manual.csv")
    textos = textos_entreno + textos_prueba
    X = np.array([vectorizar(t, vocabulario) for t in textos], dtype=np.float32)

    prob_sklearn = modelo.predict_proba(X)
    sesion = ort.InferenceSession(str(RUTA_ONNX), providers=["CPUExecutionProvider"])
    prob_onnx = sesion.run(["probabilidades"], {"features": X})[0]

    etiquetas_sklearn = modelo.predict(X)
    etiquetas_onnx = [clases[i] for i in prob_onnx.argmax(axis=1)]
    coincidencias = sum(a == b for a, b in zip(etiquetas_sklearn, etiquetas_onnx))
    diferencia = float(np.abs(prob_sklearn - prob_onnx).max())

    # Resumen con valores calculados
    tamano_kb = RUTA_ONNX.stat().st_size / 1024
    print(f"Modelo ONNX guardado en {RUTA_ONNX} ({tamano_kb:.1f} KB, opset {OPSET})")
    print(f"Entrada: [N, {len(vocabulario)}]  Salida: [N, {len(clases)}] -> {clases}")
    print(f"Frases comparadas:        {len(textos)}")
    print(f"Predicciones iguales:     {coincidencias}/{len(textos)}")
    print(f"Diferencia maxima prob.:  {diferencia:.2e} (tolerancia {TOLERANCIA:.0e})")

    if coincidencias != len(textos) or diferencia > TOLERANCIA:
        print("ERROR: el modelo ONNX no coincide con scikit-learn")
        sys.exit(1)
    print("OK: el modelo ONNX coincide con scikit-learn")


if __name__ == "__main__":
    main()
