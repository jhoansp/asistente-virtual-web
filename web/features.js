// Copia en JavaScript de src/features.py.
// Debe producir exactamente los mismos rasgos que la version de Python:
// tests/test_paridad.py lo comprueba frase por frase.

/** Minusculas, sin tildes, solo letras/numeros/espacios y espacios colapsados. */
export function normalizar(texto) {
  let t = texto.toLowerCase();
  // NFD separa la letra de su tilde; luego se quitan las marcas (Mn)
  t = t.normalize("NFD").replace(/\p{Mn}/gu, "");
  t = t.replace(/[^a-z0-9 ]+/g, " ");
  return t.replace(/\s+/g, " ").trim();
}

/** Conjunto de rasgos de un texto ya normalizado. */
export function rasgos(texto) {
  const palabras = texto ? texto.split(" ") : [];
  const salida = new Set();
  // Palabras sueltas (w:) y pares de palabras seguidas (b:)
  palabras.forEach((p, i) => {
    salida.add("w:" + p);
    if (i + 1 < palabras.length) salida.add("b:" + p + "_" + palabras[i + 1]);
  });
  // Trigramas de letras (c:) con bordes
  for (const p of palabras) {
    const marcada = "#" + p + "#";
    for (let i = 0; i < marcada.length - 2; i++) salida.add("c:" + marcada.slice(i, i + 3));
  }
  // Letras de la palabra ordenadas (s:): "hloa" y "hola" dan "ahlo". El texto ya
  // viene normalizado (solo a-z, 0-9), asi que sort() ordena igual que Python.
  for (const p of palabras) {
    if (p.length >= 3) salida.add("s:" + [...p].sort().join(""));
  }
  return salida;
}

/** Float32Array de largo = tamano del vocabulario, con norma L2 = 1. */
export function vectorizar(texto, vocabulario, tamano) {
  const vector = new Float32Array(tamano);
  for (const r of rasgos(normalizar(texto))) {
    const indice = vocabulario[r];
    if (indice !== undefined) vector[indice] = 1;
  }
  let suma = 0;
  for (const v of vector) suma += v * v;
  const norma = Math.sqrt(suma);
  if (norma > 0) for (let i = 0; i < vector.length; i++) vector[i] /= norma;
  return vector;
}
