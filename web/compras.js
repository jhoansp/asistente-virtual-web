// Copia en JavaScript de src/compras.py: busquedas de productos y comparacion
// de precios que da el usuario. No inventa precios: ninguna tienda los ofrece
// gratis y sin key.

import * as contabilidad from "./contabilidad.js";

// Dominio de MercadoLibre y codigo de pais (Google Shopping) por pais
const TIENDAS_PAIS = {
  ecuador: ["com.ec", "ec"], mexico: ["com.mx", "mx"], colombia: ["com.co", "co"],
  peru: ["com.pe", "pe"], chile: ["cl", "cl"], argentina: ["com.ar", "ar"],
  uruguay: ["com.uy", "uy"], venezuela: ["com.ve", "ve"], bolivia: ["com.bo", "bo"],
  paraguay: ["com.py", "py"], guatemala: ["com.gt", "gt"], "costa rica": ["co.cr", "cr"],
  panama: ["com.pa", "pa"], "republica dominicana": ["com.do", "do"], espana: [null, "es"],
};
// Codigo de region del navegador (es-EC) -> pais
const PAIS_POR_REGION = {
  EC: "ecuador", MX: "mexico", CO: "colombia", PE: "peru", CL: "chile", AR: "argentina",
  UY: "uruguay", VE: "venezuela", BO: "bolivia", PY: "paraguay", GT: "guatemala",
  CR: "costa rica", PA: "panama", DO: "republica dominicana", ES: "espana",
};

const MARCAS_EXTERIOR = new Set(["amazon", "ebay", "aliexpress", "temu", "shein", "afuera", "exterior",
  "internacional", "importado", "importar", "eeuu", "usa", "miami", "china", "estados"]);
const MARCAS_PAIS = new Set(["aqui", "aca", "local", "nacional", "pais", "mercadolibre", "ciudad",
  ...Object.keys(contabilidad.IVA_POR_PAIS).flatMap((p) => p.split(" "))]);
const VERBOS_PRECIO = new Set(["cuesta", "cuestan", "vale", "valen", "precio", "sale", "salen", "a", "por",
  "pago", "pagar", "de"]);
// ("dime que...", "que no sea cara", "este fin de semana", "donde lo compro": lo que sigue ya no es el producto)
const CORTES = new Set(["cuesta", "cuestan", "vale", "valen", "sale", "salen", "con", "dime", "que", "donde", "este",
  "hoy", "ahora", "ahorita", "manana", "sobre", ...MARCAS_EXTERIOR, ...MARCAS_PAIS]);
const RELLENO = new Set([
  "donde", "compro", "comprar", "compra", "precio", "precios", "oferta", "ofertas", "barato", "barata",
  "baratos", "baratas", "mas", "de", "del", "un", "una", "unos", "unas", "el", "la", "los", "las",
  "cuanto", "busca", "buscar", "buscame", "busco", "quiero", "tienda", "tiendas", "en", "para", "me", "mi",
  "puedo", "conseguir", "consigo", "encontrar", "encuentro", "venden", "vende", "hay", "descuento",
  "descuentos", "comparar", "compara", "comparame", "mejor", "oye", "hola", "por", "favor", "a", "al",
  "que", "se", "lo", "conviene", "internet", "online", "y", "o", "si", "es", "esta", "estan",
  // Verbos y muletillas de frases largas ("ok oye estoy buscando un ...", "investiga el precio de ...")
  "ok", "estoy", "ando", "buscando", "investiga", "investigame", "averigua", "averiguame", "necesito",
  "tienes", "tiene", "ver", "pensando", "regalar", "regalarle", "cual", "cuales", "ayudame", "recomiendas",
  "recomiendame", "traer", "saldria", "saldra", "alguna", "alguno", "algun", "encuentrame", "pena",
  "ahi", "bueno", "buena", "buenos", "buenas", "sabes", "podrias", "puedes", "porfa", "xfa", "gracias",
  "orbi", "disculpa", "pregunta", "consulta", "duda", "mira", "amigo", "tengo", "nuevo", "nueva",
  "viendo", "mirando", "planeando", "idea", "sea",
]);
// "un regalo para mi mama": la persona no es parte del producto
const PERSONAS = new Set(["mama", "papa", "novia", "novio", "esposa", "esposo", "hijo", "hija", "hermano", "hermana",
  "amigo", "amiga", "abuela", "abuelo", "jefe", "sobrino", "sobrina", "primo", "prima"]);
const SEPARADORES = /,\s|;|\s(?:y|pero|mientras|vs|versus|o|e)\s/;
// Numeros seguidos de estas palabras son parte del producto ("55 pulgadas", "128 gb")
const UNIDADES = new Set(["pulgadas", "pulgada", "gb", "tb", "mb", "mp", "mah", "w", "hz", "cm", "mm", "kg",
  "litros", "ml", "pro", "max", "plus", "ultra", "mini", "series", "generacion"]);
const MONEDAS = new Set(["dolares", "dolar", "usd", "euros", "euro", "pesos", "soles", "bolivares", "quetzales",
  "colones", "balboas", "guaranies"]);
const MULTIPLICADORES = { mil: 1000, millon: 1000000, millones: 1000000 };

const esNumero = (t) => /^\d/.test(t);
const hay = (lista, conjunto) => lista.some((t) => conjunto.has(t));

// Zona horaria del dispositivo -> pais. Va antes que el idioma: muchos navegadores en
// America vienen en "es-ES" o "es" y eso no dice donde esta la persona
const PAIS_POR_ZONA = {
  "America/Guayaquil": "ecuador", "Pacific/Galapagos": "ecuador", "America/Bogota": "colombia",
  "America/Lima": "peru", "America/Santiago": "chile", "America/Punta_Arenas": "chile",
  "America/Montevideo": "uruguay", "America/Caracas": "venezuela", "America/La_Paz": "bolivia",
  "America/Asuncion": "paraguay", "America/Guatemala": "guatemala", "America/Costa_Rica": "costa rica",
  "America/Panama": "panama", "America/Santo_Domingo": "republica dominicana", "Europe/Madrid": "espana",
  "Atlantic/Canary": "espana", "Africa/Ceuta": "espana", "America/Buenos_Aires": "argentina",
};

/** Pais por la zona horaria ("America/Guayaquil"), o null si no es de un pais con tienda. */
export function paisPorZona(zona = "") {
  if (PAIS_POR_ZONA[zona]) return PAIS_POR_ZONA[zona];
  if (zona.startsWith("America/Argentina/")) return "argentina";
  // Mexico tiene varias zonas: Mexico_City, Monterrey, Cancun, Tijuana, Merida...
  if (["Mexico_City", "Monterrey", "Cancun", "Tijuana", "Merida", "Chihuahua", "Hermosillo", "Mazatlan",
    "Matamoros", "Bahia_Banderas", "Ojinaga", "Ciudad_Juarez"].includes(zona.replace("America/", ""))) return "mexico";
  return null;
}

/** El pais de la persona: por la zona horaria, si no por el idioma ("es-EC"), si no Ecuador. */
export function paisDelNavegador(idioma = globalThis.navigator?.language || "",
  zona = globalThis.Intl?.DateTimeFormat().resolvedOptions().timeZone || "") {
  return paisPorZona(zona) || PAIS_POR_REGION[(idioma.split("-")[1] || "").toUpperCase()] ||
    contabilidad.PAIS_POR_DEFECTO;
}

// Palabras que pueden ir justo antes de un precio; despues de cualquier otra
// palabra ("iphone 13") el numero es de modelo, salvo que le siga una tienda o moneda
const NO_MODELO = new Set([...VERBOS_PRECIO, ...MARCAS_EXTERIOR, ...MARCAS_PAIS, ...MONEDAS,
  "unos", "unas", "solo", "como", "apenas", "casi", "aprox", "aproximadamente", "mas", "menos", "en", "envio",
  "y", "o", "pero", "vs", "versus", "mientras", "me", "lo", "la", "los", "las", "esta", "estan", "paga", "pague"]);

/** "macbook pro de 2020", "modelo 2019": un ano del producto, no un precio. */
function esAnio(tokens, i) {
  const t = tokens[i];
  return /^\d{4}$/.test(t) && Number(t) >= 1990 && Number(t) <= 2039 && i > 0 &&
    ["de", "del", "modelo", "ano", "version"].includes(tokens[i - 1]);
}

/**
 * Tokens como en contabilidad, pero con los modelos unidos: "a15", "ps4",
 * "s23" van juntos (asi la "a" de "a15" no se lee como "a 15 dolares").
 */
function tokensCompras(texto) {
  const original = texto.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "");
  const pegados = new Set([...original.matchAll(/(?<![a-z0-9])([a-z]{1,4}\d+)(?![a-z0-9])/g)].map((m) => m[1]));
  const salida = [];
  for (const token of contabilidad.tokens(texto)) {
    const previo = salida[salida.length - 1];
    if (previo && /^\d+$/.test(token) && /^[a-z]+$/.test(previo) && pegados.has(previo + token) && !MONEDAS.has(previo)) {
      salida[salida.length - 1] = previo + token;
    } else {
      salida.push(token);
    }
  }
  return salida;
}

function clausulas(texto) {
  return ` ${texto.toLowerCase()} `.split(SEPARADORES).map(tokensCompras);
}

/** {pais, exterior, envio, sinMarca} con los precios de la frase (misma regla que en Python). */
export function leerPrecios(texto) {
  const precios = { pais: null, exterior: null, envio: null, sinMarca: [] };
  for (const tokens of clausulas(texto)) {
    const lado = hay(tokens, MARCAS_EXTERIOR) ? "exterior" : hay(tokens, MARCAS_PAIS) ? "pais" : null;
    const candidatos = [];
    tokens.forEach((token, i) => {
      if (!esNumero(token)) return;
      const antes = tokens.slice(Math.max(0, i - 2), i);
      const despues = tokens.slice(i + 1, i + 3);
      const valor = contabilidad.leerNumero(token) * (MULTIPLICADORES[despues[0]] || 1);
      // Envio: "envio de 60", "envio 90", "45,50 de envio", "60 envio"
      if (antes.includes("envio") || despues[0] === "envio" || (despues[0] === "de" && despues[1] === "envio" && despues.length === 2)) {
        if (precios.envio === null) precios.envio = valor;
        return;
      }
      if (despues.length && UNIDADES.has(despues[0])) return; // "55 pulgadas": es del producto
      if (esAnio(tokens, i)) return; // "de 2020": es el ano del producto
      const marcaDespues = despues.some((t) => MARCAS_EXTERIOR.has(t) || MARCAS_PAIS.has(t) || MONEDAS.has(t) || t in MULTIPLICADORES);
      if (i > 0 && !NO_MODELO.has(tokens[i - 1]) && !esNumero(tokens[i - 1]) && !marcaDespues) return; // "iphone 13 por ahi"
      // Solo es precio si esta junto a un verbo, una tienda, un lugar o una moneda
      const junto = antes.some((t) => VERBOS_PRECIO.has(t) || MARCAS_EXTERIOR.has(t) || MARCAS_PAIS.has(t) || MONEDAS.has(t)) ||
        despues.some((t) => MARCAS_EXTERIOR.has(t) || MARCAS_PAIS.has(t) || MONEDAS.has(t) || t in MULTIPLICADORES);
      if (junto) candidatos.push(valor);
    });
    if (!candidatos.length) continue;
    const ultimo = candidatos[candidatos.length - 1];
    if (lado && precios[lado] === null) precios[lado] = ultimo;
    else if (!lado && hay(tokens, VERBOS_PRECIO)) precios.sinMarca.push(ultimo);
  }
  // Un precio sin marca completa el que falta ("cuesta 1200 y en amazon 900")
  for (const lado of ["pais", "exterior"]) {
    if (precios[lado] === null && precios.sinMarca.length) precios[lado] = precios.sinMarca.shift();
  }
  return precios;
}

/** "donde compro un iphone 15 barato" -> "iphone 15" (misma regla que en Python). */
// Ciudades grandes de los paises con tienda (como en src/compras.py): "tablet en Quito"
// -> Ecuador, y "en quito" no es parte del producto
const CIUDADES_PAIS = {
  quito: "ecuador", guayaquil: "ecuador", cuenca: "ecuador", ambato: "ecuador", manta: "ecuador",
  loja: "ecuador", machala: "ecuador", "santo domingo de los tsachilas": "ecuador",
  "ciudad de mexico": "mexico", cdmx: "mexico", guadalajara: "mexico", monterrey: "mexico",
  puebla: "mexico", tijuana: "mexico", cancun: "mexico", merida: "mexico",
  bogota: "colombia", medellin: "colombia", cali: "colombia", barranquilla: "colombia",
  cartagena: "colombia", bucaramanga: "colombia",
  lima: "peru", arequipa: "peru", trujillo: "peru", cusco: "peru",
  "santiago de chile": "chile", valparaiso: "chile", concepcion: "chile", antofagasta: "chile",
  "buenos aires": "argentina", cordoba: "argentina", rosario: "argentina", mendoza: "argentina",
  montevideo: "uruguay", caracas: "venezuela", maracaibo: "venezuela", "valencia venezuela": "venezuela",
  "la paz": "bolivia", "santa cruz de la sierra": "bolivia", cochabamba: "bolivia",
  asuncion: "paraguay", "ciudad de guatemala": "guatemala", "san jose de costa rica": "costa rica",
  "ciudad de panama": "panama", "santo domingo": "republica dominicana",
  "santiago de los caballeros": "republica dominicana", madrid: "espana", barcelona: "espana",
  valencia: "espana", sevilla: "espana", bilbao: "espana", malaga: "espana", zaragoza: "espana",
};
// Como listas de palabras, de la mas larga a la mas corta (orden estable, igual que sorted de Python)
const CIUDADES = Object.keys(CIUDADES_PAIS).map((c) => c.split(" "))
  .map((c, i) => [c, i]).sort((a, b) => b[0].length - a[0].length || a[1] - b[1]).map(([c]) => c);
const MARCA_LUGAR = "__lugar__"; // reemplaza "en <ciudad>": corta el producto

/** ['tablet', 'en', 'quito'] -> ['tablet', '__lugar__']. */
function marcarCiudades(tokens) {
  const salida = [];
  for (let i = 0; i < tokens.length; i++) {
    if (["en", "de", "desde"].includes(tokens[i]) && i + 1 < tokens.length) {
      const ciudad = CIUDADES.find((c) => c.every((p, k) => tokens[i + 1 + k] === p));
      if (ciudad) {
        salida.push(MARCA_LUGAR);
        i += ciudad.length;
        continue;
      }
    }
    salida.push(tokens[i]);
  }
  return salida;
}

/** El pais de la primera ciudad conocida que nombra el texto, o null. */
function ciudadEn(texto) {
  const relleno = " " + contabilidad.tokens(texto).join(" ") + " ";
  const ciudad = CIUDADES.find((c) => relleno.includes(` ${c.join(" ")} `));
  return ciudad ? CIUDADES_PAIS[ciudad.join(" ")] : null;
}

export function extraerProducto(texto) {
  const tokens = marcarCiudades(tokensCompras(texto).filter((t) => t !== "%"));
  const tramos = [];
  let actual = [];
  tokens.forEach((token, i) => {
    if (esAnio(tokens, i)) {
      if (actual.length && ["de", "del"].includes(actual[actual.length - 1])) actual.pop(); // "de 2020" -> "2020"
      actual.push(token);
      return;
    }
    const siguiente = tokens[i + 1] || "";
    // Precio: despues de un verbo ("cuesta 800") o antes de un lugar o moneda ("laptop 800 aqui");
    // pegado a un nombre y menor que 100 es de modelo ("switch 2 aqui 600")
    const esPrecio = esNumero(token) && !UNIDADES.has(siguiente) && (
      (i > 0 && (VERBOS_PRECIO.has(tokens[i - 1]) || tokens[i - 1] === "envio")) ||
      ((MARCAS_EXTERIOR.has(siguiente) || MARCAS_PAIS.has(siguiente) || MONEDAS.has(siguiente)) &&
        (i === 0 || NO_MODELO.has(tokens[i - 1]) || contabilidad.leerNumero(token) >= 100)));
    const paraAlguien = ["a", "para"].includes(token) && ["mi", "mis", "su", "tu"].includes(tokens[i + 1]) &&
      PERSONAS.has(tokens[i + 2]);
    if (CORTES.has(token) || token === MARCA_LUGAR || token === "envio" || token in MULTIPLICADORES || esPrecio || paraAlguien) {
      tramos.push(actual);
      actual = [];
    } else {
      actual.push(token);
    }
  });
  tramos.push(actual);
  for (const tramo of tramos) {
    while (tramo.length && RELLENO.has(tramo[0])) tramo.shift();
    while (tramo.length && RELLENO.has(tramo[tramo.length - 1])) tramo.pop();
    // Un tramo de solo numeros no es un producto ("... y aqui 280")
    if (tramo.some((t) => !esNumero(t))) return tramo.join(" ");
  }
  return null;
}

/** El pais que nombra la frase, o el de una ciudad que nombra ("en Quito"), o el de por defecto. */
function detectarPais(texto, porDefecto) {
  const relleno = " " + contabilidad.tokens(texto).join(" ") + " ";
  return Object.keys(contabilidad.IVA_POR_PAIS).find((p) => relleno.includes(` ${p} `)) || ciudadEn(texto) ||
    porDefecto;
}

const codificar = (t) => encodeURIComponent(t).replace(/%20/g, "+");

function enlaces(producto, pais) {
  const [dominio, codigo] = TIENDAS_PAIS[pais] || [null, null];
  const q = codificar(producto);
  const delPais = [];
  if (dominio) {
    delPais.push({ etiqueta: `MercadoLibre ${contabilidad.NOMBRES_PAIS[pais]}`,
      url: `https://listado.mercadolibre.${dominio}/${producto.replaceAll(" ", "-")}` });
  }
  if (pais === "espana") delPais.push({ etiqueta: "Amazon España", url: `https://www.amazon.es/s?k=${q}` });
  if (codigo) delPais.push({ etiqueta: "Google Shopping", url: `https://www.google.com/search?tbm=shop&hl=es&gl=${codigo}&q=${q}` });
  const exterior = [
    { etiqueta: "Amazon (EE. UU.)", url: `https://www.amazon.com/s?k=${q}` },
    { etiqueta: "eBay", url: `https://www.ebay.com/sch/i.html?_nkw=${q}` },
    { etiqueta: "AliExpress", url: `https://es.aliexpress.com/wholesale?SearchText=${q}` },
  ];
  return [delPais, exterior];
}

function comparar(precios, pais) {
  const { dinero, porcentaje } = contabilidad;
  const tasa = contabilidad.IVA_POR_PAIS[pais];
  const nombrePais = contabilidad.NOMBRES_PAIS[pais];
  const envio = precios.envio || 0;
  const base = precios.exterior + envio;
  const iva = base * tasa / 100;
  const total = base + iva;
  const diferencia = precios.pais - total;
  const lineas = [`En tu país: ${dinero(precios.pais)}.`,
    `Afuera: ${dinero(precios.exterior)} + envío ${dinero(envio)} + IVA de ${nombrePais} (${porcentaje(tasa)}) ` +
    `${dinero(iva)} = ${dinero(total)} estimado.`];
  if (Math.abs(diferencia) < 0.005) lineas.push("Sale prácticamente igual.");
  else if (diferencia > 0) {
    lineas.push(`Comprando afuera te ahorrarías unos ${dinero(diferencia)} ` +
      `(${porcentaje(diferencia / precios.pais * 100)} menos).`);
  } else lineas.push(`Te conviene comprar en tu país: afuera saldría ${dinero(-diferencia)} más caro.`);
  if (precios.envio === null) lineas.push("No me dijiste el envío; lo tomé como 0.");
  lineas.push("Es un estimado: no incluye aranceles ni tasas de aduana o del courier, que dependen " +
    "del producto y de tu país; revísalos antes de comprar.");
  return lineas;
}

/** Devuelve {respuesta, enlaces: [{etiqueta, url}]}. */
export function responder(texto, pais = paisDelNavegador()) {
  pais = detectarPais(texto, pais in TIENDAS_PAIS ? pais : contabilidad.PAIS_POR_DEFECTO);
  const producto = extraerProducto(texto);
  const precios = leerPrecios(texto);
  if (precios.pais !== null && precios.exterior !== null) {
    const lineas = [...(producto ? [`Comparación para ${producto}:`] : []), ...comparar(precios, pais)];
    if (!producto) return { respuesta: lineas.join("\n"), enlaces: [] };
    const [delPais, exterior] = enlaces(producto, pais);
    return { respuesta: lineas.join("\n"), enlaces: [...delPais, ...exterior] };
  }
  if (!producto) {
    return { respuesta: "¿Qué producto buscas? Por ejemplo: 'dónde compro un iPhone 15' o " +
      "'el iPhone 15 cuesta 1200 aquí y 900 en Amazon con envío de 60'.", enlaces: [] };
  }
  const [delPais, exterior] = enlaces(producto, pais);
  const nombrePais = contabilidad.NOMBRES_PAIS[pais];
  const lineas = [
    `Busqué '${producto}' para ${nombrePais}. No tengo precios en vivo: las tiendas no los ofrecen ` +
    "gratis y sin key, así que no invento ofertas. Te dejo la búsqueda lista:",
    "En tu país: " + delPais.map((e) => e.etiqueta).join(" y ") + ".",
    `Tiendas internacionales que suelen enviar a ${nombrePais}: Amazon, eBay y AliExpress ` +
    "(revisa en cada producto si envía a tu país y cuánto cuesta).",
    "Si me das los precios ('cuesta 1200 aquí y 900 en Amazon con envío de 60') calculo cuánto " +
    `te ahorras con el IVA de ${nombrePais}.`,
  ];
  return { respuesta: lineas.join("\n"), enlaces: [...delPais, ...exterior] };
}
