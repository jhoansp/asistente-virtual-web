// Copia en JavaScript de src/clima.py: cliente minimo de Open-Meteo (sin API key),
// con MET Norway (api.met.no, sin key, CC BY 4.0) de respaldo si Open-Meteo falla.

import { normalizar } from "./features.js";

export const URL_GEOCODIFICACION = "https://geocoding-api.open-meteo.com/v1/search";
export const URL_CLIMA = "https://api.open-meteo.com/v1/forecast";
// Alternativa para buscar lugares si Open-Meteo falla o no encuentra el nombre
// (OpenStreetMap; tambien encuentra barrios y direcciones). Sin API key.
export const URL_NOMINATIM = "https://nominatim.openstreetmap.org/search";
// Respaldo del clima: MET Norway (Instituto Meteorologico de Noruega), cobertura mundial
export const URL_MET = "https://api.met.no/weatherapi/locationforecast/2.0/complete";

// Simbolos de MET Norway (sin _day/_night) en espanol, del mas leve al mas fuerte
const SIMBOLOS_MET = [
  ["clearsky", "despejado"], ["fair", "mayormente despejado"], ["partlycloudy", "parcialmente nublado"],
  ["cloudy", "nublado"], ["fog", "niebla"],
  ["lightrainshowers", "chubascos ligeros"], ["lightrain", "lluvia ligera"],
  ["rainshowers", "chubascos"], ["rain", "lluvia"],
  ["heavyrainshowers", "chubascos violentos"], ["heavyrain", "lluvia intensa"],
  ["lightsleetshowers", "chubascos de aguanieve"], ["lightsleet", "aguanieve ligera"],
  ["sleetshowers", "chubascos de aguanieve"], ["sleet", "aguanieve"],
  ["heavysleetshowers", "chubascos de aguanieve intensos"], ["heavysleet", "aguanieve intensa"],
  ["lightsnowshowers", "chubascos de nieve"], ["lightsnow", "nevada ligera"],
  ["snowshowers", "chubascos de nieve"], ["snow", "nevada"],
  ["heavysnowshowers", "chubascos de nieve intensos"], ["heavysnow", "nevada intensa"],
];
const ORDEN_MET = Object.fromEntries(SIMBOLOS_MET.map(([c], i) => [c, i]));
const TEXTO_MET = Object.fromEntries(SIMBOLOS_MET);

// Codigos de tiempo WMO que usa Open-Meteo, traducidos al espanol
const CODIGOS_WMO = {
  0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado",
  3: "nublado", 45: "niebla", 48: "niebla con escarcha",
  51: "llovizna ligera", 53: "llovizna", 55: "llovizna intensa",
  56: "llovizna helada", 57: "llovizna helada intensa",
  61: "lluvia ligera", 63: "lluvia", 65: "lluvia intensa",
  66: "lluvia helada", 67: "lluvia helada intensa",
  71: "nevada ligera", 73: "nevada", 75: "nevada intensa", 77: "granizo fino",
  80: "chubascos ligeros", 81: "chubascos", 82: "chubascos violentos",
  85: "chubascos de nieve", 86: "chubascos de nieve intensos",
  95: "tormenta", 96: "tormenta con granizo", 99: "tormenta con granizo fuerte",
};

// Unidades: Open-Meteo convierte; aqui solo se guardan los parametros y simbolos
export const UNIDADES = {
  celsius: { temperature_unit: "celsius", wind_speed_unit: "kmh", temp: "°C", viento: "km/h" },
  fahrenheit: { temperature_unit: "fahrenheit", wind_speed_unit: "mph", temp: "°F", viento: "mph" },
};

// Niveles del indice UV segun la OMS: [limite inferior, nombre]
const NIVELES_UV = [[11, "extremo"], [8, "muy alto"], [6, "alto"], [3, "moderado"], [0, "bajo"]];

/** Redondeo .5 hacia arriba (Math.round), igual que clima.redondear de Python. */
export const redondear = (x) => Math.round(x);

export function nivelUv(indice) {
  const valor = redondear(indice);
  return NIVELES_UV.find(([limite]) => valor >= limite)[1];
}

function parametrosUnidad(unidad) {
  const u = UNIDADES[unidad];
  return { temperature_unit: u.temperature_unit, wind_speed_unit: u.wind_speed_unit };
}

export class LugarNoEncontrado extends Error {}
export class UbicacionNoDisponible extends Error {}

// Decimales de las coordenadas enviadas a Open-Meteo: 2 decimales = unos 1 km
const DECIMALES_UBICACION = 2;

/**
 * Pide la ubicacion al navegador (el usuario ve el permiso) y la devuelve como lugar.
 * Se redondea para no enviar la posicion exacta; no se guarda en ningun lado.
 */
export function ubicacionDelNavegador({ tiempoEspera = 10000 } = {}) {
  return new Promise((resolver, rechazar) => {
    if (!navigator.geolocation) {
      rechazar(new UbicacionNoDisponible("tu navegador no permite obtener la ubicación"));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        const redondear = (x) => Number(x.toFixed(DECIMALES_UBICACION));
        resolver({ nombre: "tu ubicación", pais: "", latitud: redondear(coords.latitude),
          longitud: redondear(coords.longitude), zona_horaria: "auto" });
      },
      (error) => {
        const motivos = { 1: "no diste permiso", 2: "no se pudo determinar", 3: "tardó demasiado" };
        rechazar(new UbicacionNoDisponible(motivos[error.code] || error.message));
      },
      { timeout: tiempoEspera, maximumAge: 10 * 60 * 1000 },
    );
  });
}

/** GET que devuelve el JSON de la respuesta (corta a los 10 s para pasar a la alternativa). */
export async function obtenerJsonHttp(url, parametros) {
  let respuesta;
  try {
    respuesta = await fetch(url + "?" + new URLSearchParams(parametros), { signal: AbortSignal.timeout(10000) });
  } catch {
    // El navegador solo dice "Failed to fetch": se explica en español
    throw new Error(globalThis.navigator?.onLine === false ? "no hay conexión a internet" : "el servicio no respondió");
  }
  if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
  return respuesta.json();
}

/**
 * Redundancia: prueba cada funcion (async, sin argumentos) en orden y devuelve
 * el primer resultado. Si todas fallan, relanza el ultimo error.
 */
export async function conAlternativas(intentos) {
  let ultimo = new Error("sin alternativas");
  for (const intento of intentos) {
    try {
      return await intento();
    } catch (error) {
      ultimo = error;
    }
  }
  throw ultimo;
}

export function describir(codigo) {
  return CODIGOS_WMO[codigo] ?? `condición ${codigo}`;
}

const GRANDE = 500000; // una ciudad asi de grande es la que casi todos buscan

/**
 * El resultado mas probable. El orden de Open-Meteo casi siempre sirve, salvo cuando:
 *  - otro con el mismo nombre es una capital: "La Paz" es la de Bolivia, no la de Mexico;
 *  - el primero no es una gran ciudad y hay uno en el pais de la persona: en Ecuador,
 *    "Zamora", "Salinas" o "Tena" son las ecuatorianas;
 *  - otro con el mismo nombre es mucho mas grande: "Florencia" es la de Italia.
 */
function mejor(resultados, original, pais = null) {
  const buscado = normalizar(original), primero = resultados[0];
  const gente = (r) => r.population || 0;
  const mayorDe = (lista) => lista.reduce((a, b) => (gente(b) > gente(a) ? b : a));
  const exactos = resultados.filter((r) => normalizar(r.name) === buscado);
  const capital = exactos.find((r) => ["PPLC", "PPLG"].includes(r.feature_code) && gente(r) >= 100000);
  if (capital) return capital;
  const nombre = normalizar(primero.name);
  const parecido = nombre === buscado || nombre.startsWith(buscado + " ");
  if (gente(primero) >= GRANDE && parecido) return primero;
  if (pais) {
    const suyos = exactos.filter((r) => normalizar(r.country || "") === normalizar(pais) &&
      (!parecido || gente(r) >= 1000 || (r.feature_code || "").startsWith("PPLA")) &&
      // un pueblo no gana a una ciudad mucho mayor: "Concepción" es la de Chile
      (!parecido || gente(primero) < 20000 || gente(r) * 50 >= gente(primero)));
    if (suyos.length) return mayorDe(suyos);
  }
  const mayor = exactos.length ? mayorDe(exactos) : primero;
  return nombre === buscado && gente(primero) < 200000 && gente(mayor) >= 2 * Math.max(gente(primero), 1) ? mayor : primero;
}

/** Busca en Open-Meteo, quitando la ultima palabra si no aparece; null si no esta. */
async function geocodificarOpenMeteo(nombre, obtenerJson, pais) {
  let palabras = nombre.split(/\s+/).filter(Boolean);
  while (palabras.length) {
    const datos = await obtenerJson(URL_GEOCODIFICACION, {
      name: palabras.join(" "), count: 20, language: "es", format: "json",
    });
    const r = datos.results?.length ? mejor(datos.results, palabras.join(" "), pais) : null;
    if (r) {
      return {
        nombre: r.name, pais: PAISES_OFICIALES[r.country] ?? (r.country || ""), latitud: r.latitude,
        longitud: r.longitude, zona_horaria: r.timezone || "auto",
      };
    }
    palabras = palabras.slice(0, -1);
  }
  return null;
}

/** Busca en Nominatim (OpenStreetMap); null si no esta. */
async function geocodificarNominatim(nombre, obtenerJson) {
  const datos = await obtenerJson(URL_NOMINATIM, {
    q: nombre, format: "jsonv2", limit: 1, addressdetails: 1, "accept-language": "es",
  });
  const r = (datos || [])[0];
  if (!r) return null;
  return {
    nombre: r.name || r.display_name.split(",")[0], pais: (r.address || {}).country || "",
    latitud: Number(r.lat), longitud: Number(r.lon), zona_horaria: "auto",
  };
}

/**
 * Busca un lugar: primero en Open-Meteo y, si falla la red o no lo encuentra,
 * en Nominatim. LugarNoEncontrado si ninguno lo tiene.
 */
// Nombres de pais que Open-Meteo da de forma coloquial: se usa el oficial en espanol
const PAISES_OFICIALES = { Holanda: "Países Bajos" };

// Radio de busqueda de un sitio de la ciudad alrededor del usuario (grados, unos 30 km)
const RADIO_CERCA = 0.3;

/**
 * Un sitio de la ciudad ('parque la Carolina') cerca de la referencia, con
 * Nominatim limitado a los alrededores. null si no aparece cerca.
 */
export async function geocodificarCerca(nombre, referencia, obtenerJson = obtenerJsonHttp) {
  const { latitud: lat, longitud: lon } = referencia;
  const datos = await obtenerJson(URL_NOMINATIM, {
    q: nombre, format: "jsonv2", limit: 1, "accept-language": "es", bounded: 1,
    viewbox: `${lon - RADIO_CERCA},${lat + RADIO_CERCA},${lon + RADIO_CERCA},${lat - RADIO_CERCA}`,
  });
  if (!datos?.length) return null;
  const r = datos[0];
  return { nombre: r.name || r.display_name.split(",")[0], latitud: Number(r.lat), longitud: Number(r.lon) };
}

// Sitios y siglas que el geocodificador no conoce o confunde -> la poblacion donde estan
const ALIAS_LUGARES = { "mitad del mundo": "San Antonio de Pichincha", galapagos: "Puerto Baquerizo Moreno",
  "islas galapagos": "Puerto Baquerizo Moreno", cdmx: "Ciudad de México",
  banos: "Baños de Agua Santa", kiev: "Kyiv", "el coca": "Puerto Francisco de Orellana",
  duran: "Eloy Alfaro", playas: "General Villamil", camberra: "Canberra" };
// De un pais se usa su capital: el centro geografico cae en medio de la nada, sin zona horaria
// ("mexico") o en un pueblo que se llama igual ("inglaterra" es un pueblo de Venezuela)
const CAPITALES = {
  "mexico": "Ciudad de México", "espana": "Madrid", "argentina": "Buenos Aires", "peru": "Lima",
  "colombia": "Bogotá", "estados unidos": "Washington", "eeuu": "Washington", "ee uu": "Washington",
  "usa": "Washington", "chile": "Santiago de Chile", "japon": "Tokio", "ecuador": "Quito", "brasil": "Brasilia",
  "francia": "París", "italia": "Roma", "china": "Pekín", "rusia": "Moscú", "canada": "Ottawa",
  "australia": "Canberra", "alemania": "Berlín", "inglaterra": "Londres", "reino unido": "Londres",
  "escocia": "Edimburgo", "venezuela": "Caracas", "panama": "Ciudad de Panamá", "corea": "Seúl",
  "corea del sur": "Seúl", "india": "Nueva Delhi", "portugal": "Lisboa", "guatemala": "Ciudad de Guatemala",
  "cuba": "La Habana", "bolivia": "La Paz", "costa rica": "San José", "uruguay": "Montevideo",
  "paraguay": "Asunción", "honduras": "Tegucigalpa", "nicaragua": "Managua", "el salvador": "San Salvador",
  "republica dominicana": "Santo Domingo", "holanda": "Ámsterdam", "paises bajos": "Ámsterdam",
  "belgica": "Bruselas", "suiza": "Berna", "austria": "Viena", "grecia": "Atenas", "turquia": "Ankara",
  "egipto": "El Cairo", "sudafrica": "Pretoria", "nueva zelanda": "Wellington", "irlanda": "Dublín",
  "suecia": "Estocolmo", "noruega": "Oslo", "dinamarca": "Copenhague", "finlandia": "Helsinki",
  "polonia": "Varsovia", "ucrania": "Kyiv", "marruecos": "Rabat", "arabia saudita": "Riad",
  "israel": "Jerusalén", "indonesia": "Yakarta", "tailandia": "Bangkok", "vietnam": "Hanói",
  "filipinas": "Manila",
};

export async function geocodificar(original, obtenerJson = obtenerJsonHttp, pais = null) {
  const nombre = ALIAS_LUGARES[normalizar(original)] ?? CAPITALES[normalizar(original)] ?? original;
  let errorRed = null;
  let sinResultado = false;
  for (const buscar of [geocodificarOpenMeteo, geocodificarNominatim]) {
    try {
      const lugar = await buscar(nombre, obtenerJson, pais);
      if (lugar) return lugar;
      sinResultado = true;
    } catch (error) {
      errorRed = error;
    }
  }
  // Si una fuente respondio que no existe (y la otra fallo por la red), lo mas
  // probable es que el nombre este mal escrito. Solo si todas fallaron por la
  // red no se sabe si el lugar existe: entonces se informa el error
  if (errorRed && !sinResultado) throw errorRed;
  throw new LugarNoEncontrado(original);
}

// ---------------- Respaldo: MET Norway ----------------

const baseMet = (simbolo) => (simbolo || "").split("_")[0];

/** 'lightrainshowersandthunder_day' -> 'chubascos ligeros con tormenta'. */
export function describirMet(simbolo) {
  const base = baseMet(simbolo);
  const tormenta = base.endsWith("andthunder");
  const texto = TEXTO_MET[base.replace(/andthunder$/, "")] ?? "condición desconocida";
  return tormenta ? `${texto} con tormenta` : texto;
}

// Intensidad del resumen diario segun la lluvia total del dia (mm), igual que en Python
const MM_LIGERA = 2.0;
const MM_INTENSA = 10.0;

/** 'heavyrain_day' con 3 mm en el dia -> 'rain'; con 1 mm -> 'lightrain'. Sin precipitacion, igual. */
export function ajustarIntensidad(simbolo, mm) {
  let base = baseMet(simbolo);
  const tormenta = base.endsWith("andthunder") ? "andthunder" : "";
  base = base.replace(/andthunder$/, "");
  const raiz = base.replace(/^light/, "").replace(/^heavy/, "");
  if (!["rain", "rainshowers", "sleet", "sleetshowers", "snow", "snowshowers"].includes(raiz)) return simbolo;
  const prefijo = mm < MM_LIGERA ? "light" : mm >= MM_INTENSA ? "heavy" : "";
  return prefijo + raiz + tormenta;
}

/** Posicion del simbolo en la escala (la tormenta suma): para elegir el mas fuerte del dia. */
function fuerzaMet(simbolo) {
  const base = baseMet(simbolo);
  return (ORDEN_MET[base.replace(/andthunder$/, "")] ?? -1) + (base.endsWith("andthunder") ? 100 : 0);
}

/** Temperatura aparente (formula de Steadman que usa la oficina australiana BOM), en °C. */
export function sensacionTermica(temperatura, humedad, vientoMs) {
  const vapor = humedad / 100 * 6.105 * Math.exp(17.27 * temperatura / (237.7 + temperatura));
  return temperatura + 0.33 * vapor - 0.70 * vientoMs - 4.00;
}

/** MET da °C y m/s: se pasa a la unidad pedida. */
function convertir(celsius, vientoMs, unidad) {
  if (unidad === "fahrenheit") return [celsius * 9 / 5 + 32, vientoMs * 2.23694];
  return [celsius, vientoMs * 3.6];
}

/** Funcion que da la fecha local 'AAAA-MM-DD' del lugar para una hora UTC. */
export function fechaLocal(lugar) {
  const zona = lugar.zona_horaria;
  if (zona && zona !== "auto") {
    try {
      const f = new Intl.DateTimeFormat("en-CA", { timeZone: zona, year: "numeric", month: "2-digit", day: "2-digit" });
      return (t) => f.format(t);
    } catch { /* zona desconocida: se usa la longitud */ }
  }
  // Sin zona conocida: una hora por cada 15 grados de longitud (aproximado)
  const desfase = Math.round(lugar.longitud / 15) * 3600000;
  return (t) => new Date(t.getTime() + desfase).toISOString().slice(0, 10);
}

async function pedirMet(lugar, obtenerJson) {
  const redondo = (x) => Math.round(x * 10000) / 10000; // MET pide 4 decimales
  const datos = await obtenerJson(URL_MET, { lat: redondo(lugar.latitud), lon: redondo(lugar.longitud) });
  const serie = datos?.properties?.timeseries;
  if (!serie?.length) throw new Error("MET Norway sin datos");
  return serie;
}

/** El bloque de pronostico del paso: el de 1 hora si existe, si no el de 6 o 12 horas. */
function periodo(paso) {
  for (const clave of ["next_1_hours", "next_6_hours", "next_12_hours"]) {
    if (paso.data[clave]) return [clave, paso.data[clave]];
  }
  return [null, {}];
}

export async function climaActualMet(lugar, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
  const paso = (await pedirMet(lugar, obtenerJson))[0];
  const ahora = paso.data.instant.details;
  const [, bloque] = periodo(paso);
  const vientoMs = ahora.wind_speed ?? 0;
  const [temperatura, viento] = convertir(ahora.air_temperature, vientoMs, unidad);
  const [sensacion] = convertir(sensacionTermica(ahora.air_temperature, ahora.relative_humidity ?? 50, vientoMs), 0, unidad);
  return {
    temperatura, sensacion, humedad: ahora.relative_humidity ?? null, viento,
    descripcion: describirMet(bloque.summary?.symbol_code),
    uv: ahora.ultraviolet_index_clear_sky ?? null, // UV con cielo despejado (el maximo posible)
    fuente: "MET Norway",
  };
}

export async function pronosticoMet(lugar, dias = 7, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
  const local = fechaLocal(lugar);
  const porDia = new Map();
  for (const paso of await pedirMet(lugar, obtenerJson)) {
    const fecha = local(new Date(paso.time));
    if (!porDia.has(fecha)) porDia.set(fecha, { temps: [], simbolos: [], probs: [], mm: 0, uv: [] });
    const d = porDia.get(fecha);
    const ahora = paso.data.instant.details;
    d.temps.push(ahora.air_temperature);
    if (ahora.ultraviolet_index_clear_sky != null) d.uv.push(ahora.ultraviolet_index_clear_sky);
    const [clave, bloque] = periodo(paso);
    if (bloque.summary?.symbol_code) d.simbolos.push(bloque.summary.symbol_code);
    const detalles = bloque.details || {};
    if (detalles.probability_of_precipitation != null) d.probs.push(detalles.probability_of_precipitation);
    // Cada paso cubre su propio bloque (1 h al principio, luego 6 h): se suman sin repetir
    if (clave !== "next_12_hours") d.mm += detalles.precipitation_amount || 0;
  }
  return [...porDia].slice(0, dias).map(([fecha, d]) => ({
    fecha,
    maxima: convertir(Math.max(...d.temps), 0, unidad)[0],
    minima: convertir(Math.min(...d.temps), 0, unidad)[0],
    prob_lluvia: d.probs.length ? Math.max(...d.probs) : null, // sin probabilidad: se usan los mm
    lluvia_mm: Math.floor(d.mm * 10 + 0.5) / 10,
    descripcion: d.simbolos.length
      ? describirMet(ajustarIntensidad(d.simbolos.reduce((a, b) => (fuerzaMet(b) > fuerzaMet(a) ? b : a)), d.mm))
      : "sin datos",
    uv_max: d.uv.length ? Math.max(...d.uv) : null,
    amanecer: null, atardecer: null, fuente: "MET Norway",
  }));
}

// ---------------- Open-Meteo, con MET de respaldo ----------------

export function climaActual(lugar, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
  return conAlternativas([() => climaActualOpenMeteo(lugar, obtenerJson, unidad),
    () => climaActualMet(lugar, obtenerJson, unidad)]);
}

export function pronostico(lugar, dias = 7, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
  return conAlternativas([() => pronosticoOpenMeteo(lugar, dias, obtenerJson, unidad),
    () => pronosticoMet(lugar, dias, obtenerJson, unidad)]);
}

export async function climaActualOpenMeteo(lugar, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
  const datos = await obtenerJson(URL_CLIMA, {
    latitude: lugar.latitud, longitude: lugar.longitud,
    current: "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,uv_index",
    timezone: lugar.zona_horaria, ...parametrosUnidad(unidad),
  });
  const a = datos.current;
  return {
    temperatura: a.temperature_2m, sensacion: a.apparent_temperature,
    humedad: a.relative_humidity_2m, viento: a.wind_speed_10m,
    descripcion: describir(a.weather_code), uv: a.uv_index ?? null,
  };
}

export async function pronosticoOpenMeteo(lugar, dias = 7, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
  const datos = await obtenerJson(URL_CLIMA, {
    latitude: lugar.latitud, longitude: lugar.longitud,
    daily: "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code," +
      "uv_index_max,sunrise,sunset",
    forecast_days: dias, timezone: lugar.zona_horaria, ...parametrosUnidad(unidad),
  });
  const d = datos.daily;
  return d.time.map((fecha, i) => ({
    fecha, maxima: d.temperature_2m_max[i], minima: d.temperature_2m_min[i],
    prob_lluvia: d.precipitation_probability_max[i], descripcion: describir(d.weather_code[i]),
    uv_max: d.uv_index_max?.[i] ?? null,
    // Open-Meteo da "AAAA-MM-DDTHH:MM" en hora local del lugar
    amanecer: d.sunrise?.[i] ?? null, atardecer: d.sunset?.[i] ?? null,
  }));
}

/** {anio, mes, dia, hora, minuto} de un instante en la hora del lugar (por la longitud si no se sabe su zona). */
export function partesLocales(lugar, fecha) {
  const zona = lugar.zona_horaria;
  if (zona && zona !== "auto") {
    try {
      const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: zona, year: "numeric", month: "numeric",
        day: "numeric", hour: "numeric", minute: "numeric", hourCycle: "h23" })
        .formatToParts(fecha).map((x) => [x.type, Number(x.value)]));
      return { anio: p.year, mes: p.month, dia: p.day, hora: p.hour % 24, minuto: p.minute };
    } catch { /* zona desconocida: se usa la longitud */ }
  }
  const f = new Date(fecha.getTime() + Math.round(lugar.longitud / 15) * 3600000);
  return { anio: f.getUTCFullYear(), mes: f.getUTCMonth() + 1, dia: f.getUTCDate(), hora: f.getUTCHours(),
    minuto: f.getUTCMinutes() };
}
