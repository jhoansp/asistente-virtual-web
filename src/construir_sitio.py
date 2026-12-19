"""
Arma el sitio estatico en _site/ juntando web/ y los archivos del modelo.
Lo usan el workflow de GitHub Pages y la prueba del navegador.

    _site/index.html, *.js, estilos.css   <- web/
    _site/modelo/clasificador.onnx         <- modelo/
    _site/modelo/vocabulario.json
    _site/modelo/clases.json
"""

import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITIO = RAIZ / "_site"
ARCHIVOS_MODELO = ["clasificador.onnx", "vocabulario.json", "clases.json"]


def construir(destino=SITIO):
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(RAIZ / "web", destino)
    (destino / "modelo").mkdir()
    for nombre in ARCHIVOS_MODELO:
        shutil.copy2(RAIZ / "modelo" / nombre, destino / "modelo" / nombre)
    # .nojekyll evita que GitHub Pages procese los archivos con Jekyll
    (destino / ".nojekyll").touch()
    return destino


if __name__ == "__main__":
    sitio = construir()
    archivos = sorted(p.relative_to(sitio).as_posix() for p in sitio.rglob("*") if p.is_file())
    total_kb = sum((sitio / a).stat().st_size for a in archivos) / 1024
    print(f"Sitio en {sitio}: {len(archivos)} archivos, {total_kb:.1f} KB")
    for a in archivos:
        print(f"  {a}")
