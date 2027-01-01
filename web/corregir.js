// Copia en JavaScript de src/corregir.py: corrige errores de escritura
// ("Qutio" -> Quito, "emelek" -> Emelec) con la distancia de edicion. No corrige
// solo: devuelve una sugerencia para preguntar "¿quisiste decir ...?".

/** Minusculas, sin tildes y con espacios simples. */
export function normalizar(texto) {
  return texto.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "")
    .replace(/[^\p{L}\p{N}]/gu, " ").split(/\s+/).filter(Boolean).join(" ");
}

/** Errores que se aceptan segun el largo: mas letras, mas margen (sin pasarse). */
export function maximoErrores(largo) {
  if (largo <= 3) return 0;
  if (largo <= 5) return 1;
  if (largo <= 9) return 2;
  return 3;
}

/**
 * Distancia de edicion con intercambio de letras vecinas (Damerau, version OSA).
 * Devuelve tope + 1 en cuanto se sabe que la distancia supera el tope.
 */
export function distancia(a, b, tope) {
  if (Math.abs(a.length - b.length) > tope) return tope + 1;
  let previa2 = null;
  let previa = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const actual = [i, ...new Array(b.length).fill(0)];
    for (let j = 1; j <= b.length; j++) {
      const costo = a[i - 1] === b[j - 1] ? 0 : 1;
      actual[j] = Math.min(previa[j] + 1, actual[j - 1] + 1, previa[j - 1] + costo);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        actual[j] = Math.min(actual[j], previa2[j - 2] + 1);
      }
    }
    if (Math.min(...actual) > tope) return tope + 1;
    previa2 = previa;
    previa = actual;
  }
  return previa[b.length];
}

/**
 * El candidato mas parecido a 'escrito' (o null).
 * candidatos: [[nombreNormalizado, valor, peso]]. Gana la menor distancia; si
 * empatan, el mayor peso; luego el que va primero en la lista.
 */
export function mejor(escrito, candidatos) {
  const n = normalizar(escrito);
  const tope = maximoErrores(n.length);
  if (tope === 0) return null;
  let elegido = null;
  for (const [nombre, valor, peso] of candidatos) {
    // Filtro rapido: la primera letra casi nunca se escribe mal (salvo letras cambiadas)
    if (nombre.slice(0, 1) !== n.slice(0, 1) && nombre.slice(0, 2) !== n.slice(0, 2).split("").reverse().join("")) continue;
    const d = distancia(n, nombre, tope);
    if (d === 0) return null; // esta bien escrito: no hay nada que corregir
    if (d <= tope && (!elegido || d < elegido.d || (d === elegido.d && peso > elegido.peso))) {
      elegido = { d, peso, valor };
    }
  }
  return elegido ? elegido.valor : null;
}

// ------------------------------------------------------------------ lugares

let lugares = null;

/** [[nombre normalizado, [nombre, pais], peso]] de datos/ciudades.json (se descarga una vez). */
export function cargarLugares(url = "datos/ciudades.json") {
  lugares ??= fetch(url).then((r) => r.json()).then((d) => prepararLugares(d));
  return lugares;
}

export function prepararLugares(datos) {
  return datos.lugares.map(([nombre, i, peso]) => [normalizar(nombre), [nombre, datos.paises[i]], peso]);
}

/** [nombre, pais] del lugar mas parecido a 'escrito', o null. */
export function sugerirLugar(escrito, lista) {
  return mejor(escrito, lista);
}

export function mostrarLugar([nombre, pais]) {
  return nombre === pais ? nombre : `${nombre} (${pais})`;
}

/** El texto con 'escrito' cambiado por 'correcto' (sin importar mayusculas). */
export function reemplazar(texto, escrito, correcto) {
  const i = texto.toLowerCase().indexOf(escrito.toLowerCase());
  if (i < 0) return texto;
  return texto.slice(0, i) + correcto + texto.slice(i + escrito.length);
}

// ------------------------------------------------------------ palabras sueltas

/** Palabras que el clasificador conoce (claves 'w:' del vocabulario). */
export function palabrasConocidas(vocabulario) {
  return new Set(Object.keys(vocabulario).filter((k) => k.startsWith("w:")).map((k) => k.slice(2)));
}

let palabras = null;

/** Diccionario de palabras bien escritas (datos/palabras.json). */
export function cargarPalabras(url = "datos/palabras.json") {
  palabras ??= fetch(url).then((r) => r.json());
  return palabras;
}

const esMayuscula = (t) => t === t.toUpperCase() && t !== t.toLowerCase();

/**
 * La frase con cada palabra desconocida para el clasificador cambiada por la
 * palabra bien escrita mas parecida del diccionario, o null si no cambia nada.
 */
export function corregirFrase(texto, conocidas, diccionario) {
  const candidatos = diccionario.map((p) => [p, p, 0]);
  const todoMayusculas = esMayuscula(texto);
  const piezas = [];
  let cambio = false;
  texto.split(/\s+/).filter(Boolean).forEach((pieza, i) => {
    const n = normalizar(pieza);
    // Una palabra con mayuscula en medio de la frase suele ser un nombre
    const nombrePropio = i > 0 && esMayuscula(pieza.slice(0, 1)) && !todoMayusculas;
    if (n && !conocidas.has(n) && /^\p{L}+$/u.test(n) && !nombrePropio) {
      const arreglo = mejor(n, candidatos);
      if (arreglo) {
        piezas.push(todoMayusculas ? arreglo.toUpperCase() : arreglo);
        cambio = true;
        return;
      }
    }
    piezas.push(pieza);
  });
  return cambio ? piezas.join(" ") : null;
}

// ------------------------------------------------------- respuesta de si / no

const SI = new Set(["si", "sii", "sip", "claro", "eso", "correcto", "exacto", "dale", "ok", "okay", "vale", "afirmativo",
  "por supuesto", "asi es", "eso mismo", "si eso", "si por favor", "si porfa", "si claro", "ese", "esa",
  "si ese", "si esa", "yes", "sep", "aja"]);
const NO = new Set(["no", "nop", "nel", "negativo", "no gracias", "para nada", "tampoco", "nope", "no no"]);
// Palabras que se quitan al inicio de "no, es Quevedo" / "no, quise decir Quevedo"
const ARRANQUE_NO = new Set(["no", "es", "era", "quise", "decir", "perdon", "me", "equivoque", "sino", "en", "de",
  "el", "la", "quiero"]);
export const PREGUNTA_NOMBRE = "Entendido. ¿Cómo se escribe el nombre correcto?";
export const PREGUNTA_FRASE = "Entendido. ¿Me lo puedes decir con otras palabras?";
export const HUECO = "{}"; // marca en la plantilla el lugar de la palabra que se va a corregir

export const esSi = (texto) => SI.has(normalizar(texto));
export const esNo = (texto) => NO.has(normalizar(texto));
const limpiar = (t) => t.replace(/^[\s.,;!?¿¡]+|[\s.,;!?¿¡]+$/g, "");

/**
 * Resuelve la respuesta a un "¿quisiste decir ...?" pendiente (como atender en Python).
 * Devuelve [accion, valor, nuevoPendiente]: ["preguntar", frase, null],
 * ["decir", mensaje, pendiente] o [null, null, null].
 */
export function atender(texto, pendiente) {
  const palabrasTexto = normalizar(texto).split(" ").filter(Boolean);
  if (!palabrasTexto.length) return [null, null, null];
  const plantilla = pendiente.plantilla;
  if (pendiente.esperando) {
    // Se pidio el nombre correcto: una respuesta corta es ese nombre
    if (palabrasTexto.length <= 4 && !esSi(texto) && !esNo(texto)) {
      return ["preguntar", plantilla.replace(HUECO, limpiar(texto)), null];
    }
    return [null, null, null];
  }
  if (esSi(texto)) return ["preguntar", pendiente.corregido, null];
  if (["no", "nop", "nel"].includes(palabrasTexto[0]) || esNo(texto)) {
    // "no, es Quevedo": el resto es el nombre correcto
    const piezas = texto.split(/\s+/).filter(Boolean).map(limpiar);
    while (piezas.length && (ARRANQUE_NO.has(normalizar(piezas[0])) || NO.has(normalizar(piezas[0])) ||
      normalizar(piezas[0]) === "")) piezas.shift();
    const resto = piezas.join(" ");
    if (plantilla && resto && piezas.length <= 4) return ["preguntar", plantilla.replace(HUECO, resto), null];
    if (plantilla) return ["decir", PREGUNTA_NOMBRE, { plantilla, esperando: true }];
    return ["decir", PREGUNTA_FRASE, null];
  }
  return [null, null, null];
}
