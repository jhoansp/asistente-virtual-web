// Conecta la interfaz del chat con el asistente.

import { ClasificadorIntenciones, Conversacion, RESPUESTAS_FIJAS } from "./asistente.js";
import { elegirEjemplos } from "./ejemplos.js";
import { enlaceReporte, INTENCIONES } from "./reportes.js";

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

// Un ejemplo de cada tema; cambian en cada visita
for (const frase of elegirEjemplos()) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.textContent = frase;
  sugerencias.appendChild(boton);
}

// Aviso de que no hay internet: lo que no necesita red sigue funcionando
const avisoConexion = document.getElementById("sin-conexion");
const mostrarConexion = () => { avisoConexion.hidden = navigator.onLine; };
addEventListener("online", mostrarConexion);
addEventListener("offline", mostrarConexion);
mostrarConexion();

/** El motor ONNX: normalmente ya lo cargo index.html desde el CDN; si fallo, la copia del propio sitio. */
async function prepararMotor() {
  if (!globalThis.ort) {
    await new Promise((listo, error) => {
      const s = document.createElement("script");
      s.src = "ort/ort.wasm.min.js";
      s.onload = listo;
      s.onerror = () => error(new Error("no se pudo descargar el motor ONNX"));
      document.head.appendChild(s);
    });
  }
  // Un solo hilo: GitHub Pages no envia las cabeceras que exige el modo multihilo
  ort.env.wasm.numThreads = 1;
}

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

/**
 * Botones "Correcto" / "Incorrecto" bajo una respuesta. Nada se envia solo:
 * "Incorrecto" pregunta que se queria y ofrece un enlace para reportarlo en
 * GitHub con la cuenta de la persona (ve el texto antes de publicarlo).
 */
function agregarVotos(burbuja, { texto, intencion }) {
  const caja = document.createElement("div");
  caja.className = "votos";
  const correcto = document.createElement("button");
  correcto.type = "button";
  correcto.textContent = "Correcto";
  correcto.addEventListener("click", () => { caja.textContent = "Gracias."; });
  const incorrecto = document.createElement("button");
  incorrecto.type = "button";
  incorrecto.textContent = "Incorrecto";
  incorrecto.addEventListener("click", () => {
    caja.textContent = "";
    const lista = document.createElement("select");
    lista.setAttribute("aria-label", "¿Qué querías preguntar?");
    const primera = new Option("¿Qué querías preguntar?", "");
    primera.disabled = true;
    primera.selected = true;
    lista.appendChild(primera);
    for (const [clave, nombre] of Object.entries(INTENCIONES)) {
      if (clave !== intencion) lista.appendChild(new Option(nombre, clave));
    }
    const enlace = document.createElement("a");
    enlace.textContent = "Reportar en GitHub (público)";
    enlace.target = "_blank";
    enlace.rel = "noopener noreferrer";
    enlace.hidden = true;
    lista.addEventListener("change", () => {
      enlace.href = enlaceReporte(texto, intencion, lista.value);
      enlace.hidden = false;
    });
    caja.append(lista, enlace);
  });
  caja.append(correcto, incorrecto);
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
    // Si se completo como seguimiento ("¿y mañana?") se muestra como se entendio
    const entendi = r.pregunta ? ` · entendí: "${r.pregunta}"` : "";
    const burbuja = agregarMensaje(r.respuesta, "bot", `${r.intencion} · ${Math.round(r.confianza * 100)}%${entendi}`);
    agregarEnlaces(burbuja, r.enlaces);
    if (r.pendiente) agregarConfirmacion(burbuja);
    // Las respuestas a un "si" o "no" no son frases para entrenar: no llevan votos
    if (r.intencion !== "confirmacion") agregarVotos(burbuja, { texto: r.pregunta || texto, intencion: r.intencion });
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
  await prepararMotor();
  clasificador = await ClasificadorIntenciones.cargar();
  conversacion = new Conversacion(clasificador);
  agregarMensaje(RESPUESTAS_FIJAS.saludo, "bot");
  entrada.placeholder = "Pregúntale algo a Orbi...";
  habilitar(true);
  entrada.focus();
  document.body.dataset.listo = "1"; // marca usada por la prueba automatica
} catch (error) {
  agregarMensaje(`No se pudo cargar el modelo: ${error.message}`, "bot");
  entrada.placeholder = "El modelo no se pudo cargar";
}

// Copia para usar Orbi sin conexion (sw.js). Si el navegador no lo admite, todo sigue igual
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
