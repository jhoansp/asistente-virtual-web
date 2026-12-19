// Configuracion publica de Supabase para guardar frases y votos.
// Si queda vacia, la pagina funciona igual pero no guarda nada.
//
// Solo va aqui la clave PUBLICA (publishable o anon). Es seguro publicarla porque
// las reglas de supabase/esquema.sql solo le permiten insertar frases.
// La clave secreta (service_role / secret) NUNCA va en la web: es un secreto de GitHub.
export const SUPABASE_URL = "https://kvoaqgokpkulkojglvlk.supabase.co";
export const SUPABASE_CLAVE_PUBLICA = "sb_publishable_iQMKGu-tPIcwM3JuS6XOSA_M5smVZKX";
