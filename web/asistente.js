// Copia en JavaScript de src/asistente.py (sin la parte de consola):
// clasificador ONNX + extraccion de lugar/dia + Open-Meteo.

import * as clima from "./clima.js";
import { extraerDia, extraerLugar, pideUbicacion } from "./extraer.js";
import { normalizar, vectorizar } from "./features.js";
import * as viajes from "./viajes.js";
import * as wikipedia from "./wikipedia.js";
import * as contabilidad from "./contabilidad.js";
import * as anime from "./anime.js";
import * as deportes from "./deportes.js";
import * as bolsa from "./bolsa.js";
import * as compras from "./compras.js";
import * as corregir from "./corregir.js";
import * as seguimiento from "./seguimiento.js";
import * as utilidades from "./utilidades.js";

// Por debajo de esta confianza se pide reformular (igual que en Python)
export const UMBRAL_CONFIANZA = 0.45;
const DIAS_PRONOSTICO = 7;
const NOMBRES_DIA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];

export const RESPUESTAS_FIJAS = {
  saludo: "Hola, soy Orbi. Te ayudo con el clima, la hora, lugares cercanos, vuelos, taxis, transporte, fútbol " +
    "y otros deportes, divisas, bolsa y criptomonedas, compras, cálculos, anime y cultura general. Por ejemplo: 'qué clima" +
    " hace en Quito', 'farmacia cerca de mí' o 'cómo quedó el Barcelona'.",
  despedida: "Hasta luego.",
  ayuda: "Pregúntame por el clima actual ('temperatura en Lima'), por un día concreto ('el sábado en Tokio'), " +
    "por la semana ('pronóstico de esta semana en París'), si necesitas paraguas ('¿llevo paraguas mañana" +
    " en Quito?') o qué ropa ponerte ('¿qué me pongo hoy en Madrid?'). También busco vuelos ('vuelo de " +
    "Quito a Madrid'), te abro Uber con la ruta ('taxi al aeropuerto') o la ruta en bus o metro ('cómo " +
    "llego en metro a Sol'). Y hago cálculos: IVA, descuentos, intereses, cuotas de préstamo, " +
    "depreciación y margen ('préstamo de 10000 al 12% a 24 meses'). También sé de anime ('de qué trata " +
    "Frieren', 'top anime'), de deportes ('cómo quedó el Barcelona', 'tabla de LaLiga'), de bolsa y " +
    "criptomonedas ('cómo está la bolsa hoy', 'precio del bitcoin') y te ayudo a comprar ('dónde compro " +
    "un iPhone 15'). Además te digo la hora ('qué hora es en Tokio'), fechas ('cuántos días faltan para " +
    "Navidad'), divisas ('100 dólares en euros'), cuentas ('25 por 4'), sitios ('restaurantes cerca') y " +
    "distancias ('distancia entre Quito y Cuenca') y cultura general con Wikipedia ('capital de Francia', 'quién fue Simón Bolívar').",
  otro: "Por ahora sé de clima, hora y fechas, lugares cercanos, vuelos, taxis, transporte público, divisas, " +
    "contabilidad, anime, deportes, bolsa, compras y cultura general. Prueba con 'qué clima hace en Bogotá' o 'cómo quedó " +
    "el Real Madrid'.",
};

/** Carga el modelo ONNX con onnxruntime-web (objeto global `ort`). */
export class ClasificadorIntenciones {
  static async cargar(base = "modelo/") {
    const [vocabulario, clases] = await Promise.all([
      fetch(base + "vocabulario.json").then((r) => r.json()),
      fetch(base + "clases.json").then((r) => r.json()),
    ]);
    const sesion = await ort.InferenceSession.create(base + "clasificador.onnx",
      { executionProviders: ["wasm"] });
    return new ClasificadorIntenciones(sesion, vocabulario, clases);
  }

  constructor(sesion, vocabulario, clases) {
    this.sesion = sesion;
    this.vocabulario = vocabulario;
    this.tamano = Object.keys(vocabulario).length;
    this.clases = clases;
  }

  /** Devuelve {intencion, confianza}. */
  async predecir(texto) {
    const x = vectorizar(texto, this.vocabulario, this.tamano);
    const salida = await this.sesion.run({ features: new ort.Tensor("float32", x, [1, this.tamano]) });
    const probabilidades = salida.probabilidades.data;
    let mejor = 0;
    for (let i = 1; i < probabilidades.length; i++) if (probabilidades[i] > probabilidades[mejor]) mejor = i;
    return { intencion: this.clases[mejor], confianza: probabilidades[mejor] };
  }
}

// Fecha local en formato AAAA-MM-DD
function fechaIso(fecha) {
  const m = String(fecha.getMonth() + 1).padStart(2, "0");
  const d = String(fecha.getDate()).padStart(2, "0");
  return `${fecha.getFullYear()}-${m}-${d}`;
}

function nombreCompleto(lugar) {
  return lugar.pais ? `${lugar.nombre}, ${lugar.pais}` : lugar.nombre;
}

function nombreDelDia(iso, hoy) {
  const manana = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate() + 1);
  if (iso === fechaIso(hoy)) return "hoy";
  if (iso === fechaIso(manana)) return "mañana";
  const [a, m, d] = iso.split("-").map(Number);
  const fecha = new Date(a, m - 1, d);
  return `el ${NOMBRES_DIA[(fecha.getDay() + 6) % 7]} ${d}`;
}

const redondear = clima.redondear;

/** " Indice UV 7 (alto)." o "" si Open-Meteo no lo dio. */
function textoUv(indice, etiqueta) {
  if (indice === null || indice === undefined) return "";
  return ` ${etiqueta} ${redondear(indice)} (${clima.nivelUv(indice)}).`;
}

/** " Sale el sol a las 06:12 y se pone a las 18:20." o "" si no hay datos. */
function textoSol(d) {
  if (!d.amanecer || !d.atardecer) return "";
  return ` Sale el sol a las ${d.amanecer.slice(-5)} y se pone a las ${d.atardecer.slice(-5)}.`;
}

// Sin probabilidad de lluvia (respaldo MET Norway en muchas regiones), se decide con los mm del dia
const LLUVIA_SEGURA_MM = 2.0;
const LLUVIA_POSIBLE_MM = 0.5;

/** " Fuente: MET Norway (respaldo)." cuando Open-Meteo fallo; si no, "". */
const textoFuente = (d) => (d.fuente ? ` Fuente: ${d.fuente} (respaldo).` : "");

/** 'con 40% de probabilidad de lluvia' / 'lluvia 40%', o en mm si no hay probabilidad. */
function textoLluvia(d, corto = false) {
  if (d.prob_lluvia === null || d.prob_lluvia === undefined) {
    const mm = String(d.lluvia_mm ?? 0).replace(".", ",");
    return corto ? `lluvia ${mm} mm` : `con ${mm} mm de lluvia prevista`;
  }
  const p = redondear(d.prob_lluvia);
  return corto ? `lluvia ${p}%` : `con ${p}% de probabilidad de lluvia`;
}

/** 'segura', 'posible' o 'no', por probabilidad o, si no la hay, por mm. */
function nivelLluvia(d) {
  if (d.prob_lluvia === null || d.prob_lluvia === undefined) {
    const mm = d.lluvia_mm ?? 0;
    return mm >= LLUVIA_SEGURA_MM ? "segura" : mm >= LLUVIA_POSIBLE_MM ? "posible" : "no";
  }
  const p = redondear(d.prob_lluvia);
  return p >= LLUVIA_SEGURA ? "segura" : p >= LLUVIA_POSIBLE ? "posible" : "no";
}

async function responderActual(lugar, obtenerJson, unidad) {
  const c = await clima.climaActual(lugar, obtenerJson, unidad);
  const u = clima.UNIDADES[unidad];
  return `En ${nombreCompleto(lugar)} ahora: ${c.descripcion}, ${redondear(c.temperatura)} ${u.temp} ` +
    `(sensación de ${redondear(c.sensacion)} ${u.temp}), humedad ${redondear(c.humedad)}% ` +
    `y viento de ${redondear(c.viento)} ${u.viento}.` + textoUv(c.uv, "Índice UV") + textoFuente(c);
}

async function responderPronostico(lugar, texto, obtenerJson, unidad) {
  let dias = await clima.pronostico(lugar, DIAS_PRONOSTICO, obtenerJson, unidad);
  const u = clima.UNIDADES[unidad];
  // Las fechas vienen en la hora local del lugar: el primer dia es "hoy alli".
  // "manana" o "el lunes" se calculan desde esa fecha y no desde la del usuario.
  const [a, m, d0] = dias[0].fecha.split("-").map(Number);
  const hoy = new Date(a, m - 1, d0);
  const dia = extraerDia(texto, hoy);
  const finde = ` ${normalizar(texto)} `.includes(" fin de semana ") && dia < dias.length - 1;
  if (dia === -1 || finde) {
    // Resumen de la semana (o sabado y domingo): una linea por dia
    if (finde) dias = dias.slice(dia, dia + 2);
    const lineas = [`Pronóstico para ${nombreCompleto(lugar)}:`];
    for (const d of dias) {
      lineas.push(`  ${nombreDelDia(d.fecha, hoy)}: ${d.descripcion}, ` +
        `${redondear(d.minima)} a ${redondear(d.maxima)} ${u.temp}, ${textoLluvia(d, true)}`);
    }
    if (dias[0].fuente) lineas.push(`Fuente: ${dias[0].fuente} (respaldo).`);
    return lineas.join("\n");
  }
  if (dia >= dias.length) return `Solo tengo pronóstico para los próximos ${dias.length} días.`;
  const d = dias[dia];
  return `En ${nombreCompleto(lugar)} ${nombreDelDia(d.fecha, hoy)}: ${d.descripcion}, ` +
    `entre ${redondear(d.minima)} y ${redondear(d.maxima)} ${u.temp}, ` +
    `${textoLluvia(d)}.` + textoUv(d.uv_max, "UV máximo") + textoSol(d) + textoFuente(d);
}

// Umbrales de los consejos (probabilidad de lluvia en %, temperaturas en °C), igual que en Python
const LLUVIA_SEGURA = 50;
const LLUVIA_POSIBLE = 20;
const UV_PROTECCION = 6; // desde "alto"
const ROPA = [ // [maxima por debajo de la cual aplica, consejo]
  [10, "ropa de abrigo: chaqueta gruesa, bufanda y guantes"],
  [18, "un abrigo o chaqueta y ropa de manga larga"],
  [25, "ropa ligera"],
  [Infinity, "ropa fresca, de manga corta"],
];
const NOCHE_FRESCA = 15; // minima por debajo de la cual se sugiere algo para la noche

/** Los umbrales estan en °C: convierte si el pronostico vino en °F. */
function aCelsius(valor, unidad) {
  return unidad === "fahrenheit" ? (valor - 32) * 5 / 9 : valor;
}

/** {d, etiqueta} con el pronostico del dia que pide la frase, o {mensaje} si esta fuera de rango. */
async function diaPedido(lugar, texto, obtenerJson, unidad) {
  const dias = await clima.pronostico(lugar, DIAS_PRONOSTICO, obtenerJson, unidad);
  const [a, m, d0] = dias[0].fecha.split("-").map(Number);
  const hoy = new Date(a, m - 1, d0); // hoy en la hora local del lugar
  const indice = Math.max(extraerDia(texto, hoy), 0); // sin dia o "esta semana" = hoy
  if (indice >= dias.length) return { mensaje: `Solo tengo pronóstico para los próximos ${dias.length} días.` };
  return { d: dias[indice], etiqueta: nombreDelDia(dias[indice].fecha, hoy) };
}

async function responderParaguas(lugar, texto, obtenerJson, unidad) {
  const { d, etiqueta, mensaje } = await diaPedido(lugar, texto, obtenerJson, unidad);
  if (!d) return mensaje;
  const inicio = { segura: "Sí, lleva paraguas", posible: "Por si acaso, lleva paraguas",
    no: "No hace falta paraguas" }[nivelLluvia(d)];
  const detalle = d.prob_lluvia === null || d.prob_lluvia === undefined
    ? `se esperan ${textoLluvia(d, true).replace(/^lluvia /, "")} de lluvia`
    : `hay ${redondear(d.prob_lluvia)}% de probabilidad de lluvia`;
  return `${inicio}: en ${nombreCompleto(lugar)} ${etiqueta} ${detalle} (${d.descripcion}).` + textoFuente(d);
}

async function responderRopa(lugar, texto, obtenerJson, unidad) {
  const { d, etiqueta, mensaje } = await diaPedido(lugar, texto, obtenerJson, unidad);
  if (!d) return mensaje;
  const u = clima.UNIDADES[unidad];
  const maxima = aCelsius(d.maxima, unidad);
  let consejo = ROPA.find(([limite]) => maxima < limite)[1];
  // Dia templado pero noche fria: algo de abrigo para la manana y la noche
  if (maxima >= 18 && aCelsius(d.minima, unidad) < NOCHE_FRESCA) {
    consejo += " y una chaqueta para la mañana y la noche";
  }
  let respuesta = `En ${nombreCompleto(lugar)} ${etiqueta} habrá entre ${redondear(d.minima)} y ` +
    `${redondear(d.maxima)} ${u.temp} (${d.descripcion}): te recomiendo ${consejo}.`;
  if (nivelLluvia(d) === "segura") {
    respuesta += ` Lleva paraguas o impermeable (${textoLluvia(d, true).replace(/^lluvia /, "")} de lluvia).`;
  }
  const uv = d.uv_max;
  if (uv !== null && uv !== undefined && redondear(uv) >= UV_PROTECCION) {
    respuesta += ` Usa gorra y protector solar (UV máximo\u00a0${redondear(uv)}, ${clima.nivelUv(uv)}).`;
  }
  return respuesta + textoFuente(d);
}

// Intenciones que se responden con un consejo sobre el pronostico
const CONSEJOS = { paraguas: responderParaguas, ropa: responderRopa };

/**
 * Devuelve {respuesta, intencion, confianza, enlaces} para una frase.
 * enlaces: [{etiqueta, url}] (vuelos, taxi y transporte); vacio en el resto.
 */
export const SIN_PENDIENTE = "No tengo ninguna pregunta pendiente. ¿En qué te ayudo?";
export const NO_ENTENDI = "No estoy seguro de haberte entendido. Prueba con algo como 'qué clima hace en Quito'.";

export const SIN_PRONOSTICO = `Solo tengo pronóstico para los próximos ${DIAS_PRONOSTICO} días: más allá no es fiable. ` +
  "Pregúntame de nuevo cuando falte menos.";

const cargar = async (x) => (typeof x === "function" ? x() : x);

/**
 * Si 'nombre' parece un lugar mal escrito: {respuesta, pendiente} con la
 * pregunta "¿quisiste decir ...?"; si no se parece a ninguno, null.
 */
async function sugerenciaLugar(texto, nombre, ciudades) {
  let lista;
  try {
    lista = await cargar(ciudades);
  } catch {
    return null; // sin la lista de ciudades no se sugiere nada
  }
  const sugerido = corregir.sugerirLugar(nombre, lista);
  if (!sugerido) return null;
  const plantilla = corregir.reemplazar(texto, nombre, corregir.HUECO);
  return {
    respuesta: `Perdona, no encontré '${nombre}'. ¿Quisiste decir ${corregir.mostrarLugar(sugerido)}?`,
    pendiente: { corregido: corregir.reemplazar(texto, nombre, sugerido[0]),
      plantilla: plantilla.includes(corregir.HUECO) ? plantilla : null },
  };
}

/**
 * Responde una frase. Devuelve {respuesta, intencion, confianza, enlaces} y,
 * cuando pregunta "¿quisiste decir ...?", tambien pendiente:
 * {corregido: frase corregida, plantilla: frase con corregir.HUECO o null}.
 */
export async function responder(texto, clasificador,
  { obtenerJson = clima.obtenerJsonHttp, hoy = new Date(),
    obtenerUbicacion = clima.ubicacionDelNavegador, unidad = "celsius",
    aeropuertos = viajes.cargarAeropuertos, equipos = deportes.cargarEquipos,
    datosBolsa = bolsa.cargar, pais = compras.paisDelNavegador(),
    ciudades = corregir.cargarLugares, palabras = corregir.cargarPalabras, copiaDivisas = utilidades.cargarDivisas,
    ahora = new Date() } = {}) {
  if (corregir.esSi(texto) || corregir.esNo(texto)) {
    // Un "si" o "no" suelto responde a una pregunta; si no hay ninguna pendiente se dice
    return { respuesta: SIN_PENDIENTE, intencion: "confirmacion", confianza: 1, enlaces: [] };
  }
  // Hora, cuentas, divisas, sitios cercanos...: reglas estrictas, antes del modelo
  const directo = utilidades.detectar(texto, hoy, pais);
  if (directo) {
    return responderUtilidad(texto, directo, { obtenerJson, hoy, ahora, obtenerUbicacion, pais, copia: copiaDivisas },
      ciudades);
  }
  // Datos exactos y personas ("capital de Francia", "quien es Messi"): tambien antes del modelo
  const dato = wikipedia.detectarDato(texto, pais);
  if (dato) return responderSaber(dato, obtenerJson, hoy);
  const forzada = utilidades.forzar(texto);
  const { intencion, confianza } = forzada ? { intencion: forzada, confianza: 1 } : await clasificador.predecir(texto);
  const salida = (respuesta, enlaces = [], pendiente = null) =>
    (pendiente ? { respuesta, intencion, confianza, enlaces, pendiente } : { respuesta, intencion, confianza, enlaces });

  // Lo que el modelo no conoce pero es una pregunta de cultura general
  const consulta = !forzada && (intencion === "otro" || confianza < UMBRAL_CONFIANZA)
    ? wikipedia.detectar(texto, pais) : null;
  if (consulta) return responderSaber(consulta, obtenerJson, hoy);
  if (confianza < UMBRAL_CONFIANZA) {
    // Quizas es un error de tipeo: se corrigen las palabras desconocidas y,
    // si asi se entiende, se pregunta antes de responder
    let corregida = null;
    try {
      corregida = corregir.corregirFrase(texto, corregir.palabrasConocidas(clasificador.vocabulario),
        await cargar(palabras));
    } catch { /* sin diccionario no se corrige */ }
    if (corregida && (await clasificador.predecir(corregida)).confianza >= UMBRAL_CONFIANZA) {
      return salida(`Perdona, no te entendí bien. ¿Quisiste decir '${corregida}'?`, [],
        { corregido: corregida, plantilla: null });
    }
    return salida(NO_ENTENDI);
  }
  if (intencion in RESPUESTAS_FIJAS) return salida(RESPUESTAS_FIJAS[intencion]);
  // Calculos locales: no hace falta lugar ni red
  if (intencion === "contabilidad") return salida(contabilidad.responder(texto));
  if (intencion === "anime") {
    try {
      const r = await anime.responder(texto, { obtenerJson, hoy });
      return salida(r.respuesta, r.enlaces);
    } catch (error) {
      return salida(`No pude consultar el anime en este momento (${error.message}).`);
    }
  }
  if (intencion === "compras") {
    // Sin red: busquedas listas y, si hay precios, el calculo del ahorro
    const r = compras.responder(texto, pais);
    return salida(r.respuesta, r.enlaces);
  }
  if (intencion === "deportes" || intencion === "bolsa") {
    try {
      const r = intencion === "deportes"
        ? await deportes.responder(texto, { obtenerJson, equipos, pais })
        : await bolsa.responder(texto, { obtenerJson, datos: datosBolsa });
      if (intencion === "deportes" && r.respuesta === deportes.AYUDA) {
        // No encontro equipo ni liga: quizas esta mal escrito ("emelek")
        const sugerido = deportes.sugerirEquipo(texto, await cargar(equipos),
          corregir.palabrasConocidas(clasificador.vocabulario));
        if (sugerido) {
          const [escrito, nombre] = sugerido;
          const plantilla = corregir.normalizar(texto).replace(escrito, corregir.HUECO);
          return salida(`Perdona, no reconocí '${escrito}'. ¿Quisiste decir ${nombre}?`, [],
            { corregido: plantilla.replace(corregir.HUECO, nombre), plantilla });
        }
      }
      return salida(r.respuesta, r.enlaces);
    } catch (error) {
      const tema = intencion === "deportes" ? "los deportes" : "la bolsa";
      return salida(`No pude consultar ${tema} en este momento (${error.message}).`);
    }
  }
  if (intencion in viajes.RESPONDEDORES) {
    try {
      const r = await viajes.RESPONDEDORES[intencion](texto, { obtenerJson, hoy, obtenerUbicacion, aeropuertos, pais });
      return salida(r.respuesta, r.enlaces);
    } catch (error) {
      if (error instanceof viajes.FaltaDato) return salida(error.message);
      if (error instanceof clima.UbicacionNoDisponible) {
        return salida(`No pude obtener tu ubicación (${error.message}). Dime desde qué ciudad, ` +
          "por ejemplo 'vuelo de Quito a Madrid'.");
      }
      if (error instanceof clima.LugarNoEncontrado) {
        const sugerencia = await sugerenciaLugar(texto, error.message, ciudades);
        if (sugerencia) return salida(sugerencia.respuesta, [], sugerencia.pendiente);
        return salida(`No encontré '${error.message}'. Revisa cómo está escrito.`);
      }
      return salida(`No pude consultar el lugar en este momento (${error.message}).`);
    }
  }

  // "aqui"/"mi ubicacion" se revisa antes: "en mi ubicacion" no es una ciudad
  const pideAqui = pideUbicacion(texto);
  const nombre = pideAqui ? null : extraerLugar(texto);
  // Sin ciudad ("necesito paraguas hoy") se usa la ubicacion del navegador, que
  // pide permiso; si no se puede, se pregunta la ciudad (abajo, en el catch)
  const usarUbicacion = pideAqui || !nombre;
  const dia = extraerDia(texto, hoy);
  if (dia >= DIAS_PRONOSTICO) return salida(SIN_PRONOSTICO);

  try {
    const lugar = usarUbicacion ? await obtenerUbicacion() : await clima.geocodificar(nombre, obtenerJson, pais);
    if (intencion in CONSEJOS) return salida(await CONSEJOS[intencion](lugar, texto, obtenerJson, unidad));
    // Un dia distinto de hoy se responde con pronostico aunque el modelo diga clima_actual
    if (intencion === "clima_actual" && dia === 0) return salida(await responderActual(lugar, obtenerJson, unidad));
    return salida(await responderPronostico(lugar, texto, obtenerJson, unidad));
  } catch (error) {
    if (error instanceof clima.UbicacionNoDisponible) {
      if (!pideAqui) {
        return salida("¿De qué ciudad o país quieres saber el clima? (No pude usar tu ubicación: " +
          `${error.message}.)`);
      }
      return salida(`No pude obtener tu ubicación (${error.message}). Dime la ciudad, ` +
        "por ejemplo 'qué clima hace en Quito'.");
    }
    if (error instanceof clima.LugarNoEncontrado) {
      const sugerencia = await sugerenciaLugar(texto, nombre, ciudades);
      if (sugerencia) return salida(sugerencia.respuesta, [], sugerencia.pendiente);
      return salida(`No encontré '${nombre}'. Revisa cómo está escrito.`);
    }
    return salida(`No pude consultar el clima en este momento (${error.message}).`);
  }
}

/** Cultura general con Wikipedia y Wikidata (wikipedia.js). */
async function responderSaber(consulta, obtenerJson, hoy) {
  const salida = (respuesta, enlaces = []) => ({ respuesta, intencion: "saber", confianza: 1, enlaces });
  try {
    const r = await wikipedia.responder(consulta, { obtenerJson, hoy });
    return salida(r.respuesta, r.enlaces);
  } catch (error) {
    return salida(`No pude consultar Wikipedia en este momento (${error.message}).`);
  }
}

/** Hora, fecha, cuentas, divisas, sitios cercanos, distancia o emergencia (utilidades.js). */
async function responderUtilidad(texto, [intencion, datos], opciones, ciudades) {
  const salida = (respuesta, enlaces = []) => ({ respuesta, intencion, confianza: 1, enlaces });
  try {
    const r = await utilidades.responder(intencion, datos, opciones);
    return salida(r.respuesta, r.enlaces);
  } catch (error) {
    if (error instanceof viajes.FaltaDato) return salida(error.message);
    if (error instanceof clima.UbicacionNoDisponible) {
      return salida(`No pude obtener tu ubicación (${error.message}). Dime la ciudad.`);
    }
    if (error instanceof clima.LugarNoEncontrado) {
      const sugerencia = await sugerenciaLugar(texto, error.message, ciudades);
      if (sugerencia) return { ...salida(sugerencia.respuesta), pendiente: sugerencia.pendiente };
      return salida(`No encontré '${error.message}'. Revisa cómo está escrito.`);
    }
    return salida(`No pude consultar eso en este momento (${error.message}).`);
  }
}

/**
 * Recuerda la ultima sugerencia "¿quisiste decir ...?" para entender la
 * respuesta: "si" responde la frase corregida, "no" pide el nombre correcto
 * y "no, es Quevedo" lo usa directamente (como Conversacion en Python).
 * Tambien recuerda el tema de la ultima respuesta para las preguntas de
 * seguimiento: "¿y mañana?", "¿y en Lima?", "¿y Emelec?" (seguimiento.js).
 */
export class Conversacion {
  constructor(clasificador, opciones = {}) {
    this.clasificador = clasificador;
    this.opciones = opciones;
    this.pendiente = null;
    this.contexto = null; // tema de la ultima respuesta
    this.contextoClima = null; // ultima pregunta de clima (para "¿y mañana?" tras otro tema)
  }

  /** La pregunta completa si 'texto' es un seguimiento del tema anterior; si no, el mismo texto. */
  async completar(texto, opciones) {
    if (!this.contexto || !seguimiento.esSeguimiento(texto)) return texto;
    let contexto = this.contexto;
    // Hora, divisas y sitios cercanos tienen sus propios seguimientos ("¿y en Madrid?", "¿y el euro?")
    const seguida = utilidades.seguir(seguimiento.sinArranque(texto), contexto.intencion, opciones.hoy,
      opciones.pais ?? compras.paisDelNavegador(), contexto.texto);
    if (seguida) return seguida;
    if (contexto.intencion === "saber") {
      const otra = wikipedia.seguir(seguimiento.sinArranque(texto), contexto.texto,
        opciones.pais ?? compras.paisDelNavegador());
      if (otra) return otra;
    }
    let intencion = null;
    if (seguimiento.soloDiaOLugar(texto)) {
      // Un dia o un lugar solo tienen sentido para el clima: se usa la ultima de clima
      contexto = this.contextoClima;
    } else {
      // Si el resto ya es una pregunta clara de otro tema, es una pregunta nueva.
      // "otro" no cuenta: un nombre suelto ("tesla") no dice de que tema es
      const r = await this.clasificador.predecir(seguimiento.sinArranque(texto));
      if (r.confianza >= UMBRAL_CONFIANZA && r.intencion !== "otro" &&
        seguimiento.grupo(r.intencion) !== seguimiento.grupo(contexto.intencion)) return texto;
      if (r.confianza >= UMBRAL_CONFIANZA) intencion = r.intencion;
    }
    // Listas de equipos y de bolsa: solo se cargan si el tema las necesita
    let equipos = null;
    let datosBolsa = null;
    try {
      if (contexto?.intencion === "deportes") equipos = await cargar(opciones.equipos ?? deportes.cargarEquipos);
      if (contexto?.intencion === "bolsa") datosBolsa = await cargar(opciones.datosBolsa ?? bolsa.cargar);
    } catch { /* sin la lista no se completa ese tema */ }
    const completa = seguimiento.resolver(texto, contexto, {
      buscarEquipo: equipos && ((t) => deportes.buscarEquipo(t, equipos)),
      buscarLiga: deportes.buscarLiga,
      buscarActivo: datosBolsa && ((t) => bolsa.buscarActivo(t, datosBolsa)),
      producto: compras.extraerProducto,
      intencionNueva: intencion,
    });
    return completa || texto;
  }

  /**
   * Igual que responder, teniendo en cuenta la sugerencia pendiente y el tema
   * anterior. Si el mensaje se completo como seguimiento, r.pregunta dice como.
   */
  async decir(texto, opciones = {}) {
    const todas = { ...this.opciones, ...opciones };
    const original = texto;
    if (this.pendiente) {
      const [accion, valor, nuevo] = corregir.atender(texto, this.pendiente);
      this.pendiente = nuevo;
      if (accion === "decir") return { respuesta: valor, intencion: "confirmacion", confianza: 1, enlaces: [] };
      if (accion === "preguntar") texto = valor;
    } else {
      texto = await this.completar(texto, todas);
    }
    const r = await responder(texto, this.clasificador, todas);
    this.pendiente = r.pendiente || null;
    // El tema se recuerda solo si se entendio (y no queda una sugerencia por confirmar)
    if (r.confianza >= UMBRAL_CONFIANZA && !this.pendiente) {
      this.contexto = utilidades.CON_SEGUIMIENTO.has(r.intencion) || r.intencion === "saber" ? { intencion: r.intencion, texto }
        : seguimiento.contextoDe(texto, r.intencion) || this.contexto;
      if (seguimiento.CLIMA.has(r.intencion)) this.contextoClima = this.contexto;
    }
    if (texto !== original) r.pregunta = texto;
    return r;
  }
}
