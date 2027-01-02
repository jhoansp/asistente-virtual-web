// Copia en JavaScript de src/deportes.py: resultados, calendario y tablas.
// Fuentes: ESPN (site.api.espn.com) y TheSportsDB (key publica de pruebas "123").
// Los equipos salen de datos/equipos.json (data/generar_equipos.py).
// Tablas y jornadas: ESPN en vivo; si no responde (desde algunos navegadores su
// CDN niega el acceso), la copia datos/deportes.json (dos veces al dia).

import * as clima from "./clima.js";
import * as corregir from "./corregir.js";

const ESPN = "https://site.api.espn.com/apis/site/v2/sports";
const ESPN_TABLAS = "https://site.api.espn.com/apis/v2/sports";
const TSDB = "https://www.thesportsdb.com/api/v1/json/123";
const FILAS_TABLA = 5;
const GRUPOS_TABLA = 2;
const PARTIDOS_JORNADA = 8;

// Ligas en orden de prioridad (si dos equipos se llaman igual gana la primera)
export const LIGAS = {
  "esp.1": { deporte: "soccer", nombre: "LaLiga", alias: ["laliga", "la liga", "liga espanola", "liga de espana", "futbol espanol"] },
  "eng.1": { deporte: "soccer", nombre: "Premier League", alias: ["premier", "premier league", "liga inglesa", "futbol ingles"] },
  "ita.1": { deporte: "soccer", nombre: "Serie A", alias: ["serie a", "liga italiana", "calcio", "futbol italiano"] },
  "ger.1": { deporte: "soccer", nombre: "Bundesliga", alias: ["bundesliga", "liga alemana", "futbol aleman"] },
  "fra.1": { deporte: "soccer", nombre: "Ligue 1", alias: ["ligue 1", "liga francesa", "futbol frances"] },
  "ecu.1": { deporte: "soccer", nombre: "LigaPro Ecuador", alias: ["ligapro", "liga pro", "liga ecuatoriana", "futbol ecuatoriano", "serie a de ecuador"] },
  "col.1": { deporte: "soccer", nombre: "Liga BetPlay", alias: ["liga colombiana", "betplay", "liga betplay", "futbol colombiano"] },
  "arg.1": { deporte: "soccer", nombre: "Liga Profesional Argentina", alias: ["liga argentina", "futbol argentino", "liga profesional argentina"] },
  "mex.1": { deporte: "soccer", nombre: "Liga MX", alias: ["liga mx", "la liga mx", "liga mexicana", "futbol mexicano"] },
  "bra.1": { deporte: "soccer", nombre: "Brasileirão", alias: ["brasileirao", "liga brasilena", "futbol brasileno"] },
  "per.1": { deporte: "soccer", nombre: "Liga 1 Perú", alias: ["liga peruana", "futbol peruano", "liga 1 peru"] },
  "chi.1": { deporte: "soccer", nombre: "Primera División de Chile", alias: ["liga chilena", "futbol chileno"] },
  "por.1": { deporte: "soccer", nombre: "Primeira Liga", alias: ["liga portuguesa", "primeira liga", "futbol portugues"] },
  "ned.1": { deporte: "soccer", nombre: "Eredivisie", alias: ["eredivisie", "liga holandesa", "liga neerlandesa"] },
  "usa.1": { deporte: "soccer", nombre: "MLS", alias: ["mls", "liga estadounidense de futbol"] },
  "uefa.champions": { deporte: "soccer", nombre: "Champions League", alias: ["champions", "champions league", "liga de campeones"] },
  "conmebol.libertadores": { deporte: "soccer", nombre: "Copa Libertadores", alias: ["libertadores", "copa libertadores"] },
  // Mundial: tabla por grupos y partidos; las selecciones van aparte (abajo)
  "fifa.world": { deporte: "soccer", nombre: "Mundial", de: "del Mundial", alias: ["mundial", "copa del mundo", "copa mundial"] },
  // No es un torneo: agrupa a las selecciones nacionales de equipos.json (sin tabla ni jornada)
  selecciones: { deporte: "soccer", nombre: "Selección nacional", alias: [], soloEquipos: true },
  nba: { deporte: "basketball", nombre: "NBA", alias: ["nba", "basquet", "baloncesto"] },
  nfl: { deporte: "football", nombre: "NFL", alias: ["nfl", "futbol americano"] },
  mlb: { deporte: "baseball", nombre: "MLB", alias: ["mlb", "beisbol", "grandes ligas"] },
};

// Otras formas de llamar a un equipo -> su nombre en equipos.json
const ALIAS_EQUIPOS = {
  barca: "Barcelona", "fc barcelona": "Barcelona", atleti: "Atlético Madrid",
  "el real madrid": "Real Madrid", merengues: "Real Madrid", "man united": "Manchester United",
  "man utd": "Manchester United", "man city": "Manchester City", psg: "Paris Saint-Germain",
  juve: "Juventus", "inter de milan": "Internazionale", inter: "Internazionale",
  bayern: "Bayern Munich", "bayern munich": "Bayern Munich", "ldu quito": "Liga de Quito",
  boca: "Boca Juniors", river: "River Plate", idv: "Independiente del Valle",
  "barcelona de guayaquil": "Barcelona SC", "barcelona sc": "Barcelona SC", bsc: "Barcelona SC",
  // Con articulo ("a que hora juega el madrid", "contra quien juega el city")
  "el madrid": "Real Madrid", "al madrid": "Real Madrid", "del madrid": "Real Madrid",
  "el city": "Manchester City", "al city": "Manchester City", "del city": "Manchester City",
  "el united": "Manchester United", "al united": "Manchester United", "del united": "Manchester United",
};
// Torneos donde juega una seleccion segun su confederacion ("todas": los de todos).
// Se piden en espanol (lang=es) para que los rivales salgan como "Países Bajos".
const COMPETICIONES_SELECCION = {
  todas: ["fifa.world", "fifa.friendly"],
  conmebol: ["fifa.worldq.conmebol", "conmebol.america"],
  uefa: ["fifa.worldq.uefa", "uefa.nations", "uefa.euro"],
  concacaf: ["fifa.worldq.concacaf", "concacaf.gold", "concacaf.nations.league"],
  afc: ["fifa.worldq.afc", "afc.asian.cup"],
  caf: ["fifa.worldq.caf", "caf.nations"],
  ofc: ["fifa.worldq.ofc"],
};
// Torneos que se piden en espanol: sus equipos son paises
const EN_ESPANOL = { lang: "es", region: "us" };
// Meses hacia adelante en que se buscan amistosos (ESPN no los pone en el calendario de la seleccion)
const MESES_AMISTOSOS = 3;
// Nombres de ESPN en espanol que se corrigen
const NOMBRES_SELECCION = { "Bolívia": "Bolivia", Belize: "Belice", Benin: "Benín", Bermuda: "Bermudas" };
// Apodos de selecciones -> su nombre en equipos.json
const ALIAS_SELECCIONES = {
  "la tri": "Ecuador", albiceleste: "Argentina", "la albiceleste": "Argentina",
  canarinha: "Brasil", "la canarinha": "Brasil", verdeamarela: "Brasil", "la vinotinto": "Venezuela",
  vinotinto: "Venezuela", "la celeste": "Uruguay", "el tri": "México", "la bicolor": "Perú",
  "la furia roja": "España", "la albirroja": "Paraguay", "la verde": "Bolivia", "los cafeteros": "Colombia",
  "la sele": "Costa Rica",
};
// "la seleccion colombiana", "la seleccion espanola"
const GENTILICIOS = {
  ecuatoriana: "Ecuador", colombiana: "Colombia", argentina: "Argentina", brasilena: "Brasil",
  peruana: "Perú", chilena: "Chile", uruguaya: "Uruguay", paraguaya: "Paraguay",
  venezolana: "Venezuela", boliviana: "Bolivia", mexicana: "México", espanola: "España",
  francesa: "Francia", alemana: "Alemania", italiana: "Italia", inglesa: "Inglaterra",
  portuguesa: "Portugal", holandesa: "Países Bajos", estadounidense: "Estados Unidos",
  japonesa: "Japón", marroqui: "Marruecos", costarricense: "Costa Rica", panamena: "Panamá",
};
for (const [g, pais] of Object.entries(GENTILICIOS)) ALIAS_SELECCIONES[`seleccion ${g}`] = pais;
// Palabras que piden una seleccion aunque el nombre del pais este en otra parte
const PALABRAS_SELECCION = new Set(["seleccion", "selecciones", "tri", "combinado"]);
const ALIAS_SELECCION_NORM = new Set(Object.keys(ALIAS_SELECCIONES).map((a) => normalizar(a)));

// Nombres cortos que tambien son palabras comunes: no bastan solos para elegir equipo
const NOMBRES_GENERICOS = new Set([
  "liga", "real", "club", "deportivo", "nacional", "universidad", "independiente", "america",
  "union", "sporting", "atletico", "city", "united", "central", "sol", "ca", "fc", "sc",
  "cultural", "aurora", "mineiro", "racing", "internacional", "san", "santos", "the",
  // "Como" (Serie A) es tambien la palabra "como": "la champions como va"
  "como",
]);

const PALABRAS_TABLA = new Set(["tabla", "posiciones", "posicion", "clasificacion", "puesto", "lider", "lideres", "standings",
  "primero", "primeros", "lidera", "punta"]);

// Nombres de grupos y conferencias que ESPN manda en ingles
const GRUPOS_ES = [["Eastern Conference", "Conferencia Este"], ["Western Conference", "Conferencia Oeste"],
  ["American Football Conference", "AFC"], ["National Football Conference", "NFC"],
  ["American League", "Liga Americana"], ["National League", "Liga Nacional"], ["Group", "Grupo"]];

const DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"];
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

export const AYUDA = "Pregúntame por un equipo ('cómo quedó el Barcelona', 'cuándo juega Liga de Quito'), " +
  "por una selección ('cuándo juega Ecuador'), " +
  "por una tabla ('tabla de LaLiga') o por los partidos de una liga ('resultados de la Premier'). " +
  "Conozco " + Object.entries(LIGAS).filter(([liga]) => liga !== "selecciones").map(([, l]) => l.nombre).join(", ") +
  " y las selecciones nacionales.";
export const HISTORIAL = "Solo tengo resultados recientes, partidos próximos y tablas de la temporada actual; " +
  "no tengo el historial de años anteriores.";

/** 'de LaLiga', 'del Mundial': para titulos como 'Tabla del Mundial'. */
function de(info) {
  return info.de || `de ${info.nombre}`;
}

/** Parametros extra para pedir una liga a ESPN (el Mundial, en espanol). */
export function parametrosLiga(liga) {
  return liga === "fifa.world" ? { ...EN_ESPANOL } : {};
}

/** Minusculas, sin tildes ni signos: "Atlético-Madrid" -> "atletico madrid". */
export function normalizar(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "")
    .replace(/[^a-z0-9]+/g, " ").trim().split(/\s+/).filter(Boolean).join(" ");
}

const contiene = (t, n) => Boolean(n) && ` ${t} `.includes(` ${n} `);

// ------------------------------------------------------------------ equipos

let equiposCargados = null;
export function cargarEquipos(url = "datos/equipos.json") {
  equiposCargados ??= fetch(url).then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  });
  return equiposCargados;
}

function indiceNombres(equipos) {
  const porNombre = {};
  for (const e of equipos) porNombre[e[2]] ??= e; // el primero (liga de mas prioridad) gana
  const indice = [];
  for (const e of equipos) {
    for (const nombre of new Set([e[2], e[3]])) {
      const n = normalizar(nombre);
      if (n.length > 2 && !NOMBRES_GENERICOS.has(n)) indice.push([n, e]);
    }
  }
  for (const [alias, nombre] of Object.entries(ALIAS_EQUIPOS)) {
    if (porNombre[nombre]) indice.push([normalizar(alias), porNombre[nombre]]);
  }
  // Apodos de selecciones ("la tri"): solo apuntan a selecciones, nunca a clubes
  const selecciones = {};
  for (const e of equipos) if (e[0] === "selecciones") selecciones[e[2]] = e;
  for (const [alias, nombre] of Object.entries(ALIAS_SELECCIONES)) {
    if (selecciones[nombre]) indice.push([normalizar(alias), selecciones[nombre]]);
  }
  return indice;
}

/**
 * El equipo nombrado; gana el nombre mas largo y luego la liga de mas prioridad.
 * Un club gana a una seleccion ("Emelec de Ecuador" es Emelec), salvo que se pida
 * la seleccion ("la seleccion de Ecuador", "la tri"). Tampoco se toma el pais como
 * seleccion si nombra una liga, salvo el Mundial.
 */
export function buscarEquipo(texto, equipos) {
  const t = normalizar(texto);
  const orden = Object.keys(LIGAS);
  const mayor = (a, b) => a[0] > b[0] || (a[0] === b[0] && a[1] > b[1]);
  let club = null;
  let seleccion = null;
  for (const [nombre, e] of indiceNombres(equipos)) {
    if (!contiene(t, nombre)) continue;
    const clave = [nombre.length, -orden.indexOf(e[0])];
    if (e[0] === "selecciones") {
      if (!seleccion || mayor(clave, seleccion[0])) seleccion = [clave, e, nombre];
    } else if (!club || mayor(clave, club[0])) {
      club = [clave, e];
    }
  }
  if (seleccion) {
    const pedida = t.split(" ").some((p) => PALABRAS_SELECCION.has(p)) || ALIAS_SELECCION_NORM.has(seleccion[2]);
    if (pedida) return seleccion[1];
    const liga = buscarLiga(texto);
    if (!club && (liga === null || liga === "fifa.world")) return seleccion[1];
  }
  return club ? club[1] : null;
}

/**
 * [loEscrito, nombreDelEquipo] si el texto trae un equipo mal escrito ("emelek"
 * -> Emelec), o null. Solo se miran trozos con alguna palabra que el
 * clasificador no conoce, para no "corregir" palabras normales en equipos.
 */
export function sugerirEquipo(texto, equipos, conocidas) {
  const palabras = normalizar(texto).split(" ").filter(Boolean);
  const candidatos = indiceNombres(equipos).map(([n, e]) => [n, e[2], 0]);
  for (const largo of [3, 2, 1]) { // primero los trozos largos
    for (let i = 0; i + largo <= palabras.length; i++) {
      const trozo = palabras.slice(i, i + largo);
      if (trozo.every((p) => conocidas.has(p)) || trozo.join(" ").length < 4) continue;
      const nombre = corregir.mejor(trozo.join(" "), candidatos);
      if (nombre) return [trozo.join(" "), nombre];
    }
  }
  return null;
}

/** La liga nombrada (gana el alias mas largo). */
export function buscarLiga(texto) {
  const t = normalizar(texto);
  let mejor = null;
  for (const [liga, info] of Object.entries(LIGAS)) {
    for (const alias of info.alias) {
      if (contiene(t, alias) && (!mejor || alias.length > mejor[0])) mejor = [alias.length, liga];
    }
  }
  return mejor ? mejor[1] : null;
}

let copiaCargada = null;
export function cargarCopia(url = "datos/deportes.json") {
  copiaCargada ??= fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  return copiaCargada;
}

/** {datos, fechaCopia}. Primero ESPN en vivo; si falla, la copia. */
async function conCopia(clave, pedir, copia) {
  try {
    return { datos: await pedir(), fechaCopia: null };
  } catch (error) {
    const contenido = copia ? await copia() : null;
    const datos = contenido?.ligas?.[clave];
    if (datos === undefined || datos === null) throw error;
    return { datos, fechaCopia: contenido.actualizado };
  }
}

function fuente(fechaCopia) {
  if (!fechaCopia) return "Fuente: ESPN.";
  const [a, m, d] = fechaCopia.slice(0, 10).split("-");
  return `Fuente: copia de ESPN del ${d}/${m}/${a} (ESPN no respondió ahora).`;
}

// ------------------------------------------------------------------- fechas

/** "2027-01-02T20:00Z" o "2027-01-02T20:00:00" (UTC) -> Date. */
export function leerFecha(iso) {
  let t = iso.trim().replace(" ", "T");
  if (t.length === 10) t += "T00:00";
  if (!/(Z|[+-]\d\d:\d\d)$/.test(t)) t += "Z";
  return new Date(t);
}

/** "sáb 2 ene 15:00" en la zona pedida (la del navegador si no hay). */
export function textoFecha(fecha, zona, conHora = true) {
  const partes = Object.fromEntries(new Intl.DateTimeFormat("en-US", {
    timeZone: zona, year: "numeric", month: "numeric", day: "numeric",
    hour: "numeric", minute: "numeric", hourCycle: "h23",
  }).formatToParts(fecha).map((p) => [p.type, p.value]));
  const [a, m, d] = [Number(partes.year), Number(partes.month), Number(partes.day)];
  const diaSemana = (new Date(Date.UTC(a, m - 1, d)).getUTCDay() + 6) % 7; // lunes = 0
  let texto = `${DIAS[diaSemana]} ${d} ${MESES[m - 1]}`;
  if (conHora) texto += ` ${String(Number(partes.hour) % 24).padStart(2, "0")}:${partes.minute.padStart(2, "0")}`;
  return texto;
}

// --------------------------------------------------------------------- ESPN

function marcador(competidor) {
  let m = competidor.score;
  if (m && typeof m === "object") m = m.displayValue;
  return m === undefined || m === null || m === "" ? null : String(m);
}

function partidoEspn(evento) {
  const comp = evento.competitions[0];
  let local = comp.competitors.find((c) => c.homeAway === "home");
  let visita = comp.competitors.find((c) => c.homeAway === "away");
  if (!local || !visita) [local, visita] = comp.competitors;
  const estado = (comp.status || evento.status || {}).type || {};
  return {
    fecha: leerFecha(evento.date), local: local.team.displayName, visita: visita.team.displayName,
    golesLocal: marcador(local), golesVisita: marcador(visita),
    estado: estado.state || "pre", detalle: estado.shortDetail || "",
  };
}

const porFecha = (a, b) => a.fecha - b.fecha;

async function partidosEquipoEspn(equipo, obtenerJson) {
  const [liga, id] = equipo;
  const deporte = LIGAS[liga].deporte;
  const url = `${ESPN}/${deporte}/${liga}/teams/${id}/schedule`;
  const partidos = ((await obtenerJson(url, {})).events || []).map(partidoEspn);
  if (deporte === "soccer") {
    // En futbol el calendario solo trae lo jugado; lo que viene esta en fixture
    try {
      partidos.push(...((await obtenerJson(url, { fixture: "true" })).events || []).map(partidoEspn));
    } catch { /* sin proximos: se muestra lo jugado */ }
  }
  return partidos.sort(porFecha);
}

function nombrePais(nombre) {
  return NOMBRES_SELECCION[nombre] || nombre;
}

/**
 * Nombres de pais corregidos ("Bolívia" -> Bolivia); con la lista de equipos,
 * los nombres en ingles de TheSportsDB pasan al espanol ("Brazil" -> Brasil).
 */
function enEspanol(partidos, equipos = []) {
  const ingles = {};
  for (const e of equipos) if (e[0] === "selecciones") ingles[e[5]] = e[2];
  for (const p of partidos) {
    p.local = nombrePais(ingles[p.local] || p.local);
    p.visita = nombrePais(ingles[p.visita] || p.visita);
  }
  return partidos;
}

/** ['202701', '202702', ...]: este mes y los 'cuantos' siguientes. */
function mesesSiguientes(hoy, cuantos) {
  const meses = [];
  let anio = hoy.getFullYear();
  let mes = hoy.getMonth() + 1;
  for (let i = 0; i <= cuantos; i++) {
    meses.push(`${anio}${String(mes).padStart(2, "0")}`);
    if (mes === 12) { anio += 1; mes = 1; } else { mes += 1; }
  }
  return meses;
}

/**
 * Partidos de una seleccion: ESPN los separa por torneo (Mundial, amistosos,
 * eliminatoria, copa continental), asi que se piden todos a la vez y se juntan.
 */
async function partidosSeleccionEspn(equipo, obtenerJson, hoy = new Date()) {
  const torneos = [...COMPETICIONES_SELECCION.todas, ...(COMPETICIONES_SELECCION[equipo[4]] || [])];
  const calendarios = await Promise.allSettled(torneos.map((torneo) =>
    obtenerJson(`${ESPN}/soccer/${torneo}/teams/${equipo[1]}/schedule`, { ...EN_ESPANOL })));
  // Amistosos que vienen: estan en la jornada de cada mes, no en el calendario del equipo
  const jornadas = await Promise.allSettled(mesesSiguientes(hoy, MESES_AMISTOSOS).map((mes) =>
    obtenerJson(`${ESPN}/soccer/fifa.friendly/scoreboard`, { dates: mes, ...EN_ESPANOL })));
  const partidos = [];
  const vistos = new Set();
  const agregar = (evento) => {
    const p = partidoEspn(evento);
    const clave = `${p.fecha.getTime()}|${p.local}|${p.visita}`;
    if (!vistos.has(clave)) { // un partido puede salir en dos torneos
      vistos.add(clave);
      partidos.push(p);
    }
  };
  for (const r of calendarios) if (r.status === "fulfilled") (r.value.events || []).forEach(agregar);
  for (const r of jornadas) {
    if (r.status !== "fulfilled") continue;
    for (const evento of r.value.events || []) {
      const ids = new Set(evento.competitions[0].competitors.map((c) => c.team?.id));
      if (ids.has(equipo[1])) agregar(evento);
    }
  }
  if (!calendarios.some((r) => r.status === "fulfilled")) throw calendarios[calendarios.length - 1].reason;
  return enEspanol(partidos).sort(porFecha);
}

function partidoTsdb(e) {
  const instante = e.strTimestamp || (e.dateEvent || "") + (e.strTime ? "T" + e.strTime : "");
  const jugado = e.intHomeScore !== null && e.intHomeScore !== undefined && e.intHomeScore !== "";
  return {
    fecha: leerFecha(instante), local: e.strHomeTeam || "", visita: e.strAwayTeam || "",
    golesLocal: jugado ? e.intHomeScore : null, golesVisita: jugado ? e.intAwayScore : null,
    estado: jugado ? "post" : "pre", detalle: "",
  };
}

async function partidosEquipoTsdb(nombre, obtenerJson) {
  const equipos = (await obtenerJson(`${TSDB}/searchteams.php`, { t: nombre })).teams || [];
  if (!equipos.length) return [];
  const id = equipos[0].idTeam;
  const pasados = (await obtenerJson(`${TSDB}/eventslast.php`, { id })).results || [];
  const futuros = (await obtenerJson(`${TSDB}/eventsnext.php`, { id })).events || [];
  return [...pasados, ...futuros].map(partidoTsdb).sort(porFecha);
}

/** Partidos del equipo en el calendario de su liga guardado en la copia (null si no hay). */
function partidosEquipoCopia(equipo, contenido) {
  const datos = contenido?.ligas?.[`${equipo[0]}/calendario`];
  if (!datos) return null;
  let partidos = (datos.events || []).map(partidoEspn);
  if (equipo[0] === "selecciones") partidos = enEspanol(partidos);
  return partidos.filter((p) => p.local === equipo[2] || p.visita === equipo[2]);
}

/**
 * {partidos, fuente}. ESPN primero; si falla, TheSportsDB y luego la copia. Para
 * una seleccion la copia va antes que TheSportsDB (que gratis solo da su ultimo
 * partido registrado). equipos: lista completa para traducir rivales en ingles.
 */
export async function partidosEquipo(equipo, obtenerJson, copia = null, equipos = null) {
  let error = null;
  const esSeleccion = equipo[0] === "selecciones";
  try {
    const partidos = esSeleccion ? await partidosSeleccionEspn(equipo, obtenerJson)
      : await partidosEquipoEspn(equipo, obtenerJson);
    if (partidos.length) return { partidos, fuente: "ESPN" };
  } catch (e) {
    error = e;
  }
  let contenido;
  if (esSeleccion && copia) {
    // Para selecciones la copia (de hace horas) es mejor que TheSportsDB
    contenido = await copia();
    const partidos = partidosEquipoCopia(equipo, contenido);
    if (partidos && partidos.length) return { partidos, fuente: fuente(contenido.actualizado).slice("Fuente: ".length, -1) };
  }
  try {
    // TheSportsDB busca por el nombre en ingles (las selecciones lo guardan aparte)
    let partidos = await partidosEquipoTsdb(esSeleccion ? equipo[5] : equipo[2], obtenerJson);
    if (esSeleccion) partidos = enEspanol(partidos, equipos || [equipo]);
    if (partidos.length) return { partidos, fuente: "TheSportsDB" };
  } catch (e) {
    error = error || e;
  }
  if (contenido === undefined) contenido = copia ? await copia() : null;
  const partidos = partidosEquipoCopia(equipo, contenido);
  if (partidos !== null) return { partidos, fuente: fuente(contenido.actualizado).slice("Fuente: ".length, -1) };
  if (error) throw error;
  return { partidos: [], fuente: "TheSportsDB" };
}

// --------------------------------------------------------------- respuestas

function textoPartido(p) {
  // Antes de empezar ESPN manda marcador 0: no se muestra
  if (p.estado === "pre" || p.golesLocal === null) return `${p.local} vs ${p.visita}`;
  return `${p.local} ${p.golesLocal}-${p.golesVisita} ${p.visita}`;
}

function ganador(p) {
  const gl = Number(p.golesLocal), gv = Number(p.golesVisita);
  if (p.golesLocal === null || Number.isNaN(gl) || Number.isNaN(gv)) return "";
  if (gl === gv) return "empate";
  return `ganó ${gl > gv ? p.local : p.visita}`;
}

export function enlaceTabla(liga) {
  if (LIGAS[liga].deporte === "soccer") return `https://www.espn.com/soccer/standings/_/league/${liga}`;
  return `https://www.espn.com/${liga}/standings`;
}

function enlaceEquipo([liga, id]) {
  if (LIGAS[liga].deporte === "soccer") return `https://www.espn.com/soccer/team/_/id/${id}`;
  return `https://www.espn.com/${liga}/team/_/id/${id}`;
}

async function responderEquipo(equipo, obtenerJson, zona, copia = null, equipos = null) {
  const { partidos, fuente: origen } = await partidosEquipo(equipo, obtenerJson, copia, equipos);
  if (!partidos.length) return { respuesta: `No encontré partidos recientes ni próximos de ${equipo[2]}.`, enlaces: [] };
  const lineas = [`${equipo[2]} (${LIGAS[equipo[0]].nombre}):`];
  const enJuego = partidos.filter((p) => p.estado === "in");
  const jugados = partidos.filter((p) => p.estado === "post");
  const proximos = partidos.filter((p) => p.estado === "pre");
  if (enJuego.length) lineas.push(`En juego ahora: ${textoPartido(enJuego[0])} (${enJuego[0].detalle || "en vivo"}).`);
  if (jugados.length) {
    const p = jugados[jugados.length - 1];
    const g = ganador(p);
    lineas.push(`Último partido (${textoFecha(p.fecha, zona, false)}): ${textoPartido(p)}` + (g ? `, ${g}.` : "."));
  }
  if (proximos.length) lineas.push(`Próximo: ${textoPartido(proximos[0])}, ${textoFecha(proximos[0].fecha, zona)}.`);
  // Las selecciones juegan pocas veces al ano: se dice en vez de callarlo
  else if (equipo[0] === "selecciones") lineas.push("Próximo: todavía no hay partidos anunciados.");
  lineas.push(`Fuente: ${origen}.`);
  return { respuesta: lineas.join("\n"), enlaces: [{ etiqueta: `${equipo[2]} en ESPN`, url: enlaceEquipo(equipo) }] };
}

const estadisticas = (e) => Object.fromEntries((e.stats || []).map((s) => [s.name, s]));

function valor(stats, nombre) {
  const s = stats[nombre] || {};
  if (s.value !== undefined && s.value !== null) return s.value;
  const n = parseFloat(String(s.displayValue ?? "").replace("+", ""));
  return Number.isNaN(n) ? null : n;
}

function nombreGrupo(nombre) {
  for (const [ingles, espanol] of GRUPOS_ES) nombre = nombre.replaceAll(ingles, espanol);
  return nombre;
}

async function responderTabla(liga, obtenerJson, resaltar = null, copia = null) {
  const info = LIGAS[liga];
  const enlaces = [{ etiqueta: `Tabla ${de(info)} en ESPN`, url: enlaceTabla(liga) }];
  const { datos, fechaCopia } = await conCopia(`${liga}/tabla`,
    () => obtenerJson(`${ESPN_TABLAS}/${info.deporte}/${liga}/standings`, parametrosLiga(liga)), copia);
  const grupos = datos.children || [datos];
  const lineas = [`Tabla ${de(info)}:`];
  let resaltada = null;
  // Se recorren todos los grupos (para hallar al equipo), pero solo se muestran los primeros
  for (const [numero, grupo] of grupos.entries()) {
    const mostrar = numero < GRUPOS_TABLA;
    let entradas = (grupo.standings || {}).entries || [];
    if (!entradas.length) continue;
    const orden = (e) => {
      const st = estadisticas(e);
      const puesto = valor(st, "rank") || valor(st, "playoffSeed");
      return [puesto ?? 999, -(valor(st, "winPercent") || 0)];
    };
    entradas = [...entradas].sort((a, b) => {
      const [x, y] = [orden(a), orden(b)];
      return x[0] - y[0] || x[1] - y[1];
    });
    const grupoEs = grupos.length > 1 ? nombreGrupo(grupo.name || "") : "";
    if (grupoEs && mostrar) lineas.push(`${grupoEs}:`);
    entradas.forEach((e, indice) => {
      const i = indice + 1;
      const st = estadisticas(e);
      const nombre = e.team.displayName;
      const fila = info.deporte === "soccer"
        ? `${i}. ${nombre}, ${Math.trunc(valor(st, "points") || 0)} pts (${Math.trunc(valor(st, "gamesPlayed") || 0)} PJ)`
        : `${i}. ${nombre}, ${Math.trunc(valor(st, "wins") || 0)}-${Math.trunc(valor(st, "losses") || 0)}`;
      if (resaltar && nombre === resaltar) resaltada = [i, fila, grupoEs, mostrar];
      if (i <= FILAS_TABLA && mostrar) lineas.push(fila);
    });
  }
  if (lineas.length === 1) {
    return { respuesta: `No encontré la tabla ${de(info)} ahora (puede estar fuera de temporada).`, enlaces };
  }
  if (resaltar) {
    if (resaltada) {
      const [puesto, fila, grupoEs, mostrado] = resaltada;
      lineas.splice(1, 0, `${resaltar} va en el puesto ${puesto}` + (grupoEs ? ` (${grupoEs}).` : "."));
      if (puesto > FILAS_TABLA || !mostrado) lineas.push(`... ${fila}`);
    } else {
      lineas.splice(1, 0, `${resaltar} no aparece en esta tabla.`);
    }
  }
  lineas.push(fuente(fechaCopia));
  return { respuesta: lineas.join("\n"), enlaces };
}

async function responderJornada(liga, obtenerJson, zona, copia = null) {
  const info = LIGAS[liga];
  const enlaces = [{ etiqueta: `Tabla ${de(info)} en ESPN`, url: enlaceTabla(liga) }];
  const { datos, fechaCopia } = await conCopia(`${liga}/jornada`,
    () => obtenerJson(`${ESPN}/${info.deporte}/${liga}/scoreboard`, parametrosLiga(liga)), copia);
  const eventos = datos.events || [];
  if (!eventos.length) return { respuesta: `No hay partidos ${de(info)} en esta jornada.`, enlaces };
  const partidos = eventos.map(partidoEspn).sort(porFecha);
  const lineas = [`Partidos ${de(info)}:`];
  for (const p of partidos.slice(0, PARTIDOS_JORNADA)) {
    if (p.estado === "post") lineas.push(`- ${textoPartido(p)} (final)`);
    else if (p.estado === "in") lineas.push(`- ${textoPartido(p)} (${p.detalle || "en vivo"})`);
    else lineas.push(`- ${textoPartido(p)}, ${textoFecha(p.fecha, zona)}`);
  }
  lineas.push(fuente(fechaCopia));
  return { respuesta: lineas.join("\n"), enlaces };
}

// Numero de liga de ESPN (viene en el "uid" de cada partido) -> clave de LIGAS
const IDS_ESPN = {"740": "esp.1", "700": "eng.1", "730": "ita.1", "720": "ger.1", "710": "fra.1", "660": "ecu.1", "650": "col.1", "745": "arg.1", "760": "mex.1", 
  "630": "bra.1", "670": "per.1", "640": "chi.1", "715": "por.1", "725": "ned.1", "770": "usa.1", "775": "uefa.champions", "783": "conmebol.libertadores", "606": "fifa.world"};
const PARTIDOS_DIA = 15;
// "partidos de hoy", "quien gano ayer": frases que no nombran equipo ni liga
const PALABRAS_DIA = new Set(["ganaron", "gano", "juega", "juegan", "marcadores", "partido", "partidos", "resultados"]);
const RELLENO_DIA = new Set(["a", "anoche", "ayer", "como", "cuales", "dame", "de", "del", "dime", "el", "en", "favor", "fueron", "futbol", "ganaron", "gano", "hay", "hora", "hoy", 
  "hubo", "juega", "juegan", "juegos", "la", "las", "los", "manana", "marcadores", "noche", "orbi", "oye", "para", "partido", "partidos", "pasado", 
  "por", "que", "quedaron", "quien", "quienes", "resultados", "son", "tarde", "ver", "vivo"]);
const GOLEADORES = new Set(["goleador", "goleadora", "goleadores", "maximo artillero", "pichichi"]);

/** Desfase en dias (-1 ayer, 0 hoy, 1 manana) si se piden los partidos de un dia; si no, null. */
export function pideDia(texto) {
  const palabras = normalizar(texto).split(" ").filter(Boolean);
  const hay = (...lista) => lista.some((p) => palabras.includes(p));
  if (!palabras.some((p) => PALABRAS_DIA.has(p)) || palabras.some((p) => !RELLENO_DIA.has(p))) return null;
  if (hay("ayer", "anoche")) return -1;
  if (hay("manana")) return hay("pasado") ? 2 : 1;
  // Sin dia, solo en plural: "partidos" son los de hoy, pero "quien gano" no dice que partido
  return hay("hoy", "partidos", "resultados", "marcadores", "juegan") ? 0 : null;
}

/** Los partidos de futbol de un dia en las ligas conocidas, agrupados por liga. */
async function responderDia(desfase, obtenerJson, zona, copia = null, hoy = new Date()) {
  // "AAAA-MM-DD" en la zona pedida (la del navegador si no hay)
  const fechaEn = (f) => new Intl.DateTimeFormat("en-CA", { timeZone: zona, year: "numeric", month: "2-digit",
    day: "2-digit" }).format(f);
  const [a0, m0, d0] = fechaEn(hoy).split("-").map(Number);
  const dia = new Date(Date.UTC(a0, m0 - 1, d0 + desfase)).toISOString().slice(0, 10);
  const [a, m, d] = dia.split("-").map(Number);
  const cuando = { "-1": "ayer", 0: "hoy", 1: "mañana", 2: "pasado mañana" }[desfase];
  const titulo = `${cuando} (${DIAS[(new Date(Date.UTC(a, m - 1, d)).getUTCDay() + 6) % 7]} ${d} ${MESES[m - 1]})`;
  const compacta = dia.replaceAll("-", "");
  let fechaCopia = null;
  const porLiga = {};
  try {
    const datos = await obtenerJson(`${ESPN}/soccer/all/scoreboard`, { dates: compacta, limit: 300 });
    for (const evento of datos.events) {
      const liga = IDS_ESPN[(evento.uid || "").match(/~l:(\d+)/)?.[1]];
      if (liga) (porLiga[liga] ??= []).push(partidoEspn(evento));
    }
  } catch (error) {
    // Sin ESPN: lo que haya de ese dia en la copia diaria de las jornadas
    const contenido = copia ? await copia() : null;
    if (!contenido) throw error;
    fechaCopia = contenido.actualizado;
    const conocidas = new Set(Object.values(IDS_ESPN));
    for (const [clave, jornada] of Object.entries(contenido.ligas || {})) {
      const [liga, tipo] = clave.split("/");
      if (tipo !== "jornada" || !conocidas.has(liga)) continue;
      const delDia = (jornada.events || []).map(partidoEspn).filter((p) => fechaEn(p.fecha) === dia);
      if (delDia.length) porLiga[liga] = delDia;
    }
  }
  const enlaces = [{ etiqueta: "Todos los partidos en ESPN", url: `https://www.espn.com/soccer/scoreboard/_/date/${compacta}` }];
  const total = Object.values(porLiga).reduce((n, p) => n + p.length, 0);
  if (!total) return { respuesta: `No encontré partidos de fútbol para ${titulo} en las ligas que conozco.`, enlaces };
  const lineas = [`Partidos de fútbol de ${titulo}:`];
  let mostrados = 0;
  for (const liga of Object.keys(LIGAS)) {
    const partidos = (porLiga[liga] || []).sort(porFecha).slice(0, PARTIDOS_DIA - mostrados);
    if (!partidos.length) continue;
    lineas.push(`${LIGAS[liga].nombre}:`);
    mostrados += partidos.length;
    for (const p of partidos) {
      const estado = { post: " (final)", in: ` (${p.detalle || "en vivo"})` }[p.estado] ?? `, ${textoFecha(p.fecha, zona)}`;
      lineas.push(`- ${textoPartido(p)}${estado}`);
    }
  }
  if (total > mostrados) lineas.push(`Y ${total - mostrados} más en ESPN.`);
  lineas.push(fuente(fechaCopia));
  return { respuesta: lineas.join("\n"), enlaces };
}

/** "la seleccion" es la del pais de la persona; en Ecuador, "liga" es Liga de Quito. */
function equipoLocal(palabras, equipos, pais) {
  if ([...palabras].some((p) => PALABRAS_SELECCION.has(p))) {
    return equipos.find((e) => e[0] === "selecciones" && normalizar(e[2]) === pais) ?? null;
  }
  if (pais === "ecuador" && palabras.has("liga")) {
    return equipos.find((e) => e[0] === "ecu.1" && e[2] === "Liga de Quito") ?? null;
  }
  return null;
}

/** Devuelve {respuesta, enlaces: [{etiqueta, url}]}. pais: el de la persona ("ecuador"). */
export async function responder(texto, { obtenerJson = clima.obtenerJsonHttp, equipos = cargarEquipos, zona,
  copia = cargarCopia, pais = null, hoy } = {}) {
  const lista = typeof equipos === "function" ? await equipos() : equipos;
  const palabras = new Set(normalizar(texto).split(" "));
  // Solo hay resultados recientes y proximos: un ano pasado no se contesta con datos de hoy
  const anioActual = new Date().getFullYear();
  if ([...palabras].some((p) => /^\d+$/.test(p) && Number(p) >= 1900 && Number(p) < anioActual)) {
    return { respuesta: HISTORIAL, enlaces: [] };
  }
  let equipo = buscarEquipo(texto, lista);
  const liga = buscarLiga(texto);
  if (!equipo && !liga) equipo = equipoLocal(palabras, lista, pais);
  if (liga && [...palabras].some((p) => GOLEADORES.has(p)) && LIGAS[liga].deporte === "soccer") {
    return { respuesta: `No tengo la tabla de goleadores ${de(LIGAS[liga])}, pero ESPN la publica aquí:`,
      enlaces: [{ etiqueta: `Goleadores ${de(LIGAS[liga])} en ESPN`,
        url: `https://www.espn.com/soccer/stats/_/league/${liga}` }] };
  }
  if ([...palabras].some((p) => PALABRAS_TABLA.has(p))) {
    if (liga) return responderTabla(liga, obtenerJson, null, copia);
    if (equipo && equipo[0] !== "selecciones") return responderTabla(equipo[0], obtenerJson, equipo[2], copia);
  }
  if (equipo) return responderEquipo(equipo, obtenerJson, zona, copia, lista);
  if (liga) return responderJornada(liga, obtenerJson, zona, copia);
  const desfase = pideDia(texto);
  if (desfase !== null) return responderDia(desfase, obtenerJson, zona, copia, hoy);
  return { respuesta: AYUDA, enlaces: [] };
}
