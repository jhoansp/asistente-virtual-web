// Copia en JavaScript de src/viajes.py: vuelos, taxis y transporte sin API keys.
// Se arman enlaces con la ruta ya puesta a Google Flights, Skyscanner, Uber y
// Google Maps. El aeropuerto mas cercano sale de datos/aeropuertos.json
// (OurAirports, dominio publico), que solo se descarga la primera vez que hace falta.
// Las paradas cercanas salen de OpenStreetMap (Overpass), con tres servidores de
// respaldo; si ninguno responde queda el enlace de Google Maps.

import * as clima from "./clima.js";
import { esSitioLocal, extraerDia, extraerRuta, pideUbicacion, rutaLocal } from "./extraer.js";
import { normalizar } from "./features.js";

// Para vuelos: si no hay aeropuerto a menos de KM_PROPIO (el de la ciudad), uno
// grande hasta KM_PREFERIR_GRANDE gana a uno mediano mas cercano (mas rutas)
const KM_PROPIO = 30;
const KM_PREFERIR_GRANDE = 150;
const RADIO_TIERRA_KM = 6371.0;

const PALABRAS_VUELO = new Set(["vuelo", "vuelos", "volar", "avion", "pasaje", "pasajes", "boleto", "boletos"]);
// Servidores publicos de Overpass (OpenStreetMap), en orden de preferencia
export const URLS_OVERPASS = [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.private.coffee/api/interpreter",
  "https://overpass.kumi.systems/api/interpreter",
];
// Las paradas se piden primero a Nominatim, que responde en menos de un segundo; Overpass
// es mas completo pero a ratos tarda o falla (504), asi que va de respaldo y una sola vuelta
const AMPLIAR_RADIO = 3;
const PARADAS_MAXIMAS = 5;
export const ENLACES_PARADAS = 3; // cuantas paradas llevan boton a Google Maps

// Por medio: frases que Nominatim entiende (en ingles) y tipos de OpenStreetMap que se aceptan
const TIPOS_BUS = ["bus_stop", "bus_station"];
const TIPOS_TREN = ["station", "halt", "tram_stop", "subway_entrance", "stop"];
const FRASES_MEDIO = {
  "estaciones de metro": [["metro station"], ["station", "subway_entrance"]],
  "estaciones de tren": [["train station"], ["station", "halt"]],
  "paradas de tranvía": [["tram stop"], ["tram_stop"]],
  "paradas de bus": [["bus stop"], TIPOS_BUS],
  "paradas de transporte público": [["bus stop", "metro station"], [...TIPOS_BUS, ...TIPOS_TREN]],
};
const SIN_NOMBRE = "Parada sin nombre";
// Palabras del medio -> [que buscar en Google Maps, radio en metros, filtros de Overpass]
const MEDIOS = [
  [["metro", "subte", "subterraneo"], "estaciones de metro", 1500,
    ['nwr["station"="subway"]', 'nwr["railway"="station"]["subway"="yes"]']],
  [["tren", "trenes"], "estaciones de tren", 3000, ['nwr["railway"="station"]', 'nwr["railway"="halt"]']],
  [["tranvia"], "paradas de tranvía", 1000, ['nwr["railway"="tram_stop"]']],
  [["bus", "buses", "autobus", "colectivo", "micro", "omnibus"], "paradas de bus", 600,
    ['nwr["highway"="bus_stop"]', 'nwr["amenity"="bus_station"]']],
];
const MEDIO_GENERAL = [[], "paradas de transporte público", 800,
  ['nwr["highway"="bus_stop"]', 'nwr["amenity"="bus_station"]', 'nwr["railway"~"^(station|halt|tram_stop)$"]']];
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

// OurAirports da los nombres en ingles: el tipo se pasa al espanol (como en Python)
const TIPOS_AEROPUERTO = [["International Airport", "Aeropuerto Internacional"],
  ["Regional Airport", "Aeropuerto Regional"], ["National Airport", "Aeropuerto Nacional"],
  ["Domestic Airport", "Aeropuerto Nacional"], ["Municipal Airport", "Aeropuerto Municipal"],
  ["Air Base", "Base Aérea"], ["Airport", "Aeropuerto"]];

/** 'Mariscal Sucre International Airport' -> 'Aeropuerto Internacional Mariscal Sucre'. */
export function nombreAeropuerto(nombre) {
  for (const [ingles, espanol] of TIPOS_AEROPUERTO) {
    if (nombre.endsWith(" " + ingles)) return `${espanol} ${nombre.slice(0, -ingles.length - 1)}`;
  }
  return nombre;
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
  return { iata: a[0], nombre: nombreAeropuerto(a[1]), ciudad: a[2], pais: a[3], latitud: a[4], longitud: a[5],
    distancia: d };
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

export async function ubicacion(obtenerUbicacion, falta) {
  if (!obtenerUbicacion) throw new FaltaDato(falta);
  return obtenerUbicacion();
}

const RELLENO_VUELO = new Set([...PALABRAS_VUELO, "barato", "baratos", "busco", "quiero", "un"]);

/** "vuelo quito galapagos" -> ["quito", "galapagos"]: dos nombres sin preposicion. */
function parSuelto(texto) {
  const piezas = texto.split(/\s+/).map((p) => p.replace(/^[¿?¡!.,;:]+|[¿?¡!.,;:]+$/g, ""))
    .filter((p) => p && !RELLENO_VUELO.has(normalizar(p)));
  return piezas.length === 2 && piezas.every((p) => /^\p{L}+$/u.test(p)) ? piezas : [null, null];
}

/** Cada respondedor devuelve {respuesta, enlaces: [{etiqueta, url}]}. */
async function responderVuelo(texto, { obtenerJson, hoy, obtenerUbicacion, aeropuertos, pais }) {
  let { origen: origenN, destino: destinoN } = extraerRuta(texto);
  const palabras = new Set(normalizar(texto).split(" "));
  const lista = await aeropuertos();
  // "aeropuerto mas cercano a Cuenca": solo se informa del aeropuerto
  if (palabras.has("aeropuerto") && ![...PALABRAS_VUELO].some((p) => palabras.has(p))) {
    const nombre = origenN || destinoN;
    const lugar = nombre && !pideUbicacion(texto)
      ? await clima.geocodificar(nombre, obtenerJson, pais)
      : await ubicacion(obtenerUbicacion, "Dime la ciudad, por ejemplo 'aeropuerto más cercano a Cuenca'.");
    const a = aeropuertoCercano(lugar.latitud, lugar.longitud, lista, false);
    const ciudad = a.ciudad ? `, en ${a.ciudad}` : "";
    return {
      respuesta: `El aeropuerto más cercano a ${lugar.nombre} es ${describirAeropuerto(a)}${ciudad}, ` +
        `a unos ${clima.redondear(a.distancia)} km en línea recta.`,
      enlaces: [{ etiqueta: "Cómo llegar (Google Maps)", url: enlaceMapsRuta(coordenadas(a)) }],
    };
  }

  if (!destinoN && !origenN) [origenN, destinoN] = parSuelto(texto);
  if (!destinoN) throw new FaltaDato("¿A dónde quieres volar? Por ejemplo: 'vuelo de Quito a Madrid'.");
  const destino = await clima.geocodificar(destinoN, obtenerJson, pais);
  const origen = origenN && !pideUbicacion(texto)
    ? await clima.geocodificar(origenN, obtenerJson, pais)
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
      `y llegas a ${describirAeropuerto(ad)}. No tengo precios ni descuentos en vivo (no hay una fuente gratis y sin key), así que no ` +
      "invento ofertas: en Google Flights activa 'Seguir precios' y te avisa cuando baje. " +
      "Los precios y horarios están en estos buscadores:",
    enlaces: [
      { etiqueta: "Google Flights", url: enlaceGoogleFlights(ao.iata, ad.iata, fecha) },
      { etiqueta: "Skyscanner", url: enlaceSkyscanner(ao.iata, ad.iata, fecha) },
    ],
  };
}

/** Un sitio de la ciudad cerca del origen o del usuario; null si no hay ubicacion o no aparece. */
async function sitioCerca(nombre, origen, obtenerUbicacion, obtenerJson) {
  try {
    const referencia = origen || await ubicacion(obtenerUbicacion, "");
    return await clima.geocodificarCerca(nombre, referencia, obtenerJson);
  } catch {
    return null;
  }
}

// Un viaje en taxi mas largo que esto casi siempre es un nombre confundido: "de la Carolina al
// Quicentro" son dos sitios de Quito, no Carolina del Norte
const KM_TAXI_MAXIMO = 300;
const DESTINOS_PROPIOS = new Set(["casa", "mi casa", "trabajo", "mi trabajo", "mi oficina"]);

/** Si el viaje sale absurdamente largo, usa los sitios con esos nombres cerca de la persona (si existen). */
async function corregirLejanos(origen, origenN, destino, destinoN, obtenerUbicacion, obtenerJson) {
  const km = (a, b) => distanciaKm(a.latitud, a.longitud, b.latitud, b.longitud);
  const igual = [origen, destino];
  if (!destino || !obtenerUbicacion || (origen && km(origen, destino) <= KM_TAXI_MAXIMO)) return igual;
  try {
    const usuario = await obtenerUbicacion();
    if (!origen && km(usuario, destino) <= KM_TAXI_MAXIMO) return igual;
    const cercaDestino = await clima.geocodificarCerca(destinoN, usuario, obtenerJson);
    const cercaOrigen = origen ? await clima.geocodificarCerca(origenN, usuario, obtenerJson) : null;
    // Solo si aparecen todos: mezclar uno cercano con uno lejano no arregla nada
    return cercaDestino && (cercaOrigen || !origen) ? [cercaOrigen, cercaDestino] : igual;
  } catch {
    return igual; // sin permiso de ubicacion o sin red
  }
}

async function responderTaxi(texto, { obtenerJson, obtenerUbicacion, aeropuertos, pais }) {
  const { origen: origenN, destino: destinoN } = rutaLocal(texto);
  if (destinoN && DESTINOS_PROPIOS.has(normalizar(destinoN))) {
    // Orbi no sabe (ni guarda) donde vive la persona; Uber si tiene sus sitios guardados
    return { respuesta: `No sé dónde queda tu ${normalizar(destinoN).split(" ").pop()} porque no guardo direcciones: abre ` +
      `Uber y elige tu sitio guardado o escribe la dirección. ${OTRAS_APPS}`,
    enlaces: [{ etiqueta: "Pedir en Uber", url: enlaceUber() }] };
  }
  let origen = origenN && !pideUbicacion(texto) ? await clima.geocodificar(origenN, obtenerJson, pais) : null;
  let destino = null;
  if (destinoN && normalizar(destinoN).split(" ").includes("aeropuerto")) {
    // "taxi al aeropuerto": el mas cercano al origen (o al usuario)
    const referencia = origen ||
      await ubicacion(obtenerUbicacion, "¿Desde qué ciudad? Por ejemplo: 'taxi de Quito al aeropuerto'.");
    const a = aeropuertoCercano(referencia.latitud, referencia.longitud, await aeropuertos(), false);
    destino = { nombre: a.nombre, latitud: a.latitud, longitud: a.longitud };
  } else if (destinoN && esSitioLocal(destinoN)) {
    // "taxi al parque la Carolina": se busca cerca, no en todo el mundo
    destino = await sitioCerca(destinoN, origen, obtenerUbicacion, obtenerJson);
  } else if (destinoN) {
    try {
      destino = await clima.geocodificar(destinoN, obtenerJson, pais);
    } catch (error) {
      // Google Maps puede encontrar direcciones que el geocodificador no
      if (!(error instanceof clima.LugarNoEncontrado)) throw error;
    }
    [origen, destino] = await corregirLejanos(origen, origenN, destino, destinoN, obtenerUbicacion, obtenerJson);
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
  } else if (destinoN) {
    respuesta = `No encontré '${destinoN}' en el mapa abierto: abre Uber y escribe el destino en la app. ` +
      "Google Maps suele encontrarlo aunque tenga un error de escritura.";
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

/** Por distancia y sin nombres repetidos (una parada a cada lado de la calle cuenta una vez). */
function sinRepetir(sitios, maximo) {
  const vistos = new Set(), unicos = [];
  for (const s of [...sitios].sort((a, b) => a.distancia - b.distancia)) {
    // Sin tildes ni mayusculas: "Benalcázar" y "Benalcazár" son la misma parada
    const clave = normalizar(s.nombre);
    if (vistos.has(clave) && s.nombre !== "" && s.nombre !== SIN_NOMBRE) continue;
    vistos.add(clave);
    unicos.push(s);
  }
  return unicos.slice(0, maximo);
}

/**
 * Sitios de un tipo cerca de un punto, con Nominatim (OpenStreetMap). Prueba cada radio
 * (metros) hasta juntar 'suficientes'. tipos = null acepta todo (busqueda por nombre).
 */
export async function sitiosNominatim(latitud, longitud, radios, frases, tipos, obtenerJson, suficientes = 1,
  maximo = PARADAS_MAXIMAS) {
  let encontrados = [];
  for (const radio of radios) {
    // Un grado de latitud son unos 111 km; el de longitud se encoge lejos del ecuador
    const dlat = radio / 111000;
    const dlon = dlat / Math.max(Math.cos(latitud * Math.PI / 180), 0.01);
    encontrados = [];
    for (const frase of frases) {
      const datos = await obtenerJson(clima.URL_NOMINATIM, {
        q: frase, format: "jsonv2", limit: 40, "accept-language": "es", bounded: 1,
        viewbox: [longitud - dlon, latitud + dlat, longitud + dlon, latitud - dlat].map((x) => x.toFixed(5)).join(","),
      });
      for (const r of datos) {
        if (tipos && !tipos.includes(r.type)) continue;
        const lat = Number(r.lat), lon = Number(r.lon);
        const metros = distanciaKm(latitud, longitud, lat, lon) * 1000;
        // El recuadro tiene esquinas mas lejanas que el radio
        if (metros <= radio) encontrados.push({ nombre: r.name || "", latitud: lat, longitud: lon, distancia: metros });
      }
    }
    if (encontrados.length >= suficientes) break;
  }
  return sinRepetir(encontrados, maximo);
}

/** Consulta Overpass QL: elementos con esos filtros dentro del radio. */
export function consultaOverpass(latitud, longitud, radio, filtros) {
  const partes = filtros.map((f) => `${f}(around:${radio},${latitud},${longitud});`).join("");
  return `[out:json][timeout:15];(${partes});out center 80;`;
}

/**
 * Las paradas mas cercanas segun OpenStreetMap: primero con Nominatim y, si falla, probando
 * cada servidor de Overpass. Lista de {nombre, latitud, longitud, distancia (m)}; mismo nombre cuenta una vez.
 */
export async function paradasCercanas(latitud, longitud, radio, filtros, obtenerJson, busqueda = null) {
  if (busqueda in FRASES_MEDIO) {
    const [frases, tipos] = FRASES_MEDIO[busqueda];
    try {
      // Si no hay ninguna en el radio normal se mira mas lejos: se muestra la distancia
      const sitios = await sitiosNominatim(latitud, longitud, [radio, radio * AMPLIAR_RADIO], frases, tipos, obtenerJson);
      return sitios.map((s) => ({ ...s, nombre: s.nombre || SIN_NOMBRE }));
    } catch { /* sin Nominatim: Overpass */ }
  }
  const data = consultaOverpass(latitud, longitud, radio, filtros);
  const datos = await clima.conAlternativas(URLS_OVERPASS.map((url) => () => obtenerJson(url, { data })));
  const paradas = [];
  for (const e of datos.elements || []) {
    // Nodos traen lat/lon; vias y relaciones traen el centro
    const lat = e.lat ?? e.center?.lat, lon = e.lon ?? e.center?.lon;
    if (lat === undefined || lon === undefined) continue;
    const t = e.tags || {};
    const nombre = t.name || (t.ref ? `Parada ${t.ref}` : SIN_NOMBRE);
    paradas.push({ nombre, latitud: lat, longitud: lon, distancia: distanciaKm(latitud, longitud, lat, lon) * 1000 });
  }
  return sinRepetir(paradas, PARADAS_MAXIMAS);
}

/** "a 120 m" o "a 1,4 km". */
export function textoDistancia(metros) {
  if (metros < 1000) return `a ${clima.redondear(metros)} m`;
  return `a ${(clima.redondear(metros / 100) / 10).toFixed(1).replace(".", ",")} km`;
}

/** Ruta en Google Maps, o las paradas cercanas con OpenStreetMap. */
async function responderTransporte(texto, { obtenerJson, obtenerUbicacion, pais }) {
  let { origen: origenN, destino: destinoN } = rutaLocal(texto);
  const palabras = new Set(normalizar(texto).split(" "));
  const [, busqueda, radio, filtros] = MEDIOS.find(([claves]) => claves.some((c) => palabras.has(c))) || MEDIO_GENERAL;
  if (pideUbicacion(texto)) origenN = null;
  if (destinoN) {
    const desde = origenN ? ` desde ${origenN}` : " desde donde estás";
    return {
      respuesta: `Ruta en transporte público${desde} hasta ${destinoN} en Google Maps, con horarios y transbordos:`,
      enlaces: [{ etiqueta: "Ver la ruta (Google Maps)", url: enlaceMapsRuta(destinoN, origenN, "transit") }],
    };
  }

  // Paradas cercanas: hace falta un punto (la ciudad nombrada o el usuario)
  const enlaceMaps = { etiqueta: `Ver ${busqueda} (Google Maps)`,
    url: enlaceMapsBuscar(origenN ? `${busqueda} en ${origenN}` : busqueda) };
  const donde = origenN ? `en ${origenN}` : "cerca de ti";
  const cercanas = origenN ? `en ${origenN}` : "a ti";
  let paradas;
  try {
    const lugar = origenN ? await clima.geocodificar(origenN, obtenerJson, pais) : await ubicacion(obtenerUbicacion, "");
    paradas = await paradasCercanas(lugar.latitud, lugar.longitud, radio, filtros, obtenerJson, busqueda);
  } catch {
    // Sin ubicacion o sin OpenStreetMap, Google Maps sigue sirviendo
    return { respuesta: `Estas son las ${busqueda} ${donde} según Google Maps:`, enlaces: [enlaceMaps] };
  }
  if (!paradas.length) {
    return { respuesta: `OpenStreetMap no tiene ${busqueda} en los ${textoDistancia(radio * AMPLIAR_RADIO).slice(2)} a la redonda. Prueba en Google Maps:`,
      enlaces: [enlaceMaps] };
  }
  const lineas = [`${busqueda[0].toUpperCase()}${busqueda.slice(1)} más cercanas ${cercanas} (OpenStreetMap):`,
    ...paradas.map((p) => `- ${p.nombre}, ${textoDistancia(p.distancia)}`)];
  const enlaces = paradas.slice(0, ENLACES_PARADAS)
    .map((p) => ({ etiqueta: p.nombre, url: enlaceMapsBuscar(`${p.latitud},${p.longitud}`) }));
  return { respuesta: lineas.join("\n"), enlaces: [...enlaces, enlaceMaps] };
}

// Intencion -> funcion que la responde
export const RESPONDEDORES = { vuelo: responderVuelo, taxi: responderTaxi, transporte: responderTransporte };
