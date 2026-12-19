// Copia en JavaScript de src/extraer.py: lugar y dia de una frase.
// tests/test_paridad.py comprueba que da lo mismo que la version de Python.

import { normalizar } from "./features.js";

const PREPOSICIONES = new Set(["en", "de", "del", "para", "por", "a"]);

// Palabras que terminan el nombre del lugar (si no vienen con mayuscula)
const CORTES = new Set([
  "hoy", "manana", "pasado", "ahora", "ahorita", "mismo", "esta", "este",
  "estos", "el", "la", "los", "las", "un", "una", "proxima", "proximo",
  "proximos", "siguientes", "fin", "favor", "porfa", "durante", "y", "o",
  "que", "como", "cual", "cuanto", "cuando", "donde", "hace", "hay", "va",
  "estara", "llueve", "lloviendo", "habra", "hara", "noche", "tarde",
  "lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo",
  "semana", "dias", "ahi", "alla", "aqui",
]);

// Palabras que nunca son lugar aunque vayan tras una preposicion
const NO_LUGAR = new Set(["clima", "tiempo", "temperatura", "pronostico", "prevision",
  "viajar", "ir", "verdad", "nuevo", "grados"]);

const DIAS_SEMANA = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"];

// Expresiones que piden el clima de donde esta el usuario (normalizadas)
const EXPRESIONES_UBICACION = ["aqui", "aca", "por aqui", "por aca", "mi ubicacion", "donde estoy",
  "mi zona", "mi ciudad", "mi localidad"];

/** true si la frase pide el clima de donde esta el usuario ("clima aqui"). */
export function pideUbicacion(texto) {
  const t = " " + normalizar(texto) + " ";
  return EXPRESIONES_UBICACION.some((e) => t.includes(` ${e} `));
}

// Igual que str.isupper() de Python sobre la primera letra
function esMayuscula(palabra) {
  const c = palabra.slice(0, 1);
  return c !== "" && c === c.toUpperCase() && c !== c.toLowerCase();
}

function esCorte(original, normalizada) {
  if (PREPOSICIONES.has(normalizada) || NO_LUGAR.has(normalizada)) return true;
  return CORTES.has(normalizada) && !esMayuscula(original);
}

/** Nombre del lugar tal como lo escribio el usuario, o null. */
export function extraerLugar(texto) {
  const originales = texto.replace(/[¿?¡!.,;:"]/g, " ").split(/\s+/).filter(Boolean);
  const normalizadas = originales.map(normalizar);
  const candidatos = [];

  let i = 0;
  while (i < originales.length) {
    if (!PREPOSICIONES.has(normalizadas[i])) { i++; continue; }
    const partes = [];
    let j = i + 1;
    while (j < originales.length) {
      const orig = originales[j], norm = normalizadas[j];
      const siguiente = j + 1 < originales.length ? originales[j + 1] : "";
      // "de" dentro del nombre: "Rio de Janeiro", "Ciudad de Mexico"
      if (norm === "de" && partes.length && esMayuscula(siguiente)) {
        partes.push(orig); j++; continue;
      }
      if (esCorte(orig, norm)) break;
      // Si el nombre empezo con mayuscula, una minuscula lo termina
      if (partes.length && esMayuscula(partes[0]) && !esMayuscula(orig)) break;
      partes.push(orig);
      j++;
    }
    if (partes.length) candidatos.push(partes.join(" "));
    i = Math.max(j, i + 1);
  }

  if (!candidatos.length) return null;
  const conMayuscula = candidatos.filter(esMayuscula);
  const elegidos = conMayuscula.length ? conMayuscula : candidatos;
  return elegidos[elegidos.length - 1];
}

/**
 * Dias desde hoy que pide la frase (0 si no dice nada).
 * -1 = resumen de 7 dias ("esta semana", "proximos dias").
 */
export function extraerDia(texto, hoy = new Date()) {
  // getDay() empieza en domingo; se pasa a lunes = 0 como en Python
  const diaHoy = (hoy.getDay() + 6) % 7;
  const t = " " + normalizar(texto) + " ";
  if (t.includes(" pasado manana ")) return 2;
  if (t.includes(" fin de semana ")) return (5 - diaHoy + 7) % 7;
  if (["semana", "proximos dias", "siguientes dias", "extendido"].some((p) => t.includes(` ${p} `))) {
    return -1;
  }
  for (let indice = 0; indice < DIAS_SEMANA.length; indice++) {
    // "el sabado" dicho un sabado se entiende como hoy (0)
    if (t.includes(` ${DIAS_SEMANA[indice]} `)) return (indice - diaHoy + 7) % 7;
  }
  if (t.includes(" manana ")) return 1;
  return 0;
}
