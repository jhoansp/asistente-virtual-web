// Copia en JavaScript de src/anime.py: anime sin API keys.
// Fuentes en orden: Kitsu (kitsu.app), Jikan (MyAnimeList) y Kitsu (kitsu.io).

import * as clima from "./clima.js";

const KITSU = "https://kitsu.app/api/edge";
const KITSU_ANTIGUO = "https://kitsu.io/api/edge";
const JIKAN = "https://api.jikan.moe/v4";
const CANTIDAD_LISTA = 5;
const LARGO_SINOPSIS = 300;

// Palabras que no son parte del titulo ("de que trata Naruto" -> "Naruto")
const VACIAS = new Set([
  "que", "de", "del", "trata", "tratan", "sobre", "informacion", "info", "dime", "dame",
  "el", "la", "los", "las", "lo", "anime", "animes", "serie", "series", "cuantos",
  "cuantas", "episodios", "capitulos", "caps", "tiene", "tienen", "puntuacion",
  "calificacion", "nota", "rating", "es", "bueno", "buena", "recomiendas", "me", "un",
  "una", "quiero", "saber", "busca", "buscar", "acerca", "cuentame", "como", "va", "cual",
  "temporadas", "temporada", "hay", "esta", "emision", "sinopsis", "resumen", "datos",
  "ver", "vale", "pena", "y", "o", "por", "favor", "oye", "hola", "en", "a", "al",
  "cuando", "salio", "sale", "estreno", "ano", "genero", "generos", "puedes", "podrias",
  "decir", "decirme", "sabes", "conoces", "the", "mal", "myanimelist", "kitsu",
]);
// Palabras cortas que pueden ir dentro de un titulo ("El viaje de Chihiro", "Attack on Titan")
const CONECTORES = new Set(["de", "del", "la", "el", "no", "of", "the", "y", "on", "to", "wa", "ga"]);

const PALABRAS_TOP = new Set(["mejores", "mejor", "top", "ranking", "recomiendame", "recomienda",
  "recomendacion", "recomendaciones", "populares", "recomiendas"]);
const PALABRAS_TEMPORADA = new Set(["temporada", "estrenos", "estreno", "estrenan", "emision", "nuevos",
  "nuevo", "actual", "ahora", "salen", "estrenando", "moda", "tendencia", "tendencias", "saliendo"]);

// Como se pide un genero -> categoria de Kitsu (las frases de dos palabras van primero)
const GENEROS = {"ciencia ficcion": "science-fiction", "vida cotidiana": "slice-of-life", "artes marciales": "martial-arts", 
  "accion": "action", "romance": "romance", "romantico": "romance", "romanticos": "romance", "amor": "romance", 
  "comedia": "comedy", "gracioso": "comedy", "graciosos": "comedy", "terror": "horror", "miedo": "horror", "aventura": "adventure", "aventuras": "adventure", "fantasia": "fantasy", "deportes": "sports", 
  "deporte": "sports", "misterio": "mystery", "drama": "drama", "psicologico": "psychological", "magia": "magic", "musica": "music", "mecha": "mecha", "robots": "mecha", "isekai": "isekai", "escolar": "school-life"};
const NOMBRES_GENERO = {"accion": "acción", "romantico": "romance", "romanticos": "romance", "gracioso": "comedia", "graciosos": "comedia", "miedo": "terror", 
  "fantasia": "fantasía", "psicologico": "tipo psicológico", "musica": "música", "ciencia ficcion": "ciencia ficción", "escolar": "tipo escolar", "deporte": "deportes"};
// Con estas palabras un genero es una recomendacion ("un anime de accion"), no un titulo
const PARECIDO = new Set(["parecida", "parecido", "parecidos", "similar", "similares"]);
for (const p of [...PARECIDO, "puedo", "podria", "ver", "veo", "algun", "alguno", "algo", "otro", "otros", "a", "al",
  "con"]) VACIAS.add(p);

// Las palabras de ranking y temporada nunca son titulo ("estrenos de anime")
for (const p of [...PALABRAS_TOP, ...PALABRAS_TEMPORADA, "estan", "esta", "hay"]) VACIAS.add(p);

const ESTADOS = {
  finished: "terminado", current: "en emisión", upcoming: "por estrenar",
  tba: "por anunciar", unreleased: "sin estrenar",
  "Finished Airing": "terminado", "Currently Airing": "en emisión", "Not yet aired": "por estrenar",
};
// Estaciones de Kitsu por mes (invierno = enero a marzo)
const ESTACIONES = ["winter", "winter", "winter", "spring", "spring", "spring",
  "summer", "summer", "summer", "fall", "fall", "fall"];

export const AYUDA = "Pregúntame por un anime ('de qué trata Frieren', 'cuántos episodios tiene One Piece'), " +
  "por los mejores ('top anime') o por los estrenos ('animes de esta temporada').";

const sinTildes = (t) => t.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "");

/** Palabras originales (sin signos) y su forma normalizada. */
function palabras(texto) {
  const originales = texto.match(/[^\s¿?¡!.,;:"]+/g) || [];
  return [originales, originales.map(sinTildes)];
}

/** Ultimo tramo de palabras no vacias; conectores cortos entre dos palabras del titulo. */
export function extraerTitulo(texto) {
  const [originales, normalizadas] = palabras(texto);
  let fin = normalizadas.length - 1;
  while (fin >= 0 && VACIAS.has(normalizadas[fin])) fin--;
  if (fin < 0) return null;
  let inicio = fin;
  while (inicio > 0) {
    const anterior = normalizadas[inicio - 1];
    if (!VACIAS.has(anterior)) inicio -= 1;
    else if (CONECTORES.has(anterior) && inicio >= 2 && !VACIAS.has(normalizadas[inicio - 2])) inicio -= 2;
    else break;
  }
  return originales.slice(inicio, fin + 1).join(" ");
}

// ------------------------------------------------------------------ fuentes

function kitsuADict(item, base) {
  const a = item.attributes;
  const nota = a.averageRating;
  return {
    titulo: a.canonicalTitle || "", tituloIngles: (a.titles || {}).en || "",
    ano: (a.startDate || "").slice(0, 4) || null, episodios: a.episodeCount ?? null,
    nota: nota ? Number(nota) / 10 : null, // Kitsu puntua sobre 100
    estado: ESTADOS[a.status] ?? (a.status || ""), sinopsis: a.synopsis || "",
    url: `${base.replace("/api/edge", "")}/anime/${a.slug}`, fuente: "Kitsu",
  };
}

function jikanADict(a) {
  const ano = a.year || a.aired?.prop?.from?.year;
  return {
    titulo: a.title || "", tituloIngles: a.title_english || "", ano: ano ? String(ano) : null,
    episodios: a.episodes ?? null, nota: a.score ?? null,
    estado: ESTADOS[a.status] ?? (a.status || ""), sinopsis: a.synopsis || "",
    url: a.url || "", fuente: "MyAnimeList",
  };
}

const kitsu = async (base, p, obtenerJson) =>
  ((await obtenerJson(`${base}/anime`, p)).data || []).map((i) => kitsuADict(i, base));
const jikan = async (ruta, p, obtenerJson) =>
  ((await obtenerJson(`${JIKAN}${ruta}`, p)).data || []).map(jikanADict);

/** La primera fuente con datos; [] si alguna respondio sin datos; error solo si todas fallaron. */
async function primeraConDatos(intentos) {
  let errorRed = null, algunaRespondio = false;
  for (const intento of intentos) {
    let resultado;
    try {
      resultado = await intento();
    } catch (error) {
      errorRed = error;
      continue;
    }
    if (resultado.length) return resultado;
    algunaRespondio = true;
  }
  if (errorRed && !algunaRespondio) throw errorRed;
  return [];
}

export function buscar(titulo, obtenerJson) {
  return primeraConDatos([
    () => kitsu(KITSU, { "filter[text]": titulo, "page[limit]": 1 }, obtenerJson),
    () => jikan("/anime", { q: titulo, limit: 1, sfw: "true" }, obtenerJson),
    () => kitsu(KITSU_ANTIGUO, { "filter[text]": titulo, "page[limit]": 1 }, obtenerJson),
  ]);
}

/** [nombre, categoria de Kitsu] del genero que pide la frase, si no queda nada mas que pueda ser un titulo. */
export function generoDe(texto) {
  const t = palabras(texto)[1].join(" ");
  for (const [nombre, categoria] of Object.entries(GENEROS)) {
    if (!` ${t} `.includes(` ${nombre} `)) continue;
    const resto = t.replaceAll(nombre, " ").split(" ").filter((p) => p && !VACIAS.has(p));
    return resto.length ? null : [nombre, categoria];
  }
  return null;
}

/** Los mejor puntuados que tienen todas esas categorias (solo Kitsu los clasifica asi). */
function porGenero(categorias, obtenerJson, cantidad = CANTIDAD_LISTA) {
  const p = { "filter[categories]": categorias.join(","), "filter[subtype]": "TV", sort: "-averageRating",
    "page[limit]": cantidad };
  return primeraConDatos([() => kitsu(KITSU, p, obtenerJson), () => kitsu(KITSU_ANTIGUO, p, obtenerJson)]);
}

/** {hallado, lista} de animes que comparten los generos principales; hallado = null si no existe. */
async function parecidos(titulo, obtenerJson) {
  const p = { "filter[text]": titulo, "page[limit]": 1, include: "categories" };
  const [datos] = await primeraConDatos([KITSU, KITSU_ANTIGUO].map((base) => async () =>
    [await obtenerJson(`${base}/anime`, p)]));
  if (!datos?.data?.length) return { hallado: null, lista: [] };
  const hallado = datos.data[0].attributes.canonicalTitle || titulo;
  const conocidos = new Set(Object.values(GENEROS));
  const categorias = (datos.included || []).filter((c) => c.type === "categories").map((c) => c.attributes.slug)
    .filter((c) => conocidos.has(c)).slice(0, 2);
  if (!categorias.length) return { hallado, lista: [] };
  // Se piden de mas para quitar las temporadas del mismo anime
  const clave = sinTildes(titulo);
  const lista = (await porGenero(categorias, obtenerJson, CANTIDAD_LISTA * 2))
    .filter((a) => !sinTildes(`${a.titulo} ${a.tituloIngles}`).includes(clave));
  return { hallado, lista: lista.slice(0, CANTIDAD_LISTA) };
}

function mejores(obtenerJson) {
  const p = { "filter[subtype]": "TV", sort: "-averageRating", "page[limit]": CANTIDAD_LISTA };
  return primeraConDatos([
    () => kitsu(KITSU, p, obtenerJson),
    () => jikan("/top/anime", { type: "tv", limit: CANTIDAD_LISTA, sfw: "true" }, obtenerJson),
    () => kitsu(KITSU_ANTIGUO, p, obtenerJson),
  ]);
}

function deTemporada(hoy, obtenerJson) {
  const p = { "filter[season]": ESTACIONES[hoy.getMonth()], "filter[seasonYear]": hoy.getFullYear(),
    sort: "-userCount", "page[limit]": CANTIDAD_LISTA };
  return primeraConDatos([
    () => kitsu(KITSU, p, obtenerJson),
    () => jikan("/seasons/now", { limit: CANTIDAD_LISTA, sfw: "true" }, obtenerJson),
    () => kitsu(KITSU_ANTIGUO, p, obtenerJson),
  ]);
}

// --------------------------------------------------------------- respuestas

/** 8.888 -> "8,9/10" (redondeo .5 hacia arriba, igual que en Python). */
function textoNota(a) {
  if (!a.nota) return "sin puntuación";
  const decimas = clima.redondear(a.nota * 10);
  return `${Math.floor(decimas / 10)},${decimas % 10}/10`;
}

function recortar(texto, largo = LARGO_SINOPSIS) {
  const t = texto.split(/\s+/).filter(Boolean).join(" ");
  if (t.length <= largo) return t;
  const corte = t.slice(0, largo);
  return corte.slice(0, corte.lastIndexOf(" ")) + "...";
}

/** Devuelve {respuesta, enlaces: [{etiqueta, url}]}. */
export async function responder(texto, { obtenerJson = clima.obtenerJsonHttp, hoy = new Date() } = {}) {
  const normalizadas = new Set(palabras(texto)[1]);
  const hay = (conjunto) => [...normalizadas].some((p) => conjunto.has(p));
  let lista, encabezado;
  const genero = generoDe(texto);
  const tituloPedido = extraerTitulo(texto);
  if (hay(PARECIDO) && !genero && tituloPedido) {
    const r = await parecidos(tituloPedido, obtenerJson);
    if (!r.hallado) {
      return { respuesta: `No encontré un anime llamado '${tituloPedido}'. Revisa cómo está escrito.`, enlaces: [] };
    }
    lista = r.lista;
    encabezado = `Animes del mismo género que ${r.hallado}, los mejor puntuados`;
  } else if (genero) {
    lista = await porGenero([genero[1]], obtenerJson);
    encabezado = `Animes de ${NOMBRES_GENERO[genero[0]] ?? genero[0]} mejor puntuados`;
  } else if (hay(PALABRAS_TEMPORADA) && !tituloPedido) {
    lista = await deTemporada(hoy, obtenerJson);
    encabezado = "Animes más populares de esta temporada";
  } else if (hay(PALABRAS_TOP) || (!tituloPedido && hay(new Set(["ver", "veo"])))) {
    lista = await mejores(obtenerJson);
    encabezado = "Animes mejor puntuados";
  } else {
    const titulo = extraerTitulo(texto);
    if (!titulo) return { respuesta: AYUDA, enlaces: [] };
    const resultados = await buscar(titulo, obtenerJson);
    if (!resultados.length) {
      return { respuesta: `No encontré un anime llamado '${titulo}'. Revisa cómo está escrito.`, enlaces: [] };
    }
    const a = resultados[0];
    const nombre = a.titulo + (a.tituloIngles && a.tituloIngles !== a.titulo ? ` (${a.tituloIngles})` : "");
    const datos = [a.ano, a.episodios ? `${a.episodios} episodios` : null, a.estado].filter(Boolean);
    let respuesta = `${nombre}: ${datos.join(", ")}. Puntuación: ${textoNota(a)} en ${a.fuente}.`;
    if (a.sinopsis) respuesta += `\nSinopsis (en inglés): ${recortar(a.sinopsis)}`;
    return { respuesta, enlaces: [{ etiqueta: `Ver en ${a.fuente}`, url: a.url }] };
  }
  if (!lista.length) return { respuesta: "No pude obtener la lista de animes ahora. Prueba más tarde.", enlaces: [] };
  const lineas = [`${encabezado} (${lista[0].fuente}):`,
    ...lista.map((a, i) => `${i + 1}. ${a.titulo}${a.ano ? ` (${a.ano})` : ""}, ${textoNota(a)}`)];
  return { respuesta: lineas.join("\n"), enlaces: lista.slice(0, 3).map((a) => ({ etiqueta: a.titulo, url: a.url })) };
}
