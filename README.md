# Orbi (asistente-virtual-web)

Orbi es un asistente virtual gratis que entiende preguntas sobre el clima, la hora, lugares
cercanos, vuelos, taxis, transporte, deportes, divisas, bolsa, compras, contabilidad y anime. Un clasificador de intenciones pequeño (exportado a ONNX)
corre en el navegador. Los datos del clima vienen de Open-Meteo y los aeropuertos de
OurAirports.

**Sin API keys:** la página es pública y su código se puede leer, así que cualquier key
quedaría a la vista. Todo lo que usa es gratis y abierto, o se resuelve con enlaces que
llevan la búsqueda ya armada a Google Flights, Skyscanner, Uber o Google Maps.

## Estado

- [x] Paso 1: dataset y clasificador de intenciones
- [x] Paso 2: exportar a ONNX y verificar que las predicciones coinciden
- [x] Paso 3: extraer la ciudad y consultar Open-Meteo
- [x] Paso 4: interfaz web en GitHub Pages
- [x] Paso 5: reentrenamiento automático con GitHub Actions y reportes de GitHub (sin keys)

## Utilidades (reglas antes del modelo)

`src/utilidades.py` (y `web/utilidades.js`) reconoce con reglas lo que no necesita un modelo. Una
regla solo actúa si en la frase no sobra ninguna palabra; ante la duda decide el clasificador.
`tests/test_utilidades.py` pasa todas las frases etiquetadas de `data/` para comprobar que las
reglas no le quitan ninguna que el modelo ya entendía.

| Intención | Ejemplos | De dónde sale |
|---|---|---|
| `hora` | "¿qué hora es en Tokio?", "¿y en Madrid?" | zona horaria del lugar |
| `fecha` | "¿qué día cae el 24 de mayo?", "¿cuánto falta para Semana Santa?" | cálculo local |
| `calculo` | "(12,5 + 7) x 4", "raíz cuadrada de 81" | analizador propio, sin `eval` |
| `divisas` | "100 dólares en euros", "¿a cuánto está el yen?", "¿y a libras?" | currency-api, 24 monedas |
| `cercanos` | "farmacia cerca de mí", "restaurantes en Ambato" | OpenStreetMap (Nominatim) |
| `distancia` | "¿qué distancia hay entre Quito y Cuenca?" | línea recta y enlace a la ruta |
| `emergencia` | "llama a una ambulancia" | número de emergencias del país y líneas de ayuda |
| `saber` | "capital de Francia", "¿quién fue Simón Bolívar?", "¿qué es la fotosíntesis?", "¿y la de Perú?" | Wikidata y Wikipedia |
| `identidad`, `gracias`, `saludo`, `queja` | "¿quién eres?", "no me sirve" | texto fijo |

### Cultura general

`src/wikipedia.py` (y `web/wikipedia.js`) responde de tres formas, de más a menos segura:
- **Dato exacto** de Wikidata: capital, presidencia, jefe de gobierno, alcaldía, población, moneda,
  idioma, superficie, altura, fecha y lugar de nacimiento, muerte, edad, autor, director, pintor e
  inventor. Solo se usan valores vigentes: un cargo con fecha de fin no cuenta.
- **Resumen**: las primeras frases del artículo de Wikipedia ("quién fue...", "qué es...").
- **Búsqueda**: otras preguntas que el modelo no conoce ("cuánto pesa un elefante"). Da el artículo
  más cercano, solo si contiene todas las palabras, y dice claramente que no es la respuesta exacta.

El tema se busca primero por el título exacto, con las redirecciones de Wikipedia ("Messi" lleva a
"Lionel Messi"), y después con el buscador. Si un nombre es varias cosas ("Mercurio", "Titanic"),
ofrece las opciones. "Qué significa" una palabra sin artículo enlaza al diccionario de la RAE.

Los datos y "quién es + nombre" se reconocen antes que el modelo; lo demás, solo si el modelo dice
`otro` o duda. Si no hay un artículo que hable de lo preguntado, se dice: no se inventa nada.

## Intenciones del modelo

`saludo`, `despedida`, `clima_actual`, `pronostico`, `paraguas`, `ropa`, `vuelo`, `taxi`,
`transporte`, `contabilidad`, `anime`, `deportes`, `bolsa`, `compras`, `ayuda`, `otro`

- `paraguas` ("¿llevo paraguas mañana en Quito?"): según la probabilidad de lluvia del día
  pedido: 50% o más, sí; de 20% a 49%, por si acaso; menos de 20%, no hace falta.
- `ropa` ("¿qué me pongo hoy en Madrid?"): según la máxima del día (abrigo, chaqueta,
  ropa ligera o fresca), con chaqueta extra si la noche es fría, paraguas si llueve y
  protector solar si el UV es alto. Los umbrales están en °C y se convierten si usas °F.
- `vuelo` ("vuelo de Quito a Madrid mañana", "aeropuerto más cercano a Cuenca"): busca el
  aeropuerto más cercano a cada lugar y da enlaces a Google Flights y Skyscanner con los
  códigos IATA y la fecha. Sin origen usa la ubicación del navegador.
- `taxi` ("pide un taxi al aeropuerto", "uber de Quito a Cumbayá"): abre Uber con origen y
  destino cargados, y la app muestra el precio antes de pedir. Sin origen, Uber usa el GPS
  del teléfono. DiDi, Cabify e inDrive no publican enlaces con ruta, así que solo se
  indica que se abran a mano; también se da la ruta en Google Maps.
- `transporte` ("cómo llego en metro a Sol", "paradas de bus cerca"): ruta en transporte
  público en Google Maps, o las 5 paradas más cercanas (bus, metro, tren o tranvía) con
  su distancia, sacadas de OpenStreetMap (Nominatim y, de respaldo, Overpass).

- `contabilidad`: cálculos sin ninguna API (`src/contabilidad.py` y su copia exacta
  `web/contabilidad.js`):
  - IVA: sumarlo ("IVA de 100") o quitarlo ("112 con IVA incluido"). Usa la tarifa del país
    nombrado ("IVA en España de 100"), la que se escriba ("IVA 12% de 80") o la de Ecuador
    (15%). Las tarifas cambian; la respuesta lo recuerda.
  - Porcentajes ("20% de 150") y descuentos ("descuento del 15% en 200").
  - Interés simple y compuesto, con capitalización anual, semestral, trimestral, mensual o
    diaria ("interés compuesto de 1000 al 5% por 10 años").
  - Cuota de préstamo con el sistema francés ("préstamo de 10000 al 12% a 24 meses").
  - Depreciación lineal con valor residual y margen de ganancia ("compro a 80 y vendo a 100").
  - Lee "1.500", "1,500.50", "1.500,50", "2,5%", "10 mil" y "2 millones"; escribe 1.234,56.

- `anime` ("de qué trata Frieren", "top anime", "animes de esta temporada"): ficha con año,
  episodios, estado, puntuación y sinopsis (en inglés), el ranking o los estrenos de la
  temporada actual. También por género ("un anime de acción") o parecidos a otro ("anime
  parecido a Naruto"). Fuentes sin key: Kitsu, Jikan (MyAnimeList) y Kitsu por su dominio antiguo.

- `deportes` ("cómo quedó el Barcelona", "cuándo juega Liga de Quito", "tabla de LaLiga",
  "en qué puesto va Emelec", "resultados de la Premier"): último resultado, partido en juego
  y próximo partido de un equipo (con la hora de tu zona), tabla de posiciones (con el puesto
  del equipo, aunque esté en otro grupo) y partidos de la jornada. 17 ligas de fútbol
  (España, Inglaterra, Italia, Alemania, Francia, Portugal, Países Bajos, Ecuador, Colombia,
  Argentina, México, Brasil, Perú, Chile, MLS, Champions y Libertadores), Mundial, NBA, NFL
  y MLB. También las selecciones nacionales ("cuándo juega Ecuador", "cómo le fue a la tri",
  "resultados de la selección colombiana"): sus partidos se juntan del Mundial, los amistosos,
  la eliminatoria y la copa de su confederación, con los nombres en español. Un club gana a
  una selección ("Emelec de Ecuador" es Emelec) salvo que se pida la selección. Los
  392 clubes y 198 selecciones están en `web/datos/equipos.json` (`data/generar_equipos.py`), porque ESPN
  no deja pedir su lista desde el navegador. Desde algunos navegadores o redes, el CDN de ESPN
  niega el acceso (filtra robots): por eso hay una copia de tablas y jornadas que el workflow
  `datos.yml` publica dos veces al día (con los partidos de selecciones de 90 días atrás y
  90 adelante), y TheSportsDB para los partidos de un equipo. Años pasados ("quién ganó el
  mundial de 2010") se responden con honestidad: solo hay resultados recientes. "Partidos de
  hoy" o "quién ganó anoche" reúnen los del día en todas las ligas de fútbol.
- `bolsa` ("cómo está la bolsa hoy", "cómo va Apple", "mejores inversiones", "precio del
  bitcoin"): índices y lo que más subió y bajó en el día, ficha de un activo (día, mes, año,
  volatilidad, tendencia frente a la media de 200 días, caída máxima) y un ranking por
  rendimiento del año dividido por su volatilidad. Sigue 3 índices, 22 acciones, 5 ETF y
  7 criptomonedas. **Siempre** termina con un aviso: es un análisis estadístico superficial,
  puede tener errores o retrasos, no es 100% certero ni asesoría financiera.
  - Acciones, ETF e índices: `web/datos/bolsa.json`, que el workflow `datos.yml` actualiza
    dos veces al día (Yahoo Finance no deja pedir sus datos desde el navegador).
  - Criptomonedas: CoinGecko en vivo.
- `compras` ("dónde compro un iPhone 15", "el iPhone 15 cuesta 1200 aquí y 900 en Amazon con
  envío de 60"): ninguna tienda ofrece sus precios gratis y sin key (la API de MercadoLibre
  responde 403), así que **Orbi no inventa precios ni ofertas**. Deja la búsqueda lista en
  MercadoLibre y Google Shopping de tu país (según el idioma del navegador, o el país que
  nombres) y en Amazon, eBay y AliExpress. Si le das los precios, calcula el total de
  comprar afuera (precio + envío + IVA de tu país) y cuánto ahorras, y avisa que no incluye
  aranceles ni tasas de aduana o del courier.
- `vuelo`: tampoco hay una fuente gratis de precios de vuelos, así que no se inventan
  descuentos; la respuesta recuerda que Google Flights avisa cuando baja el precio
  ("Seguir precios").

## Redundancia

Si un servicio no responde, se usa otro:

| Qué | Primero | Alternativa |
|---|---|---|
| Buscar un lugar | Open-Meteo | Nominatim (OpenStreetMap), que además encuentra barrios y direcciones |
| Anime | Kitsu (kitsu.app) | Jikan (MyAnimeList), luego kitsu.io |
| Deportes: último y próximo partido | ESPN | TheSportsDB (key pública de pruebas "123") |
| Deportes: tablas y jornadas | ESPN | copia de ESPN (`web/datos/deportes.json`), dos veces al día |
| Criptomonedas en vivo | CoinGecko | copia diaria de `bolsa.json` |
| Datos diarios de bolsa | Yahoo Finance | Stooq (acciones e índices), CoinGecko (criptos); si ambos fallan, se conserva el dato anterior con su fecha |
| Cultura general | Wikipedia (título exacto y buscador) | el buscador de Wikidata y su descripción corta |
| Paradas cercanas | Nominatim | Overpass: overpass-api.de, overpass.private.coffee y overpass.kumi.systems |
| Divisas | currency-api (jsDelivr) | copia diaria `web/datos/divisas.json`, con su fecha |
| Motor ONNX | jsDelivr (con huella `integrity`) | copia en el propio sitio (`ort/`) |
| Paradas, si nada responde o no hay ubicación | | enlace de búsqueda en Google Maps |

`clima.con_alternativas` (Python) y `conAlternativas` (JS) prueban cada opción en orden.

## Interfaz

Estilo "liquid glass": paneles translúcidos con desenfoque sobre un fondo de color, con
modo oscuro. Si el navegador no soporta el desenfoque, o el sistema pide menos
transparencia o menos animaciones, los paneles pasan a ser opacos y sin movimiento.

Los aeropuertos (`web/datos/aeropuertos.json`) se regeneran con
`python data/generar_aeropuertos.py`: solo los que tienen vuelos regulares y código IATA.

Los botones de ejemplo salen al azar de `web/ejemplos.js`, uno de cada tema; una prueba
comprueba que cada frase se entiende como su tema.

### Sin conexión e instalable

`web/sw.js` (service worker) guarda la página, el modelo y el motor ONNX en la primera visita.
Después Orbi abre sin internet: funcionan los cálculos, las fechas, la contabilidad, y las divisas
y la bolsa con la última copia; lo demás avisa de que no hay conexión. Con conexión siempre se usa
la versión más nueva. `web/manifest.webmanifest` permite instalarlo como app en el teléfono o el
computador. La lista de archivos y la versión las pone `src/construir_sitio.py`.

### Qué ciudad se elige

- Un país es su capital ("clima en México" es Ciudad de México).
- Entre lugares con el mismo nombre gana una capital ("La Paz" es la de Bolivia), luego una gran
  ciudad, luego la del país de la persona (en Ecuador, "Salinas" o "Tena" son las ecuatorianas).
- Los nombres con "de" o con artículo se entienden también en minúsculas ("rio de janeiro",
  "los angeles"): la lista está en `NOMBRES_COMPUESTOS` de `src/extraer.py`.

## Entrenar el modelo

```bash
pip install -r requirements.txt
python data/generar_dataset.py   # genera data/intenciones.csv a partir de plantillas
python src/entrenar.py           # entrena y guarda el modelo en modelo/
python src/exportar_onnx.py      # exporta a modelo/clasificador.onnx y verifica que coincide
```

`src/entrenar.py` mide la precisión con `data/prueba_manual.csv` (frases escritas a mano
que no salen de las plantillas) y guarda los resultados en `modelo/metricas.json`.

### Prueba masiva de comprensión

`src/evaluar_comprension.py` mide si el modelo entiende frases como las escribe la gente:
- `data/prueba_masiva.csv`: frases largas y coloquiales escritas a mano ("ok oye estoy
  buscando un macbook pro de 2020...").
- De cada frase salen 6 variantes con ruido: muletillas al inicio y al final, errores de
  tipeo (letra vecina del teclado, letra que falta, letras cambiadas) y mayúsculas.
- Una frase cuenta como bien entendida solo si la intención es correcta **y** la confianza
  pasa el umbral.
- `--ciega` usa `data/prueba_ciega.csv`, escrita después de ajustar el modelo para medir
  sin trampa (no se usó para decidir nada del entrenamiento del clasificador).

Los productos y animes de la prueba masiva no están en las listas con que se generan
los ejemplos, para medir si el modelo generaliza a nombres que no vio.

El entrenamiento agrega ruido parecido (otras muletillas y otro generador de tipeos, para
no medir lo mismo que se entrena) y un rasgo con las letras de cada palabra ordenadas,
que iguala letras cambiadas de lugar ("hloa" = "hola").

```bash
python src/evaluar_comprension.py            # prueba masiva
python src/evaluar_comprension.py --ciega    # prueba ciega
python src/evaluar_comprension.py --detalle  # lista cada fallo, tambien con ruido
```

### Corrección de errores ("¿quisiste decir ...?")

Cuando algo parece mal escrito, Orbi no adivina: pregunta y espera la respuesta.
- Lugar que no existe: busca el más parecido entre 32671 ciudades y países
  (`web/datos/ciudades.json`, de GeoNames, licencia CC BY 4.0, vía `data/generar_ciudades.py`; entre dos igual de
  parecidos gana la ciudad con aeropuerto grande). "clima en Qutio" -> "Perdona, no encontré
  'Qutio'. ¿Quisiste decir Quito (Ecuador)?". Sirve para clima, vuelos, taxi y transporte.
- Equipo mal escrito: "cuándo juega emelek" -> "¿Quisiste decir Emelec?".
- Frase que el modelo no entiende: corrige las palabras que no conoce con un diccionario de
  543 palabras bien escritas (`web/datos/palabras.json`, sale de las plantillas del
  entrenamiento) y, si así se entiende, pregunta "¿Quisiste decir '...'?". En las pruebas
  masiva y ciega, de 50 frases con tipeos que no entendía, 26 reciben la sugerencia correcta
  y 2 una equivocada (que se rechaza con "no").

La respuesta: "sí" (o el botón Sí) responde la frase corregida; "no" pide el nombre
correcto y lo usa en la misma frase; "no, es Manta" lo usa directamente. Una pregunta nueva
olvida la sugerencia. La comparación usa la distancia de edición con letras cambiadas de
lugar (1 error hasta 5 letras, 2 hasta 9, 3 en nombres más largos), y la misma regla está en
`src/corregir.py` y `web/corregir.js`.

### Sitios de la ciudad y país de compras

- "Cómo llego al mercado de la Ofelia", "quiero ir al centro comercial El Jardín": el
  destino es todo lo que sigue a "a/al/hasta/hacia", con sus "de" internos
  (`extraer_destino` en `src/extraer.py`), y la respuesta es la ruta en Google Maps.
- "Taxi al parque La Carolina": un sitio de la ciudad (parque, mercado, hospital...) se
  busca con Nominatim solo en unos 30 km alrededor del usuario, para no cargar en Uber
  un parque del mismo nombre en otro país. Si no aparece, Orbi lo dice y deja la ruta en
  Google Maps, que tolera errores de escritura.
- Compras: el país sale de la ciudad nombrada ("tablet en Quito" -> Ecuador), si no de
  la zona horaria del dispositivo y solo al final del idioma del navegador (muchos
  navegadores en América vienen en "es-ES").
- Los aeropuertos se nombran en español ("Aeropuerto Internacional Mariscal Sucre").

### Respaldo del clima

Si Open-Meteo falla (caída o límite de pedidos), el clima actual y el pronóstico
salen de MET Norway (`api.met.no`, gratis, sin key, cobertura mundial), y la respuesta
termina con "Fuente: MET Norway (respaldo)." Diferencias del respaldo:
- El pronóstico diario se arma con la serie horaria de MET, agrupada por día local.
- La sensación térmica se calcula con la fórmula de Steadman (la misma idea que usa
  Open-Meteo); el UV es el de cielo despejado, es decir, el máximo posible.
- MET no da amanecer ni atardecer, y en muchas regiones tampoco probabilidad de lluvia:
  entonces Orbi da la lluvia prevista en mm y decide el paraguas por esa cantidad
  (desde 2 mm "sí", desde 0,5 mm "por si acaso").

### Preguntas de seguimiento

Orbi recuerda el tema de la última respuesta (intención, lugar, día, equipo o activo)
y completa los seguimientos cortos antes de responder (`src/seguimiento.py` y
`web/seguimiento.js`, misma regla):
- Clima: tras "qué clima hace en Quito", "¿y mañana?" -> pronóstico de mañana en Quito;
  "¿y en Lima?" conserva el día; "¿y hoy?" vuelve al clima de ahora; "¿y qué ropa me
  pongo?" cambia de consejo con el mismo lugar y día; "¿y aquí?" usa la ubicación.
- Deportes: "¿y Emelec?", "¿y la Premier?", "¿y la tabla?" (del equipo o liga anterior).
- Bolsa ("¿y Tesla?"), compras ("¿y un iPad?") y anime ("¿y Naruto?").

Un día o un lugar solos ("mañana?", "en Loja") usan la última pregunta de clima aunque
en medio se haya hablado de otra cosa. Si el seguimiento ya es una pregunta clara de otro
tema ("y cómo quedó el Barcelona" después del clima), se responde como pregunta nueva. En
la web, el pie de la respuesta muestra cómo se entendió ("entendí: ...").

### Monitor diario de fuentes

`.github/workflows/monitor.yml` corre cada día `src/monitor_fuentes.py`, sin API keys:
- Hace una consulta pequeña a cada servicio (Open-Meteo, MET Norway, Nominatim, currency-api, los tres
  servidores de Overpass, ESPN, TheSportsDB, CoinGecko, Kitsu, Jikan, Wikipedia y Wikidata) y comprueba
  que la respuesta traiga los datos esperados, no solo que conteste. Un fallo se
  reintenta una vez a los 10 segundos.
- Revisa que las copias `bolsa.json`, `deportes.json` y `divisas.json` no tengan más de 2 días.
- Agrupa las fuentes que son respaldo unas de otras: si cae una pero su respaldo
  responde, solo se anota; si un tema se queda sin ninguna, el workflow queda en rojo
  y abre un issue "Fuentes caídas" (etiqueta `monitor`), que se cierra solo cuando
  todo vuelve a responder.
- El informe completo queda en el resumen de cada ejecución, en la pestaña Actions.

Para correrlo a mano: `python src/monitor_fuentes.py`.

### Fuentes y licencias

La página tiene un panel "Fuentes y créditos" (bajo el cuadro de texto) con las
atribuciones que piden las fuentes:

| Fuente | Uso | Licencia o condición |
|---|---|---|
| Open-Meteo | clima y geocodificación | datos CC BY 4.0 (atribución visible) |
| MET Norway | clima de respaldo | datos CC BY 4.0 (atribución visible) |
| OpenStreetMap (Nominatim, Overpass) | lugares, sitios cercanos y paradas | ODbL (atribución visible) |
| GeoNames (world-cities) | sugerencias de ciudades | CC BY 4.0 |
| OurAirports | aeropuertos | dominio público |
| ESPN, TheSportsDB | deportes | API no oficial de ESPN; TheSportsDB con su key pública de pruebas |
| Yahoo Finance, Stooq | bolsa (copia diaria) | uso no comercial |
| currency-api | divisas | CC0 |
| CoinGecko | criptomonedas | API gratis con atribución |
| Kitsu, Jikan (MyAnimeList) | anime | APIs públicas |
| Wikipedia en español | cultura general (resúmenes) | CC BY-SA 4.0 (se cita y se enlaza el artículo) |
| Wikidata | cultura general (datos) | CC0 |
| ONNX Runtime Web | modelo en el navegador | MIT |

Cada respuesta de deportes, bolsa, anime y transporte dice además de qué fuente salió.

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
python src/asistente.py --fahrenheit "clima en Miami"   # en °F y mph
```

Responde el clima actual, un día concreto ("mañana", "el sábado", "pasado mañana") o un
resumen de 7 días ("esta semana", "próximos días"). El clima actual incluye el índice UV,
y el pronóstico de un día, el UV máximo y la hora de salida y puesta del sol. En la web, el
botón °C/°F cambia la unidad (en °F el viento va en mph) y se recuerda en el navegador. Necesita acceso a
`api.open-meteo.com` y `geocoding-api.open-meteo.com` (gratis, sin API key).

## Versión web

`web/` tiene la página: `features.js` y `extraer.js` son copias exactas de las versiones de
Python, y el `.onnx` corre en el navegador con onnxruntime-web (cargado desde jsDelivr).
Las preguntas se responden en el navegador y el clima se pide directo a Open-Meteo.

Preguntas como "¿qué clima hace aquí?" o "¿va a llover mañana en mi ubicación?" usan la
ubicación del navegador (el usuario ve el permiso). Las coordenadas se redondean a 2
decimales (unos 1 km) antes de enviarlas a Open-Meteo y no se guardan en ningún lado.

Probarla en local:

```bash
npm ci                                     # motor ONNX de respaldo (opcional)
python src/construir_sitio.py              # arma _site/ con web/ y el modelo
python -m http.server -d _site 8000        # abrir http://localhost:8000
```

### Publicar en GitHub Pages

El workflow `.github/workflows/pages.yml` corre las pruebas, arma el sitio y lo publica en
cada push a `main` que toque la web, el modelo o el código. Para que funcione:

1. El repositorio tiene que ser público (o la cuenta tener GitHub Pro para Pages privado).
2. En *Settings > Pages > Build and deployment > Source* elegir **GitHub Actions**.

## Reentrenamiento automático sin keys

Orbi no usa bases de datos, cuentas ni keys: no guarda preguntas y la página no envía
nada por su cuenta (la prueba del navegador lo comprueba).

1. Bajo cada respuesta hay "Correcto" / "Incorrecto". "Incorrecto" pregunta qué se
   quería y arma un enlace a un reporte nuevo (*issue*) de este repositorio, con la frase
   y la intención correcta. La persona lo envía con su propia cuenta de GitHub, después de
   ver el texto (es público).
2. Tú revisas los reportes y, si la intención correcta está bien, les pones la etiqueta
   `revisada`. Solo el dueño del repositorio (o quien tenga permiso de *triage*) puede poner
   etiquetas, así que nadie más puede meter frases al entrenamiento.
3. Cada lunes, `.github/workflows/reentrenar.yml` lee solo los reportes con esa etiqueta
   (con el token que GitHub Actions ya trae; no hay que crear secretos), reentrena,
   exporta a ONNX y pasa un control de calidad: si la precisión en
   `data/prueba_manual.csv` baja, o sube la fracción de esas frases con confianza bajo
   el umbral (45%, el asistente no las responde), o baja la prueba masiva (más de 0,5 puntos,
   o bajo 97% en las frases a mano y 92% con ruido), el modelo nuevo **no** se publica. Si pasa, hace commit
   del modelo y vuelve a publicar la página. También se puede lanzar a mano en *Actions*.

Las frases revisadas no se copian al repositorio: el workflow las lee en cada ejecución y
solo guarda su huella en `modelo/revisadas_huella.txt`.

## Pruebas

```bash
python -m unittest discover -s tests
```

No necesitan red:
- `tests/test_asistente.py` usa respuestas falsas de Open-Meteo.
- `tests/test_deportes.py` usa respuestas reales de ESPN grabadas en `tests/datos/`.
- `tests/test_bolsa.py` prueba las estadísticas con series conocidas y que el actualizador no
  escriba si fallan demasiados activos.
- `tests/test_compras.py` tiene una tabla de frases con el producto y los precios esperados.
- `tests/test_utilidades.py` cubre las reglas, la elección de ciudades, los partidos del día y los
  animes por género, con red falsa y paridad con JavaScript.
- `tests/test_ejemplos.py` revisa los botones de ejemplo y el service worker.
- `tests/test_paridad.py` comprueba con Node.js que la versión JavaScript da exactamente los
  mismos rasgos, lugar, día y respuestas (contabilidad, deportes, bolsa y compras) que la de Python.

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
data/prueba_masiva.csv    prueba masiva de comprension (frases largas y coloquiales)
data/prueba_ciega.csv     prueba ciega, escrita despues de ajustar el modelo
data/generar_aeropuertos.py  aeropuertos de OurAirports para web/datos/
data/generar_equipos.py   equipos y selecciones de ESPN para web/datos/
data/generar_ciudades.py  ciudades y paises (GeoNames) para sugerir lugares mal escritos
src/features.py           normalización y vectorización del texto (se replicará en JS)
src/entrenar.py           entrenamiento y evaluación
src/exportar_onnx.py      exportación a ONNX y verificación contra scikit-learn
src/predecir.py           clasificación usando solo el .onnx
src/extraer.py            extracción de lugar y día con reglas (se replicará en JS)
src/clima.py              cliente de Open-Meteo (geocodificación, actual, pronóstico)
src/contabilidad.py       IVA, porcentajes, intereses, préstamos, depreciación y margen
src/anime.py              anime con Kitsu y Jikan
src/deportes.py           resultados, calendario y tablas con ESPN y TheSportsDB
src/bolsa.py              bolsa (copia diaria) y criptomonedas (CoinGecko)
src/actualizar_bolsa.py   baja los datos de bolsa y calcula las estadísticas (workflow datos.yml)
src/actualizar_deportes.py  copia de tablas y jornadas de ESPN (workflow datos.yml)
src/utilidades.py         hora, fecha, cálculos, divisas, sitios cercanos, distancia y emergencias
src/actualizar_divisas.py  copia diaria de las tasas de cambio (workflow datos.yml)
src/wikipedia.py          cultura general con Wikipedia y Wikidata
src/compras.py            búsquedas en tiendas y comparación de precios
src/viajes.py             vuelos, taxi y transporte (aeropuerto cercano y enlaces)
src/asistente.py          asistente por consola que une todo
src/construir_sitio.py    arma _site/ para GitHub Pages
src/descargar_revisadas.py  lee los reportes de GitHub con la etiqueta revisada
src/control_calidad.py    impide publicar un modelo que empeora
src/evaluar_comprension.py  prueba masiva y ciega con variantes con errores de tipeo
src/corregir.py           "¿quisiste decir ...?": lugares, equipos y palabras mal escritas
src/seguimiento.py        preguntas de seguimiento ("¿y mañana?", "¿y en Lima?")
src/monitor_fuentes.py    monitor diario: revisa cada fuente y las copias diarias
web/                      página web (HTML, CSS y JS)
tests/                    pruebas sin red (Python, paridad con JS y navegador)
.github/workflows/        publicación en Pages, reentrenamiento semanal y datos de bolsa, deportes y divisas
modelo/                   vocabulario, clases y métricas
```
