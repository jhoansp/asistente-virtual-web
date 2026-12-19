// Copia en JavaScript de src/clima.py: cliente minimo de Open-Meteo (sin API key).

export const URL_GEOCODIFICACION = "https://geocoding-api.open-meteo.com/v1/search";
export const URL_CLIMA = "https://api.open-meteo.com/v1/forecast";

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

/** GET que devuelve el JSON de la respuesta. */
export async function obtenerJsonHttp(url, parametros) {
  const respuesta = await fetch(url + "?" + new URLSearchParams(parametros));
  if (!respuesta.ok) throw new Error(`HTTP ${respuesta.status}`);
  return respuesta.json();
}

export function describir(codigo) {
  return CODIGOS_WMO[codigo] ?? `condición ${codigo}`;
}

/** Busca un lugar; si no aparece, prueba quitando la ultima palabra. */
export async function geocodificar(nombre, obtenerJson = obtenerJsonHttp) {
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
  throw new LugarNoEncontrado(nombre);
}

export async function climaActual(lugar, obtenerJson = obtenerJsonHttp) {
  const datos = await obtenerJson(URL_CLIMA, {
    latitude: lugar.latitud, longitude: lugar.longitud,
    current: "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
    timezone: lugar.zona_horaria,
  });
  const a = datos.current;
  return {
    temperatura: a.temperature_2m, sensacion: a.apparent_temperature,
    humedad: a.relative_humidity_2m, viento: a.wind_speed_10m,
    descripcion: describir(a.weather_code),
  };
}

export async function pronostico(lugar, dias = 7, obtenerJson = obtenerJsonHttp) {
  const datos = await obtenerJson(URL_CLIMA, {
    latitude: lugar.latitud, longitude: lugar.longitud,
    daily: "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
    forecast_days: dias, timezone: lugar.zona_horaria,
  });
  const d = datos.daily;
  return d.time.map((fecha, i) => ({
    fecha, maxima: d.temperature_2m_max[i], minima: d.temperature_2m_min[i],
    prob_lluvia: d.precipitation_probability_max[i], descripcion: describir(d.weather_code[i]),
  }));
}
