// Lado JavaScript de la paridad del respaldo MET Norway (tests/test_clima_met.py).
// Lee por stdin {lugar, met, unidad} y escribe {actual, dias} calculados con web/clima.js.

import * as clima from "../web/clima.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const { lugar, met, unidad } = JSON.parse(entrada);
const red = async () => met; // red falsa: siempre la respuesta de MET
process.stdout.write(JSON.stringify({
  actual: await clima.climaActualMet(lugar, red, unidad),
  dias: await clima.pronosticoMet(lugar, 7, red, unidad),
}));
