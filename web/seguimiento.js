// Copia en JavaScript de src/seguimiento.py: preguntas de seguimiento
// ("¿y mañana?", "¿y en Lima?", "¿y Emelec?", "¿y la tabla?"). Con el contexto
// de la respuesta anterior se reescribe el seguimiento como pregunta completa.

import { normalizar } from "./corregir.js";
import { extraerLugar, pideUbicacion } from "./extraer.js";

export const CLIMA = new Set(["clima_actual", "pronostico", "paraguas", "ropa"]);
// Pregunta completa por intencion
const PLANTILLAS = {
  clima_actual: (dia, lugar) => `que clima hace${dia}${lugar}`,
  pronostico: (dia, lugar) => `como estara el clima${dia}${lugar}`,
  paraguas: (dia, lugar) => `necesito paraguas${dia}${lugar}`,
  ropa: (dia, lugar) => `que ropa me pongo${dia}${lugar}`,
};
// Expresiones de dia que entiende extraerDia, de la mas larga a la mas corta
const DIA = new RegExp("\\b(pasado manana|(?:este |el )?fin de semana|(?:esta |la )?semana|proximos dias|" +
  "(?:el )?(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)|manana|hoy)\\b");
const PALABRAS_TABLA = new Set(["tabla", "posiciones", "posicion", "clasificacion", "puesto"]);
const MAX_PALABRAS = 6; // un seguimiento es corto; lo largo es una pregunta nueva

/** Clima, pronostico, paraguas y ropa son un mismo tema. */
export const grupo = (intencion) => (CLIMA.has(intencion) ? "clima" : intencion);

/** El dia que pide el texto ('manana', 'el sabado', 'esta semana'...), normalizado, o null. */
export function expresionDia(texto) {
  // "Santo Domingo" es un lugar, no el dia domingo
  const m = normalizar(texto).replaceAll("santo domingo", "santo_domingo").match(DIA);
  return m ? m[1] : null;
}

/** Lo que se recuerda de una pregunta ya respondida (o null si su tema no tiene seguimiento). */
export function contextoDe(texto, intencion) {
  if (CLIMA.has(intencion)) {
    // "aqui" se recuerda como tal: el seguimiento vuelve a usar la ubicacion
    const lugar = pideUbicacion(texto) ? "aqui" : extraerLugar(texto);
    return { intencion, texto, lugar, dia: expresionDia(texto) };
  }
  if (["deportes", "bolsa", "compras", "anime"].includes(intencion)) return { intencion, texto };
  return null;
}

const limpiar = (p) => p.replace(/^[¿?¡!.,;:]+|[¿?¡!.,;:]+$/g, "");

/** '¿y en Lima?' -> 'en Lima': sin la 'y' del inicio ni signos. */
export function sinArranque(texto) {
  const piezas = texto.split(/\s+/).map(limpiar).filter(Boolean);
  if (piezas.length && ["y", "e"].includes(normalizar(piezas[0]))) piezas.shift();
  return piezas.join(" ");
}

const palabrasDe = (texto) => normalizar(texto).split(" ").filter(Boolean);

/** 'mañana', 'el sabado', 'en Lima', 'aqui': seguimientos que solo pueden ser de clima. */
export function soloDiaOLugar(texto) {
  const palabras = palabrasDe(sinArranque(texto));
  if (!palabras.length) return false;
  const resto = palabras.join(" ");
  return expresionDia(resto) === resto || (["en", "para"].includes(palabras[0]) && palabras.length <= 4) ||
    (palabras.length <= 3 && pideUbicacion(resto));
}

/** Empieza con 'y' ('¿y mañana?') o es muy corto y solo dice un dia o 'en/para ...'. */
export function esSeguimiento(texto) {
  const palabras = palabrasDe(texto);
  if (!palabras.length || palabras.length > MAX_PALABRAS) return false;
  if (palabras[0] === "y" && palabras.length > 1) return true;
  const resto = palabras.join(" ");
  return palabras.length <= 3 && (["en", "para"].includes(palabras[0]) || expresionDia(resto) === resto);
}

/**
 * La pregunta completa para un seguimiento, o null si no se puede completar.
 * Los buscadores (de deportes, bolsa y compras) se pasan como funciones del texto.
 */
export function resolver(texto, contexto, { buscarEquipo, buscarLiga, buscarActivo, producto,
  intencionNueva = null } = {}) {
  const resto = sinArranque(texto);
  if (!resto || !contexto) return null;
  let intencion = contexto.intencion;
  if (CLIMA.has(intencion)) {
    const dia = expresionDia(resto);
    const aqui = pideUbicacion(resto);
    // Lugar nuevo: "en Lima", "para Cuenca" o solo "Lima"
    const palabras = palabrasDe(resto);
    let lugar = null;
    if (!aqui && ["en", "para", "de"].includes(palabras[0])) {
      lugar = extraerLugar("clima " + resto);
    } else if (!aqui) {
      // Solo el nombre ("y Lima"): solo en seguimientos cortos, sin contar el dia
      const sinDia = dia ? normalizar(resto).replace(dia, "").split(" ").filter(Boolean) : palabras;
      lugar = sinDia.length <= 3 ? extraerLugar("clima en " + resto) : null;
    }
    if (!dia && !lugar && !aqui) {
      if (!CLIMA.has(intencionNueva) || intencionNueva === intencion) return null;
      intencion = intencionNueva; // otro consejo del clima, mismo lugar y dia
    }
    // Un dia distinto de hoy es pronostico; "hoy" vuelve al clima de ahora
    if (intencion === "clima_actual" && dia && dia !== "hoy") intencion = "pronostico";
    else if (intencion === "pronostico" && dia === "hoy") intencion = "clima_actual";
    const lugarFinal = aqui ? "aqui" : (lugar || contexto.lugar);
    // Cambiar de lugar conserva el dia
    const diaFinal = dia || contexto.dia;
    return PLANTILLAS[intencion](diaFinal ? ` ${diaFinal}` : "",
      lugarFinal ? (lugarFinal === "aqui" ? " aqui" : ` en ${lugarFinal}`) : "");
  }
  const palabras = new Set(palabrasDe(resto));
  if (intencion === "deportes") {
    if ((buscarEquipo && buscarEquipo(resto)) || (buscarLiga && buscarLiga(resto))) return `cuando juega ${resto}`;
    if ([...palabras].some((p) => PALABRAS_TABLA.has(p))) return `tabla de posiciones ${sinArranque(contexto.texto)}`;
    return null;
  }
  if (intencion === "bolsa" && buscarActivo && buscarActivo(resto)) return `como va ${resto}`;
  if (intencion === "compras" && producto && producto(resto)) return `cuanto cuesta ${resto}`;
  if (intencion === "anime" && palabras.size <= 4) return `de que trata ${resto}`;
  return null;
}
