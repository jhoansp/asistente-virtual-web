// Copia en JavaScript de src/asistente.py (sin la parte de consola):
// clasificador ONNX + extraccion de lugar/dia + Open-Meteo.

import * as clima from "./clima.js";
import { extraerDia, extraerLugar, pideUbicacion } from "./extraer.js";
import { vectorizar } from "./features.js";

// Por debajo de esta confianza se pide reformular (igual que en Python)
export const UMBRAL_CONFIANZA = 0.45;
const DIAS_PRONOSTICO = 7;
const NOMBRES_DIA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];

export const RESPUESTAS_FIJAS = {
  saludo: "Hola. Puedo decirte el clima de cualquier ciudad o país. Por ejemplo: " +
          "'qué clima hace en Quito' o 'va a llover mañana en Madrid'.",
  despedida: "Hasta luego.",
  ayuda: "Pregúntame por el clima actual ('temperatura en Lima'), por un día concreto " +
         "('el sábado en Tokio') o por la semana ('pronóstico de esta semana en París').",
  otro: "Solo sé responder sobre el clima. Prueba con 'qué clima hace en Bogotá'.",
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

async function responderActual(lugar, obtenerJson, unidad) {
  const c = await clima.climaActual(lugar, obtenerJson, unidad);
  const u = clima.UNIDADES[unidad];
  return `En ${nombreCompleto(lugar)} ahora: ${c.descripcion}, ${redondear(c.temperatura)} ${u.temp} ` +
    `(sensación de ${redondear(c.sensacion)} ${u.temp}), humedad ${redondear(c.humedad)}% ` +
    `y viento de ${redondear(c.viento)} ${u.viento}.` + textoUv(c.uv, "Índice UV");
}

async function responderPronostico(lugar, texto, obtenerJson, unidad) {
  const dias = await clima.pronostico(lugar, DIAS_PRONOSTICO, obtenerJson, unidad);
  const u = clima.UNIDADES[unidad];
  // Las fechas vienen en la hora local del lugar: el primer dia es "hoy alli".
  // "manana" o "el lunes" se calculan desde esa fecha y no desde la del usuario.
  const [a, m, d0] = dias[0].fecha.split("-").map(Number);
  const hoy = new Date(a, m - 1, d0);
  const dia = extraerDia(texto, hoy);
  if (dia === -1) {
    const lineas = [`Pronóstico para ${nombreCompleto(lugar)}:`];
    for (const d of dias) {
      lineas.push(`  ${nombreDelDia(d.fecha, hoy)}: ${d.descripcion}, ` +
        `${redondear(d.minima)} a ${redondear(d.maxima)} ${u.temp}, lluvia ${redondear(d.prob_lluvia)}%`);
    }
    return lineas.join("\n");
  }
  if (dia >= dias.length) return `Solo tengo pronóstico para los próximos ${dias.length} días.`;
  const d = dias[dia];
  return `En ${nombreCompleto(lugar)} ${nombreDelDia(d.fecha, hoy)}: ${d.descripcion}, ` +
    `entre ${redondear(d.minima)} y ${redondear(d.maxima)} ${u.temp}, ` +
    `con ${redondear(d.prob_lluvia)}% de probabilidad de lluvia.` +
    textoUv(d.uv_max, "UV máximo") + textoSol(d);
}

/** Devuelve {respuesta, intencion, confianza} para una frase. */
export async function responder(texto, clasificador,
  { obtenerJson = clima.obtenerJsonHttp, hoy = new Date(),
    obtenerUbicacion = clima.ubicacionDelNavegador, unidad = "celsius" } = {}) {
  const { intencion, confianza } = await clasificador.predecir(texto);
  const salida = (respuesta) => ({ respuesta, intencion, confianza });

  if (confianza < UMBRAL_CONFIANZA) {
    return salida("No estoy seguro de haberte entendido. Prueba con algo como 'qué clima hace en Quito'.");
  }
  if (intencion in RESPUESTAS_FIJAS) return salida(RESPUESTAS_FIJAS[intencion]);

  // "aqui"/"mi ubicacion" se revisa antes: "en mi ubicacion" no es una ciudad
  const usarUbicacion = pideUbicacion(texto);
  const nombre = usarUbicacion ? null : extraerLugar(texto);
  if (!usarUbicacion && !nombre) {
    return salida("¿De qué ciudad o país quieres saber el clima? También puedes preguntar " +
      "'qué clima hace aquí'.");
  }
  const dia = extraerDia(texto, hoy);

  try {
    const lugar = usarUbicacion ? await obtenerUbicacion() : await clima.geocodificar(nombre, obtenerJson);
    // Un dia distinto de hoy se responde con pronostico aunque el modelo diga clima_actual
    if (intencion === "clima_actual" && dia === 0) return salida(await responderActual(lugar, obtenerJson, unidad));
    return salida(await responderPronostico(lugar, texto, obtenerJson, unidad));
  } catch (error) {
    if (error instanceof clima.UbicacionNoDisponible) {
      return salida(`No pude obtener tu ubicación (${error.message}). Dime la ciudad, ` +
        "por ejemplo 'qué clima hace en Quito'.");
    }
    if (error instanceof clima.LugarNoEncontrado) {
      return salida(`No encontré '${nombre}'. Revisa cómo está escrito.`);
    }
    return salida(`No pude consultar el clima en este momento (${error.message}).`);
  }
}
