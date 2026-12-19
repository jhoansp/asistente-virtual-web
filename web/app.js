// Conecta la interfaz del chat con el asistente.

import { ClasificadorIntenciones, RESPUESTAS_FIJAS, responder } from "./asistente.js";

const mensajes = document.getElementById("mensajes");
const formulario = document.getElementById("formulario");
const entrada = document.getElementById("entrada");
const enviar = document.getElementById("enviar");
const sugerencias = document.getElementById("sugerencias");

// Un solo hilo: GitHub Pages no envia las cabeceras que exige el modo multihilo
ort.env.wasm.numThreads = 1;

let clasificador = null;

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
    const r = await responder(texto, clasificador);
    pensando.remove();
    agregarMensaje(r.respuesta, "bot", `${r.intencion} · ${Math.round(r.confianza * 100)}%`);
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
  agregarMensaje(RESPUESTAS_FIJAS.saludo, "bot");
  entrada.placeholder = "Ej.: clima en Lima";
  habilitar(true);
  entrada.focus();
  document.body.dataset.listo = "1"; // marca usada por la prueba automatica
} catch (error) {
  agregarMensaje(`No se pudo cargar el modelo: ${error.message}`, "bot");
  entrada.placeholder = "El modelo no se pudo cargar";
}
