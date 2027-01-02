"""
Los ejemplos que se ofrecen como botones (web/ejemplos.js) se entienden como su
tema, y el service worker del sitio armado lista archivos que existen.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import construir_sitio  # noqa: E402
import seguimiento  # noqa: E402
import utilidades  # noqa: E402
import wikipedia  # noqa: E402
from asistente import UMBRAL_CONFIANZA  # noqa: E402
from predecir import ClasificadorIntenciones  # noqa: E402


class TestEjemplos(unittest.TestCase):
    @unittest.skipIf(shutil.which("node") is None, "Node.js no esta instalado")
    def test_cada_ejemplo_se_entiende(self):
        codigo = "import(process.argv[1]).then((m) => console.log(JSON.stringify([m.EJEMPLOS, m.elegirEjemplos(() => 0.99)])))"
        salida = subprocess.run(["node", "-e", codigo, (RAIZ / "web" / "ejemplos.js").as_uri()], capture_output=True,
                                text=True, check=True, encoding="utf-8")
        ejemplos, elegidos = json.loads(salida.stdout)
        self.assertEqual(elegidos, [frases[-1] for _, frases in ejemplos])
        modelo = ClasificadorIntenciones()
        for tema, frases in ejemplos:
            for frase in frases:
                with self.subTest(frase=frase):
                    directo = utilidades.detectar(frase, date(2027, 1, 2))
                    intencion, confianza = (directo[0], 1) if directo else modelo.predecir(frase)
                    if not directo and (wikipedia.detectar_dato(frase) or
                                        intencion == "otro" and wikipedia.detectar(frase)):
                        intencion, confianza = "saber", 1
                    self.assertEqual(seguimiento.grupo(intencion), tema)
                    self.assertGreaterEqual(confianza, UMBRAL_CONFIANZA)


class TestSitio(unittest.TestCase):
    def test_service_worker(self):
        with tempfile.TemporaryDirectory() as carpeta:
            sitio = construir_sitio.construir(Path(carpeta) / "sitio")
            sw = (sitio / "sw.js").read_text(encoding="utf-8")
            archivos = json.loads(re.search(r"const ARCHIVOS = (\[.*\]);", sw).group(1))
            self.assertNotIn('"desarrollo"', sw)
            self.assertIn("modelo/clasificador.onnx", archivos)
            self.assertIn("datos/divisas.json", archivos)
            self.assertFalse([a for a in archivos if a.startswith("ort/") or not (sitio / a).exists()])
            # Todo lo que importa un modulo esta en la lista
            for js in sitio.glob("*.js"):
                for importado in re.findall(r'from "\./([^"]+)"', js.read_text(encoding="utf-8")):
                    self.assertIn(importado, archivos)


if __name__ == "__main__":
    unittest.main()
