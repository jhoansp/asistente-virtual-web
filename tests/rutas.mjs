// Lado JavaScript de la paridad de tests/test_rutas_locales.py: destinos en la ciudad,
// productos con ciudad, pais por zona horaria y nombres de aeropuerto.
import { rutaLocal, esSitioLocal } from "../web/extraer.js";
import * as compras from "../web/compras.js";
import { nombreAeropuerto } from "../web/viajes.js";

let entrada = "";
for await (const trozo of process.stdin) entrada += trozo;
const { rutas, productos, aeropuertos } = JSON.parse(entrada);
process.stdout.write(JSON.stringify({
  rutas: rutas.map((f) => { const r = rutaLocal(f); return [r.origen, r.destino, esSitioLocal(r.destino)]; }),
  productos: productos.map((f) => [compras.extraerProducto(f), compras.responder(f, "espana").respuesta.split("\n")[0]]),
  aeropuertos: aeropuertos.map(nombreAeropuerto),
}));
