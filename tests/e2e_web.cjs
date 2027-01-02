// Prueba la pagina en un Chromium real con Playwright.
//  - onnxruntime-web se sirve desde node_modules en lugar del CDN
//  - Open-Meteo se reemplaza por respuestas falsas (prueba sin red y repetible)
//
// Uso: python src/construir_sitio.py && node tests/e2e_web.cjs [captura.png]

// Permite interceptar tambien lo que pide el service worker (prueba sin conexion)
process.env.PW_EXPERIMENTAL_SERVICE_WORKER_NETWORK_EVENTS = "1";
const http = require("http");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const RAIZ = path.resolve(__dirname, "..");
const SITIO = path.join(RAIZ, "_site");
const ORT_DIST = path.join(RAIZ, "node_modules", "onnxruntime-web", "dist");
const CDN_ORT = /https:\/\/cdn\.jsdelivr\.net\/npm\/onnxruntime-web@[^/]+\/dist\/(.+)/;
const TIPOS = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript",
  ".css": "text/css", ".json": "application/json", ".onnx": "application/octet-stream",
  ".wasm": "application/wasm", ".webmanifest": "application/manifest+json", ".png": "image/png" };
const CORS = { "Access-Control-Allow-Origin": "*" };
// El motor ONNX desde node_modules, como lo sirve el CDN
const rutaMotor = (ruta) => {
  const archivo = path.join(ORT_DIST, ruta.request().url().match(CDN_ORT)[1]);
  return ruta.fulfill({ path: archivo, contentType: TIPOS[path.extname(archivo)], headers: CORS });
};

// Servidor estatico minimo para _site/
function servir() {
  const servidor = http.createServer((req, res) => {
    const ruta = decodeURIComponent(new URL(req.url, "http://x").pathname);
    const archivo = path.join(SITIO, ruta.endsWith("/") ? ruta + "index.html" : ruta);
    if (!archivo.startsWith(SITIO) || !fs.existsSync(archivo)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": TIPOS[path.extname(archivo)] || "application/octet-stream" });
    fs.createReadStream(archivo).pipe(res);
  });
  return new Promise((ok) => servidor.listen(0, "127.0.0.1", () => ok(servidor)));
}

// Respuestas falsas de Open-Meteo
function apiFalsa(url) {
  const u = new URL(url);
  if (u.hostname.startsWith("geocoding")) {
    const nombre = u.searchParams.get("name").toLowerCase();
    const lugares = {
      quito: { name: "Quito", country: "Ecuador", latitude: -0.22, longitude: -78.51, timezone: "America/Guayaquil" },
      madrid: { name: "Madrid", country: "España", latitude: 40.42, longitude: -3.7, timezone: "Europe/Madrid" },
      tokio: { name: "Tokio", country: "Japón", latitude: 35.69, longitude: 139.69, timezone: "Asia/Tokyo" },
    };
    return lugares[nombre] ? { results: [lugares[nombre]] } : {};
  }
  if (u.searchParams.has("current")) {
    // En °F Open-Meteo devuelve valores ya convertidos (y viento en mph)
    const enF = u.searchParams.get("temperature_unit") === "fahrenheit";
    return { current: { temperature_2m: enF ? 62.2 : 16.8, apparent_temperature: enF ? 60.6 : 15.9,
      relative_humidity_2m: 70, wind_speed_10m: enF ? 6.0 : 9.6, weather_code: 3, uv_index: 7.4 } };
  }
  const dias = Number(u.searchParams.get("forecast_days"));
  const hoy = new Date();
  const time = Array.from({ length: dias }, (_, i) => {
    const f = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + i);
    return `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, "0")}-${String(f.getDate()).padStart(2, "0")}`;
  });
  return { daily: { time, temperature_2m_max: time.map((_, i) => 12 + i),
    temperature_2m_min: time.map((_, i) => 4 + i),
    precipitation_probability_max: time.map((_, i) => 10 * i), weather_code: time.map(() => 61),
    uv_index_max: time.map(() => 11.2), sunrise: time.map((f) => `${f}T06:05`),
    sunset: time.map((f) => `${f}T18:21`) } };
}

function comprobar(condicion, mensaje) {
  if (!condicion) throw new Error("FALLO: " + mensaje);
  console.log("ok  " + mensaje);
}

(async () => {
  const servidor = await servir();
  const url = `http://127.0.0.1:${servidor.address().port}/`;
  const navegador = await chromium.launch();
  const captura = process.argv[2];
  // Ubicacion simulada con permiso concedido (para "clima aqui")
  // Zona horaria fija para que las horas de los partidos no dependan de la maquina
  const pagina = await navegador.newPage({ viewport: { width: 420, height: 860 }, timezoneId: "America/Guayaquil",
    serviceWorkers: "block", // se prueba aparte, al final
    deviceScaleFactor: captura ? 2 : 1,
    geolocation: { latitude: -0.2201234, longitude: -78.5123456 }, permissions: ["geolocation"] });
  pagina.setDefaultTimeout(10000); // un fallo se ve pronto
  const erroresConsola = [];
  pagina.on("pageerror", (e) => erroresConsola.push(e.message));

  await pagina.route(CDN_ORT, rutaMotor);
  // Los ejemplos de los botones son al azar: con 0 salen siempre los primeros de cada tema
  await pagina.addInitScript(() => { Math.random = () => 0; });
  const pedidosWiki = []; // parametros pedidos a Wikipedia y Wikidata
  const pedidosClima = []; // URLs pedidas a Open-Meteo, para revisar las coordenadas
  // openMeteoCaido: el pronostico de Open-Meteo responde 429 para probar el respaldo MET Norway
  let openMeteoCaido = false;
  const rutaClima = (ruta) => {
    pedidosClima.push(ruta.request().url());
    if (openMeteoCaido && ruta.request().url().includes("api.open-meteo.com/v1/forecast")) {
      return ruta.fulfill({ status: 429, body: "Too Many Requests", headers: { "Access-Control-Allow-Origin": "*" } });
    }
    ruta.fulfill({ json: apiFalsa(ruta.request().url()), headers: { "Access-Control-Allow-Origin": "*" } });
  };
  await pagina.route(/open-meteo\.com/, rutaClima);
  // MET Norway falso: 3 dias de pasos horarios desde ahora, con lluvia de 1 mm cada hora
  await pagina.route(/api\.met\.no/, (ruta) => {
    const inicio = Date.now() - (Date.now() % 3600000);
    const timeseries = Array.from({ length: 72 }, (_, h) => ({
      time: new Date(inicio + h * 3600000).toISOString().replace(".000", ""),
      data: { instant: { details: { air_temperature: 10 + (h % 24) / 3, relative_humidity: 80, wind_speed: 2,
        ultraviolet_index_clear_sky: 2 } },
        next_1_hours: { summary: { symbol_code: "lightrain" }, details: { precipitation_amount: 1 } } },
    }));
    ruta.fulfill({ json: { properties: { timeseries } }, headers: { "Access-Control-Allow-Origin": "*" } });
  });
  // OpenStreetMap falso: Nominatim no conoce nada (como Open-Meteo con lugares
  // inventados) y Overpass responde con dos paradas; el primer servidor de
  // Overpass esta "caido" para probar que se usa el siguiente
  const pedidosOverpass = [];
  let paradasNominatim = false; // primero caido para paradas: prueba el respaldo de Overpass
  await pagina.route(/nominatim\.openstreetmap\.org/, (ruta) => {
    const q = new URL(ruta.request().url()).searchParams.get("q");
    if (q === "bus stop" && !paradasNominatim) return ruta.abort();
    const sitios = { "bus stop": [{ name: "Parada Norte", type: "bus_stop", lat: "-0.2190", lon: "-78.5125" }],
      pharmacy: [{ name: "Fybeca", type: "pharmacy", lat: "-0.2210", lon: "-78.5123" },
        { name: "Bar La Farmacia", type: "bar", lat: "-0.2202", lon: "-78.5123" }] };
    return ruta.fulfill({ json: sitios[q] || [], headers: CORS });
  });
  // Divisas: tasas fijas; con divisasCaidas responde la copia del sitio
  let divisasCaidas = false;
  await pagina.route(/currency-api/, (ruta) => (divisasCaidas ? ruta.abort()
    : ruta.fulfill({ headers: CORS, json: { date: "2027-01-02", usd: { usd: 1, eur: 0.8, cop: 4000, mxn: 20, pen: 3.5,
      ars: 1000, clp: 900, brl: 5, gbp: 0.7, jpy: 150 } } })));
  // Wikimedia falso: dos países y Bolívar; lo demás no existe
  await pagina.route(/(wikipedia|wikidata)\.org/, (ruta) => {
    const p = new URL(ruta.request().url()).searchParams;
    pedidosWiki.push(p);
    const articulos = { Francia: ["Francia", "País.", "Q142"], "Perú": ["Perú", "País.", "Q419"],
      "Simón Bolívar": ["Simón Bolívar", "Simón Bolívar (Caracas, 1783-Santa Marta, 1830) fue un militar venezolano.", "Q8605"] };
    const capitales = { Q142: "Q90", Q419: "Q2868" };
    const a = (p.get("titles") || "").split("|").map((t) => articulos[t]).find(Boolean);
    const json = p.get("action") === "wbgetclaims" ? { claims: { P36: [{ rank: "normal", mainsnak: { datavalue: { value:
        { id: capitales[p.get("entity")] } } } }] } }
      : p.get("action") === "wbgetentities" ? { entities: { Q90: { labels: { es: { value: "París" } } },
        Q2868: { labels: { es: { value: "Lima" } } } } }
      : a ? { query: { pages: [{ title: a[0], extract: a[1], pageprops: { wikibase_item: a[2] } }] } } : {};
    return ruta.fulfill({ headers: CORS, json });
  });
  // Anime falso: Kitsu "caido" para probar que responde Jikan (MyAnimeList)
  await pagina.route(/kitsu\.(app|io)|api\.jikan\.moe/, (ruta) => {
    if (!ruta.request().url().includes("jikan")) return ruta.abort();
    ruta.fulfill({ headers: { "Access-Control-Allow-Origin": "*" }, json: { data: [{
      title: "Sousou no Frieren", title_english: "Frieren: Beyond Journey's End", year: 2023, episodes: 28,
      score: 9.29, status: "Finished Airing", synopsis: "An elf mage.", url: "https://myanimelist.net/anime/52991" }] } });
  });
  // Deportes: ESPN responde con datos reales grabados (tests/datos/deportes_espn.json),
  // salvo el calendario de equipos, "caido" para probar el respaldo de TheSportsDB
  const espn = JSON.parse(fs.readFileSync(path.join(RAIZ, "tests", "datos", "deportes_espn.json"), "utf8"));
  const cors = { "Access-Control-Allow-Origin": "*" };
  await pagina.route(/site\.api\.espn\.com/, (ruta) => {
    const u = ruta.request().url();
    if (u.includes("/schedule") || u.includes("nba/standings")) return ruta.abort();
    const clave = Object.keys(espn).find((k) => k === u || k === u + "?");
    return clave ? ruta.fulfill({ headers: cors, json: espn[clave] }) : ruta.abort();
  });
  await pagina.route(/thesportsdb\.com/, (ruta) => {
    const u = ruta.request().url();
    if (u.includes("Liga+de+Quito")) return ruta.abort(); // caido: se usa la copia publicada
    const json = u.includes("searchteams") ? { teams: [{ idTeam: "133739" }] }
      : u.includes("eventslast") ? { results: [{ strHomeTeam: "Barcelona", strAwayTeam: "Real Sociedad",
        intHomeScore: "3", intAwayScore: "0", strTimestamp: "2026-12-19T20:00:00" }] }
      : { events: [{ strHomeTeam: "Espanyol", strAwayTeam: "Barcelona", intHomeScore: null,
        strTimestamp: "2027-01-02T20:00:00" }] };
    ruta.fulfill({ headers: cors, json });
  });
  // Criptomonedas: CoinGecko falso con un precio fijo
  await pagina.route(/api\.coingecko\.com/, (ruta) =>
    ruta.fulfill({ headers: cors, json: { bitcoin: { usd: 50000.5, usd_24h_change: 1.234 } } }));
  await pagina.route(/overpass/, (ruta) => {
    const u = ruta.request().url();
    pedidosOverpass.push(u);
    if (u.startsWith("https://overpass-api.de/")) return ruta.abort();
    ruta.fulfill({ headers: { "Access-Control-Allow-Origin": "*" }, json: { elements: [
      { type: "node", lat: -0.2195, lon: -78.5120, tags: { name: "La Y", highway: "bus_stop" } },
      { type: "node", lat: -0.2250, lon: -78.5100, tags: { highway: "bus_stop" } },
    ] } });
  });
  // La pagina no debe enviar datos a ningun lado: se anota cualquier POST/PUT
  const envios = [];
  pagina.on("request", (pedido) => { if (!["GET", "HEAD"].includes(pedido.method())) envios.push(pedido.url()); });

  try {
    await pagina.goto(url);
    await pagina.waitForSelector("body[data-listo='1']", { timeout: 30000 });
    comprobar(true, "el modelo ONNX carga en el navegador");

    // Envia una pregunta y devuelve el texto de la ultima respuesta del bot
    async function preguntar(texto) {
      const antes = await pagina.locator(".mensaje.bot:not(.pensando)").count();
      await pagina.fill("#entrada", texto);
      await pagina.click("#enviar");
      await pagina.waitForFunction((n) =>
        document.querySelectorAll(".mensaje.bot:not(.pensando)").length > n, antes);
      return pagina.locator(".mensaje.bot:not(.pensando)").last().innerText();
    }

    let r = await preguntar("que clima hace en Quito");
    comprobar(r.includes("Quito, Ecuador") && r.includes("17\u00a0°C") && r.includes("clima_actual"),
      "clima actual: " + r.split("\n")[0]);

    comprobar(r.includes("Índice UV\u00a07 (muy alto).") === false && r.includes("Índice UV\u00a07 (alto)."),
      "índice UV en el clima actual (7.4 -> 7, alto)");

    r = await preguntar("va a llover mañana en Madrid?");
    comprobar(r.includes("Madrid, España mañana") && r.includes("pronostico"),
      "pronóstico de mañana: " + r.split("\n")[0]);
    comprobar(r.includes("UV máximo\u00a011 (extremo).") && r.includes("Sale el sol a las 06:05 y se pone a las 18:21."),
      "UV máximo y salida/puesta del sol en el pronóstico");

    // Preguntas de seguimiento: usan el lugar y el dia de la pregunta anterior
    r = await preguntar("¿y en Tokio?");
    comprobar(r.includes("Tokio, Japón mañana") && r.includes('entendí: "como estara el clima manana en Tokio"'), "'¿y en Tokio?' conserva mañana: " + r.split("\n")[0].slice(0, 60));
    r = await preguntar("¿y hoy?");
    comprobar(r.includes("Tokio, Japón ahora") && r.includes("clima_actual"),
      "'¿y hoy?' vuelve al clima de ahora: " + r.split("\n")[0].slice(0, 60));

    // Como llegar a un sitio de la ciudad y taxi a un sitio (frases reales que fallaban)
    r = await preguntar("ayudame quier llegar al mercado de la ofelia dame ubicaciones desde mi ubicacion");
    comprobar(r.includes("hasta mercado de la ofelia en Google Maps") && r.includes("transporte"),
      "ruta al mercado de la Ofelia: " + r.split("\n")[0].slice(0, 80));
    r = await preguntar("quiero un taxi al parque la carolian");
    comprobar(r.includes("No encontré 'parque la carolian'") && r.includes("Ver la ruta (Google Maps)"),
      "taxi a un sitio que el mapa no tiene: " + r.split("\n")[0].slice(0, 80));
    // El pais de compras sale de la zona horaria antes que del idioma del navegador
    comprobar(await pagina.evaluate(async () =>
      (await import("./compras.js")).paisDelNavegador("es-ES", "America/Guayaquil")) === "ecuador",
    "compras: zona horaria de Ecuador gana al idioma es-ES");

    // Respaldo del clima: con Open-Meteo "caido" (429) responde MET Norway y lo dice
    openMeteoCaido = true;
    r = await preguntar("que clima hace en Tokio");
    comprobar(r.includes("Tokio, Japón ahora: lluvia ligera") && r.includes("Fuente: MET Norway (respaldo)."),
      "con Open-Meteo caído responde MET Norway: " + r.split("\n")[0].slice(0, 70));
    r = await preguntar("necesito paraguas mañana en Tokio");
    comprobar(r.includes("Sí, lleva paraguas") && r.includes("mm de lluvia"), "paraguas con MET usa los mm: " +
      r.split("\n")[0].slice(0, 90));
    openMeteoCaido = false;

    // Selector de unidad: pasa a °F/mph y lo pide asi a Open-Meteo
    await pagina.click("#unidad");
    comprobar(await pagina.locator("#unidad").innerText() === "°F" &&
      await pagina.locator("#unidad").getAttribute("aria-pressed") === "true", "el botón cambia a °F");
    r = await preguntar("que clima hace en Quito");
    const pedidoF = new URL(pedidosClima.at(-1));
    comprobar(r.includes("62\u00a0°F") && r.includes("6\u00a0mph") && !r.includes("°C") &&
      pedidoF.searchParams.get("temperature_unit") === "fahrenheit" &&
      pedidoF.searchParams.get("wind_speed_unit") === "mph", "respuesta en °F y mph: " + r.split("\n")[0]);
    // La eleccion se recuerda al recargar la pagina
    await pagina.reload();
    await pagina.waitForSelector("body[data-listo='1']");
    comprobar(await pagina.locator("#unidad").innerText() === "°F", "la unidad elegida se recuerda al recargar");
    await pagina.click("#unidad"); // se deja en °C para el resto de la prueba

    await pagina.click("text=Pronóstico de esta semana en Tokio");
    await pagina.waitForFunction(() => [...document.querySelectorAll(".mensaje.bot")].some((m) =>
      m.innerText.includes("Pronóstico para Tokio")));
    r = await pagina.locator(".mensaje.bot").last().innerText();
    comprobar(r.split("\n").filter((l) => l.includes("°C")).length === 7, "botón de sugerencia y resumen de 7 días");

    // Consejos: en la api falsa el dia i tiene lluvia 10*i %, maxima 12+i y UV 11.2
    r = await preguntar("llevo paraguas mañana en Madrid?");
    comprobar(r.startsWith("No hace falta paraguas: en Madrid, España mañana hay 10%") && r.includes("paraguas"),
      "paraguas: " + r.split("\n")[0]);
    r = await preguntar("que ropa me pongo hoy en Madrid");
    comprobar(r.includes("un abrigo o chaqueta y ropa de manga larga") && r.includes("protector solar") &&
      r.includes("UV máximo\u00a011") && r.includes("ropa"), "ropa: " + r.split("\n")[0]);

    // Viajes: enlaces con la ruta ya puesta (sin API keys)
    const enlaces = () => pagina.locator(".mensaje.bot").last().locator(".enlaces a")
      .evaluateAll((as) => as.map((a) => ({ texto: a.textContent, url: a.href, target: a.target, rel: a.rel })));
    r = await preguntar("Vuelo de Quito a Madrid");
    let e = await enlaces();
    comprobar(r.includes("(UIO)") && r.includes("(MAD)") && r.includes("vuelo") &&
      new URL(e[0].url).searchParams.get("q") === "Flights from UIO to MAD" &&
      e[1].url.endsWith("/transport/flights/uio/mad/") && e.every((x) => x.target === "_blank" && x.rel.includes("noopener")),
      "vuelo: " + r.split("\n")[0]);
    r = await preguntar("Pide un taxi al aeropuerto");
    e = await enlaces();
    const uber = new URL(e[0].url);
    comprobar(r.includes("Mariscal Sucre") && uber.hostname === "m.uber.com" &&
      uber.searchParams.get("pickup") === "my_location" && uber.searchParams.get("dropoff[latitude]") === "-0.125",
      "taxi al aeropuerto con Uber: " + r.split("\n")[0]);
    r = await preguntar("como llego en metro a Sol");
    e = await enlaces();
    const maps = new URL(e[0].url);
    comprobar(r.includes("transporte") && maps.searchParams.get("travelmode") === "transit" &&
      maps.searchParams.get("destination") === "Sol", "transporte: " + r.split("\n")[0]);

    r = await preguntar("Paradas de bus cerca");
    e = await enlaces();
    const servidores = new Set(pedidosOverpass.map((u) => new URL(u).hostname));
    comprobar(r.includes("Paradas de bus más cercanas a ti (OpenStreetMap)") && r.includes("- La Y, a ") &&
      r.includes("Parada sin nombre") && e[0].texto === "La Y" && servidores.size === 2,
      "paradas con OpenStreetMap usando el servidor de respaldo: " + r.split("\n")[1]);

    paradasNominatim = true;
    const overpassAntes = pedidosOverpass.length;
    r = await preguntar("Paradas de bus cerca");
    comprobar(r.includes("- Parada Norte, a ") && pedidosOverpass.length === overpassAntes,
      "paradas con Nominatim, sin esperar a Overpass: " + r.split("\n")[1]);

    // --- Utilidades: se reconocen con reglas, antes del modelo ---
    r = await preguntar("farmacia cerca de mi");
    e = await enlaces();
    comprobar(r.includes("Farmacias cerca de ti (OpenStreetMap)") && r.includes("- Fybeca, a ") && !r.includes("Bar La") &&
      e[0].texto === "Fybeca", "sitios cercanos: " + r.split("\n")[1]);
    r = await preguntar("¿Qué hora es en Tokio?");
    const horaTokio = new Intl.DateTimeFormat("es", { timeZone: "Asia/Tokyo", hour: "2-digit", hourCycle: "h23" }).format(new Date());
    comprobar(r.includes("En Tokio, Japón") && r.includes(`${horaTokio.padStart(2, "0")}:`) && r.includes("Asia/Tokyo"),
      "hora en otra ciudad: " + r.split("\n")[0]);
    r = await preguntar("¿y en Madrid?");
    comprobar(r.includes("En Madrid, España") && r.includes("Europe/Madrid"), "seguimiento de la hora: " + r.split("\n")[0]);
    r = await preguntar("que dia cae el 24 de mayo");
    comprobar(r.includes("24 de mayo de"), "fecha: " + r.split("\n")[0]);
    r = await preguntar("cuanto es (12,5 + 7) x 4");
    comprobar(r.startsWith("(12,5 + 7) × 4 = 78"), "cálculo: " + r.split("\n")[0]);
    r = await preguntar("100 dolares en euros");
    comprobar(r.includes("= 80,00 euros") && r.includes("02/01/2027"), "divisas: " + r.split("\n")[0]);
    divisasCaidas = true;
    r = await preguntar("¿y el yen?");
    comprobar(r.includes("1,00 yen") && r.includes("copia guardada en el sitio"), "divisas con la copia: " + r.split("\n")[0]);
    r = await preguntar("me quiero morir");
    comprobar(r.includes("911") && (await enlaces())[0].url.startsWith("https://findahelpline.com"), "mensaje de crisis con ayuda");

    // Contabilidad: calculo local, sin pedir nada a la red
    const pedidosAntes = pedidosClima.length;
    r = await preguntar("Préstamo de 10000 al 12% a 24 meses");
    comprobar(r.includes("cuota mensual 470,73") && r.includes("contabilidad") && pedidosClima.length === pedidosAntes,
      "contabilidad: " + r.split("\n")[0]);

    r = await preguntar("¿De qué trata Frieren?");
    e = await enlaces();
    comprobar(r.includes("Sousou no Frieren (Frieren: Beyond Journey's End): 2023, 28 episodios, terminado.") &&
      r.includes("9,3/10 en MyAnimeList") && r.includes("anime") && e[0].url === "https://myanimelist.net/anime/52991",
      "anime con Jikan de respaldo: " + r.split("\n")[0]);

    // Deportes: respaldo de TheSportsDB (ESPN caido) y tabla real de ESPN
    r = await preguntar("¿Cómo quedó el Barcelona?");
    comprobar(r.includes("Barcelona 3-0 Real Sociedad, ganó Barcelona.") &&
      r.includes("Próximo: Espanyol vs Barcelona, sáb 2 ene 15:00.") && r.includes("Fuente: TheSportsDB.") &&
      r.includes("deportes"), "deportes con TheSportsDB de respaldo: " + r.split("\n")[1]);
    r = await preguntar("tabla de la liga española");
    comprobar(r.includes("1. Barcelona, 51 pts (18 PJ)") && r.includes("Fuente: ESPN."),
      "tabla de posiciones: " + r.split("\n")[1]);

    // Sin ciudad: usa la ubicacion del navegador (aqui tiene permiso)
    r = await preguntar("necesito paraguas hoy");
    comprobar(r.includes("en tu ubicación"), "sin ciudad usa la ubicación: " + r.split("\n")[0].slice(0, 80));

    // Frases de la captura del usuario, con el producto bien extraido
    r = await preguntar("Ok oye estoy buscando un macbook pro de 2020 dime que puedes encontrar de ofertas sobre el");
    comprobar(r.includes("Busqué 'macbook pro 2020'"), "frase larga de compras: " + r.split("\n")[0].slice(0, 60));
    r = await preguntar("Investiga el precio de un macbook pro 2020");
    comprobar(r.includes("Busqué 'macbook pro 2020'"), "investiga el precio (antes iba a bolsa): " + r.split("\n")[0].slice(0, 60));

    r = await preguntar("cuando juega Liga de Quito");
    comprobar(r.includes("Liga de Quito (LigaPro Ecuador):") && r.includes("Fuente: copia de ESPN del"),
      "partidos de un equipo con la copia si ESPN y TheSportsDB fallan: " + r.split("\n")[1]);

    r = await preguntar("tabla de la NBA");
    comprobar(r.includes("Conferencia Este:") && r.includes("Fuente: copia de ESPN del"),
      "tabla con la copia publicada si ESPN no responde: " + r.split("\n")[1]);

    // Bolsa: copia diaria publicada (datos/bolsa.json) y CoinGecko en vivo, siempre con el aviso
    r = await preguntar("¿Cómo está la bolsa hoy?");
    comprobar(r.includes("Índices: S&P 500") && r.includes("no es 100% certero ni asesoría financiera") &&
      r.includes("bolsa"), "bolsa: " + r.split("\n")[1]);
    r = await preguntar("precio del bitcoin");
    comprobar(r.includes("Bitcoin: 50.000,50 USD (24 h: +1,23%).") && r.includes("asesoría financiera"),
      "bitcoin en vivo: " + r.split("\n")[0]);

    // Compras: comparacion sin red y enlaces a tiendas
    r = await preguntar("El iPhone 15 cuesta 1200 aquí y 900 en Amazon con envío de 60");
    e = await enlaces();
    comprobar(r.includes("te ahorrarías unos 96,00 (8% menos)") && r.includes("compras") &&
      e.some((x) => x.url === "https://www.amazon.com/s?k=iphone+15"),
      "compras con el ahorro estimado: " + r.split("\n")[3]);
    const paisColombia = await pagina.evaluate(async () =>
      (await import("./compras.js")).paisDelNavegador("es-CO", "UTC"));
    comprobar(paisColombia === "colombia", "país de compras según el idioma del navegador (es-CO) si la zona horaria no dice el país");

    r = await preguntar("clima en Xyzlandia");
    comprobar(r.includes("No encontré"), "lugar inexistente: " + r.split("\n")[0]);

    // Lugar mal escrito: pregunta "¿quisiste decir ...?" con botones Si/No
    r = await preguntar("clima en Qutio");
    comprobar(r.includes("¿Quisiste decir Quito (Ecuador)?") &&
      await pagina.locator(".mensaje.bot").last().locator(".confirmar button").count() === 2,
      "lugar mal escrito sugiere: " + r.split("\n")[0]);
    const antesSi = await pagina.locator(".mensaje.bot:not(.pensando)").count();
    await pagina.locator(".confirmar button", { hasText: "Sí" }).click();
    await pagina.waitForFunction((n) => document.querySelectorAll(".mensaje.bot:not(.pensando)").length > n, antesSi);
    r = await pagina.locator(".mensaje.bot:not(.pensando)").last().innerText();
    comprobar(r.includes("En Quito, Ecuador") && await pagina.locator(".confirmar").count() === 0,
      "el botón Sí responde con el lugar corregido: " + r.split("\n")[0]);
    // "no, es ..." corrige con el nombre que da la persona
    r = await preguntar("clima en Madird");
    comprobar(r.includes("¿Quisiste decir Madrid (España)?"), "otra sugerencia: " + r.split("\n")[0]);
    r = await preguntar("no, es Tokio");
    comprobar(r.includes("En Tokio, Japón") && await pagina.locator(".confirmar").count() === 0,
      "'no, es Tokio' usa el nombre dado y quita los botones: " + r.split("\n")[0]);
    r = await preguntar("si");
    comprobar(r.includes("No tengo ninguna pregunta pendiente"), "un 'si' suelto: " + r.split("\n")[0]);

    r = await preguntar("hola");
    comprobar(r.startsWith("Hola"), "saludo");

    // --- Cultura general: dato, seguimiento, resumen y algo que no existe ---
    r = await preguntar("¿cuál es la capital de Francia?");
    comprobar(r.startsWith("La capital de Francia es París.") && r.includes("Fuente: Wikidata"), "dato: " + r.split("\n")[0]);
    r = await preguntar("¿y la de Perú?");
    comprobar(r.startsWith("La capital de Perú es Lima."), "seguimiento de un dato: " + r.split("\n")[0]);
    r = await preguntar("quien fue Simón Bolívar");
    const leer = pagina.locator(".mensaje.bot").last().getByRole("link", { name: /Wikipedia/ });
    comprobar(r.includes("fue un militar venezolano.") && r.includes("CC BY-SA 4.0") &&
      (await leer.getAttribute("href")) === "https://es.wikipedia.org/wiki/Sim%C3%B3n_Bol%C3%ADvar",
      "resumen de Wikipedia con su licencia y enlace");
    r = await preguntar("cuanto pesa un elefante");
    comprobar(r.startsWith("No encontré una respuesta segura"), "sin artículo no se inventa nada: " + r.split("\n")[0]);
    comprobar(pedidosWiki.length > 0 && pedidosWiki.every((p) => p.get("origin") === "*"), "consultas anónimas a Wikimedia (origin=*)");

    // --- "Clima aqui" con la ubicacion del navegador ---
    // Se espera una respuesta nueva (otra anterior tambien puede decir "tu ubicación")
    const antes = await pagina.locator(".mensaje.bot").count();
    await pagina.click("text=¿Qué clima hace aquí?");
    await pagina.waitForFunction((antes) => {
      const bots = [...document.querySelectorAll(".mensaje.bot:not(.pensando)")];
      return bots.length > antes && bots.at(-1).innerText.includes("tu ubicación");
    }, antes);
    r = await pagina.locator(".mensaje.bot").last().innerText();
    const ultimo = new URL(pedidosClima.at(-1));
    comprobar(r.startsWith("En tu ubicación ahora") && ultimo.searchParams.get("latitude") === "-0.22" &&
      ultimo.searchParams.get("longitude") === "-78.51",
      "clima aquí: usa la ubicación redondeada a 2 decimales (-0.22, -78.51)");
    comprobar(!pedidosClima.some((u) => u.includes("geocoding") && u.includes("ubicaci")),
      "'mi ubicación' nunca se busca como nombre de ciudad");

    // Permiso de ubicacion denegado: pide la ciudad en lugar de fallar
    const sinPermiso = await navegador.newPage({ serviceWorkers: "block" });
    await sinPermiso.route(CDN_ORT, rutaMotor);
    await sinPermiso.route(/open-meteo\.com/, rutaClima);
    await sinPermiso.goto(url);
    await sinPermiso.waitForSelector("body[data-listo='1']", { timeout: 30000 });
    await sinPermiso.fill("#entrada", "va a llover mañana aqui");
    await sinPermiso.click("#enviar");
    await sinPermiso.waitForSelector("text=No pude obtener tu ubicación", { timeout: 15000 });
    comprobar(true, "sin permiso de ubicación: " +
      (await sinPermiso.locator(".mensaje.bot").last().innerText()).split("\n")[0]);
    await sinPermiso.close();

    // --- Reportes sin keys: nada se envia solo; "Incorrecto" arma un enlace a GitHub ---
    comprobar(await pagina.locator("#aviso").isVisible(), "aviso de privacidad visible");
    // Creditos visibles (Open-Meteo y GeoNames piden CC BY 4.0; OpenStreetMap, ODbL)
    await pagina.locator("#creditos summary").click();
    const creditos = await pagina.locator("#creditos").innerText();
    comprobar(["Open-Meteo", "CC BY 4.0", "OpenStreetMap", "ODbL", "GeoNames", "OurAirports", "ESPN", "CoinGecko",
      "Kitsu", "currency-api", "Wikipedia", "CC BY-SA 4.0", "Wikidata"].every((f) => creditos.includes(f)), "panel de fuentes y créditos con las atribuciones");
    await preguntar("cuanto cuesta un pasaje a Lima");
    const ultima = pagina.locator(".mensaje.bot").last();
    await ultima.getByRole("button", { name: "Incorrecto", exact: true }).click();
    await ultima.locator("select").selectOption("compras"); // la intención que Orbi eligió no sale en la lista
    const reporte = new URL(await ultima.locator(".votos a").getAttribute("href"));
    comprobar(reporte.origin + reporte.pathname === "https://github.com/jhoansp/asistente-virtual-web/issues/new" &&
      reporte.searchParams.get("body").startsWith("frase: cuanto cuesta un pasaje a Lima\n") &&
      reporte.searchParams.get("body").includes("\ncorrecta: compras\n"),
      "'Incorrecto' arma el reporte de GitHub con la frase y la intención elegida");
    await preguntar("que clima hace en Quito");
    await pagina.locator(".mensaje.bot").last().getByRole("button", { name: "Correcto", exact: true }).click();
    await pagina.waitForSelector("text=Gracias.");
    comprobar(envios.length === 0, "la página no envía datos a ningún servidor (POST: " + envios.length + ")");

    // --- CDN caido: el motor ONNX sale de la copia del propio sitio (ort/) ---
    const sinCdn = await navegador.newPage({ serviceWorkers: "block" });
    await sinCdn.route(CDN_ORT, (ruta) => ruta.abort());
    await sinCdn.goto(url);
    await sinCdn.waitForSelector("body[data-listo='1']", { timeout: 30000 });
    comprobar(await sinCdn.locator("#sugerencias button").count() === 17, "con el CDN caído carga el motor propio");
    await sinCdn.close();

    // --- Sin conexion: tras la primera visita, el service worker abre la pagina guardada ---
    const contexto = await navegador.newContext();
    await contexto.route(CDN_ORT, rutaMotor);
    const guardada = await contexto.newPage();
    await guardada.goto(url);
    await guardada.waitForSelector("body[data-listo='1']", { timeout: 30000 });
    await guardada.evaluate(() => navigator.serviceWorker.ready);
    await guardada.waitForFunction(async () => {
      const motor = (await caches.keys()).find((n) => n.startsWith("orbi-motor"));
      return motor && (await (await caches.open(motor)).keys()).length === 3;
    });
    await contexto.unroute(CDN_ORT);
    await contexto.setOffline(true);
    servidor.closeAllConnections();
    await guardada.reload();
    await guardada.waitForSelector("body[data-listo='1']", { timeout: 30000 });
    comprobar(await guardada.locator("#sin-conexion").isVisible(), "sin conexión la página abre y lo avisa");
    for (const [frase, esperado] of [["hola", "Hola"], ["25 por 4", "= 100"], ["100 dolares en euros", "copia guardada"],
      ["clima en Quito", "no hay conexión a internet"]]) {
      const n = await guardada.locator(".mensaje.bot:not(.pensando)").count();
      await guardada.fill("#entrada", frase);
      await guardada.click("#enviar");
      await guardada.waitForFunction((x) => document.querySelectorAll(".mensaje.bot:not(.pensando)").length > x, n,
        { timeout: 60000 });
      const t = await guardada.locator(".mensaje.bot").last().innerText();
      comprobar(t.includes(esperado), `sin conexión, "${frase}": ` + t.split("\n")[0]);
    }
    await contexto.close();

    comprobar(erroresConsola.length === 0, "sin errores de JavaScript " + erroresConsola.join("; "));

    if (captura) {
      // Captura de la conversacion de prueba con dos preguntas de clima
      await pagina.goto(url);
      await pagina.waitForSelector("body[data-listo='1']");
      await preguntar("que clima hace en Quito");
      await preguntar("va a llover mañana en Madrid?");
      await pagina.screenshot({ path: captura });
      console.log("captura guardada en " + captura);
    }
  } finally {
    await navegador.close();
    servidor.close();
  }
})().catch((e) => { console.error(e.message); process.exit(1); });
