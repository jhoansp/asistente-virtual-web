// Copia en JavaScript de src/utilidades.py: lo que se reconoce con reglas antes de
// preguntarle al modelo (hora, fecha, cuentas, divisas, sitios cercanos, distancia y
// emergencias). Las reglas casi siempre exigen que no sobre ninguna palabra; ante la
// duda no se reconoce nada y decide el modelo.

import * as clima from "./clima.js";
import * as contabilidad from "./contabilidad.js";
import { MESES, esSitioLocal, extraerDia, extraerFecha, extraerLugar, extraerRuta, pideUbicacion, unirNombres } from "./extraer.js";
import { normalizar } from "./features.js";
import * as viajes from "./viajes.js";

// ---------------------------------------------------- tablas (las mismas de Python)

const DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"];
export const NOMBRES_MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
  "noviembre", "diciembre"];
// Muletillas que no cambian lo que se pide
const CORTESIA = new Set(["a", "ahora", "ahorita", "ayudame", "dame", "decir", "decirme", "dime", "favor", "gracias", "hola", "hoy",
  "me", "mismo", "necesito", "ok", "orbi", "oye", "podrias", "por", "porfa", "porfavor", "puedes", "quiero",
  "quisiera", "saber", "sabes", "y"]);
const RELLENO_HORA = new Set(["aca", "actual", "aqui", "das", "de", "del", "el", "en", "es", "exacta", "hay", "hora", "horas", "la", "las",
  "local", "los", "que", "sera", "seran", "son", "tienen", "tienes"]);
const FESTIVOS = {"navidad": [25, 12], "nochebuena": [24, 12], "ano nuevo": [1, 1], "fin de ano": [31, 12],
  "nochevieja": [31, 12], "san valentin": [14, 2], "halloween": [31, 10], "dia de reyes": [6, 1]};
// Fiestas que dependen de la Pascua: dias antes o despues del domingo de Pascua
const MOVILES = {"semana santa": -7, "domingo de ramos": -7, "jueves santo": -3, "viernes santo": -2, "domingo de pascua": 0,
  "domingo de resurreccion": 0, "pascua": 0, "carnaval": -48};
const RELLENO_FECHA = new Set(["actual", "cae", "cuando", "cuanto", "cuantos", "de", "del", "dia", "dias", "el", "empieza", "en", "es",
  "estamos", "este", "falta", "faltan", "fecha", "fue", "hasta", "hay", "la", "para", "proximo", "que",
  "quedan", "semana", "sera"]);
// Codigo -> [singular, plural]
const MONEDAS = {"usd": ["dólar estadounidense", "dólares estadounidenses"], "eur": ["euro", "euros"],
  "gbp": ["libra esterlina", "libras esterlinas"], "jpy": ["yen", "yenes"], "cny": ["yuan", "yuanes"],
  "chf": ["franco suizo", "francos suizos"], "cad": ["dólar canadiense", "dólares canadienses"],
  "aud": ["dólar australiano", "dólares australianos"], "cop": ["peso colombiano", "pesos colombianos"],
  "mxn": ["peso mexicano", "pesos mexicanos"], "ars": ["peso argentino", "pesos argentinos"],
  "clp": ["peso chileno", "pesos chilenos"], "uyu": ["peso uruguayo", "pesos uruguayos"],
  "dop": ["peso dominicano", "pesos dominicanos"], "pen": ["sol peruano", "soles peruanos"],
  "brl": ["real brasileño", "reales brasileños"], "bob": ["boliviano", "bolivianos"], "pyg": ["guaraní",
  "guaraníes"], "ves": ["bolívar", "bolívares"], "gtq": ["quetzal", "quetzales"],
  "crc": ["colón costarricense", "colones costarricenses"], "krw": ["won surcoreano", "wones surcoreanos"],
  "inr": ["rupia india", "rupias indias"], "rub": ["rublo ruso", "rublos rusos"]};
// Como lo escribe la gente -> codigo (gana la forma mas larga)
const ALIAS_MONEDA = {"libra": "gbp", "libras": "gbp", "dolares canadienses": "cad", "dolar canadiense": "cad",
  "dolares australianos": "aud", "dolar australiano": "aud", "dolares americanos": "usd",
  "dolar americano": "usd", "dolares estadounidenses": "usd", "dolar estadounidense": "usd", "dolares": "usd",
  "dolar": "usd", "usd": "usd", "euros": "eur", "euro": "eur", "eur": "eur", "libras esterlinas": "gbp",
  "libra esterlina": "gbp", "gbp": "gbp", "yenes": "jpy", "yen": "jpy", "jpy": "jpy", "yuanes": "cny",
  "yuan": "cny", "francos suizos": "chf", "franco suizo": "chf", "pesos colombianos": "cop",
  "peso colombiano": "cop", "cop": "cop", "pesos mexicanos": "mxn", "peso mexicano": "mxn", "mxn": "mxn",
  "pesos argentinos": "ars", "peso argentino": "ars", "ars": "ars", "pesos chilenos": "clp",
  "peso chileno": "clp", "clp": "clp", "pesos uruguayos": "uyu", "peso uruguayo": "uyu",
  "pesos dominicanos": "dop", "peso dominicano": "dop", "soles peruanos": "pen", "sol peruano": "pen",
  "soles": "pen", "reales brasilenos": "brl", "real brasileno": "brl", "reales": "brl", "brl": "brl",
  "bolivianos": "bob", "boliviano": "bob", "guaranies": "pyg", "guarani": "pyg", "bolivares": "ves",
  "bolivar": "ves", "quetzales": "gtq", "quetzal": "gtq", "colones": "crc", "colon costarricense": "crc",
  "wones": "krw", "rupias": "inr", "rupia": "inr", "rublos": "rub", "rublo": "rub"};
const MONEDA_PAIS = {"ecuador": "usd", "espana": "eur", "mexico": "mxn", "colombia": "cop", "peru": "pen", "chile": "clp",
  "argentina": "ars", "bolivia": "bob", "uruguay": "uyu", "paraguay": "pyg", "venezuela": "ves",
  "guatemala": "gtq", "costa rica": "crc", "panama": "usd", "republica dominicana": "dop"};
const COMPARAR_DOLAR = ["eur", "cop", "pen", "mxn"];
const RELLENO_DIVISA = new Set(["al", "cambiar", "cambio", "como", "conversion", "convertir", "convierte", "cotizacion", "cual", "cuales",
  "cuanto", "cuantos", "cuesta", "de", "del", "el", "en", "equivale", "equivalen", "es", "esta", "estan", "la",
  "las", "los", "mil", "millon", "millones", "moneda", "para", "pasa", "pasame", "pasar", "precio", "que",
  "seria", "serian", "son", "tasa", "tengo", "tipo", "un", "una", "uno", "va", "vale", "valen", "valor"]);
const PIDE_COTIZACION = new Set(["cambio", "como", "cotizacion", "cuanto", "precio", "tasa", "va", "vale", "valor"]);
export const URL_DIVISAS =
  "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/usd.min.json";
// [palabras que lo nombran, nombre en plural, frase de Nominatim, tipos de OpenStreetMap]
const CATEGORIAS = [
  [["farmacia", "farmacias", "botica", "drogueria"], "farmacias", "pharmacy", ["pharmacy"]],
  [["restaurante", "restaurantes", "restaurant", "donde comer", "puedo comer", "lugares para comer", "sitio para comer"], "restaurantes", "restaurant", ["restaurant", "fast_food", "food_court"]],
  [["pizza", "pizzeria", "pizzerias", "comer pizza"], "pizzerías", "pizza", ["restaurant", "fast_food"]],
  [["hamburguesa", "hamburguesas", "hamburgueseria"], "hamburgueserías", "burger", ["restaurant", "fast_food"]],
  [["sushi"], "restaurantes de sushi", "sushi", ["restaurant", "fast_food"]],
  [["heladeria", "heladerias", "helado", "helados"], "heladerías", "ice cream", ["ice_cream"]],
  [["cafeteria", "cafeterias", "cafe", "cafes"], "cafeterías", "cafe", ["cafe"]],
  [["cajero", "cajeros", "cajero automatico", "cajeros automaticos"], "cajeros automáticos", "atm", ["atm"]],
  [["banco", "bancos"], "bancos", "bank", ["bank"]],
  [["gasolinera", "gasolineras", "bomba de gasolina", "estacion de servicio"], "gasolineras", "fuel", ["fuel"]],
  [["hospital", "hospitales", "clinica", "clinicas", "centro de salud"], "hospitales y clínicas", "hospital", ["hospital", "clinic", "doctors"]],
  [["supermercado", "supermercados", "super"], "supermercados", "supermarket", ["supermarket"]],
  [["hotel", "hoteles", "hostal", "hostales", "hospedaje", "donde dormir"], "hoteles", "hotel", ["hotel", "hostel", "guest_house", "motel"]],
  [["policia", "upc", "comisaria", "estacion de policia", "puesto de policia"], "puestos de policía", "police", ["police"]],
  [["gimnasio", "gimnasios", "gym"], "gimnasios", "gym", ["fitness_centre", "sports_centre"]],
  [["parque", "parques"], "parques", "park", ["park"]],
  [["cine", "cines"], "cines", "cinema", ["cinema"]],
  [["panaderia", "panaderias"], "panaderías", "bakery", ["bakery"]],
  [["veterinaria", "veterinarias", "veterinario"], "veterinarias", "veterinary", ["veterinary"]],
  [["bar", "bares", "discoteca", "discotecas"], "bares y discotecas", "bar", ["bar", "pub", "nightclub"]],
  [["parqueadero", "parqueaderos", "estacionamiento", "parking"], "parqueaderos", "parking", ["parking"]],
  [["museo", "museos"], "museos", "museum", ["museum"]],
  [["iglesia", "iglesias"], "iglesias", "church", ["place_of_worship", "church"]],
  [["bano publico", "banos publicos", "bano"], "baños públicos", "toilets", ["toilets"]],
];
// Cadenas conocidas: se buscan por su nombre
const MARCAS = {"supermaxi": "Supermaxi", "megamaxi": "Megamaxi", "tuti": "Tuti", "santa maria": "Santa María",
  "fybeca": "Fybeca", "sana sana": "Sana Sana", "cruz azul": "Cruz Azul", "primax": "Primax", "kfc": "KFC",
  "mcdonalds": "McDonald's", "burger king": "Burger King", "starbucks": "Starbucks", "oxxo": "OXXO",
  "mercadona": "Mercadona", "carrefour": "Carrefour", "exito": "Éxito", "walmart": "Walmart"};
const RELLENO_CERCA = new Set(["abierta", "abiertas", "abierto", "abiertos", "aca", "al", "algo", "algun", "alguna", "algunas", "algunos",
  "alrededor", "aqui", "automatico", "barata", "baratas", "barato", "baratos", "buen", "buena", "buenas",
  "bueno", "buenos", "busca", "buscar", "busco", "cerca", "cercana", "cercanas", "cercano", "cercanos",
  "ciudad", "comer", "como", "cual", "cuales", "de", "del", "desde", "donde", "dormir", "el", "en",
  "encontrar", "encuentra", "es", "esta", "estan", "estoy", "hay", "ir", "la", "las", "llegar", "llego", "los",
  "lugar", "lugares", "mas", "mejor", "mejores", "mi", "mis", "muestrame", "para", "proxima", "proximo",
  "puedo", "que", "queda", "quedan", "recomienda", "recomiendame", "sitio", "sitios", "son", "tienes",
  "ubicacion", "un", "una", "unas", "unos", "urgente", "ver", "vuelta", "zona"]);
const RADIOS_CERCA = [700, 2500, 6000]; // metros: se amplia solo si aparecen pocos
const RADIO_CIUDAD = 4000;
const SITIOS_MAXIMOS = 5;
const SITIOS_SUFICIENTES = 3;
const RELLENO_DISTANCIA = new Set(["a", "al", "aqui", "auto", "carro", "coche", "conduciendo", "cual", "cuantas", "cuanto", "cuantos", "de",
  "del", "demora", "demoro", "desde", "distancia", "el", "en", "entre", "es", "esta", "hasta", "hay", "horas",
  "ir", "kilometros", "km", "la", "lejos", "llegar", "manejando", "mi", "que", "queda", "se", "son", "tan",
  "tarda", "tardo", "tiempo", "ubicacion", "viaje"]);
const NUMEROS_EMERGENCIA = {"ecuador": "911", "espana": "112", "mexico": "911", "colombia": "123",
  "peru": "105 (policía), 106 (ambulancia) o 116 (bomberos)",
  "chile": "133 (policía), 131 (ambulancia) o 132 (bomberos)", "argentina": "911", "bolivia": "110 (policía)",
  "uruguay": "911", "paraguay": "911", "venezuela": "911", "guatemala": "110 (policía) o 122 (bomberos)",
  "costa rica": "911", "panama": "911", "republica dominicana": "911"};
const MAXIMO_CALCULO = 1e15; // mas alla un numero decimal ya no es exacto

// ------------------------------------------------- patrones (los mismos de Python)

const HORA = /\b(que horas?|hora actual|hora exacta|dime la hora|la hora (en|de)|^hora (local |actual )?en)\b/;
const FECHA = /\b(que (dia|fecha)|fecha de hoy|fecha actual|a cuantos? estamos|cuantos? (dias )?faltan?|cuantos dias (hay|quedan)|cuando (es|cae|empieza))\b/;
const INICIO_CALCULO = /^(?:(?:oye|orbi|hola|por favor|dime|cuanto|cuantos|es|son|da|dan|seria|calcula|calcular|calculame|resuelve|el|la|resultado|de|resultado de|hacer|suma|sumar|a)\s+)*/;
const CERCA = /\b(cerca|cercan[oa]s?|mas proxim[oa]s?|por aqui|por aca|alrededor|a la vuelta|en mi zona)\b/;
const DISTANCIA = /\b(distancia|cuantos (km|kilometros)|que tan lejos|cuanto (se )?(demora|tarda|hay)|cuanto (me )?(demoro|tardo)|cuantas horas)\b/;
const ENTRE = /\bentre\s+(.+?)\s+y\s+(.+)$/i;
const COLA_VIAJE = /\s+(en (carro|auto|coche)|manejando|conduciendo|por favor|porfa|hoy|ahora)\b.*$/i;
const EMERGENCIA = /\b(emergencias?|auxilio|(llama|llamar|llamen)( a)?( la| los| una)? (policia|ambulancia|bomberos)|necesito (una ambulancia|a la policia|la policia|a los bomberos)|numero de( la| los)? (policia|ambulancia|bomberos)|me estan robando|me robaron)\b/;
const CRISIS = /\b(suicid\w*|me quiero morir|quiero morir(me)?|quitarme la vida|matarme|hacerme dano)\b/;
const IDENTIDAD_RX = /^(hola |oye )?(y )?(quien eres|como te llamas|cual es tu nombre|que eres|tu nombre|eres un robot|eres una ia|eres humano|quien te creo|quien te hizo)( tu| orbi)?$/;
const GRACIAS = /^(ok |bueno |muchas |mil )*gracias\b(?!.*\b(adios|chao|chau|luego|vemos|bye|pronto|manana|hasta)\b)/;
const HORA_SOL = /\b(amanece|anochece|atardece|oscurece|(sale|oculta|pone|mete|esconde) el sol|el sol se|(puesta|salida) del? sol|ocaso)\b/;
const UV = /\b(bloqueador|protector solar|indice uv|rayos uv|radiacion solar|radiacion uv)\b/;
const COMPRA = /\b(compr\w*|precios?|barat\w*|ofertas?|busco|vend\w*|cuesta|tienda)\b/;
const NOTICIAS = /^(dame |dime |las |ultimas |que |hay )*noticias( de| del| en)?( hoy| mundo| dia| ecuador)*$/;
const LEJOS = /\b(?:lejos|distancia)\s+(?:est[aá]n?|queda)\s+(.+?)\s+(?:de|desde)\s+(.+)$/i;
const ANIMO_RX = /^(hola |oye |y )*(como estas|como te va|como andas|que tal estas|todo bien)( orbi| hoy| tu)*$/;
const QUEJA = /^(eso |esto |orbi )?(no (me )?(sirve|sirves|ayuda|ayudas|entendiste|entiendes)|no es eso|no era eso|esta mal|te equivocaste|respuesta incorrecta)$/;
const SIN_DATOS = /\b(formula (1|uno)|f1|motogp|ufc|boxeo)\b/;
const CLIMA_INGLES = /\b(weather|forecast)\b/;
// Palabras -> simbolo (en orden: las mas largas primero)
const OPERADORES = [
  [/\bdividid[oa]s? (?:para|por|entre)\b/g, "/"],
  [/\bmultiplicad[oa]s? por\b/g, "*"],
  [/\belevad[oa]s? a(?: la)?\b/g, "^"],
  [/\bal cuadrado\b/g, "^2"],
  [/\bal cubo\b/g, "^3"],
  [/\b(?:la )?mitad de\b/g, "0,5 *"],
  [/\bdoble de\b/g, "2 *"],
  [/\btriple de\b/g, "3 *"],
  [/\b(?:la )?raiz(?: cuadrada)? de\b/g, "r"],
  [/\bmas\b/g, "+"],
  [/\bmenos\b/g, "-"],
  [/\bpor\b/g, "*"],
  [/\bentre\b/g, "/"],
  [/(?<=[\d)])\s*x\s*(?=[\d(])/g, "*"],
  [/[×·]/g, "*"],
  [/÷/g, "/"],
];

export const IDENTIDAD = "Soy Orbi, un asistente virtual gratuito y de código abierto. No soy una persona: un modelo pequeño que corre en tu navegador entiende tu pregunta y busco la respuesta en fuentes abiertas. Escribe 'ayuda' para ver qué sé hacer.";
export const ANIMO = "Todo bien, gracias por preguntar. ¿En qué te ayudo?";
export const PERDON = "Perdona. Prueba a decírmelo con otras palabras, por ejemplo con el nombre de la ciudad, del equipo o del producto. Si la respuesta estaba mal, pulsa 'Incorrecto' debajo de ella para que se corrija.";
export const DE_NADA = "De nada. Aquí estoy si necesitas algo más.";

// ----------------------------------------------------------------- ayudas

/** true si queda alguna palabra que no este permitida (ni sea muletilla). */
const sobra = (palabras, permitidas) => palabras.some((p) => !permitidas.has(p) && !CORTESIA.has(p));

const trozos = (t) => t.split(" ").filter(Boolean);

/** Las palabras sin las del nombre de un lugar. */
function sinNombre(palabras, nombre) {
  const delNombre = new Set(trozos(normalizar(nombre || "")));
  return palabras.filter((p) => !delNombre.has(p));
}

const dos = (n) => String(n).padStart(2, "0");
const diaSemana = (a, m, d) => DIAS[(new Date(Date.UTC(a, m - 1, d)).getUTCDay() + 6) % 7];
/** "sábado 2 de enero de 2027". */
const fechaLarga = (a, m, d, conAnio = true) =>
  `${diaSemana(a, m, d)} ${d} de ${NOMBRES_MES[m - 1]}${conAnio ? ` de ${a}` : ""}`;
const mayuscula = (t) => t[0].toUpperCase() + t.slice(1);

// ------------------------------------------------------------------- hora

function detectarHora(texto, t, palabras) {
  if (!HORA.test(t) || ` ${t}`.includes(" a que hora")) return null;
  const lugar = pideUbicacion(texto) ? null : extraerLugar(texto);
  return sobra(sinNombre(palabras, lugar), RELLENO_HORA) ? null : { lugar };
}

const sonLas = (h, m) => `${h === 1 ? "es la" : "son las"} ${dos(h)}:${dos(m)}`;

async function responderHora(datos, { obtenerJson, pais, ahora, zona: zonaPropia }) {
  if (!datos.lugar) {
    const f = clima.partesLocales({ zona_horaria: zonaPropia || Intl.DateTimeFormat().resolvedOptions().timeZone,
      longitud: 0 }, ahora);
    return { respuesta: `${mayuscula(sonLas(f.hora, f.minuto))} del ${fechaLarga(f.anio, f.mes, f.dia, false)}, ` +
      "según tu dispositivo.", enlaces: [] };
  }
  const lugar = await clima.geocodificar(datos.lugar, obtenerJson, pais);
  const f = clima.partesLocales(lugar, ahora);
  const zona = lugar.zona_horaria || "auto";
  const nombre = lugar.pais ? `${lugar.nombre}, ${lugar.pais}` : lugar.nombre;
  // Sin zona conocida se calcula por la longitud: puede variar una hora y se dice
  const nota = zona === "auto" ? "hora aproximada" : `zona horaria ${zona}`;
  return { respuesta: `En ${nombre} ${sonLas(f.hora, f.minuto)} del ${fechaLarga(f.anio, f.mes, f.dia, false)} (${nota}).`,
    enlaces: [] };
}

// ------------------------------------------------------------------ fecha

const sumarDias = (f, n) => new Date(f.getFullYear(), f.getMonth(), f.getDate() + n);
const iso = (f) => `${f.getFullYear()}-${dos(f.getMonth() + 1)}-${dos(f.getDate())}`;

/** Domingo de Pascua (algoritmo gregoriano anonimo), en milisegundos UTC. */
function pascua(anio) {
  const e = Math.floor, a = anio % 19, b = e(anio / 100), c = anio % 100;
  const h = (19 * a + b - e(b / 4) - e((b - e((b + 8) / 25) + 1) / 3) + 15) % 30;
  const n = (32 + 2 * (b % 4) + 2 * e(c / 4) - h - (c % 4)) % 7;
  const x = h + n - 7 * e((a + 11 * h + 22 * n) / 451) + 114;
  return [e(x / 31), (x % 31) + 1];
}

/** Date local de una fiesta en un año. */
export function fechaFestivo(nombre, anio) {
  const [dia, mes] = nombre in MOVILES ? pascua(anio).reverse() : FESTIVOS[nombre];
  return new Date(anio, mes - 1, dia + (MOVILES[nombre] ?? 0));
}

function detectarFecha(texto, t, palabras, hoy) {
  if (!FECHA.test(t)) return null;
  const dia0 = sumarDias(hoy, 0);
  let objetivo = null, usadas = new Set();
  const festivo = [...Object.keys(FESTIVOS), ...Object.keys(MOVILES)].find((f) => ` ${t} `.includes(` ${f} `));
  const explicita = extraerFecha(texto, hoy);
  if (festivo) {
    objetivo = fechaFestivo(festivo, hoy.getFullYear());
    if (objetivo < dia0) objetivo = fechaFestivo(festivo, hoy.getFullYear() + 1);
    usadas = new Set(festivo.split(" "));
  } else if (explicita) {
    objetivo = explicita;
    usadas = new Set(palabras.filter((p) => /^\d+$/.test(p) || p in MESES || p === "primero"));
  } else if (palabras.includes("ayer")) {
    objetivo = sumarDias(hoy, -1);
    usadas = new Set(["ayer"]);
  } else if (!palabras.includes("semana")) {
    objetivo = sumarDias(hoy, extraerDia(texto, hoy));
    usadas = new Set(["manana", "pasado", ...DIAS.map(normalizar)]);
  }
  if (!objetivo || sobra(palabras.filter((p) => !usadas.has(p)), RELLENO_FECHA)) return null;
  return { fecha: iso(objetivo), cuenta: t.includes("falta") || t.includes("quedan") || t.includes("cuantos dias hay") };
}

function responderFecha(datos, { hoy }) {
  const [a, m, d] = datos.fecha.split("-").map(Number);
  const dias = Math.round((Date.UTC(a, m - 1, d) - Date.UTC(hoy.getFullYear(), hoy.getMonth(), hoy.getDate())) / 864e5);
  const larga = fechaLarga(a, m, d);
  let respuesta;
  if (dias === 0) respuesta = `Hoy es ${larga}.`;
  else if (datos.cuenta && dias > 0) respuesta = `${dias === 1 ? "Falta 1 día" : `Faltan ${dias} días`} para el ${larga}.`;
  else if (dias === 1) respuesta = `Mañana es ${larga}.`;
  else if (dias === -1) respuesta = `Ayer fue ${larga}.`;
  else {
    const nota = dias > 0 ? `faltan ${dias} días` : `hace ${-dias} días`;
    respuesta = `El ${d} de ${NOMBRES_MES[m - 1]} de ${a} ${dias > 0 ? "es" : "fue"} ${diaSemana(a, m, d)} (${nota}).`;
  }
  return { respuesta, enlaces: [] };
}

// ---------------------------------------------------------------- calculo

/** "cuanto es 25 por 4?" -> ["25", "*", "4"], o null si no es solo una cuenta. */
function expresion(texto) {
  let t = texto.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "").replace(/[¿?¡!=:]/g, " ").trim();
  // Telefonos y fechas ("099-123-4567", "10/12/2026") no son cuentas
  if (/^\d+([-/])\d+\1\d+$/.test(t.replaceAll(" ", ""))) return null;
  t = (t + " ").replace(INICIO_CALCULO, "").trim();
  for (const [patron, simbolo] of OPERADORES) t = t.replace(patron, ` ${simbolo} `);
  t = t.replace(/[ .,;]+$/, "");
  const piezas = t.match(/\d+(?:[.,]\d+)*|[-+*/^()r]/g) || [];
  if (piezas.join("") !== t.replace(/\s+/g, "") || !piezas.some((p) => "+*/^r-".includes(p))) return null;
  return piezas.some((p) => /^\d/.test(p)) ? piezas : null;
}

class ErrorCuenta extends Error {}
const DEMASIADO = "Ese número es demasiado grande para calcularlo con exactitud.";

/** Calcula la expresion respetando el orden de las operaciones (sin eval). */
function calcular(piezas) {
  let i = 0;
  const ver = () => piezas[i];
  function atomo() {
    const pieza = piezas[i++];
    if (pieza === undefined) throw new SyntaxError("incompleta");
    if (pieza === "r") {
      const valor = ver() === "-" ? signo() : atomo();
      if (valor < 0) throw new ErrorCuenta("La raíz cuadrada de un número negativo no es un número real.");
      return Math.sqrt(valor);
    }
    if (pieza === "(") {
      const valor = suma();
      if (piezas[i++] !== ")") throw new SyntaxError("falta )");
      return valor;
    }
    if (!/^\d/.test(pieza)) throw new SyntaxError("signo suelto");
    return contabilidad.leerNumero(pieza);
  }
  function potencia() {
    const base = atomo();
    if (ver() !== "^") return base;
    i++;
    const exponente = signo();
    if (Math.abs(exponente) > 100 || (base === 0 && exponente < 0) || (base < 0 && !Number.isInteger(exponente))) {
      throw new ErrorCuenta(DEMASIADO);
    }
    const valor = base ** exponente;
    if (!Number.isFinite(valor)) throw new ErrorCuenta(DEMASIADO);
    return valor;
  }
  function signo() {
    if (ver() !== "-") return potencia();
    i++;
    return -signo();
  }
  function producto() {
    let valor = signo();
    while (ver() === "*" || ver() === "/") {
      if (piezas[i++] === "*") valor *= signo();
      else {
        const divisor = signo();
        if (divisor === 0) throw new ErrorCuenta("No se puede dividir para cero.");
        valor /= divisor;
      }
    }
    return valor;
  }
  function suma() {
    let valor = producto();
    while (ver() === "+" || ver() === "-") valor = piezas[i++] === "+" ? valor + producto() : valor - producto();
    return valor;
  }
  const valor = suma();
  if (i < piezas.length) throw new SyntaxError("sobran piezas");
  return valor;
}

/** 1234.5 -> "1.234,5" (hasta 'decimales' cifras, sin ceros de sobra; .5 hacia arriba). */
export function numero(x, decimales = 6) {
  const escala = BigInt(10 ** decimales);
  const valor = BigInt(Math.floor(Math.abs(x) * 10 ** decimales + 0.5));
  const texto = String(valor / escala).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const fraccion = decimales ? String(valor % escala).padStart(decimales, "0").replace(/0+$/, "") : "";
  return (x < 0 && valor ? "-" : "") + texto + (fraccion ? "," + fraccion : "");
}

function detectarCalculo(texto) {
  const piezas = expresion(texto);
  if (!piezas) return null;
  let valor;
  try {
    valor = calcular(piezas);
  } catch (error) {
    return error instanceof ErrorCuenta ? { error: error.message } : null;
  }
  if (Math.abs(valor) > MAXIMO_CALCULO) return { error: DEMASIADO };
  const simbolos = { "*": "×", "/": "÷", r: "√" };
  const escrita = piezas.map((p) => (/^\d/.test(p) ? numero(contabilidad.leerNumero(p)) : simbolos[p] ?? p)).join(" ")
    .replaceAll("( ", "(").replaceAll(" )", ")").replaceAll("√ ", "√").replaceAll(" ^ ", "^");
  return { expresion: escrita, valor };
}

const responderCalculo = (datos) =>
  ({ respuesta: datos.error || `${datos.expresion} = ${numero(datos.valor)}`, enlaces: [] });

// ---------------------------------------------------------------- divisas

function detectarDivisas(t, pais) {
  let relleno = ` ${t} `;
  const halladas = [];
  const alias = { ...ALIAS_MONEDA };
  const local = MONEDA_PAIS[pais];
  // "pesos" a secas: los del pais de la persona, si usa pesos
  if (["cop", "mxn", "ars", "clp", "uyu", "dop"].includes(local)) Object.assign(alias, { pesos: local, peso: local });
  const nombres = Object.keys(alias).sort((a, b) => b.length - a.length || (a < b ? -1 : 1));
  for (const nombre of nombres) {
    // Cada forma se tapa al encontrarla: "pesos colombianos" no cuenta otra vez como "pesos"
    let i;
    while ((i = relleno.indexOf(` ${nombre} `)) >= 0) {
      halladas.push([i, alias[nombre]]);
      relleno = relleno.slice(0, i + 1) + "_".repeat(nombre.length) + relleno.slice(i + 1 + nombre.length);
    }
  }
  halladas.sort((a, b) => a[0] - b[0]);
  let resto = trozos(relleno).filter((p) => !/^_+$/.test(p));
  // "el dolar en Colombia": la segunda moneda es la del pais
  if (halladas.length === 1) {
    const nombrado = Object.keys(MONEDA_PAIS).find((p) => relleno.includes(` ${p} `));
    if (nombrado) {
      resto = resto.filter((p) => !nombrado.split(" ").includes(p));
      if (MONEDA_PAIS[nombrado] !== halladas[0][1]) halladas.push([relleno.length, MONEDA_PAIS[nombrado]]);
    }
  }
  if (!halladas.length || halladas.length > 2 || sobra(resto.filter((p) => !/^\d+$/.test(p)), RELLENO_DIVISA)) return null;
  if (halladas.length === 1 && !resto.some((p) => PIDE_COTIZACION.has(p))) return null;
  return halladas.map(([, codigo]) => codigo);
}

/** La cantidad de dinero de la frase (1 si no hay); null si hay varias. */
function cantidadDe(texto) {
  const cifras = texto.match(/\d+(?:[.,]\d+)*/g) || [];
  if (!cifras.length) return 1;
  if (cifras.length > 1) return null;
  // "50 mil pesos", "2 millones de pesos"
  const t = normalizar(texto);
  const factor = /\d (millon|millones)\b/.test(t) ? 1e6 : /\d mil\b/.test(t) ? 1e3 : 1;
  return contabilidad.leerNumero(cifras[0]) * factor;
}

let divisasCargadas = null;
/** La copia diaria de las tasas (se descarga una vez). */
export function cargarDivisas(url = "datos/divisas.json") {
  divisasCargadas ??= fetch(url).then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  });
  return divisasCargadas;
}

/** Tasas en vivo o, si no responde, la copia diaria del sitio. */
async function tasas(obtenerJson, copia) {
  try {
    const datos = await obtenerJson(URL_DIVISAS, {});
    if (!datos.date || !datos.usd) throw new Error("sin tasas");
    return { fecha: datos.date, porDolar: datos.usd, esCopia: false };
  } catch {
    const datos = await copia();
    return { fecha: datos.date, porDolar: datos.usd, esCopia: true };
  }
}

/** Dos decimales; las cantidades menores que 1, con mas cifras para que no salga 0,00. */
const monto = (x) => (Math.abs(x) >= 1 || x === 0 ? contabilidad.dinero(x) : numero(x, Math.abs(x) < 0.01 ? 6 : 4));
const enMoneda = (x, codigo) => `${monto(x)} ${MONEDAS[codigo][x === 1 ? 0 : 1]}`;

async function responderDivisas(datos, { obtenerJson, pais, copia }) {
  const { fecha, porDolar, esCopia } = await tasas(obtenerJson, copia);
  const { de: origen, a: destino, cantidad } = datos;
  const local = MONEDA_PAIS[pais];
  let destinos;
  if (destino) destinos = [destino];
  else if (origen === "usd") {
    destinos = [...(local && local !== "usd" ? [local] : []), ...COMPARAR_DOLAR.filter((m) => m !== local)];
  } else destinos = ["usd", ...(local && local !== "usd" && local !== origen ? [local] : [])];
  const convertidos = destinos.map((d) => enMoneda(cantidad * porDolar[d] / porDolar[origen], d));
  const [a, m, d] = fecha.split("-");
  const nota = esCopia ? "copia guardada en el sitio, " : "";
  const cuerpo = convertidos.length === 1
    ? `${enMoneda(cantidad, origen)} = ${convertidos[0]}.`
    : `${enMoneda(cantidad, origen)} equivale a:\n${convertidos.map((c) => `- ${c}`).join("\n")}`;
  return { respuesta: `${cuerpo}\nTasa de referencia del ${d}/${m}/${a} (${nota}currency-api). Los bancos y casas de cambio ` +
    "cobran un margen: el valor final puede variar.", enlaces: [] };
}

// --------------------------------------------------------------- cercanos

function detectarCercanos(texto, t, palabras) {
  const relleno = ` ${t} `;
  const tiene = (n) => relleno.includes(` ${n} `);
  let nombre = Object.keys(MARCAS).find(tiene);
  let datos;
  if (nombre) datos = { busqueda: MARCAS[nombre], frase: MARCAS[nombre], tipos: null };
  else {
    for (const [nombres, busqueda, frase, tipos] of CATEGORIAS) {
      for (const n of nombres) {
        if (tiene(n) && (!nombre || n.length > nombre.length)) { nombre = n; datos = { busqueda, frase, tipos }; }
      }
    }
    if (!nombre) return null;
  }
  const delTipo = nombre.split(" ");
  const cerca = CERCA.test(t) || pideUbicacion(texto);
  let lugar = cerca ? null : extraerLugar(texto);
  // "restaurantes en el parque": un sitio generico no es una ciudad
  if (lugar && (trozos(normalizar(lugar)).some((p) => delTipo.includes(p)) || esSitioLocal(lugar))) lugar = null;
  if (sobra(sinNombre(palabras, lugar).filter((p) => !delTipo.includes(p)), RELLENO_CERCA)) return null;
  // "como llego al parque de las iguanas" es una ruta a un sitio concreto
  if (!cerca && ["como", "llegar", "llego", "ir"].some((p) => palabras.includes(p))) return null;
  // "donde queda la iglesia": pregunta por un sitio concreto, no por los cercanos
  if (!cerca && !lugar && ["el", "la"].some((p) => palabras.includes(p)) && datos.tipos) return null;
  return { ...datos, lugar };
}

async function responderCercanos(datos, { obtenerJson, pais, obtenerUbicacion }) {
  const { busqueda, lugar: lugarN } = datos;
  const enlace = { etiqueta: `Ver ${busqueda} (Google Maps)`,
    url: viajes.enlaceMapsBuscar(lugarN ? `${busqueda} en ${lugarN}` : `${busqueda} cerca de mi`) };
  let donde = lugarN ? `en ${lugarN}` : "cerca de ti";
  let sitios, punto;
  try {
    punto = lugarN ? await clima.geocodificar(lugarN, obtenerJson, pais) : await viajes.ubicacion(obtenerUbicacion, "");
    sitios = await viajes.sitiosNominatim(punto.latitud, punto.longitud, lugarN ? [RADIO_CIUDAD] : RADIOS_CERCA,
      [datos.frase], datos.tipos, obtenerJson, SITIOS_SUFICIENTES, SITIOS_MAXIMOS * 3);
  } catch {
    return { respuesta: `Aquí puedes ver ${busqueda} ${donde} en Google Maps:`, enlaces: [enlace] };
  }
  // Los sitios sin nombre solo se muestran si hay pocos con nombre
  const conNombre = sitios.filter((s) => s.nombre);
  sitios = (conNombre.length >= SITIOS_SUFICIENTES ? conNombre : sitios).slice(0, SITIOS_MAXIMOS);
  if (!sitios.length) {
    return { respuesta: `No encontré ${busqueda} ${donde} en OpenStreetMap. Prueba en Google Maps:`, enlaces: [enlace] };
  }
  if (lugarN) donde = `en ${punto.nombre}`;
  const lineas = [`${mayuscula(busqueda)} ${donde} (OpenStreetMap):`, ...sitios.map((s) =>
    `- ${s.nombre || "Sin nombre"}, ${viajes.textoDistancia(s.distancia)}${lugarN ? " del centro" : ""}`)];
  const enlaces = sitios.slice(0, viajes.ENLACES_PARADAS).map((s) => ({
    etiqueta: s.nombre || `Sitio ${viajes.textoDistancia(s.distancia)}`,
    url: viajes.enlaceMapsBuscar(`${s.latitud},${s.longitud}`) }));
  return { respuesta: lineas.join("\n"), enlaces: [...enlaces, enlace] };
}

// -------------------------------------------------------------- distancia

function detectarDistancia(texto, t, palabras) {
  if (!DISTANCIA.test(t)) return null;
  const limpio = unirNombres(texto.replace(/[¿?¡!.;:"]/g, " ").replace(/\s+/g, " ").trim().replace(COLA_VIAJE, ""));
  const m = limpio.match(ENTRE), lejos = limpio.match(LEJOS);
  const { origen, destino } = m ? { origen: m[1], destino: m[2] }
    : lejos ? { origen: lejos[2], destino: lejos[1] } : extraerRuta(limpio);
  const aqui = pideUbicacion(texto);
  if (!destino || (!origen && !aqui)) return null;
  if (sobra(sinNombre(sinNombre(palabras, origen), destino), RELLENO_DISTANCIA)) return null;
  return { origen: aqui ? null : origen, destino };
}

async function responderDistancia(datos, { obtenerJson, pais, obtenerUbicacion }) {
  const destino = await clima.geocodificar(datos.destino, obtenerJson, pais);
  const origen = datos.origen
    ? await clima.geocodificar(datos.origen, obtenerJson, pais)
    : await viajes.ubicacion(obtenerUbicacion, "¿Desde dónde? Por ejemplo: 'distancia entre Quito y Cuenca'.");
  const km = viajes.distanciaKm(origen.latitud, origen.longitud, destino.latitud, destino.longitud);
  return {
    respuesta: `Entre ${origen.nombre} y ${destino.nombre} hay unos ${numero(clima.redondear(km))} km en línea recta. ` +
      "Por carretera es más: Google Maps te da los kilómetros y el tiempo con el tráfico de ahora.",
    enlaces: [{ etiqueta: "Ver la ruta en carro (Google Maps)",
      url: viajes.enlaceMapsRuta(`${destino.latitud},${destino.longitud}`, `${origen.latitud},${origen.longitud}`) }],
  };
}

// ------------------------------------------------------------- emergencia

function responderEmergencia(datos, { pais }) {
  const lugar = datos.pais || pais;
  const numeros = lugar in NUMEROS_EMERGENCIA
    ? `En ${contabilidad.NOMBRES_PAIS[lugar]} marca ${NUMEROS_EMERGENCIA[lugar]}.`
    : "Marca el número de emergencias de tu país (112 en Europa, 911 en gran parte de América).";
  if (datos.crisis) {
    return {
      respuesta: "Siento mucho que estés pasando por esto. No tienes que llevarlo a solas: habla ahora con alguien de " +
        `confianza. Si estás en peligro, pide ayuda ya. ${numeros} Yo soy un programa y no puedo llamar por ti, ` +
        "pero en esta página encuentras líneas de ayuda gratuitas de tu país.",
      enlaces: [{ etiqueta: "Líneas de ayuda por país", url: "https://findahelpline.com/es" }],
    };
  }
  return { respuesta: `${numeros} Yo no puedo llamar por ti. Si hay peligro, llama ya desde tu teléfono.`, enlaces: [] };
}

// ---------------------------------------------------------------- entrada

/** La intencion del modelo que corresponde seguro a la frase, o null si decide el modelo. */
export function forzar(texto) {
  const t = normalizar(texto);
  if (HORA_SOL.test(t)) return "pronostico";
  if (CLIMA_INGLES.test(t)) return t.includes("tomorrow") || t.includes("forecast") ? "pronostico" : "clima_actual";
  if (SIN_DATOS.test(t) && !COMPRA.test(t)) return "otro";
  if (UV.test(t) && !COMPRA.test(t)) return "clima_actual";
  return NOTICIAS.test(t) ? "otro" : null;
}

/** [intencion, datos] si alguna regla reconoce la frase; null si decide el modelo. */
export function detectar(texto, hoy = new Date(), pais = contabilidad.PAIS_POR_DEFECTO) {
  const t = normalizar(texto);
  const palabras = trozos(t);
  if (!palabras.length) return null;
  if (CRISIS.test(t)) return ["emergencia", { crisis: true, pais: null }];
  let datos = detectarCercanos(texto, t, palabras);
  if (datos) return ["cercanos", datos];
  if (EMERGENCIA.test(t) && palabras.length <= 12) {
    return ["emergencia", { crisis: false, pais: Object.keys(NUMEROS_EMERGENCIA).find((p) => ` ${t} `.includes(` ${p} `)) ?? null }];
  }
  if (IDENTIDAD_RX.test(t)) return ["identidad", {}];
  if (GRACIAS.test(t) && palabras.length <= 5) return ["gracias", {}];
  if (ANIMO_RX.test(t)) return ["saludo", {}];
  if (QUEJA.test(t)) return ["queja", {}];
  if ((datos = detectarCalculo(texto))) return ["calculo", datos];
  const monedas = detectarDivisas(t, pais);
  const cantidad = monedas ? cantidadDe(texto) : null;
  if (cantidad !== null && new Set(monedas).size === monedas.length) {
    return ["divisas", { de: monedas[0], a: monedas[1] ?? null, cantidad }];
  }
  if ((datos = detectarHora(texto, t, palabras))) return ["hora", datos];
  if ((datos = detectarFecha(texto, t, palabras, hoy))) return ["fecha", datos];
  if ((datos = detectarDistancia(texto, t, palabras))) return ["distancia", datos];
  return null;
}

// Temas de este modulo que aceptan preguntas de seguimiento ("¿y en Madrid?", "¿y el euro?", "¿y farmacias?")
export const CON_SEGUIMIENTO = new Set(["hora", "divisas", "cercanos"]);
const INTENTOS = { hora: ["que hora es {}", "que hora es en {}"], divisas: ["a cuanto esta {}"], cercanos: ["{} cerca"] };

/** La pregunta completa de un seguimiento ya sin la "y" del inicio, o null. */
export function seguir(resto, intencion, hoy = new Date(), pais = contabilidad.PAIS_POR_DEFECTO, anterior = null) {
  if (detectar(resto, hoy, pais)) return resto;
  // "20 euros a dolares" y luego "¿y a libras?": la misma cantidad en otra moneda
  const previo = anterior && intencion === "divisas" ? detectar(anterior, hoy, pais) : null;
  if (previo?.[0] === "divisas" && /^(a|en) /.test(normalizar(resto))) {
    const datos = previo[1];
    const frase = `${numero(datos.cantidad)} ${MONEDAS[datos.de][1]} ${resto}`;
    const reconocido = detectar(frase, hoy, pais);
    if (reconocido?.[0] === "divisas" && reconocido[1].a) return frase;
  }
  for (const intento of INTENTOS[intencion] || []) {
    const frase = intento.replace("{}", resto);
    const reconocido = detectar(frase, hoy, pais);
    // "que hora es mañana" no es otra pregunta de hora: hace falta un lugar
    if (reconocido?.[0] === intencion && (intencion !== "hora" || reconocido[1].lugar)) return frase;
  }
  return null;
}

const RESPONDEDORES = {
  hora: responderHora, fecha: responderFecha, calculo: responderCalculo, divisas: responderDivisas,
  cercanos: responderCercanos, distancia: responderDistancia, emergencia: responderEmergencia,
  identidad: () => ({ respuesta: IDENTIDAD, enlaces: [] }), gracias: () => ({ respuesta: DE_NADA, enlaces: [] }),
  saludo: () => ({ respuesta: ANIMO, enlaces: [] }), queja: () => ({ respuesta: PERDON, enlaces: [] }),
};

/** {respuesta, enlaces} de una utilidad ya reconocida con detectar. */
export async function responder(intencion, datos, { obtenerJson = clima.obtenerJsonHttp, hoy = new Date(),
  ahora = new Date(), zona, obtenerUbicacion, pais = contabilidad.PAIS_POR_DEFECTO, copia = cargarDivisas } = {}) {
  return RESPONDEDORES[intencion](datos, { obtenerJson, hoy, ahora, zona, obtenerUbicacion, pais, copia });
}
