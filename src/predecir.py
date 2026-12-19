"""
Clasifica frases usando solo el modelo ONNX (sin scikit-learn).

Uso:
    python src/predecir.py "que clima hace en Quito" "hola"
"""

import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort

from features import vectorizar

DIR_MODELO = Path(__file__).resolve().parent.parent / "modelo"


class ClasificadorIntenciones:
    """Carga el .onnx, el vocabulario y las clases una sola vez."""

    def __init__(self, dir_modelo=DIR_MODELO):
        self.vocabulario = json.loads((dir_modelo / "vocabulario.json").read_text(encoding="utf-8"))
        self.clases = json.loads((dir_modelo / "clases.json").read_text(encoding="utf-8"))
        self.sesion = ort.InferenceSession(
            str(dir_modelo / "clasificador.onnx"), providers=["CPUExecutionProvider"])

    def predecir(self, texto):
        """Devuelve (intencion, confianza) para una frase."""
        x = np.array([vectorizar(texto, self.vocabulario)], dtype=np.float32)
        probabilidades = self.sesion.run(["probabilidades"], {"features": x})[0][0]
        indice = int(probabilidades.argmax())
        return self.clases[indice], float(probabilidades[indice])


if __name__ == "__main__":
    clasificador = ClasificadorIntenciones()
    for frase in sys.argv[1:]:
        intencion, confianza = clasificador.predecir(frase)
        print(f"{intencion:<13} {confianza:6.1%}  {frase}")
