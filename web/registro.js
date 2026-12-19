// Guarda frases en Supabase (tabla public.frases) usando su API REST.
// Sin librerias: un POST con fetch basta.

import { SUPABASE_CLAVE_PUBLICA, SUPABASE_URL } from "./config.js";

// Por debajo de esta confianza la frase se guarda sola para revisarla
export const UMBRAL_GUARDAR = 0.6;

export const registroActivo = Boolean(SUPABASE_URL && SUPABASE_CLAVE_PUBLICA);

/** Cabeceras de Supabase; las claves antiguas (JWT) tambien van como Bearer. */
function cabeceras(clave) {
  const h = { apikey: clave, "Content-Type": "application/json", Prefer: "return=minimal" };
  if (clave.startsWith("eyJ")) h.Authorization = `Bearer ${clave}`;
  return h;
}

/**
 * Inserta una frase. Nunca lanza error: si falla, el chat sigue funcionando.
 * Devuelve true si se guardo.
 */
export async function guardarFrase({ texto, intencion, confianza, voto = null }) {
  if (!registroActivo) return false;
  try {
    const respuesta = await fetch(`${SUPABASE_URL}/rest/v1/frases`, {
      method: "POST",
      headers: cabeceras(SUPABASE_CLAVE_PUBLICA),
      body: JSON.stringify({
        texto: texto.slice(0, 200),
        intencion_predicha: intencion,
        confianza: Math.min(1, Math.max(0, confianza)),
        voto,
      }),
    });
    return respuesta.ok;
  } catch {
    return false;
  }
}
