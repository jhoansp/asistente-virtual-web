// Lado JavaScript de la paridad de src/wikipedia.py (tests/test_wikipedia.py).
// Lee por stdin {detectar: [textos], seguir: [[resto, anterior]], recortar: [extractos], responder: [[texto, caidos]],
// hoy, red} y escribe lo que devuelve web/. La red falsa usa la misma clave que Python; "caidos" son acciones que fallan.
import * as w from "../web/wikipedia.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const e = JSON.parse(entrada);
const [a, m, d] = e.hoy.split("-").map(Number);

const obtener = (caidos) => async (url, p) => {
  const accion = p.generator ?? p.action;
  if (caidos.includes(accion)) throw new Error("caido");
  return e.red[[accion, p.gsrsearch ?? p.search ?? p.entity ?? p.ids ?? p.titles, p.property ?? ""].join("|")] ?? {};
};

const responder = [];
for (const [texto, caidos] of e.responder) {
  try {
    const r = await w.responder(w.detectar(texto, "ecuador"), { obtenerJson: obtener(caidos), hoy: new Date(a, m - 1, d, 12) });
    responder.push([r.respuesta, r.enlaces.map((x) => [x.etiqueta, x.url])]);
  } catch { responder.push("error"); }
}
process.stdout.write(JSON.stringify({
  detectar: e.detectar.map((t) => w.detectar(t, "ecuador")),
  datos: e.detectar.map((t) => w.detectarDato(t, "ecuador")),
  seguir: e.seguir.map(([r, previa]) => w.seguir(r, previa, "ecuador")),
  recortar: e.recortar.map((t) => w.recortar(t)),
  responder,
}));
