// Reportes de frases mal entendidas, sin keys ni servicios externos.
//
// La pagina no envia nada por su cuenta: arma un enlace a "New issue" de GitHub
// con la frase y la intencion correcta, y la persona decide si lo envia con su
// propia cuenta (ve el texto antes). El workflow reentrenar.yml solo usa los
// reportes a los que el dueno del repositorio pone la etiqueta "revisada".

const REPOSITORIO = "https://github.com/jhoansp/asistente-virtual-web";
const LARGO_MAXIMO = 200; // lo mismo que acepta src/descargar_revisadas.py

// Intencion -> como se muestra en la lista (las mismas 16 del modelo)
export const INTENCIONES = {
  clima_actual: "Clima de ahora",
  pronostico: "Pronóstico de otro día",
  paraguas: "Si necesito paraguas",
  ropa: "Qué ropa ponerme",
  vuelo: "Vuelos",
  taxi: "Taxi",
  transporte: "Bus o metro",
  deportes: "Deportes",
  bolsa: "Bolsa o criptomonedas",
  compras: "Compras",
  contabilidad: "Cálculos (IVA, préstamos...)",
  anime: "Anime",
  saludo: "Saludo",
  despedida: "Despedida",
  ayuda: "Qué sabe hacer Orbi",
  otro: "Otra cosa",
};

/**
 * Enlace a un reporte nuevo en GitHub con la frase ya escrita.
 * El cuerpo usa lineas "clave: valor", que es lo que lee el reentrenamiento.
 */
export function enlaceReporte(texto, entendida, correcta) {
  // Una sola linea y sin pasarse del largo: el formato del reporte no se rompe
  const frase = texto.replace(/\s+/g, " ").trim().slice(0, LARGO_MAXIMO);
  const cuerpo = [
    `frase: ${frase}`,
    `entendi: ${entendida}`,
    `correcta: ${correcta}`,
    "",
    "Reporte enviado desde Orbi. Este texto es público: revisa que no tenga datos personales.",
  ].join("\n");
  const parametros = new URLSearchParams({ title: `Frase mal entendida: ${frase.slice(0, 60)}`, body: cuerpo });
  return `${REPOSITORIO}/issues/new?${parametros.toString()}`;
}
