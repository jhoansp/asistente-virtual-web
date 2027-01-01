// Copia en JavaScript de src/bolsa.py: bolsa (copia diaria datos/bolsa.json) y
// criptomonedas (CoinGecko en vivo, con la copia diaria de respaldo).
// Toda respuesta lleva el AVISO: analisis superficial, no asesoria financiera.

import * as clima from "./clima.js";

const COINGECKO = "https://api.coingecko.com/api/v3/simple/price";
const CANTIDAD = 5;
const CANTIDAD_DIA = 3;

export const AVISO = "Aviso: es un análisis estadístico superficial con datos que pueden tener errores o retrasos; " +
  "no es 100% certero ni asesoría financiera. Lo que pasó antes no garantiza lo que pasará.";

const PALABRAS_MEJORES = new Set(["mejores", "mejor", "invertir", "inversion", "inversiones", "recomiendas",
  "recomienda", "recomiendame", "conviene", "comprar", "rentables", "rentable"]);
const PALABRAS_CRIPTO = new Set(["cripto", "criptos", "criptomoneda", "criptomonedas", "crypto", "criptoactivos"]);
const TIPOS_INVERTIBLES = new Set(["accion", "etf"]);

export function normalizar(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "")
    .replace(/[^a-z0-9&]+/g, " ").trim().split(/\s+/).filter(Boolean).join(" ");
}

let datosCargados = null;
export function cargar(url = "datos/bolsa.json") {
  datosCargados ??= fetch(url).then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  });
  return datosCargados;
}

// ------------------------------------------------------------------ formato

/** Redondeo .5 hacia arriba, igual en Python y JavaScript. */
function redondear(x, decimales) {
  const factor = 10 ** decimales;
  return Math.floor(Math.abs(x) * factor + 0.5) / factor * (x >= 0 ? 1 : -1);
}

/** 1234.5 -> "1.234,50". */
export function numero(x, decimales = 2) {
  const valor = redondear(x, decimales);
  let [entero, fraccion] = Math.abs(valor).toFixed(decimales).split(".");
  const grupos = [];
  while (entero) {
    grupos.unshift(entero.slice(-3));
    entero = entero.slice(0, -3);
  }
  return (valor < 0 ? "-" : "") + grupos.join(".") + (fraccion ? "," + fraccion : "");
}

const precio = (x) => numero(x, Math.abs(x) < 1 ? 4 : 2);

function cambio(x) {
  if (x === null || x === undefined) return "s. d.";
  return (redondear(x, 2) > 0 ? "+" : "") + numero(x) + "%";
}

function fechaCorta(iso) {
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

// ----------------------------------------------------------------- busqueda

export function buscarActivo(texto, datos) {
  const t = ` ${normalizar(texto)} `;
  let mejor = null;
  for (const a of datos.activos) {
    for (const alias of [...a.alias, a.simbolo.toLowerCase()]) {
      const n = normalizar(alias);
      if (n && t.includes(` ${n} `) && (!mejor || n.length > mejor[0])) mejor = [n.length, a];
    }
  }
  return mejor ? mejor[1] : null;
}

const deTipo = (datos, tipos) => datos.activos.filter((a) => tipos.has(a.tipo));

// --------------------------------------------------------------- respuestas

function detalle(a) {
  const lineas = [`${a.nombre} (${a.simbolo}): ${precio(a.cierre)}${a.tipo === "indice" ? "" : " USD"} ` +
    `al cierre del ${fechaCorta(a.fecha)}.`,
  `Día: ${cambio(a.dia)}. Mes: ${cambio(a.mes)}. Año: ${cambio(a.ano)}.`];
  const extra = [];
  if (a.volatilidad !== null && a.volatilidad !== undefined) extra.push(`Volatilidad anual: ${numero(a.volatilidad, 1)}%`);
  if (a.tendencia) {
    const lado = a.tendencia === "alcista" ? "sobre" : "bajo";
    extra.push(`tendencia ${a.tendencia} (precio ${lado} su media de 200 días)`);
  }
  if (a.caida_max !== null && a.caida_max !== undefined) extra.push(`caída máxima en el año: ${numero(a.caida_max, 1)}%`);
  if (extra.length) lineas.push(extra.join("; ") + ".");
  lineas.push(`Fuente: ${a.fuente || "copia diaria"}.`);
  return lineas;
}

/** La fecha de cierre mas comun entre acciones e indices (las criptos cotizan a diario). */
function fechaBolsa(datos) {
  let fechas = datos.activos.filter((a) => a.tipo !== "cripto").map((a) => a.fecha);
  if (!fechas.length) fechas = [datos.actualizado];
  const cuenta = {};
  for (const f of fechas) cuenta[f] = (cuenta[f] || 0) + 1;
  return Object.keys(cuenta).sort((x, y) => cuenta[y] - cuenta[x] || (y > x ? 1 : y < x ? -1 : 0))[0];
}

const porSimbolo = (a, b) => (a.simbolo < b.simbolo ? -1 : a.simbolo > b.simbolo ? 1 : 0);

function resumenMercado(datos) {
  const lineas = [`Bolsa al cierre del ${fechaCorta(fechaBolsa(datos))}:`];
  const indices = deTipo(datos, new Set(["indice"]));
  if (indices.length) lineas.push("Índices: " + indices.map((a) => `${a.nombre} ${cambio(a.dia)}`).join(", ") + ".");
  const conDia = deTipo(datos, TIPOS_INVERTIBLES).filter((a) => a.dia !== null && a.dia !== undefined);
  // Orden estable: por cambio y luego por simbolo, para que Python y JS coincidan
  const suben = [...conDia].sort((a, b) => b.dia - a.dia || porSimbolo(a, b)).filter((a) => a.dia > 0).slice(0, CANTIDAD_DIA);
  const bajan = [...conDia].sort((a, b) => a.dia - b.dia || porSimbolo(a, b)).filter((a) => a.dia < 0).slice(0, CANTIDAD_DIA);
  lineas.push("Más subieron: " + (suben.map((a) => `${a.nombre} ${cambio(a.dia)}`).join(", ") || "ninguna") + ".");
  lineas.push("Más bajaron: " + (bajan.map((a) => `${a.nombre} ${cambio(a.dia)}`).join(", ") || "ninguna") + ".");
  return lineas;
}

function mejores(datos) {
  const candidatos = deTipo(datos, TIPOS_INVERTIBLES).filter((a) => a.ano !== null && a.ano !== undefined && a.volatilidad);
  const ranking = [...candidatos].sort((a, b) => (b.ano / b.volatilidad - a.ano / a.volatilidad) || porSimbolo(a, b)).slice(0, CANTIDAD);
  if (!ranking.length) return ["No tengo suficientes datos del último año para comparar."];
  const lineas = [`Mejor relación rendimiento/riesgo del último año (al ${fechaCorta(fechaBolsa(datos))}):`];
  ranking.forEach((a, i) => {
    lineas.push(`${i + 1}. ${a.nombre}: ${cambio(a.ano)} en el año, volatilidad ${numero(a.volatilidad, 1)}%` +
      `${a.tendencia ? ", tendencia " + a.tendencia : ""}.`);
  });
  lineas.push("Método: rendimiento del año dividido por su volatilidad, entre las " +
    `${candidatos.length} acciones y ETF que sigo. Diversificar suele reducir el riesgo.`);
  return lineas;
}

async function criptoEnVivo(activos, obtenerJson) {
  const datos = await obtenerJson(COINGECKO, { ids: activos.map((a) => a.coingecko).join(","),
    vs_currencies: "usd", include_24hr_change: "true" });
  const lineas = activos.map((a) => {
    const p = datos[a.coingecko] || {};
    if (p.usd === null || p.usd === undefined) throw new Error(`CoinGecko sin precio de ${a.nombre}`);
    return `${a.nombre}: ${precio(p.usd)} USD (24 h: ${cambio(p.usd_24h_change)}).`;
  });
  return [...lineas, "Fuente: CoinGecko, en vivo."];
}

async function cripto(activos, obtenerJson) {
  try {
    return await criptoEnVivo(activos, obtenerJson);
  } catch {
    // Respaldo: la copia diaria
    return [...activos.map((a) => `${a.nombre}: ${precio(a.cierre)} USD el ${fechaCorta(a.fecha)} (día: ${cambio(a.dia)}).`),
      "Fuente: copia diaria (CoinGecko no respondió ahora)."];
  }
}

/** Devuelve {respuesta, enlaces: [{etiqueta, url}]}. */
export async function responder(texto, { obtenerJson = clima.obtenerJsonHttp, datos = cargar } = {}) {
  const d = typeof datos === "function" ? await datos() : datos;
  const palabras = new Set(normalizar(texto).split(" "));
  const activo = buscarActivo(texto, d);
  let lineas, enlaces = [];
  if (activo && activo.tipo === "cripto") {
    lineas = await cripto([activo], obtenerJson);
    enlaces = [{ etiqueta: `${activo.nombre} en CoinGecko`, url: `https://www.coingecko.com/es/monedas/${activo.coingecko}` }];
  } else if (activo) {
    lineas = detalle(activo);
    enlaces = [{ etiqueta: `${activo.nombre} en Yahoo Finanzas`,
      url: `https://finance.yahoo.com/quote/${activo.simbolo.replace("^", "%5E")}` }];
  } else if ([...palabras].some((p) => PALABRAS_CRIPTO.has(p))) {
    lineas = await cripto(deTipo(d, new Set(["cripto"])), obtenerJson);
    enlaces = [{ etiqueta: "Criptomonedas en CoinGecko", url: "https://www.coingecko.com/es" }];
  } else if ([...palabras].some((p) => PALABRAS_MEJORES.has(p))) {
    lineas = mejores(d);
  } else {
    lineas = resumenMercado(d);
    enlaces = [{ etiqueta: "Mercados en Yahoo Finanzas", url: "https://finance.yahoo.com/markets/" }];
  }
  return { respuesta: [...lineas, AVISO].join("\n"), enlaces };
}
