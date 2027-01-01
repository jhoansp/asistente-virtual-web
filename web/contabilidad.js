// Copia en JavaScript de src/contabilidad.py: calculos de contabilidad sin API.
// tests/test_paridad.py comprueba que ambas versiones responden lo mismo.

// Tarifa general del IVA (o su equivalente) por pais, en %. Sin pais: Ecuador.
export const IVA_POR_PAIS = {
  ecuador: 15, espana: 21, mexico: 16, colombia: 19, peru: 18,
  chile: 19, argentina: 21, bolivia: 13, uruguay: 22, paraguay: 10,
  venezuela: 16, guatemala: 12, "costa rica": 13, panama: 7,
  "republica dominicana": 18,
};
export const NOMBRES_PAIS = {
  ecuador: "Ecuador", espana: "España", mexico: "México", colombia: "Colombia",
  peru: "Perú", chile: "Chile", argentina: "Argentina", bolivia: "Bolivia",
  uruguay: "Uruguay", paraguay: "Paraguay", venezuela: "Venezuela",
  guatemala: "Guatemala", "costa rica": "Costa Rica", panama: "Panamá",
  "republica dominicana": "República Dominicana",
};
export const PAIS_POR_DEFECTO = "ecuador";

// Veces por ano que se capitalizan los intereses compuestos
const CAPITALIZACION = [["diaria", 365], ["mensual", 12], ["trimestral", 4], ["semestral", 2]];

// Palabras que deciden el calculo (texto sin tildes)
const PALABRAS_MARGEN = new Set(["margen", "ganancia", "utilidad", "markup", "rentabilidad"]);
const PALABRAS_DEPRECIACION = new Set(["depreciacion", "depreciar", "deprecia", "depreciado"]);
const PALABRAS_PRESTAMO = new Set(["cuota", "cuotas", "prestamo", "credito", "hipoteca", "amortizacion"]);
const PALABRAS_INTERES = new Set(["interes", "intereses", "ahorro", "ahorrar", "invierto", "invertir",
  "inversion", "plazo"]);
const PALABRAS_IVA = new Set(["iva", "igv", "itbms", "impuesto"]);
const PALABRAS_SIN_IVA = new Set(["sin", "incluido", "incluye", "quitar", "quita", "quitale", "desglosa",
  "desglosar", "base"]);
const PALABRAS_DESCUENTO = new Set(["descuento", "rebaja", "descontar", "oferta"]);
const PALABRAS_COSTO = new Set(["compro", "compre", "comprar", "compra", "costo", "cuesta", "costaria", "pague"]);
const PALABRAS_VENTA = new Set(["vendo", "vendi", "vender", "venta", "vende", "precio"]);
const PALABRAS_RESIDUAL = new Set(["residual", "salvamento", "rescate"]);

export const AYUDA = "Puedo calcular: IVA ('IVA de 100' o '112 con IVA incluido'), porcentajes y " +
  "descuentos ('descuento del 15% en 200'), interés simple o compuesto " +
  "('interés compuesto de 1000 al 5% por 10 años'), cuotas de préstamo " +
  "('préstamo de 10000 al 12% a 24 meses'), depreciación ('depreciación de 5000 en " +
  "5 años') y margen ('compro a 80 y vendo a 100').";

const alguna = (conjunto, palabras) => [...palabras].some((p) => conjunto.has(p));

// ----------------------------------------------------------------- lectura

/** Minusculas sin tildes, separado en numeros, palabras y "%". */
export function tokens(texto) {
  const t = texto.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "");
  return t.match(/\d+(?:[.,]\d+)*|[a-z]+|%/g) || [];
}

/** "1.500" -> 1500, "2,5" -> 2.5, "1.500,50" -> 1500.5 (misma regla que en Python). */
export function leerNumero(token) {
  if (token.includes(".") && token.includes(",")) {
    const decimal = token.lastIndexOf(".") > token.lastIndexOf(",") ? "." : ",";
    const miles = decimal === "." ? "," : ".";
    return Number(token.split(miles).join("").replace(decimal, "."));
  }
  for (const sep of [".", ","]) {
    if (token.includes(sep)) {
      const partes = token.split(sep);
      if (partes.length > 2 || partes[1].length === 3) return Number(partes.join(""));
      return Number(token.replace(sep, "."));
    }
  }
  return Number(token);
}

/** Clasifica los numeros de la frase por lo que los rodea. */
export function extraerDatos(texto) {
  const t = tokens(texto);
  const datos = { tasa: null, meses: null, anos: null, costo: null, venta: null, residual: null, montos: [] };
  let i = 0;
  while (i < t.length) {
    if (!/^\d/.test(t[i])) { i++; continue; }
    let valor = leerNumero(t[i]);
    let siguiente = t[i + 1] ?? "";
    // "10 mil", "2 millones"
    if (siguiente === "mil") { valor *= 1000; i++; }
    else if (siguiente === "millon" || siguiente === "millones") { valor *= 1000000; i++; }
    siguiente = t[i + 1] ?? "";
    const despues = t[i + 2] ?? "";
    const antes = t.slice(Math.max(0, i - 3), i);
    if (siguiente === "%" || (siguiente === "por" && despues === "ciento")) datos.tasa = valor;
    else if (siguiente === "ano" || siguiente === "anos") datos.anos = valor;
    else if (siguiente === "mes" || siguiente === "meses") datos.meses = valor;
    else if (alguna(PALABRAS_RESIDUAL, antes)) datos.residual = valor;
    else if (alguna(PALABRAS_COSTO, antes)) datos.costo = valor;
    else if (alguna(PALABRAS_VENTA, antes)) datos.venta = valor;
    else datos.montos.push(valor);
    i++;
  }
  return datos;
}

// ------------------------------------------------------------------ formato

/** 1234.5 -> "1.234,50" (redondeo .5 hacia arriba, igual que en Python). */
export function dinero(x) {
  const centavos = Math.floor(Math.abs(x) * 100 + 0.5);
  const entero = Math.floor(centavos / 100), resto = centavos % 100;
  const grupos = String(entero).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return (x < 0 && centavos ? "-" : "") + `${grupos},${String(resto).padStart(2, "0")}`;
}

/** 12.5 -> "12,5%", 15 -> "15%" (hasta 2 decimales). */
export function porcentaje(x) {
  const valor = Math.floor(Math.abs(x) * 100 + 0.5) / 100;
  return (x < 0 && valor ? "-" : "") + String(valor).replace(".", ",") + "%";
}

function monto(d) {
  if (d.montos.length) return d.montos[0];
  return d.venta !== null ? d.venta : d.costo;
}

function plazoEnAnos(d) {
  if (d.anos !== null) return d.anos;
  if (d.meses !== null) return d.meses / 12;
  return null;
}

function textoPlazo(d) {
  if (d.anos !== null) return `${porcentaje(d.anos).slice(0, -1)} año${d.anos === 1 ? "" : "s"}`;
  return `${porcentaje(d.meses).slice(0, -1)} mes${d.meses === 1 ? "" : "es"}`;
}

// ----------------------------------------------------------------- calculos

function calcularIva(texto, palabras, d) {
  const m = monto(d);
  if (m === null) return "¿De qué valor? Por ejemplo: 'IVA de 100' o '112 con IVA incluido'.";
  // Con las palabras en orden, para paises de dos palabras ("costa rica")
  const relleno = " " + tokens(texto).join(" ") + " ";
  const pais = Object.keys(IVA_POR_PAIS).find((p) => relleno.includes(` ${p} `)) ?? null;
  let tasa, origen;
  if (d.tasa !== null) {
    tasa = d.tasa; origen = "";
  } else {
    const clave = pais || PAIS_POR_DEFECTO;
    tasa = IVA_POR_PAIS[clave];
    origen = ` (tarifa de ${NOMBRES_PAIS[clave]}` + (pais ? "; confírmala, las tarifas cambian)"
      : "; para otra escribe 'IVA 21% de 100' o 'IVA en España de 100')");
  }
  if (alguna(PALABRAS_SIN_IVA, palabras)) {
    const base = m / (1 + tasa / 100);
    return `De ${dinero(m)} con IVA incluido (${porcentaje(tasa)}): base sin IVA ` +
      `${dinero(base)} e IVA ${dinero(m - base)}.${origen}`;
  }
  const iva = m * tasa / 100;
  return `IVA (${porcentaje(tasa)}) de ${dinero(m)}: ${dinero(iva)}. Total con IVA: ${dinero(m + iva)}.${origen}`;
}

function calcularInteres(texto, palabras, d) {
  const anos = plazoEnAnos(d), capital = monto(d), tasa = d.tasa;
  if (capital === null || tasa === null || anos === null) {
    return "Necesito el monto, la tasa anual y el plazo. Por ejemplo: " +
      "'interés compuesto de 1000 al 5% por 10 años'.";
  }
  if (palabras.has("simple")) {
    const interes = capital * tasa / 100 * anos;
    return `Interés simple de ${dinero(capital)} al ${porcentaje(tasa)} anual durante ` +
      `${textoPlazo(d)}: ${dinero(interes)}. Total: ${dinero(capital + interes)}.`;
  }
  const [nombre, veces] = CAPITALIZACION.find(([n]) => palabras.has(n)) ?? ["anual", 1];
  const final = capital * (1 + tasa / 100 / veces) ** (veces * anos);
  return `Interés compuesto de ${dinero(capital)} al ${porcentaje(tasa)} anual durante ` +
    `${textoPlazo(d)}, con capitalización ${nombre}: monto final ${dinero(final)} ` +
    `(intereses ${dinero(final - capital)}). Si es interés simple, escribe 'interés simple'.`;
}

function calcularPrestamo(texto, palabras, d) {
  const anos = plazoEnAnos(d), m = monto(d), tasa = d.tasa;
  if (m === null || tasa === null || anos === null) {
    return "Necesito el monto, la tasa anual y el plazo. Por ejemplo: " +
      "'cuota de un préstamo de 10000 al 12% a 24 meses'.";
  }
  const meses = Math.floor(anos * 12 + 0.5);
  if (meses <= 0) return "El plazo debe ser de al menos un mes.";
  const i = tasa / 100 / 12;
  // Sistema frances: cuota fija. Con tasa 0 es el monto dividido en partes iguales.
  const cuota = i === 0 ? m / meses : m * i / (1 - (1 + i) ** -meses);
  const total = cuota * meses;
  return `Préstamo de ${dinero(m)} al ${porcentaje(tasa)} anual a ${meses} meses: cuota ` +
    `mensual ${dinero(cuota)} (sistema francés, cuota fija). Pagas ${dinero(total)} en ` +
    `total, ${dinero(total - m)} de intereses. El banco puede sumar seguros y comisiones.`;
}

function calcularDepreciacion(texto, palabras, d) {
  const anos = plazoEnAnos(d), costo = monto(d);
  if (costo === null || anos === null || anos <= 0) {
    return "Necesito el costo y la vida útil. Por ejemplo: " +
      "'depreciación de 5000 en 5 años con valor residual 500'.";
  }
  const residual = d.residual || 0;
  const anual = (costo - residual) / anos;
  const conResidual = residual ? ` (valor residual ${dinero(residual)})` : "";
  return `Depreciación lineal de ${dinero(costo)} en ${textoPlazo(d)}${conResidual}: ` +
    `${dinero(anual)} por año (${dinero(anual / 12)} por mes).`;
}

function calcularMargen(texto, palabras, d) {
  let { costo, venta } = d;
  // "margen de 80 a 100": el primer monto es el costo y el segundo la venta
  const montos = [...d.montos];
  if (costo === null && montos.length) costo = montos.shift();
  if (venta === null && montos.length) venta = montos.shift();
  if (costo === null || venta === null) {
    return "Dime el costo y el precio de venta. Por ejemplo: 'margen si compro a 80 y vendo a 100'.";
  }
  const ganancia = venta - costo;
  const palabra = ganancia >= 0 ? "ganancia" : "pérdida";
  const margen = venta ? porcentaje(ganancia / venta * 100) : "no se puede calcular";
  const recargo = costo ? porcentaje(ganancia / costo * 100) : "no se puede calcular";
  return `Compras a ${dinero(costo)} y vendes a ${dinero(venta)}: ${palabra} de ` +
    `${dinero(Math.abs(ganancia))}. Margen sobre la venta: ${margen}; recargo sobre el costo: ${recargo}.`;
}

function calcularPorcentaje(texto, palabras, d) {
  const tasa = d.tasa, m = monto(d);
  if (tasa === null || m === null) return AYUDA;
  const parte = m * tasa / 100;
  if (alguna(PALABRAS_DESCUENTO, palabras)) {
    return `Descuento del ${porcentaje(tasa)} sobre ${dinero(m)}: ahorras ${dinero(parte)} ` +
      `y pagas ${dinero(m - parte)}.`;
  }
  return `El ${porcentaje(tasa)} de ${dinero(m)} es ${dinero(parte)}.`;
}

/** Elige el calculo segun las palabras de la frase y lo hace. */
/**
 * Decimos de Ecuador (misma regla que en Python). Decimo cuarto: un salario
 * basico unificado; no se pone una cifra fija para no dar un dato viejo.
 */
function calcularDecimo(texto, palabras, d) {
  const meses = d.meses !== null ? d.meses : 12;
  if (palabras.has("cuarto") || palabras.has("14")) {
    return "El décimo cuarto sueldo (Ecuador) es un salario básico unificado por año completo, " +
      `proporcional a los meses trabajados (${porcentaje(meses).slice(0, -1)} de 12 = ${porcentaje(meses / 12 * 100)} del SBU). ` +
      "El valor del SBU lo fija el Ministerio del Trabajo cada año.";
  }
  const sueldo = d.montos.length ? d.montos[0] : null;
  if (sueldo === null) return "Dime tu sueldo mensual, por ejemplo: 'décimo tercero si gano 800 al mes'.";
  return `Décimo tercero con sueldo de ${dinero(sueldo)} al mes y ${porcentaje(meses).slice(0, -1)} meses trabajados: ` +
    `${dinero(sueldo * meses / 12)} (lo ganado en el año dividido para 12; si el sueldo cambió, ` +
    "suma lo ganado en esos meses y divide para 12).";
}

export function responder(texto) {
  const palabras = new Set(tokens(texto));
  const d = extraerDatos(texto);
  if (["decimo", "decimotercero", "decimocuarto", "aguinaldo"].some((p) => palabras.has(p))) {
    if (palabras.has("decimocuarto")) palabras.add("cuarto");
    return calcularDecimo(texto, palabras, d);
  }
  if (alguna(PALABRAS_MARGEN, palabras) || (d.costo !== null && d.venta !== null)) return calcularMargen(texto, palabras, d);
  if (alguna(PALABRAS_DEPRECIACION, palabras)) return calcularDepreciacion(texto, palabras, d);
  if (alguna(PALABRAS_PRESTAMO, palabras)) return calcularPrestamo(texto, palabras, d);
  if (alguna(PALABRAS_INTERES, palabras) || palabras.has("compuesto")) return calcularInteres(texto, palabras, d);
  if (alguna(PALABRAS_IVA, palabras)) return calcularIva(texto, palabras, d);
  return calcularPorcentaje(texto, palabras, d);
}
