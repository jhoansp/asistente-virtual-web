// Copia en JavaScript de src/extraer.py: lugar, dia y ruta de una frase.
// tests/test_paridad.py comprueba que da lo mismo que la version de Python.

import { normalizar } from "./features.js";

const PREPOSICIONES = new Set(["en", "de", "del", "para", "por", "a"]);

// Articulos que se saltan entre la preposicion y el nombre
const ARTICULOS = new Set(["el", "la", "los", "las"]);

// Para rutas: que marca el origen y que el destino ("de Quito a Madrid")
const MARCAS_ORIGEN = new Set(["de", "del", "desde", "en"]);
const MARCAS_DESTINO = new Set(["a", "al", "hasta", "hacia", "para"]);
// Preposiciones de ruta que tambien terminan un nombre ("de quito hasta lima")
const PREPOSICIONES_RUTA = new Set(["desde", "hasta", "hacia", "al"]);

// Palabras que terminan el nombre del lugar (si no vienen con mayuscula)
const CORTES = new Set([
  "hoy", "manana", "pasado", "ahora", "ahorita", "mismo", "esta", "este",
  "estos", "el", "la", "los", "las", "un", "una", "proxima", "proximo",
  "proximos", "siguientes", "fin", "favor", "porfa", "durante", "y", "o",
  "que", "como", "cual", "cuanto", "cuando", "donde", "hace", "hay", "va",
  "estara", "llueve", "lloviendo", "habra", "hara", "noche", "tarde",
  "lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo",
  "semana", "dias", "ahi", "alla", "aqui", "cerca", "cercano", "cercana",
]);

// Palabras que nunca son lugar aunque vayan tras una preposicion
const NO_LUGAR = new Set(["clima", "tiempo", "temperatura", "pronostico", "prevision",
  "viajar", "ir", "verdad", "nuevo", "grados",
  // Medios de transporte: "paradas de bus" no es un viaje desde "bus"
  "vuelo", "vuelos", "avion", "taxi", "taxis", "uber", "bus", "buses",
  "metro", "tren", "trenes", "tranvia", "transporte", "parada", "paradas",
  "estacion", "estaciones", "ida", "vuelta", "precio", "pasaje", "pasajes", "trole", "trolebus", "ecovia", "metrovia", "metrobus"]);

// Palabras que no son lugar cuando van en minuscula; con mayuscula si pueden
// serlo ("Playa del Carmen", la estacion "Sol" de Madrid)
const GENERICAS = new Set([
  // Verbos que siguen a "a" ("me voy a mojar", "para pedir taxi")
  "mojar", "mojarme", "salir", "llover", "granizar", "nevar", "comer", "trabajar", "estudiar",
  "correr", "caminar", "pedir", "usar", "ponerme", "vestir", "vestirme", "volar", "llegar",
  "dormir", "jugar", "pasear", "hacer",
  // Lugares genericos: no son una ciudad ("a casa", "a la playa")
  "casa", "playa", "montana", "trabajo", "oficina", "universidad", "colegio", "escuela",
  "fiesta", "boda", "cine", "parque", "gimnasio", "calle",
  // Palabras del clima y de otros temas ("para el frio de Ambato")
  "frio", "calor", "lluvia", "sol", "viento", "nieve", "humedad", "granizo", "sombrilla",
  "paraguas", "impermeable", "abrigo", "ropa", "chaqueta", "codigo", "app", "aplicacion"]);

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
  if (PREPOSICIONES.has(normalizada) || PREPOSICIONES_RUTA.has(normalizada) ||
      NO_LUGAR.has(normalizada)) return true;
  return (CORTES.has(normalizada) || GENERICAS.has(normalizada)) && !esMayuscula(original);
}

/**
 * Lista de [marca, nombre] con cada nombre que sigue a una de las marcas.
 * Un nombre ya leido no se vuelve a mirar: en "a Ciudad de Mexico" el "de"
 * es parte del nombre y no marca otro candidato.
 */
function candidatos(texto, marcas) {
  const originales = texto.replace(/[¿?¡!.,;:"]/g, " ").split(/\s+/).filter(Boolean);
  const normalizadas = originales.map(normalizar);
  const lista = [];

  let i = 0;
  while (i < originales.length) {
    if (!marcas.has(normalizadas[i])) { i++; continue; }
    const partes = [];
    let j = i + 1;
    while (j < originales.length) {
      const orig = originales[j], norm = normalizadas[j];
      const siguiente = j + 1 < originales.length ? originales[j + 1] : "";
      // "de"/"del" dentro del nombre: "Rio de Janeiro", "Playa del Carmen" (no "aeropuerto de Quito")
      if ((norm === "de" || norm === "del") && partes.length && esMayuscula(partes[0]) && esMayuscula(siguiente)) {
        partes.push(orig); j++; continue;
      }
      // Articulo justo tras la preposicion: "a la Ciudad de Mexico"
      if (!partes.length && ARTICULOS.has(norm) && !esMayuscula(orig)) { j++; continue; }
      if (esCorte(orig, norm)) break;
      // Si el nombre empezo con mayuscula, una minuscula lo termina
      if (partes.length && esMayuscula(partes[0]) && !esMayuscula(orig)) break;
      partes.push(orig);
      j++;
    }
    if (partes.length) lista.push([normalizadas[i], partes.join(" ")]);
    i = Math.max(j, i + 1);
  }
  return lista;
}

/** El ultimo nombre, prefiriendo los que empiezan con mayuscula. */
function elegir(nombres) {
  if (!nombres.length) return null;
  const conMayuscula = nombres.filter(esMayuscula);
  const elegidos = conMayuscula.length ? conMayuscula : nombres;
  return elegidos[elegidos.length - 1];
}

/** Nombre del lugar tal como lo escribio el usuario, o null. */
export function extraerLugar(texto) {
  return elegir(candidatos(texto, PREPOSICIONES).map(([, nombre]) => nombre)) || mayusculasAlFinal(texto);
}

/**
 * Sin preposicion ("cuantos grados marca Quito"): las palabras con mayuscula
 * del final, si no son la primera palabra de la frase ni el nombre del asistente.
 */
function mayusculasAlFinal(texto) {
  const palabras = texto.replace(/[¿?¡!.,;:"]/g, " ").split(/\s+/).filter(Boolean);
  const partes = [];
  for (let i = palabras.length - 1; i > 0; i--) {
    const norm = normalizar(palabras[i]);
    if (!esMayuscula(palabras[i]) || CORTES.has(norm) || norm === "orbi") break;
    partes.unshift(palabras[i]);
  }
  return partes.join(" ") || null;
}

/**
 * {origen, destino} de un viaje; cualquiera puede ser null.
 * "aqui" o "mi ubicacion" no cuentan como nombre: eso lo revisa pideUbicacion.
 */
export function extraerRuta(texto) {
  const marcas = new Set([...MARCAS_ORIGEN, ...MARCAS_DESTINO]);
  const lista = candidatos(texto, marcas)
    .filter(([, n]) => !EXPRESIONES_UBICACION.includes(normalizar(n)));
  return {
    origen: elegir(lista.filter(([m]) => MARCAS_ORIGEN.has(m)).map(([, n]) => n)),
    destino: elegir(lista.filter(([m]) => MARCAS_DESTINO.has(m)).map(([, n]) => n)),
  };
}

/**
 * Dias desde hoy que pide la frase (0 si no dice nada).
 * -1 = resumen de 7 dias ("esta semana", "proximos dias").
 */
export function extraerDia(texto, hoy = new Date()) {
  // getDay() empieza en domingo; se pasa a lunes = 0 como en Python
  const diaHoy = (hoy.getDay() + 6) % 7;
  // "Santo Domingo" es un lugar, no el dia domingo
  const t = (" " + normalizar(texto) + " ").replace(" santo domingo ", " santo_domingo ");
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

// ---------------- Destinos dentro de la ciudad (como en src/extraer.py) ----------------
// "quiero llegar al mercado de la Ofelia", "taxi al parque la Carolina": el destino
// es todo lo que sigue a "a/al/hasta/hacia" hasta una palabra que ya no es parte del nombre.
const MARCAS_IR = new Set(["a", "al", "hasta", "hacia"]);
// Verbos tras "a" que no son destino ("ayudame a llegar al ...")
const VERBOS_TRAS_A = new Set(["llegar", "ir", "irme", "ver", "buscar", "encontrar", "pedir", "comprar", "saber",
  "conocer"]);
// Palabras que terminan el destino
const FIN_DESTINO = new Set(["desde", "dame", "dime", "damelo", "por", "porfa", "porfis", "porfavor", "favor", "con",
  "y", "que", "como", "ahora", "hoy", "manana", "rapido", "urgente", "en", "gracias", "ya", "ahorita", "para", "pls",
  "please", "o", "mas", "cuanto", "cuesta", "cobra", "sale"]);
// Primeras palabras de un sitio de la ciudad (no una ciudad): se busca cerca del usuario
const SITIOS_LOCALES = new Set(["parque", "mercado", "centro", "hospital", "clinica", "universidad", "colegio",
  "escuela", "estadio", "museo", "iglesia", "basilica", "catedral", "terminal", "plaza", "hotel", "restaurante",
  "mall", "calle", "avenida", "av", "barrio", "zoologico", "teatro", "banco", "farmacia", "supermercado",
  "gasolinera", "cine", "biblioteca", "embajada", "consulado", "ministerio", "municipio", "edificio", "torre",
  "conjunto", "urbanizacion", "mitad", "mirador", "cerro", "laguna", "volcan", "estacion", "parada", "coliseo",
  "polideportivo", "cementerio", "feria", "casa", "oficina", "aeropuerto", "panecillo", "comisariato", "megamaxi",
  "supermaxi"]);
const ARTICULOS_INICIO = new Set(["el", "la", "los", "las", "un", "una"]);
const ARTICULOS_FIN = new Set([...ARTICULOS_INICIO, "mi", "tu", "de", "del"]);

/** 'quiero llegar al mercado de la ofelia dame ...' -> 'mercado de la ofelia' (o null). */
export function extraerDestino(texto) {
  const originales = texto.replace(/[¿?¡!.,;:"]/g, " ").split(/\s+/).filter(Boolean);
  const normalizadas = originales.map(normalizar);
  for (let i = 0; i < normalizadas.length; i++) {
    if (!MARCAS_IR.has(normalizadas[i]) || i + 1 >= normalizadas.length || VERBOS_TRAS_A.has(normalizadas[i + 1])) continue;
    const partes = [];
    for (let j = i + 1; j < originales.length; j++) {
      if (FIN_DESTINO.has(normalizadas[j]) || MARCAS_IR.has(normalizadas[j])) break;
      partes.push([originales[j], normalizadas[j]]);
    }
    // Sin articulos ni "de" sueltos en las puntas ("a la mitad del mundo" -> "mitad del mundo")
    while (partes.length && ARTICULOS_INICIO.has(partes[0][1])) partes.shift();
    while (partes.length && ARTICULOS_FIN.has(partes[partes.length - 1][1])) partes.pop();
    const nombre = partes.map(([o]) => o).join(" ");
    if (nombre && !EXPRESIONES_UBICACION.includes(normalizar(nombre)) && !NO_LUGAR.has(partes[0][1])) return nombre;
  }
  return null;
}

/** true si el destino es un sitio de la ciudad ('parque la Carolina'), no una ciudad. */
export function esSitioLocal(destino) {
  const palabras = normalizar(destino || "").split(" ").filter(Boolean);
  return palabras.length > 0 && (SITIOS_LOCALES.has(palabras[0]) || ["mi", "tu"].includes(palabras[0]));
}

/** {origen, destino} de un viaje con el destino completo; un origen dentro del destino se descarta. */
export function rutaLocal(texto) {
  let { origen, destino } = extraerRuta(texto);
  const completo = extraerDestino(texto);
  if (completo && (!destino || normalizar(completo).includes(normalizar(destino)))) destino = completo;
  // El origen empieza dentro del nombre del destino: era un "de" del nombre
  if (origen && destino && normalizar(destino).split(" ").includes(normalizar(origen).split(" ")[0])) origen = null;
  return { origen, destino };
}
