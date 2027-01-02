// Copia en JavaScript de src/wikipedia.py: cultura general con Wikipedia y Wikidata, sin key.
// Tipos de pregunta: "dato" (valor exacto de Wikidata), "resumen" (comienzo del articulo de
// Wikipedia), "palabra" (significado) y "buscar" (el articulo mas cercano, diciendo que no es la respuesta exacta).
// Solo se consulta Wikimedia cuando la persona pregunta. El texto de Wikipedia es CC BY-SA 4.0
// (se cita y se enlaza el articulo); los datos de Wikidata son CC0.

import * as clima from "./clima.js";
import * as contabilidad from "./contabilidad.js";
import { normalizar } from "./features.js";
import { expresionDia } from "./seguimiento.js";
import { NOMBRES_MES, numero } from "./utilidades.js";

const URL_WIKIPEDIA = "https://es.wikipedia.org/w/api.php";
const URL_WIKIDATA = "https://www.wikidata.org/w/api.php";
const LARGO_RESUMEN = 420; // letras del resumen: dos o tres frases

// ------------------------------------------------- patrones (los mismos de Python)

const INICIO = /^(?:(?:oye|orbi|hola|buenas|ey|a ver|por favor|porfa|perdon|una consulta|una cosa|una pregunta|dime|sabes|quiero saber|quisiera saber|necesito saber|me puedes decir|puedes decirme|me podrias decir|y)\s+)+/;
const FINAL = /(?:\s+(?:por favor|porfa|porfis|gracias|de antemano|ya|hoy|ahora|actual|actualmente|orbi))+$/;
// [clave, patron con el nombre en el grupo 1, propiedades de Wikidata, frase para Wikipedia si falta el dato]
const DATOS = [
  ["capital", /^(?:(?:cual|que ciudad|que) es )?(?:la )?capital (?:de|del) (?:el |la |los |las |un |una )?(.+)$/,
    ["P36"], "capital de {}"],
  ["presidente", /^(?:(?:quien es|como se llama) )?(?:el |la )?(?:actual )?president[ea](?: actual)?(?: (?:de|del) (?:el |la |los |las |un |una )?(.+))?$/,
    ["P35", "P488"], "presidente de {}"],
  ["gobierno", /^(?:(?:quien es|como se llama) )?(?:el |la )?(?:actual )?(?:primer ministro|primera ministra|jefe de gobierno)(?: (?:de|del) (?:el |la |los |las |un |una )?(.+))$/,
    ["P6"], "primer ministro de {}"],
  ["alcalde", /^(?:(?:quien es|como se llama) )?(?:el |la )?(?:actual )?alcald(?:e|esa) (?:de|del) (?:el |la |los |las |un |una )?(.+)$/,
    ["P6"], "alcalde de {}"],
  ["poblacion", /^(?:(?:cuantos habitantes|cuanta gente|cuantas personas|que poblacion) (?:hay|tiene|viven?)(?: en)?|(?:cual es )?(?:la )?poblacion (?:de|del)) (?:el |la |los |las |un |una )?(.+)$/,
    ["P1082"], "población de {}"],
  ["moneda", /^(?:(?:cual es|que) )?(?:la )?moneda (?:oficial )?(?:de|del|usan en|se usa en|hay en|tiene) (?:el |la |los |las |un |una )?(.+)$/,
    ["P38"], "moneda de {}"],
  ["idioma", /^(?:en )?(?:(?:cual es|cuales son|que) )?(?:el |los )?idiomas? (?:oficial(?:es)? )?(?:se hablan? |hablan |oficial(?:es)? )?(?:en|de|del) (?:el |la |los |las |un |una )?(.+)$/,
    ["P37"], "idioma de {}"],
  ["superficie", /^(?:cual es )?(?:la )?(?:superficie|extension) (?:de|del) (?:el |la |los |las |un |una )?(.+)$/,
    ["P2046"], "superficie de {}"],
  ["nacimiento", /^(?:cuando|en que ano|en que fecha|que dia) nacio (.+)$/,
    ["P569"], "{}"],
  ["lugar", /^(?:en )?(?:donde|que ciudad|que pais) nacio (.+)$/,
    ["P19"], "{}"],
  ["muerte", /^(?:cuando|en que ano|en que fecha|que dia) (?:murio|fallecio) (.+)$/,
    ["P570"], "{}"],
  ["edad", /^(?:cuantos anos|que edad) tiene (?:el |la |los |las |un |una )?(.+)$/,
    ["P569", "P570"], "edad de {}"],
  ["altura", /^(?:cuanto mide|que altura tiene|(?:cual es )?(?:la )?(?:altura|altitud) (?:de|del)) (?:el |la |los |las |un |una )?(.+)$/,
    ["P2044", "P2048"], "{}"],
  ["autor", /^(?:quien escribio|(?:quien es )?(?:el |la )?autora? (?:de|del)) (.+)$/,
    ["P50", "P170"], "{}"],
  ["director", /^(?:quien dirigio|(?:quien es )?(?:el |la )?directora? de la pelicula) (.+)$/,
    ["P57"], "{} película"],
  ["pintor", /^quien pinto (.+)$/,
    ["P170"], "{}"],
  ["inventor", /^quien (?:invento|descubrio) (?:el |la |los |las |un |una )?(.+)$/,
    ["P61"], "{}"],
];
const RESUMEN = /^(?:quien(?:es)? (?:es|fue|era|son|fueron)|que (?:es|son|fue|era|significa)|que quiere decir|definicion de|hablame (?:de|del|sobre)|cuentame (?:de|del|sobre)|informacion (?:de|del|sobre)|busca(?:r)? en wikipedia|wikipedia)(?: la palabra)? (?:el |la |los |las |un |una |unos |unas )?(.+)$/;
// Se reconocen antes que el modelo: "quien es messi" (lo toma por un equipo) y "que es el bitcoin" (por el precio)
const PERSONA = /^(?:quien (?:es|fue|era) (?!(?:el|la|los|las|un|una|mas)\b)|que (?:es|son) (?:el|la|los|las|un|una) (?=\S+(?: (?:de )?\S+)?$))(.+)$/;
const PALABRA = /^(?:que significa|que quiere decir|definicion de|significado de)(?: la palabra)? (?:el |la )?(\S+)$/;
// Lo que no es un tema de enciclopedia: pronombres, comparaciones y frases dirigidas a Orbi
const SIN_TEMA = /^(?:mi|tu|su|mejor|peor|quien|que|lo|ese|esa|eso|este|esta|esto|ella|ellos|ellas|usted|hoy)\b|^el$|\b(?:me|te|tu|mi|yo|orbi)\b/;
const PREGUNTA = /^(?:quien(?:es)?|cuando|cuantos?|cuantas?|donde|en donde|cual(?:es)?|como funcionan?|en que) .+/;
const POR_QUE = /^por que .+/; // un articulo casi nunca lo responde: se da la busqueda
const NOMBRE_SEGUIDO = /^(?:de |del |en |a )?(?:el |la |los |las )?(.+)$/;
// "El rio mas largo", "el primero en...": el titulo debe decirlo tambien, o seria un rio largo cualquiera
const EN_TITULO = new Set(["mas", "mayor", "mejor", "menor", "menos", "peor", "primer", "primera", "primero"]);
// Palabras sin contenido: no cuentan para saber si el articulo habla de lo que se pregunto
const VACIAS = new Set(["a", "al", "ante", "como", "cual", "cuales", "cuando", "cuanta", "cuantas", "cuanto",
  "cuantos", "de", "del", "donde", "el", "en", "es", "esta", "este", "fue", "funciona", "funcionan", "ha", "hay",
  "la", "las", "lo", "los", "mi", "mide", "o", "para", "pesa", "por", "que", "quien", "quienes", "se", "son",
  "su", "sus", "tiene", "un", "una", "y"]);
// Nombre en la frase -> como buscarlo (los que Wikidata no pone primero)
const ALIAS = {"eeuu": "estados unidos", "ee uu": "estados unidos", "usa": "estados unidos",
  "inglaterra": "reino unido", "holanda": "países bajos", "mona lisa": "la gioconda",
  "la mona lisa": "la gioconda", "bombilla": "lámpara incandescente", "bombillo": "lámpara incandescente"};
// Jefe del gobierno y no del Estado: en España el jefe del Estado es el rey
const PRESIDENTE_GOBIERNO = new Set(["espana"]);
// Unidad de Wikidata -> [factor, unidad en que se muestra]
const UNIDADES = {"Q11573": [1, "m"], "Q174728": [0.01, "m"], "Q828224": [1000, "m"], "Q712226": [1, "km²"],
  "Q35852": [0.01, "km²"], "Q25343": [1e-06, "km²"]};
const CON_NOMBRES = {
  capital: "La capital de {} es {}.",
  presidente: "{1} ocupa la presidencia de {0}.",
  gobierno: "{1} encabeza el gobierno de {0}.",
  alcalde: "{1} está al frente de la alcaldía de {0}.",
  moneda: "En {} se usa: {}.",
  idioma: "Idioma oficial de {}: {}.",
  lugar: "{} nació en {}.",
  autor: "Autoría de {}: {}.",
  director: "Dirección de {}: {}.",
  pintor: "{} es obra de {}.",
  inventor: "{}: su invención o descubrimiento se atribuye a {}.",
};
const VARIOS = new Set(["autor", "director", "idioma", "inventor", "moneda"]); // los demas datos tienen un solo valor
const CAMBIAN = new Set(["alcalde", "gobierno", "presidente"]);

// --------------------------------------------------------------- deteccion

const limpiar = (texto) => normalizar(texto).replace(INICIO, "").replace(FINAL, "");
const contenido = (t) => t.split(" ").filter((p) => p && !VACIAS.has(normalizar(p)));

/** El nombre con sus tildes y eñes ("montana" -> "montaña"), que el buscador distingue. */
function comoSeEscribio(texto, nombre) {
  const palabras = texto.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  const planas = palabras.map((p) => normalizar(p));
  const buscadas = nombre.split(" ");
  const i = planas.findIndex((_, j) => buscadas.every((b, k) => planas[j + k] === b));
  return i < 0 ? nombre : palabras.slice(i, i + buscadas.length).join(" ");
}

/** {tipo: "dato", ...} si pide un dato exacto o pregunta por una persona con nombre; si no, null. */
export function detectarDato(texto, pais = contabilidad.PAIS_POR_DEFECTO) {
  const t = limpiar(texto);
  for (const [clave, patron] of DATOS) {
    const m = t.match(patron);
    if (!m) continue;
    // "quien es el presidente": el del pais de la persona
    const nombre = (m[1] && comoSeEscribio(texto, m[1])) || (contabilidad.NOMBRES_PAIS[pais] ?? pais);
    return nombre ? { tipo: "dato", clave, nombre } : null;
  }
  const m = t.match(PERSONA);
  return m && !SIN_TEMA.test(m[1]) ? { tipo: "resumen", nombre: comoSeEscribio(texto, m[1]) } : null;
}

/** Como detectarDato, y ademas resumenes y preguntas abiertas: para cuando el modelo no sabe de que se habla. */
export function detectar(texto, pais = contabilidad.PAIS_POR_DEFECTO) {
  const dato = detectarDato(texto, pais);
  if (dato) return dato;
  const t = limpiar(texto);
  const palabra = t.match(PALABRA);
  const m = palabra || t.match(RESUMEN);
  if (m) {
    return SIN_TEMA.test(m[1]) ? null
      : { tipo: palabra ? "palabra" : "resumen", nombre: comoSeEscribio(texto, m[1]) };
  }
  // A la busqueda van solo las palabras con contenido: exige que esten todas
  if (POR_QUE.test(t)) return SIN_TEMA.test(t.slice(8)) ? null : { tipo: "abierta", nombre: comoSeEscribio(texto, t) };
  const nombre = PREGUNTA.test(t) ? contenido(comoSeEscribio(texto, t)).join(" ") : "";
  return nombre && !SIN_TEMA.test(nombre) ? { tipo: "buscar", nombre } : null;
}

// --------------------------------------------------------------- Wikipedia

/** El primer parrafo sin pronunciaciones, hasta 'largo' letras y terminado en frase completa. */
export function recortar(extracto, largo = LARGO_RESUMEN) {
  const t = extracto.replace(/[\u200b\u200e\u200f\u00ad]/g, "").replaceAll("\u00a0", " ").trim().split("\n")[0]
    // "(pronunciacion en aleman: /.../ ();": solo estorba; lo demas del parentesis se queda
    .replace(/\((?:pronunciaci[oó]n|en [a-záéíóúñ]+,? pronunciado|pronunciado|AFI)[^();]*(?:\([^()]*\))?\s*;?\s*/g, "(")
    // Espacios que se pierden al quitar las notas: "Unidas(NN. UU.)", "mayúsculas)es", "Hispanoamérica,es", "Sul )"
    .replace(/(?<=[a-záéíóúñ])\(/g, " (").replace(/([),])(?=[a-záéíóúñ])/g, "$1 ").replace(/\s+\)/g, ")")
    // Escritura japonesa o china: "Son Goku (孫 悟空, Son Goku?)"
    .replace(/\s*\([^()]*[\u3040-\u30ff\u4e00-\u9fff][^()]*\)/g, "")
    .replace(/\/[^/\s][^/]{0,60}\/\s*;?\s*/g, "")
    .replace(/\(\s*[;,]?\s*/g, "(").replace(/\s*\(\)/g, "").replace(/\s+/g, " ").trim();
  let corte = 0;
  // Fin de frase: punto tras una palabra de 3 letras o mas (no "n. 1879" ni "Washington D. C.") y mayuscula despues
  for (const m of t.matchAll(/[a-záéíóúñü0-9)»"\]]{3}\.(?= [A-ZÁÉÍÓÚÑ¿¡«"]|$)/g)) {
    const fin = m.index + m[0].length;
    if (fin > largo) break;
    corte = fin;
  }
  if (corte) return t.slice(0, corte);
  return t.length <= largo ? t : t.slice(0, t.lastIndexOf(" ", largo - 1)).replace(/[ ,;:]+$/, "") + "…";
}

const enlaceArticulo = (titulo) => "https://es.wikipedia.org/wiki/" + encodeURIComponent(titulo.replaceAll(" ", "_"))
  .replaceAll("%2C", ",");
const enlaceBusqueda = (nombre) => "https://es.wikipedia.org/w/index.php?" + new URLSearchParams({ search: nombre });

/** Las APIs de Wikimedia avisan de algunos errores con 200 y un campo "error". */
async function pedir(url, parametros, obtenerJson) {
  const datos = await obtenerJson(url, { format: "json", origin: "*", ...parametros });
  if (datos.error) throw new Error("Wikimedia devolvió un error");
  return datos;
}

/** Como puede llamarse el articulo: "simon bolivar" -> ["Simon bolivar", "Simon Bolivar"]; "iva" -> ["Iva", "IVA"]. */
function titulos(nombre) {
  const mayuscula = (p) => p.slice(0, 1).toUpperCase() + p.slice(1);
  return [...new Set([mayuscula(nombre), nombre.split(" ").map(mayuscula).join(" "),
    ...(nombre.length <= 5 ? [nombre.toUpperCase()] : [])])];
}

const EXTRACTO = { action: "query", formatversion: 2, prop: "extracts|pageprops", exintro: 1, explaintext: 1, exlimit: 5,
  ppprop: "disambiguation|wikibase_item", redirects: 1 };
const comoArticulo = (p) => ({ titulo: p.title, texto: recortar(p.extract), id: p.pageprops?.wikibase_item ?? null });
const ambigua = (p) => "disambiguation" in (p.pageprops || {});

/**
 * El articulo que se llama asi, siguiendo las redirecciones de Wikipedia ("Messi" -> "Lionel Messi").
 * "ambiguo" si es una lista de significados ("Mercurio"); null si no hay.
 */
async function porTitulo(nombre, obtenerJson) {
  const q = (await pedir(URL_WIKIPEDIA, { ...EXTRACTO, titles: titulos(nombre).join("|") }, obtenerJson)).query || {};
  const cambios = new Map([...(q.normalized || []), ...(q.redirects || [])].map((c) => [c.from, c.to]));
  const paginas = new Map((q.pages || []).filter((p) => p.extract).map((p) => [p.title, p]));
  let hayAmbigua = false;
  for (let titulo of titulos(nombre)) {
    for (let i = 0; i < 3; i += 1) titulo = cambios.get(titulo) ?? titulo; // una redireccion puede llevar a otra
    const p = paginas.get(titulo);
    if (p && !ambigua(p)) return comoArticulo(p);
    hayAmbigua ||= Boolean(p);
  }
  return hayAmbigua ? "ambiguo" : null;
}

/** Comienzo de la palabra sin su terminacion: "altas" y "alto" -> "alt", "planetas" -> "plane". */
function raiz(palabra) {
  const p = normalizar(palabra).slice(0, 5);
  return p.length > 3 ? p.replace(/[aeos]+$/, "") : p;
}

/** Los articulos que encuentra el buscador y que de verdad hablan de lo buscado, en su orden. */
async function porBusqueda(nombre, obtenerJson) {
  const datos = await pedir(URL_WIKIPEDIA, { ...EXTRACTO, generator: "search", gsrsearch: nombre, gsrlimit: 5 }, obtenerJson);
  const utiles = contenido(nombre);
  const buscadas = (utiles.length ? utiles : nombre.split(" ")).map(raiz);
  return [...(datos.query?.pages || [])].sort((a, b) => (a.index ?? 99) - (b.index ?? 99)).filter((p) => {
    if (ambigua(p) || !p.extract) return false;
    // El buscador siempre devuelve algo, aunque no tenga que ver: deben estar todas las palabras
    const palabras = normalizar(`${p.title} ${p.extract}`).split(" ");
    return buscadas.every((b) => palabras.some((x) => x.startsWith(b)));
  }).map(comoArticulo);
}

/** {titulo, texto, id} del articulo sobre ese nombre, {opciones: [titulos]} si es ambiguo o null si no hay. */
async function articulo(nombre, obtenerJson) {
  const exacto = await porTitulo(nombre, obtenerJson);
  if (exacto && exacto !== "ambiguo") return exacto;
  const hallados = await porBusqueda(nombre, obtenerJson);
  if (exacto === "ambiguo") {
    // Solo los que llevan el nombre en el titulo: "Mercurio (planeta)", "Mercurio (elemento)"
    // y primero los que empiezan por el
    const plano = normalizar(nombre);
    return { opciones: hallados.map((a) => a.titulo).filter((t) => normalizar(t).includes(plano))
      .sort((a, b) => normalizar(b).startsWith(plano) - normalizar(a).startsWith(plano)).slice(0, 4) };
  }
  return hallados[0] ?? null;
}

// ---------------------------------------------------------------- Wikidata

/** [{id, nombre, descripcion}] que se llaman asi en Wikidata: para cuando Wikipedia no responde o es ambigua. */
async function entidades(nombre, obtenerJson) {
  const datos = await pedir(URL_WIKIDATA, { action: "wbsearchentities", search: nombre, language: "es", uselang: "es",
    type: "item", limit: 5 }, obtenerJson);
  // El nombre debe estar en la etiqueta: por alias "messi" tambien encuentra la ciudad de Mesina
  return (datos.search || []).filter((e) => {
    const etiqueta = normalizar(e.label || "").split(" ");
    return e.label && !(e.description || "").includes("desambiguación") &&
      normalizar(nombre).split(" ").every((p) => etiqueta.includes(p));
  }).map((e) => ({ id: e.id, nombre: e.label, descripcion: e.description || "" }));
}

/** La fecha de un calificador como texto comparable, o "". */
const tiempo = (calificadores, propiedad) =>
  (calificadores?.[propiedad] || []).find((c) => c.datavalue)?.datavalue.value.time ?? "";

/** [[valor, fecha del dato]] validos hoy: los preferidos o los que no terminaron; el mas reciente primero. */
function vigentes(afirmaciones) {
  const conValor = afirmaciones.filter((a) => a.rank !== "deprecated" && a.mainsnak.datavalue);
  const preferidas = conValor.filter((a) => a.rank === "preferred");
  // P582: fecha de fin. Un presidente que ya termino no se da aunque sea el unico
  return (preferidas.length ? preferidas : conValor).filter((a) => !("P582" in (a.qualifiers || {})))
    .map((a) => [a.mainsnak.datavalue.value, tiempo(a.qualifiers, "P585") || tiempo(a.qualifiers, "P580")])
    .sort((a, b) => (a[1] < b[1] ? 1 : a[1] > b[1] ? -1 : 0));
}

async function afirmaciones(entidad, propiedad, obtenerJson) {
  const datos = await pedir(URL_WIKIDATA, { action: "wbgetclaims", entity: entidad, property: propiedad }, obtenerJson);
  return vigentes(datos.claims?.[propiedad] || []);
}

/** Los nombres en español de unos elementos de Wikidata ("Q2900" -> "Quito"). */
async function nombresDe(ids, obtenerJson) {
  const datos = await pedir(URL_WIKIDATA, { action: "wbgetentities", ids: ids.join("|"), props: "labels", languages: "es",
    languagefallback: 1 }, obtenerJson);
  return ids.map((i) => datos.entities[i].labels?.es?.value).filter(Boolean);
}

/** Fecha de Wikidata -> "14 de marzo de 1879", "marzo de 1879" o "1879"; null si es menos precisa. */
function fechaTexto(valor) {
  const m = valor.time.match(/^([+-])(\d+)-(\d\d)-(\d\d)T/);
  if (!m || valor.precision < 9) return null;
  let texto = m[1] === "-" ? `${Number(m[2])} a. C.` : String(Number(m[2]));
  if (valor.precision >= 10) texto = `${NOMBRES_MES[Number(m[3]) - 1]} de ${texto}`;
  return valor.precision >= 11 ? `${Number(m[4])} de ${texto}` : texto;
}

/** [anio, mes, dia] de una fecha exacta despues de Cristo, o null. */
function partes(valor) {
  const m = valor.time.match(/^\+(\d+)-(\d\d)-(\d\d)T/);
  return m && valor.precision >= 11 ? m.slice(1).map(Number) : null;
}
const anios = ([a, m, d], [a2, m2, d2]) => a2 - a - (m2 < m || (m2 === m && d2 < d) ? 1 : 0);

function medida(valor) {
  const unidad = UNIDADES[valor.unit.split("/").pop()];
  return unidad ? `${numero(Number(valor.amount) * unidad[0], 2)} ${unidad[1]}` : null;
}

const unir = (n) => (n.length === 1 ? n[0] : `${n.slice(0, -1).join(", ")} y ${n.at(-1)}`);
const escribir = (plantilla, a, b) => (plantilla.includes("{0}")
  ? plantilla.replace("{0}", () => a).replace("{1}", () => b)
  : plantilla.replace("{}", () => a).replace("{}", () => b));

const conAlias = (nombre) => ALIAS[normalizar(nombre)] ?? nombre;

/** Como articulo, para una pelicula: {opciones} si hay varias con ese nombre ("Titanic"). */
async function peliculas(nombre, obtenerJson) {
  const hallados = await porBusqueda(`${nombre} película`, obtenerJson);
  const plano = normalizar(nombre);
  const iguales = hallados.filter((a) => normalizar(a.titulo) === plano || /^ pelicula\b/.test(
    normalizar(a.titulo).startsWith(plano) ? normalizar(a.titulo).slice(plano.length) : ""));
  return iguales.length > 1 ? { opciones: iguales.map((a) => a.titulo).slice(0, 4) } : iguales[0] ?? hallados[0] ?? null;
}

/** {id, nombre, titulo} de lo que se pregunta; titulo es null si no se sabe su articulo. null si no hay. */
async function buscarTema(clave, nombre, obtenerJson) {
  let a = null;
  try {
    a = clave === "director" ? await peliculas(nombre, obtenerJson) : await articulo(conAlias(nombre), obtenerJson);
  } catch { /* se intenta con Wikidata */ }
  // "Titanic (película de 1997)" -> "Titanic"
  if (a?.id) return { id: a.id, nombre: a.titulo.replace(/ \([^()]*\)$/, ""), titulo: a.titulo };
  if (clave === "director" && a?.opciones) return a;
  const parecidas = clave !== "director" ? await entidades(conAlias(nombre), obtenerJson) : [];
  return parecidas.length ? { ...parecidas[0], titulo: null } : null;
}

/** [texto, tema] del dato pedido, [null, {opciones}] si hay que elegir o null si Wikidata no lo tiene. */
async function dato(clave, nombre, obtenerJson, hoy) {
  const propiedades = clave === "presidente" && PRESIDENTE_GOBIERNO.has(normalizar(nombre)) ? ["P6"]
    : DATOS.find((d) => d[0] === clave)[2];
  const tema = await buscarTema(clave, nombre, obtenerJson);
  if (!tema) return null;
  if (tema.opciones) return [null, tema];
  const valores = await Promise.all(propiedades.map((p) => afirmaciones(tema.id, p, obtenerJson)));
  const texto = await textoDato(clave, tema.nombre.slice(0, 1).toUpperCase() + tema.nombre.slice(1), valores, obtenerJson, hoy);
  return texto ? [texto, tema] : null;
}

async function textoDato(clave, nombre, valores, obtenerJson, hoy) {
  if (clave === "altura") {
    const m = valores.filter((v) => v.length).map((v) => medida(v[0][0])).find(Boolean);
    return m ? `${nombre} mide ${m}.` : null;
  }
  // Jefe de Estado o, en una organizacion ("la FIFA"), quien la preside; autor o creador
  if (clave === "presidente" || clave === "autor") valores = [valores.find((v) => v.length) ?? []];
  if (!valores[0].length) return null;
  const [valor, cuando] = valores[0][0];
  if (clave in CON_NOMBRES) {
    const ids = valores[0].slice(0, VARIOS.has(clave) ? 5 : 1).map(([v]) => v.id).filter(Boolean);
    const nombres = ids.length ? await nombresDe(ids, obtenerJson) : [];
    return nombres.length ? escribir(CON_NOMBRES[clave], nombre, unir(nombres)).replaceAll("..", ".") : null;
  }
  if (clave === "poblacion") {
    return `${nombre} tiene ${numero(Number(valor.amount), 0)} habitantes${cuando ? ` (${cuando.slice(1, 5)})` : ""}.`;
  }
  if (clave === "superficie") {
    const m = medida(valor);
    return m ? `La superficie de ${nombre} es de ${m}.` : null;
  }
  const fecha = fechaTexto(valor);
  if (!fecha) return null;
  const exacta = valor.precision >= 11 ? "el " : "en ";
  if (clave === "nacimiento") return `${nombre} nació ${exacta}${fecha}.`;
  if (clave === "muerte") return `${nombre} murió ${exacta}${fecha}.`;
  // Edad: la de hoy o la que tenia al morir
  const nacio = partes(valor);
  const fin = valores[1].length ? valores[1][0][0] : null;
  const murio = fin && partes(fin);
  if (!nacio || (fin && !murio)) return null;
  if (murio) return `${nombre} vivió ${anios(nacio, murio)} años: nació el ${fecha} y murió el ${fechaTexto(fin)}.`;
  const edad = anios(nacio, [hoy.getFullYear(), hoy.getMonth() + 1, hoy.getDate()]);
  return edad < 120 ? `${nombre} tiene ${edad} años: nació el ${fecha}.` : null;
}

// ---------------------------------------------------------------- entrada

const leer = (a) => ({ etiqueta: `Leer '${a.titulo}' en Wikipedia`, url: enlaceArticulo(a.titulo) });

/** Respuesta cuando un nombre es varias cosas: un enlace por cada una. */
const elegir = (nombre, opciones) => ({
  respuesta: `'${nombre.slice(0, 1).toUpperCase() + nombre.slice(1)}' puede ser varias cosas. Elige una o pregúntame con más detalle:`,
  enlaces: [...opciones.map((t) => ({ etiqueta: t, url: enlaceArticulo(t) })), buscarEnlace(nombre)],
});
const buscarEnlace = (nombre) => ({ etiqueta: "Buscar en Wikipedia", url: enlaceBusqueda(nombre) });
const sinRespuesta = (nombre) => ({
  respuesta: "No encontré una respuesta segura a eso. Prueba con el nombre de la persona, el lugar o el tema, o búscalo aquí:",
  enlaces: [buscarEnlace(nombre)],
});

/** El articulo de Wikipedia; si Wikipedia falla, la descripcion de Wikidata. Con prefijo, es una busqueda. */
async function resumen(nombre, obtenerJson, prefijo = "") {
  const buscado = conAlias(nombre);
  const busqueda = [buscarEnlace(buscado)];
  let a;
  try {
    // Una pregunta entera no es el titulo de un articulo: directo al buscador
    if (prefijo) {
      const exigidas = normalizar(buscado).split(" ").filter((p) => EN_TITULO.has(p)).map(raiz);
      a = (await porBusqueda(buscado, obtenerJson)).find((x) => exigidas.every((e) =>
        normalizar(x.titulo).split(" ").some((t) => t.startsWith(e))));
    } else a = await articulo(buscado, obtenerJson);
  } catch (error) {
    const e = prefijo ? null : (await entidades(buscado, obtenerJson)).find((x) => x.descripcion);
    if (!e) throw error;
    return { respuesta: `${e.nombre}: ${e.descripcion}.\nFuente: Wikidata (Wikipedia no respondió ahora).`, enlaces: busqueda };
  }
  if (!a && prefijo) return sinRespuesta(nombre);
  if (!a) {
    return { respuesta: `No encontré nada sobre '${nombre}' en Wikipedia. Revisa cómo está escrito o búscalo aquí:`,
      enlaces: busqueda };
  }
  if (a.opciones) return elegir(nombre, a.opciones);
  return { respuesta: `${prefijo.replace("{}", () => a.titulo)}${a.texto}\nFuente: Wikipedia (CC BY-SA 4.0).`, enlaces: [leer(a)] };
}

/** El significado de una palabra: el articulo que se llama asi o, si no hay, el enlace al diccionario. */
async function significado(palabra, obtenerJson) {
  const diccionario = { etiqueta: `Ver '${palabra}' en el diccionario de la RAE`, url: "https://dle.rae.es/" + encodeURIComponent(palabra) };
  const a = await porTitulo(palabra, obtenerJson).catch(() => null);
  if (!a || a === "ambiguo") {
    return { respuesta: `No tengo un diccionario, pero aquí puedes ver qué significa '${palabra}':`, enlaces: [diccionario] };
  }
  return { respuesta: `${a.texto}\nFuente: Wikipedia (CC BY-SA 4.0).`, enlaces: [leer(a), diccionario] };
}

/** {respuesta, enlaces} de una pregunta ya reconocida con detectar. */
export async function responder(datos, { obtenerJson = clima.obtenerJsonHttp, hoy = new Date() } = {}) {
  const { tipo, clave, nombre } = datos;
  if (tipo === "resumen") return resumen(nombre, obtenerJson);
  if (tipo === "palabra") return significado(nombre, obtenerJson);
  if (tipo === "abierta") return sinRespuesta(nombre);
  if (tipo === "buscar") {
    return resumen(nombre, obtenerJson, "No tengo la respuesta exacta. Lo más cercano en Wikipedia es «{}»:\n");
  }
  let encontrado = null;
  let falta = "No tengo ese dato exacto";
  try {
    encontrado = await dato(clave, nombre, obtenerJson, hoy);
  } catch {
    // Sin Wikidata: lo que diga Wikipedia, avisando de que el dato no se pudo mirar
    falta = "No pude consultar el dato exacto ahora";
  }
  if (encontrado) {
    const [texto, tema] = encontrado;
    if (!texto) return elegir(nombre, tema.opciones);
    const nota = CAMBIAN.has(clave) ? ", que puede tardar en recoger un cambio reciente" : "";
    // Sin el titulo se usa la direccion oficial que lleva al articulo en español de ese elemento
    return { respuesta: `${texto}\nFuente: Wikidata${nota}.`, enlaces: [{ etiqueta: "Leer más en Wikipedia",
      url: tema.titulo ? enlaceArticulo(tema.titulo)
      : `https://www.wikidata.org/wiki/Special:GoToLinkedPage/eswiki/${tema.id}` }] };
  }
  const frase = DATOS.find((d) => d[0] === clave)[3].replace("{}", () => nombre);
  // Un articulo parecido podria hablar del cargo de otra institucion
  if (CAMBIAN.has(clave)) return { respuesta: `${falta}. Puedes buscarlo aquí:`, enlaces: [buscarEnlace(frase)] };
  return resumen(frase, obtenerJson, `${falta}. Lo más cercano en Wikipedia es «{}»:\n`);
}

/** "¿y la de Peru?" tras "capital de Francia" -> la misma pregunta con otro nombre; null si no aplica. */
export function seguir(resto, anterior, pais = contabilidad.PAIS_POR_DEFECTO) {
  if (detectarDato(resto, pais)) return resto;
  const t = limpiar(resto).replace(/^(?:el|la|los|las) (?=(?:de|del) )/, "");
  const previo = anterior ? detectar(anterior, pais) : null;
  // Un nombre corto: una frase larga es otra pregunta
  if (!previo || ["buscar", "abierta"].includes(previo.tipo) || !t || t.split(" ").length > 5 || PREGUNTA.test(t) ||
    RESUMEN.test(t)) return null;
  const frase = limpiar(anterior);
  // "¿y mañana?" o "¿y en Lima?" tras una capital son del clima; "¿y en Brasil?" si vale tras "idioma ... en Suiza"
  if (expresionDia(t) || (t.startsWith("en ") && !` ${frase} `.includes(" en "))) return null;
  const nombre = comoSeEscribio(resto, t.match(NOMBRE_SEGUIDO)[1]);
  const viejo = normalizar(previo.nombre);
  // "quien es el presidente" (sin pais) y luego "¿y el de Peru?"
  return frase.endsWith(viejo) ? frase.slice(0, frase.length - viejo.length) + nombre : `${frase} de ${nombre}`;
}
