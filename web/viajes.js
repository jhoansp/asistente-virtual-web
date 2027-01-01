// Copia en JavaScript de src/viajes.py: vuelos, taxis y transporte sin API keys.
// Se arman enlaces con la ruta ya puesta a Google Flights, Skyscanner, Uber y
// Google Maps. El aeropuerto mas cercano sale de datos/aeropuertos.json
// (OurAirports, dominio publico), que solo se descarga la primera vez que hace falta.

import * as clima from "./clima.js";
import { extraerDia, extraerRuta, pideUbicacion } from "./extraer.js";
import { normalizar } from "./features.js";

// Para vuelos: si no hay aeropuerto a menos de KM_PROPIO (el de la ciudad), uno
// grande hasta KM_PREFERIR_GRANDE gana a uno mediano mas cercano (mas rutas)
const KM_PROPIO = 30;
const KM_PREFERIR_GRANDE = 150;
const RADIO_TIERRA_KM = 6371.0;

const PALABRAS_VUELO = new Set(["vuelo", "vuelos", "volar", "avion", "pasaje", "pasajes", "boleto", "boletos"]);
// Palabras del medio de transporte -> que buscar en Google Maps
const MEDIOS = [
  [["metro", "subte", "subterraneo"], "estaciones de metro"],
  [["tren", "trenes"], "estaciones de tren"],
  [["tranvia"], "paradas de tranvía"],
  [["bus", "buses", "autobus", "colectivo", "micro", "omnibus"], "paradas de bus"],
];
const BUSQUEDA_GENERAL = "paradas de transporte público";
const OTRAS_APPS = "DiDi, Cabify o inDrive no permiten abrir la ruta desde otra página: " +
  "ábrelas y escribe el destino allí.";

/** Falta el origen o el destino y no se puede adivinar: se pide al usuario. */
export class FaltaDato extends Error {}

// ------------------------------------------------------------- aeropuertos

let aeropuertosCargados = null;

/** Lista de [iata, nombre, ciudad, pais, latitud, longitud, grande] (se descarga una vez). */
export function cargarAeropuertos(url = "datos/aeropuertos.json") {
  aeropuertosCargados ??= fetch(url).then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  });
  return aeropuertosCargados;
}

/** Distancia en linea recta (formula del haversine). */
export function distanciaKm(lat1, lon1, lat2, lon2) {
  const rad = (x) => (x * Math.PI) / 180;
  const a = Math.sin(rad(lat2 - lat1) / 2) ** 2 +
    Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(rad(lon2 - lon1) / 2) ** 2;
  return 2 * RADIO_TIERRA_KM * Math.asin(Math.sqrt(a));
}

/** El aeropuerto mas cercano; con preferirGrande (vuelos) la misma regla que en Python. */
export function aeropuertoCercano(latitud, longitud, aeropuertos, preferirGrande = true) {
  const conDistancia = aeropuertos
    .map((a) => [distanciaKm(latitud, longitud, a[4], a[5]), a])
    .sort((x, y) => x[0] - y[0]);
  let [d, a] = conDistancia[0];
  if (preferirGrande && d > KM_PROPIO) {
    const grande = conDistancia.find(([dg, ag]) => ag[6] && dg <= KM_PREFERIR_GRANDE);
    if (grande) [d, a] = grande;
  }
  return { iata: a[0], nombre: a[1], ciudad: a[2], pais: a[3], latitud: a[4], longitud: a[5], distancia: d };
}

// ----------------------------------------------------------------- enlaces

const dosDigitos = (n) => String(n).padStart(2, "0");
const fechaIso = (f) => `${f.getFullYear()}-${dosDigitos(f.getMonth() + 1)}-${dosDigitos(f.getDate())}`;

export function enlaceGoogleFlights(origen, destino, fecha = null) {
  // Google Flights entiende la busqueda escrita en ingles; hl=es muestra la pagina en espanol
  const q = `Flights from ${origen} to ${destino}` + (fecha ? ` on ${fechaIso(fecha)}` : "");
  return "https://www.google.com/travel/flights?" + new URLSearchParams({ q, hl: "es" });
}

export function enlaceSkyscanner(origen, destino, fecha = null) {
  const ruta = `https://www.skyscanner.net/transport/flights/${origen.toLowerCase()}/${destino.toLowerCase()}/`;
  if (!fecha) return ruta;
  return ruta + `${String(fecha.getFullYear()).slice(-2)}${dosDigitos(fecha.getMonth() + 1)}${dosDigitos(fecha.getDate())}/`;
}

/** Enlace universal de Uber: sin origen usa el GPS del telefono; sin destino la app lo pide. */
export function enlaceUber(origen = null, destino = null) {
  const p = new URLSearchParams({ action: "setPickup" });
  if (origen) {
    p.set("pickup[latitude]", origen.latitud);
    p.set("pickup[longitude]", origen.longitud);
    p.set("pickup[nickname]", origen.nombre);
  } else {
    p.set("pickup", "my_location");
  }
  if (destino) {
    p.set("dropoff[latitude]", destino.latitud);
    p.set("dropoff[longitude]", destino.longitud);
    p.set("dropoff[nickname]", destino.nombre);
  }
  return "https://m.uber.com/ul/?" + p;
}

/** Ruta en Google Maps; sin origen, Maps usa la ubicacion del usuario. */
export function enlaceMapsRuta(destino, origen = null, modo = "driving") {
  const p = new URLSearchParams({ api: "1" });
  if (origen) p.set("origin", origen);
  p.set("destination", destino);
  p.set("travelmode", modo);
  return "https://www.google.com/maps/dir/?" + p;
}

/** Busqueda en Google Maps (cerca del usuario si la consulta no dice donde). */
export function enlaceMapsBuscar(consulta) {
  return "https://www.google.com/maps/search/?" + new URLSearchParams({ api: "1", query: consulta });
}

// -------------------------------------------------------------- respuestas

const coordenadas = (l) => `${l.latitud},${l.longitud}`;
const describirAeropuerto = (a) => `${a.nombre} (${a.iata})`;

async function ubicacion(obtenerUbicacion, falta) {
  if (!obtenerUbicacion) throw new FaltaDato(falta);
  return obtenerUbicacion();
}

/** Cada respondedor devuelve {respuesta, enlaces: [{etiqueta, url}]}. */
async function responderVuelo(texto, { obtenerJson, hoy, obtenerUbicacion, aeropuertos }) {
  const { origen: origenN, destino: destinoN } = extraerRuta(texto);
  const palabras = new Set(normalizar(texto).split(" "));
  const lista = await aeropuertos();
  // "aeropuerto mas cercano a Cuenca": solo se informa del aeropuerto
  if (palabras.has("aeropuerto") && ![...PALABRAS_VUELO].some((p) => palabras.has(p))) {
    const nombre = origenN || destinoN;
    const lugar = nombre && !pideUbicacion(texto)
      ? await clima.geocodificar(nombre, obtenerJson)
      : await ubicacion(obtenerUbicacion, "Dime la ciudad, por ejemplo 'aeropuerto más cercano a Cuenca'.");
    const a = aeropuertoCercano(lugar.latitud, lugar.longitud, lista, false);
    const ciudad = a.ciudad ? `, en ${a.ciudad}` : "";
    return {
      respuesta: `El aeropuerto más cercano a ${lugar.nombre} es ${describirAeropuerto(a)}${ciudad}, ` +
        `a unos ${clima.redondear(a.distancia)} km en línea recta.`,
      enlaces: [{ etiqueta: "Cómo llegar (Google Maps)", url: enlaceMapsRuta(coordenadas(a)) }],
    };
  }

  if (!destinoN) throw new FaltaDato("¿A dónde quieres volar? Por ejemplo: 'vuelo de Quito a Madrid'.");
  const destino = await clima.geocodificar(destinoN, obtenerJson);
  const origen = origenN && !pideUbicacion(texto)
    ? await clima.geocodificar(origenN, obtenerJson)
    : await ubicacion(obtenerUbicacion, `¿Desde dónde sales? Por ejemplo: 'vuelo de Quito a ${destino.nombre}'.`);
  const ao = aeropuertoCercano(origen.latitud, origen.longitud, lista);
  const ad = aeropuertoCercano(destino.latitud, destino.longitud, lista);
  if (ao.iata === ad.iata) {
    return { respuesta: `${origen.nombre} y ${destino.nombre} usan el mismo aeropuerto, ` +
      `${describirAeropuerto(ao)}: no hace falta volar.`, enlaces: [] };
  }
  // Fecha solo si la frase pide un dia concreto distinto de hoy
  const dia = extraerDia(texto, hoy);
  const fecha = dia > 0 ? new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + dia) : null;
  const cuando = fecha ? ` el ${dosDigitos(fecha.getDate())}/${dosDigitos(fecha.getMonth() + 1)}/${fecha.getFullYear()}` : "";
  return {
    respuesta: `Vuelos de ${origen.nombre} a ${destino.nombre}${cuando}: sales de ${describirAeropuerto(ao)} ` +
      `y llegas a ${describirAeropuerto(ad)}. Los precios y horarios están en estos buscadores:`,
    enlaces: [
      { etiqueta: "Google Flights", url: enlaceGoogleFlights(ao.iata, ad.iata, fecha) },
      { etiqueta: "Skyscanner", url: enlaceSkyscanner(ao.iata, ad.iata, fecha) },
    ],
  };
}

async function responderTaxi(texto, { obtenerJson, obtenerUbicacion, aeropuertos }) {
  const { origen: origenN, destino: destinoN } = extraerRuta(texto);
  const origen = origenN && !pideUbicacion(texto) ? await clima.geocodificar(origenN, obtenerJson) : null;
  let destino = null;
  if (destinoN && normalizar(destinoN).split(" ").includes("aeropuerto")) {
    // "taxi al aeropuerto": el mas cercano al origen (o al usuario)
    const referencia = origen ||
      await ubicacion(obtenerUbicacion, "¿Desde qué ciudad? Por ejemplo: 'taxi de Quito al aeropuerto'.");
    const a = aeropuertoCercano(referencia.latitud, referencia.longitud, await aeropuertos(), false);
    destino = { nombre: a.nombre, latitud: a.latitud, longitud: a.longitud };
  } else if (destinoN) {
    try {
      destino = await clima.geocodificar(destinoN, obtenerJson);
    } catch (error) {
      // Google Maps puede encontrar direcciones que el geocodificador no
      if (!(error instanceof clima.LugarNoEncontrado)) throw error;
    }
  }

  const desde = origen ? ` desde ${origen.nombre}` : " desde donde estás";
  let respuesta;
  if (destino) {
    respuesta = `Abre Uber con el viaje${desde} hasta ${destino.nombre} ya cargado: ` +
      "la app te muestra el precio y el tiempo antes de confirmar.";
    if (origen) {
      const km = distanciaKm(origen.latitud, origen.longitud, destino.latitud, destino.longitud);
      respuesta += ` Son unos ${clima.redondear(km)} km en línea recta.`;
    }
  } else {
    respuesta = "Abre Uber (usa tu ubicación como origen) y escribe el destino en la app.";
  }
  const enlaces = [{ etiqueta: "Pedir en Uber", url: enlaceUber(origen, destino) }];
  if (destino || destinoN) {
    enlaces.push({ etiqueta: "Ver la ruta (Google Maps)",
      url: enlaceMapsRuta(destino ? coordenadas(destino) : destinoN, origen ? coordenadas(origen) : null) });
  }
  return { respuesta: respuesta + " " + OTRAS_APPS, enlaces };
}

/** No consulta ninguna API: Google Maps calcula la ruta o busca las paradas. */
async function responderTransporte(texto) {
  let { origen: origenN, destino: destinoN } = extraerRuta(texto);
  const palabras = new Set(normalizar(texto).split(" "));
  const medio = MEDIOS.find(([claves]) => claves.some((c) => palabras.has(c)));
  const busqueda = medio ? medio[1] : BUSQUEDA_GENERAL;
  if (pideUbicacion(texto)) origenN = null;
  if (destinoN) {
    const desde = origenN ? ` desde ${origenN}` : " desde donde estás";
    return {
      respuesta: `Ruta en transporte público${desde} hasta ${destinoN} en Google Maps, con horarios y transbordos:`,
      enlaces: [{ etiqueta: "Ver la ruta (Google Maps)", url: enlaceMapsRuta(destinoN, origenN, "transit") }],
    };
  }
  if (origenN) {
    return {
      respuesta: `Estas son las ${busqueda} en ${origenN} según Google Maps:`,
      enlaces: [{ etiqueta: `Ver ${busqueda} (Google Maps)`, url: enlaceMapsBuscar(`${busqueda} en ${origenN}`) }],
    };
  }
  return {
    respuesta: `Estas son las ${busqueda} cerca de ti según Google Maps (usa tu ubicación):`,
    enlaces: [{ etiqueta: `Ver ${busqueda} (Google Maps)`, url: enlaceMapsBuscar(busqueda) }],
  };
}

// Intencion -> funcion que la responde
export const RESPONDEDORES = { vuelo: responderVuelo, taxi: responderTaxi, transporte: responderTransporte };
