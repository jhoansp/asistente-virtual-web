// Lado JavaScript de la paridad de src/utilidades.py (tests/test_utilidades.py).
// Lee por stdin {detectar: [[texto, hoy, pais]], seguir: [[resto, tema]], responder: [[intencion, datos]],
// dias, anime, hoy, ahora, zona, red, copia} y escribe lo que devuelve web/ para cada entrada. Red falsa: cada
// URL (sin parametros, o con "?clave=valor" de los que distinguen) tiene su respuesta; lo que falta falla.
import * as u from "../web/utilidades.js";
import * as deportes from "../web/deportes.js";
import * as anime from "../web/anime.js";
import { extraerFecha } from "../web/extraer.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const e = JSON.parse(entrada);
const fecha = (t) => { const [a, m, d] = t.split("-").map(Number); return new Date(a, m - 1, d, 12); };
const iso = (f) => f && `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, "0")}-${String(f.getDate()).padStart(2, "0")}`;

async function obtenerJson(url, p) {
  const r = e.red[`${url}|${p.name ?? p.q ?? p["filter[categories]"] ?? p["filter[text]"] ?? p.dates ?? ""}`];
  if (r === undefined) throw new Error("caido: " + url);
  return r;
}
const QUITO = { nombre: "tu ubicación", pais: "", latitud: -0.18, longitud: -78.47, zona_horaria: "America/Guayaquil" };
const opciones = { obtenerJson, hoy: fecha(e.hoy), ahora: new Date(e.ahora), zona: e.zona,
  obtenerUbicacion: async () => QUITO, pais: "ecuador", copia: async () => e.copia };
const pares = (r) => [r.respuesta, r.enlaces.map((x) => [x.etiqueta, x.url])];

const respuestas = [];
for (const [intencion, datos] of e.responder) respuestas.push(pares(await u.responder(intencion, datos, opciones)));
const dias = [];
for (const [texto, copia] of e.dias) {
  dias.push(pares(await deportes.responder(texto, { obtenerJson, equipos: [], zona: e.zona, copia: async () => copia,
    pais: "ecuador", hoy: new Date(e.ahora) })));
}
const animes = [];
for (const texto of e.anime) animes.push(pares(await anime.responder(texto, { obtenerJson, hoy: fecha(e.hoy) })));

process.stdout.write(JSON.stringify({
  detectar: e.detectar.map(([t, hoy, pais]) => u.detectar(t, fecha(hoy), pais)),
  forzar: e.detectar.map(([t]) => u.forzar(t)),
  fechas: e.detectar.map(([t, hoy]) => iso(extraerFecha(t, fecha(hoy)))),
  seguir: e.seguir.map(([r, tema]) => u.seguir(r, tema, fecha(e.hoy), "ecuador")),
  seguirDivisas: e.seguirDivisas.map(([r, previa]) => u.seguir(r, "divisas", fecha(e.hoy), "ecuador", previa)),
  pascuas: Array.from({ length: 40 }, (_, i) => iso(u.fechaFestivo("pascua", 2020 + i))),
  respuestas, dias, anime: animes,
}));
