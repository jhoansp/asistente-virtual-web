// Copia en JavaScript de src/clima.py: cliente minimo de Open-Meteo (sin API key).

export const URL_GEOCODIFICACION = "https://geocoding-api.open-meteo.com/v1/search";
export const URL_CLIMA = "https://api.open-meteo.com/v1/forecast";
// Alternativa para buscar lugares si Open-Meteo falla o no encuentra el nombre
// (OpenStreetMap; tambien encuentra barrios y direcciones). Sin API key.
export const URL_NOMINATIM = "https://nominatim.openstreetmap.org/search";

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
  const respuesta = await fetch(url + "?" + new URLSearchParams(parametros),
    { signal: AbortSignal.timeout(10000) });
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

/** Busca en Open-Meteo, quitando la ultima palabra si no aparece; null si no esta. */
async function geocodificarOpenMeteo(nombre, obtenerJson) {
  let palabras = nombre.split(/\s+/).filter(Boolean);
  while (palabras.length) {
    const datos = await obtenerJson(URL_GEOCODIFICACION, {
      name: palabras.join(" "), count: 1, language: "es", format: "json",
    });
    const r = (datos.results || [])[0];
    if (r) {
      return {
        nombre: r.name, pais: r.country || "", latitud: r.latitude,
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
export async function geocodificar(nombre, obtenerJson = obtenerJsonHttp) {
  let errorRed = null;
  let sinResultado = false;
  for (const buscar of [geocodificarOpenMeteo, geocodificarNominatim]) {
    try {
      const lugar = await buscar(nombre, obtenerJson);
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
  throw new LugarNoEncontrado(nombre);
}

export async function climaActual(lugar, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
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

export async function pronostico(lugar, dias = 7, obtenerJson = obtenerJsonHttp, unidad = "celsius") {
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
