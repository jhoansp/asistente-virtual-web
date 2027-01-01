// Lado JavaScript de la paridad de contabilidad (tests/test_paridad.py).
// Lee una lista de frases por stdin y escribe la respuesta de cada una.

import { responder } from "../web/contabilidad.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
process.stdout.write(JSON.stringify(JSON.parse(entrada).map(responder)));
