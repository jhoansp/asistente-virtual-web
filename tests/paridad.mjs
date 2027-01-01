// Lado JavaScript de tests/test_paridad.py.
// Lee {frases, hoy} por stdin y escribe, por cada frase, sus rasgos, lugar y dia.

import { normalizar, rasgos } from "../web/features.js";
import { extraerDia, extraerLugar, extraerRuta, pideUbicacion } from "../web/extraer.js";
import { extraerTitulo } from "../web/anime.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const { frases, hoy } = JSON.parse(entrada);

// Fecha local a partir de "AAAA-MM-DD" (sin desfase de zona horaria)
const [a, m, d] = hoy.split("-").map(Number);
const fechaHoy = new Date(a, m - 1, d);

const salida = frases.map((f) => ({
  normalizada: normalizar(f),
  rasgos: [...rasgos(normalizar(f))].sort(),
  lugar: extraerLugar(f),
  dia: extraerDia(f, fechaHoy),
  ubicacion: pideUbicacion(f),
  ruta: extraerRuta(f),
  titulo: extraerTitulo(f),
}));
process.stdout.write(JSON.stringify(salida));
