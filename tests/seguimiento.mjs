// Lado JavaScript de la paridad de seguimientos (tests/test_seguimiento.py).
// Lee por stdin [[texto, contexto, intencionNueva]] y escribe, por caso,
// {seguimiento, soloDiaOLugar, completa, contexto}.

import fs from "node:fs";
import * as s from "../web/seguimiento.js";
import * as deportes from "../web/deportes.js";
import * as bolsa from "../web/bolsa.js";
import * as compras from "../web/compras.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const casos = JSON.parse(entrada);
const leer = (ruta) => JSON.parse(fs.readFileSync(new URL(ruta, import.meta.url), "utf8"));
const equipos = leer("../web/datos/equipos.json");
const datosBolsa = leer("../web/datos/bolsa.json");

process.stdout.write(JSON.stringify(casos.map(([texto, contexto, intencionNueva]) => ({
  seguimiento: s.esSeguimiento(texto),
  soloDiaOLugar: s.soloDiaOLugar(texto),
  completa: s.resolver(texto, contexto, {
    buscarEquipo: (t) => deportes.buscarEquipo(t, equipos), buscarLiga: deportes.buscarLiga,
    buscarActivo: (t) => bolsa.buscarActivo(t, datosBolsa), producto: compras.extraerProducto, intencionNueva,
  }),
  contexto: s.contextoDe(texto, "pronostico"),
}))));
