"""
Arma el sitio estatico en _site/ juntando web/, los archivos del modelo y una
copia del motor ONNX. Lo usan el workflow de GitHub Pages y la prueba del navegador.

    _site/index.html, *.js, estilos.css   <- web/
    _site/modelo/*                         <- modelo/ (onnx, vocabulario y clases)
    _site/ort/*                            <- node_modules/onnxruntime-web (respaldo del CDN)
    _site/sw.js                            <- web/sw.js con la lista de archivos y su version
"""

import hashlib
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SITIO = RAIZ / "_site"
ARCHIVOS_MODELO = ["clasificador.onnx", "vocabulario.json", "clases.json"]
ORT = RAIZ / "node_modules" / "onnxruntime-web" / "dist"
ARCHIVOS_ORT = ["ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]


def preparar_service_worker(destino):
    """Pone en sw.js la lista de archivos del sitio y una version que cambia con su contenido."""
    # ort/ pesa 15 MB y solo es el respaldo del CDN: no se guarda por adelantado
    archivos = sorted(p for p in destino.rglob("*") if p.is_file() and p.name not in ("sw.js", ".nojekyll")
                      and p.relative_to(destino).parts[0] != "ort")
    huella = hashlib.sha256()
    for p in archivos:
        huella.update(p.relative_to(destino).as_posix().encode() + p.read_bytes())
    ruta = destino / "sw.js"
    texto = ruta.read_text(encoding="utf-8")
    huella.update(texto.encode())
    lista = ["./"] + [p.relative_to(destino).as_posix() for p in archivos]
    for marca, valor in [('const VERSION = "desarrollo";', f'const VERSION = "{huella.hexdigest()[:12]}";'),
                         ('const ARCHIVOS = ["./"];', f"const ARCHIVOS = {json.dumps(lista)};")]:
        if texto.count(marca) != 1:
            raise ValueError(f"web/sw.js no tiene la marca: {marca}")
        texto = texto.replace(marca, valor)
    ruta.write_text(texto, encoding="utf-8")


def construir(destino=SITIO):
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(RAIZ / "web", destino)
    (destino / "modelo").mkdir()
    for nombre in ARCHIVOS_MODELO:
        shutil.copy2(RAIZ / "modelo" / nombre, destino / "modelo" / nombre)
    if ORT.exists():
        (destino / "ort").mkdir()
        for nombre in ARCHIVOS_ORT:
            shutil.copy2(ORT / nombre, destino / "ort" / nombre)
    else:
        print("Aviso: sin node_modules (npm ci) el sitio queda sin la copia de respaldo del motor ONNX.")
    preparar_service_worker(destino)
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
