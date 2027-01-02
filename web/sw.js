// Service worker: permite abrir Orbi sin conexion e instalarlo como app.
//  - Archivos del sitio: primero la red (siempre la ultima version); si no hay, o
//    tarda demasiado, la copia guardada.
//  - Motor ONNX (jsDelivr, version fija): primero la copia, porque nunca cambia.
//  - Las consultas a otras paginas (clima, mapas, deportes...) no se tocan ni se guardan.
// src/construir_sitio.py reemplaza VERSION y ARCHIVOS al armar el sitio.

const VERSION = "desarrollo";
const ARCHIVOS = ["./"];
const MOTOR = ["ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]
  .map((n) => `https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/${n}`);
const CACHE_SITIO = `orbi-sitio-${VERSION}`;
const CACHE_MOTOR = "orbi-motor-1.31.1";
const ESPERA_RED = 5000; // ms antes de usar la copia si la red no contesta

self.addEventListener("install", (evento) => {
  evento.waitUntil((async () => {
    // "reload" evita guardar una version vieja de la cache normal del navegador
    const sitio = await caches.open(CACHE_SITIO);
    await sitio.addAll(ARCHIVOS.map((a) => new Request(a, { cache: "reload" })));
    // Sin el motor no se puede usar sin conexion, pero un fallo aqui no impide instalar el resto
    const motor = await caches.open(CACHE_MOTOR);
    await Promise.allSettled(MOTOR.map(async (url) => {
      if (!(await motor.match(url))) await motor.add(url);
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil((async () => {
    // Solo se borran las copias viejas de Orbi: otras paginas del mismo dominio pueden tener las suyas
    for (const nombre of await caches.keys()) {
      if (nombre.startsWith("orbi-") && ![CACHE_SITIO, CACHE_MOTOR].includes(nombre)) await caches.delete(nombre);
    }
    await self.clients.claim();
  })());
});

async function redPrimero(pedido) {
  const cache = await caches.open(CACHE_SITIO);
  const red = fetch(pedido).then(async (r) => {
    if (r.ok) await cache.put(pedido, r.clone());
    return r;
  });
  red.catch(() => {}); // si gana la copia, el fallo de la red ya no importa
  const copia = await cache.match(pedido, { ignoreSearch: true });
  if (!copia) return red;
  const espera = new Promise((ok) => { setTimeout(() => ok(copia), ESPERA_RED); });
  return Promise.race([red.catch(() => copia), espera]);
}

async function copiaPrimero(pedido) {
  const cache = await caches.open(CACHE_MOTOR);
  const copia = await cache.match(pedido.url);
  if (copia) return copia;
  const r = await fetch(pedido);
  if (r.ok) await cache.put(pedido.url, r.clone());
  return r;
}

self.addEventListener("fetch", (evento) => {
  const { request } = evento;
  if (request.method !== "GET") return;
  if (MOTOR.includes(request.url)) evento.respondWith(copiaPrimero(request));
  // Solo lo que esta dentro de la carpeta de Orbi
  else if (request.url.startsWith(self.registration.scope)) evento.respondWith(redPrimero(request));
});
