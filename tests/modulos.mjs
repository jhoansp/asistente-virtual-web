// Lado JavaScript de la paridad de deportes, bolsa y compras (tests/test_paridad.py).
// Lee por stdin {modulo, frases, respuestas, datos, pais, zona} y escribe, por
// frase, {respuesta, enlaces: [[etiqueta, url]]}. La red es falsa: cada URL
// (con sus parametros) se responde con lo grabado en "respuestas"; una entrada
// {"__error": "..."} simula que la fuente fallo.

import fs from "node:fs";
import * as deportes from "../web/deportes.js";
import * as bolsa from "../web/bolsa.js";
import * as compras from "../web/compras.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const { modulo, frases, respuestas = {}, datos, pais, zona, copia = null } = JSON.parse(entrada);

async function obtenerJson(url, parametros) {
  const clave = url + "?" + new URLSearchParams(parametros).toString();
  const r = respuestas[clave];
  if (r === undefined) throw new Error("sin respuesta grabada: " + clave);
  if (r.__error) throw new Error(r.__error);
  return r;
}

const equipos = JSON.parse(fs.readFileSync(new URL("../web/datos/equipos.json", import.meta.url), "utf8"));
const salida = [];
for (const frase of frases) {
  let r;
  if (modulo === "deportes") r = await deportes.responder(frase, { obtenerJson, equipos, zona, copia: async () => copia });
  else if (modulo === "bolsa") r = await bolsa.responder(frase, { obtenerJson, datos });
  else r = compras.responder(frase, pais);
  salida.push({ respuesta: r.respuesta, enlaces: r.enlaces.map((e) => [e.etiqueta, e.url]) });
}
process.stdout.write(JSON.stringify(salida));
