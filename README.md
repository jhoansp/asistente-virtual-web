# asistente-virtual-web

Asistente virtual básico que entiende preguntas sobre el clima de cualquier ciudad o país.
Un clasificador de intenciones pequeño (exportado a ONNX) corre en el navegador, y los
datos del clima vienen de la API de Open-Meteo.

## Estado

- [x] Paso 1: dataset y clasificador de intenciones
- [x] Paso 2: exportar a ONNX y verificar que las predicciones coinciden
- [x] Paso 3: extraer la ciudad y consultar Open-Meteo
- [x] Paso 4: interfaz web en GitHub Pages (falta activar Pages, ver abajo)
- [ ] Paso 5: reentrenamiento automático con GitHub Actions y Supabase

## Intenciones

`saludo`, `despedida`, `clima_actual`, `pronostico`, `ayuda`, `otro`

## Entrenar el modelo

```bash
pip install -r requirements.txt
python data/generar_dataset.py   # genera data/intenciones.csv a partir de plantillas
python src/entrenar.py           # entrena y guarda el modelo en modelo/
python src/exportar_onnx.py      # exporta a modelo/clasificador.onnx y verifica que coincide
```

`src/entrenar.py` mide la precisión con `data/prueba_manual.csv` (frases escritas a mano
que no salen de las plantillas) y guarda los resultados en `modelo/metricas.json`.

## Usar el modelo ONNX

```bash
python src/predecir.py "que clima hace en Quito" "hola"
```

`modelo/clasificador.onnx` recibe `features` (float32 `[N, tamano_vocabulario]`, generado con
`src/features.py`) y devuelve `probabilidades` (float32 `[N, clases]`, en el orden de
`modelo/clases.json`). Solo usa MatMul, Add y Softmax (opset 13), así que corre también en
el navegador con onnxruntime-web.

## Asistente por consola

```bash
python src/asistente.py "que clima hace en Quito" "va a llover mañana en Madrid?"
python src/asistente.py          # modo conversación
```

Responde el clima actual, un día concreto ("mañana", "el sábado", "pasado mañana") o un
resumen de 7 días ("esta semana", "próximos días"). Necesita acceso a
`api.open-meteo.com` y `geocoding-api.open-meteo.com` (gratis, sin API key).

## Versión web

`web/` tiene la página: `features.js` y `extraer.js` son copias exactas de las versiones de
Python, y el `.onnx` corre en el navegador con onnxruntime-web (cargado desde jsDelivr).
Las preguntas se responden en el navegador y el clima se pide directo a Open-Meteo.

Probarla en local:

```bash
python src/construir_sitio.py              # arma _site/ con web/ y el modelo
python -m http.server -d _site 8000        # abrir http://localhost:8000
```

### Publicar en GitHub Pages

El workflow `.github/workflows/pages.yml` corre las pruebas, arma el sitio y lo publica en
cada push a `main` que toque la web, el modelo o el código. Para que funcione:

1. El repositorio tiene que ser público (o la cuenta tener GitHub Pro para Pages privado).
2. En *Settings > Pages > Build and deployment > Source* elegir **GitHub Actions**.

## Pruebas

```bash
python -m unittest discover -s tests
```

No necesitan red: `tests/test_asistente.py` usa respuestas falsas de Open-Meteo, y
`tests/test_paridad.py` comprueba con Node.js que la versión JavaScript da exactamente los
mismos rasgos, lugar y día que la de Python.

Prueba en un navegador real (Chromium con Playwright, sin red):

```bash
npm install
python src/construir_sitio.py
node tests/e2e_web.cjs [captura.png]
```

## Estructura

```
data/generar_dataset.py   plantillas y generación del dataset
data/prueba_manual.csv    frases de prueba escritas a mano
src/features.py           normalización y vectorización del texto (se replicará en JS)
src/entrenar.py           entrenamiento y evaluación
src/exportar_onnx.py      exportación a ONNX y verificación contra scikit-learn
src/predecir.py           clasificación usando solo el .onnx
src/extraer.py            extracción de lugar y día con reglas (se replicará en JS)
src/clima.py              cliente de Open-Meteo (geocodificación, actual, pronóstico)
src/asistente.py          asistente por consola que une todo
src/construir_sitio.py    arma _site/ para GitHub Pages
web/                      página web (HTML, CSS y JS)
tests/                    pruebas sin red (Python, paridad con JS y navegador)
.github/workflows/        publicación en GitHub Pages
modelo/                   vocabulario, clases y métricas
```
