// Conecta la interfaz del chat con el asistente.

import { ClasificadorIntenciones, Conversacion, RESPUESTAS_FIJAS } from "./asistente.js";
import { guardarFrase, registroActivo, UMBRAL_GUARDAR } from "./registro.js";

const mensajes = document.getElementById("mensajes");
const formulario = document.getElementById("formulario");
const entrada = document.getElementById("entrada");
const enviar = document.getElementById("enviar");
const sugerencias = document.getElementById("sugerencias");
const botonUnidad = document.getElementById("unidad");

// Unidad elegida: se recuerda en este navegador si el almacenamiento esta disponible
const CLAVE_UNIDAD = "asistente-clima-unidad";
let unidad = "celsius";
try {
  if (localStorage.getItem(CLAVE_UNIDAD) === "fahrenheit") unidad = "fahrenheit";
} catch { /* almacenamiento bloqueado: se usa °C */ }

function mostrarUnidad() {
  const enF = unidad === "fahrenheit";
  botonUnidad.textContent = enF ? "°F" : "°C";
  botonUnidad.setAttribute("aria-pressed", String(enF));
  botonUnidad.setAttribute("aria-label", enF ? "Cambiar a grados Celsius" : "Cambiar a grados Fahrenheit");
}

botonUnidad.addEventListener("click", () => {
  unidad = unidad === "celsius" ? "fahrenheit" : "celsius";
  try { localStorage.setItem(CLAVE_UNIDAD, unidad); } catch { /* sin almacenamiento */ }
  mostrarUnidad();
});
mostrarUnidad();

// Un solo hilo: GitHub Pages no envia las cabeceras que exige el modo multihilo
ort.env.wasm.numThreads = 1;

let clasificador = null;
let conversacion = null; // recuerda el ultimo "¿quisiste decir ...?"

/** Agrega una burbuja al chat y la devuelve. */
function agregarMensaje(texto, tipo, detalle) {
  const burbuja = document.createElement("div");
  burbuja.className = `mensaje ${tipo}`;
  burbuja.textContent = texto; // textContent evita inyectar HTML
  if (detalle) {
    const pie = document.createElement("span");
    pie.className = "detalle";
    pie.textContent = detalle;
    burbuja.appendChild(pie);
  }
  mensajes.appendChild(burbuja);
  mensajes.scrollTop = mensajes.scrollHeight;
  return burbuja;
}

/** Enlaces bajo una respuesta (vuelos, Uber, Maps); se abren en otra pestana. */
function agregarEnlaces(burbuja, enlaces) {
  if (!enlaces || !enlaces.length) return;
  const caja = document.createElement("div");
  caja.className = "enlaces";
  for (const { etiqueta, url } of enlaces) {
    const a = document.createElement("a");
    a.href = url; // los arma el propio asistente (siempre https)
    a.textContent = etiqueta;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    caja.appendChild(a);
  }
  // Antes del pie con la intencion, para que quede junto al texto
  burbuja.insertBefore(caja, burbuja.querySelector(".detalle"));
}

/** Botones "Correcto" / "Incorrecto" bajo una respuesta; cada voto se guarda una vez. */
function agregarVotos(burbuja, datos) {
  const caja = document.createElement("div");
  caja.className = "votos";
  for (const [etiqueta, voto] of [["Correcto", 1], ["Incorrecto", -1]]) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.textContent = etiqueta;
    boton.addEventListener("click", async () => {
      for (const b of caja.querySelectorAll("button")) b.disabled = true;
      const ok = await guardarFrase({ ...datos, voto });
      caja.textContent = ok ? "Gracias, lo usaré para mejorar." : "No se pudo guardar el voto.";
    });
    caja.appendChild(boton);
  }
  burbuja.appendChild(caja);
}

/** Botones "Sí" / "No" bajo un "¿quisiste decir ...?": responden como si se escribieran. */
function agregarConfirmacion(burbuja) {
  const caja = document.createElement("div");
  caja.className = "confirmar";
  for (const etiqueta of ["Sí", "No"]) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.textContent = etiqueta;
    boton.addEventListener("click", () => {
      caja.remove(); // se contesta una sola vez
      preguntar(etiqueta);
    });
    caja.appendChild(boton);
  }
  burbuja.insertBefore(caja, burbuja.querySelector(".detalle"));
}

function habilitar(activo) {
  entrada.disabled = !activo;
  enviar.disabled = !activo;
  for (const b of sugerencias.querySelectorAll("button")) b.disabled = !activo;
}

async function preguntar(texto) {
  texto = texto.trim();
  if (!texto || !clasificador) return;
  agregarMensaje(texto, "usuario");
  habilitar(false);
  const pensando = agregarMensaje("Consultando...", "bot pensando");
  try {
    // Si el mensaje anterior tenia botones Si/No sin usar, se quitan: ya se respondio escribiendo
    for (const caja of mensajes.querySelectorAll(".confirmar")) caja.remove();
    const r = await conversacion.decir(texto, { unidad });
    pensando.remove();
    const burbuja = agregarMensaje(r.respuesta, "bot", `${r.intencion} · ${Math.round(r.confianza * 100)}%`);
    agregarEnlaces(burbuja, r.enlaces);
    if (r.pendiente) agregarConfirmacion(burbuja);
    // Las respuestas a un "si" o "no" no son frases para entrenar: no llevan votos
    if (registroActivo && r.intencion !== "confirmacion") {
      const datos = { texto, intencion: r.intencion, confianza: r.confianza };
      agregarVotos(burbuja, datos);
      // Las frases dudosas se guardan solas para revisarlas despues
      if (r.confianza < UMBRAL_GUARDAR) guardarFrase(datos);
    }
  } catch (error) {
    pensando.remove();
    agregarMensaje(`Ocurrió un error: ${error.message}`, "bot");
  } finally {
    habilitar(true);
    entrada.focus();
  }
}

formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const texto = entrada.value;
  entrada.value = "";
  preguntar(texto);
});

sugerencias.addEventListener("click", (evento) => {
  if (evento.target.tagName === "BUTTON") preguntar(evento.target.textContent);
});

// Carga inicial del modelo
habilitar(false);
try {
  clasificador = await ClasificadorIntenciones.cargar();
  conversacion = new Conversacion(clasificador);
  agregarMensaje(RESPUESTAS_FIJAS.saludo, "bot");
  entrada.placeholder = "Pregúntale a Orbi: clima, vuelos, taxi...";
  // El aviso de privacidad solo se muestra si de verdad se guardan frases
  document.getElementById("aviso").hidden = !registroActivo;
  habilitar(true);
  entrada.focus();
  document.body.dataset.listo = "1"; // marca usada por la prueba automatica
} catch (error) {
  agregarMensaje(`No se pudo cargar el modelo: ${error.message}`, "bot");
  entrada.placeholder = "El modelo no se pudo cargar";
}
