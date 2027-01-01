// Lado JavaScript de la paridad de la correccion (tests/test_corregir.py).
// Lee por stdin {lugares, frases, equipos, atender} y escribe lo que devuelve
// web/corregir.js (y sugerirEquipo de web/deportes.js) para cada entrada.

import fs from "node:fs";
import * as corregir from "../web/corregir.js";
import * as deportes from "../web/deportes.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const { lugares, frases, equipos, atender } = JSON.parse(entrada);

const leer = (ruta) => JSON.parse(fs.readFileSync(new URL(ruta, import.meta.url), "utf8"));
const listaLugares = corregir.prepararLugares(leer("../web/datos/ciudades.json"));
const diccionario = leer("../web/datos/palabras.json");
const conocidas = corregir.palabrasConocidas(leer("../modelo/vocabulario.json"));
const listaEquipos = leer("../web/datos/equipos.json");

process.stdout.write(JSON.stringify({
  lugares: lugares.map((l) => corregir.sugerirLugar(l, listaLugares)),
  frases: frases.map((f) => corregir.corregirFrase(f, conocidas, diccionario)),
  equipos: equipos.map((f) => deportes.sugerirEquipo(f, listaEquipos, conocidas)),
  atender: atender.map(([texto, pendiente]) => corregir.atender(texto, pendiente)),
}));
