// Ejemplos que se ofrecen como botones: uno al azar de cada tema, para que se vea
// todo lo que Orbi sabe hacer sin llenar la pantalla siempre con lo mismo.
// tests/test_ejemplos.py comprueba que cada uno se entiende como su tema.

export const EJEMPLOS = [
  ["clima", ["¿Qué clima hace aquí?", "¿Va a llover mañana en Madrid?",
    "¿Llevo paraguas mañana en Bogotá?", "¿Qué me pongo hoy en Quito?"]],
  ["cercanos", ["Farmacia cerca de mí", "Restaurantes cerca", "Cajero automático cerca", "Supermercado más cercano"]],
  ["clima", ["Pronóstico de esta semana en Tokio", "Pronóstico de esta semana en París"]],
  ["hora", ["¿Qué hora es en Tokio?", "¿Qué hora es en Madrid?", "¿Qué hora es en Nueva York?"]],
  ["deportes", ["Partidos de hoy", "¿Cómo quedó el Barcelona?", "Tabla de LaLiga", "¿Cuándo juega Ecuador?"]],
  ["divisas", ["¿A cuánto está el euro?", "100 dólares en euros", "50 euros a pesos mexicanos"]],
  ["transporte", ["Paradas de bus cerca", "¿Cómo llego en metro a Sol?", "Estación de metro más cercana"]],
  ["vuelo", ["Vuelo de Quito a Madrid", "Vuelos de Lima a Bogotá", "Aeropuerto más cercano a Cuenca"]],
  ["contabilidad", ["Préstamo de 10000 al 12% a 24 meses", "¿Cuánto es el IVA de 100?", "Descuento del 15% en 200"]],
  ["anime", ["¿De qué trata Frieren?", "Anime parecido a Naruto", "Recomiéndame un anime de acción"]],
  ["bolsa", ["¿Cómo está la bolsa hoy?", "Precio del bitcoin", "¿Cómo va Tesla?"]],
  ["compras", ["¿Dónde compro un iPhone 15?", "Ofertas de televisores", "Busco zapatillas Nike"]],
  ["fecha", ["¿Cuántos días faltan para Navidad?", "¿Qué día cae el 24 de mayo?"]],
  ["saber", ["¿Cuál es la capital de Francia?", "¿Quién fue Simón Bolívar?", "¿Qué es la fotosíntesis?",
    "¿Cuántos habitantes tiene Quito?"]],
  ["taxi", ["Pide un taxi al aeropuerto"]],
  ["distancia", ["¿Qué distancia hay entre Quito y Cuenca?"]],
  ["ayuda", ["¿Qué puedes hacer?"]],
];

/** Un ejemplo de cada tema. azar: funcion como Math.random (se puede fijar en las pruebas). */
export const elegirEjemplos = (azar = Math.random) =>
  EJEMPLOS.map(([, frases]) => frases[Math.floor(azar() * frases.length)]);
