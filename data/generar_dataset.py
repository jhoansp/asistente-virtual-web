"""
Genera el dataset de entrenamiento de intenciones a partir de plantillas.

Cada plantilla puede llevar {lugar}, que se reemplaza por ciudades y paises
de una lista, y {destino}, que se reemplaza por otro lugar distinto (rutas). El resultado se guarda en data/intenciones.csv con columnas
texto,intencion.

Las frases de prueba (data/prueba_manual.csv) NO se generan aqui: se escriben
a mano para medir el modelo con frases que nunca vio en forma de plantilla.
"""

import csv
import json
import random
import re
import sys
from pathlib import Path

# Semilla fija para que el dataset sea reproducible en cada ejecucion
random.seed(42)

# Lugares usados para rellenar {lugar}: mezcla de ciudades y paises
LUGARES = [
    "Quito", "Guayaquil", "Cuenca", "Lima", "Bogota", "Caracas", "Santiago",
    "Buenos Aires", "Montevideo", "La Paz", "Asuncion", "Ciudad de Mexico",
    "Madrid", "Barcelona", "Paris", "Londres", "Berlin", "Roma", "Lisboa",
    "Tokio", "Pekin", "Seul", "Sidney", "Nueva York", "Los Angeles",
    "Toronto", "El Cairo", "Moscu", "Dubai", "Bangkok",
    "Ecuador", "Peru", "Colombia", "Argentina", "Chile", "Espana",
    "Francia", "Japon", "Alemania", "Italia", "Canada", "Australia",
]

# Plantillas por intencion. Se buscan formas variadas de pedir lo mismo.
PLANTILLAS = {
    "clima_actual": [
        "que clima hace en {lugar}",
        "como esta el clima en {lugar}",
        "como esta el tiempo en {lugar} ahora",
        "temperatura en {lugar}",
        "cual es la temperatura actual en {lugar}",
        "esta lloviendo en {lugar}",
        "hace frio en {lugar}",
        "hace calor en {lugar} ahorita",
        "dime el clima de {lugar}",
        "clima {lugar}",
        "quiero saber el clima en {lugar} hoy",
        "cuantos grados hay en {lugar}",
        "como esta el dia en {lugar}",
        "que tiempo hace ahora mismo en {lugar}",
        # Formas comunes que faltaban ("hace sol", pedir con "me puedes decir")
        "hace sol en {lugar}",
        "me puedes decir el clima de {lugar}",
        "podrias decirme la temperatura en {lugar}",
        # "tiene" tambien se usa para el clima, no solo para episodios de anime
        "cuantos grados tiene {lugar} hoy",
    ],
    "pronostico": [
        "va a llover manana en {lugar}",
        "pronostico para {lugar}",
        "pronostico del tiempo en {lugar} esta semana",
        "como estara el clima manana en {lugar}",
        "que clima habra el fin de semana en {lugar}",
        "temperatura de manana en {lugar}",
        "lloverá pasado manana en {lugar}",
        "clima de los proximos dias en {lugar}",
        "como va a estar el tiempo en {lugar} el lunes",
        "dame el pronostico extendido de {lugar}",
        "hara frio manana en {lugar}",
        "previsión del tiempo para {lugar}",
        # Dias de la semana: antes salian con poca confianza
        "va a llover el domingo en {lugar}",
        "como estara el tiempo el viernes en {lugar}",
        "que clima habra el martes en {lugar}",
        "el sabado hara calor en {lugar}",
        "temperatura del jueves en {lugar}",
    ],
    # Consejos a partir del pronostico (se responden con lluvia, temperatura y UV)
    "paraguas": [
        "necesito paraguas en {lugar}",
        "llevo paraguas hoy en {lugar}",
        "debo llevar paraguas manana en {lugar}",
        "hace falta paraguas en {lugar}",
        "me llevo el paraguas en {lugar}",
        "necesito sombrilla en {lugar}",
        "tengo que llevar impermeable en {lugar}",
        "saco el paraguas el sabado en {lugar}",
        "sera necesario el paraguas en {lugar} manana",
        "llevo paraguas o no en {lugar}",
        "necesito paraguas", "llevo paraguas hoy", "me hace falta el paraguas",
        # "impermeable" tambien es para la lluvia
        "llevo impermeable manana en {lugar}", "necesito impermeable hoy", "me pongo el impermeable",
    ],
    "ropa": [
        "que ropa me pongo en {lugar}",
        "como me visto hoy en {lugar}",
        "que me pongo manana en {lugar}",
        "necesito abrigo en {lugar}",
        "llevo chaqueta a {lugar}",
        "debo llevar chompa en {lugar}",
        "que ropa llevo para {lugar} el viernes",
        "me pongo manga corta en {lugar}",
        "como debo vestirme en {lugar} manana",
        "hace falta sueter en {lugar}",
        "que ropa me pongo", "como me visto hoy", "necesito abrigo",
    ],
    # Viajes: se responden con enlaces (sin API keys) a buscadores y apps
    "vuelo": [
        "quiero un vuelo de {lugar} a {destino}",
        "vuelos de {lugar} a {destino}",
        "busca vuelos desde {lugar} hasta {destino}",
        "cuanto cuesta volar de {lugar} a {destino}",
        "pasajes de avion a {destino} desde {lugar}",
        "vuelos baratos a {lugar}",
        "quiero viajar en avion a {lugar}",
        "que vuelos hay a {lugar} el viernes",
        "vuelo a {lugar} manana",
        "cual es el aeropuerto de {lugar}",
        "aeropuerto mas cercano a {lugar}",
        "que vuelos hay desde aqui a {lugar}",
        "aeropuerto mas cercano", "que aeropuerto hay cerca de mi",
        "quiero comprar un vuelo", "busca vuelos baratos",
    ],
    "taxi": [
        "pide un taxi a {lugar}",
        "necesito un uber de {lugar} a {destino}",
        "cuanto cuesta un taxi de {lugar} a {destino}",
        "llevame en taxi hasta {lugar}",
        "quiero un uber para ir a {lugar}",
        "taxi desde {lugar} al aeropuerto",
        "pideme un carro a {lugar}",
        "cuanto cobra un uber hasta {lugar}",
        "llama un taxi", "pide un uber", "taxi al aeropuerto",
        "necesito un taxi aqui", "uber al aeropuerto", "quiero un didi",
    ],
    "transporte": [
        "como llego en bus a {lugar}",
        "que bus me lleva a {lugar}",
        "como voy en metro de {lugar} a {destino}",
        "ruta en transporte publico hasta {lugar}",
        "estaciones de metro en {lugar}",
        "paradas de bus en {lugar}",
        "hay tren de {lugar} a {destino}",
        "como llegar a {lugar} en transporte publico",
        "paradas de bus cerca", "metro mas cercano", "donde esta la parada de bus",
        "estacion de tren cerca de mi", "que bus pasa por aqui", "transporte publico cerca",
    ],
    # Calculos sin API: IVA, porcentajes, intereses, prestamos, depreciacion y margen
    "contabilidad": [
        "cuanto es el iva de 100", "calcula el iva de 250", "precio con iva de 80",
        "112 con iva incluido", "quitale el iva a 345", "iva en espana de 1200",
        "iva 12% de 50", "cuanto es el 20% de 150", "saca el 15 por ciento de 300",
        "descuento del 30% en 90", "cuanto pago con 25% de descuento en 60",
        "interes simple de 1000 al 5% por 3 anos", "interes compuesto de 5000 al 8% por 10 anos",
        "cuanto gano si invierto 2000 al 6% por 5 anos", "ahorro 500 al 4% anual durante 24 meses",
        "cuota de un prestamo de 10000 al 12% a 24 meses", "credito de 3000 al 15% a 18 meses",
        "hipoteca de 80000 al 9% a 20 anos", "cuanto pago al mes por un prestamo de 5000",
        "depreciacion de 5000 en 5 anos", "depreciacion lineal de un carro de 20000 en 10 anos",
        "margen si compro a 80 y vendo a 100", "que ganancia tengo si compro a 15 y vendo a 22",
        "calcula la utilidad de costo 40 y venta 55", "ayudame con contabilidad",
        "calculadora de intereses", "como calculo el iva",
    ],
    # Deportes: ESPN y TheSportsDB
    "deportes": [
        "quien gano el partido", "como quedo el barcelona", "resultado del real madrid", "cuando juega liga de quito",
        "proximo partido del barcelona", "como le fue al emelec", "tabla de la liga espanola",
        "tabla de posiciones de la premier", "en que puesto va el atletico", "resultados de la champions",
        "partidos de hoy de la liga", "quien gano el partido del boca", "como van los lakers",
        "marcador del partido de river", "como va la liga ecuatoriana", "resultados de futbol",
        "quien va primero en la nba", "partidos de la nfl", "ultimo partido del manchester united",
        "a que hora juega el psg", "gano el bayern", "clasificacion de la serie a", "lider de la bundesliga",
        "como quedo el partido de anoche", "cuando es el proximo partido de independiente del valle",
        "resultados de la libertadores", "marcador de los yankees", "como quedo el clasico",
        "como quedo el {equipo}", "cuando juega {equipo}", "resultado del {equipo}",
        "como salio el {equipo} ayer", "quien gano el {equipo} o el rival", "en que lugar va el {equipo}",
        "proximo partido de {equipo}", "como le fue a {equipo} anoche",
    ],
    # Bolsa y criptomonedas: copia diaria de Yahoo Finance y CoinGecko en vivo
    "bolsa": [
        "como esta la bolsa hoy", "como va la bolsa", "a cuanto esta el bitcoin hoy",
        "como esta el ethereum", "cuanto esta la accion de apple", "en cuanto esta el dogecoin", "precio del bitcoin", "cuanto vale el bitcoin",
        "cotizacion de apple", "como van las acciones de tesla", "acciones de nvidia", "en que invertir",
        "mejores inversiones", "que acciones subieron hoy", "que acciones bajaron hoy",
        "como esta el mercado de valores", "precio de ethereum", "como estan las criptomonedas",
        "como va el s&p 500", "el nasdaq subio o bajo", "dow jones hoy",
        "me conviene comprar acciones de amazon", "cual es la mejor accion para invertir",
        "rendimiento de microsoft", "wall street hoy", "cripto hoy", "vale la pena invertir en bitcoin",
        "cuanto cotiza el etf del oro", "acciones de coca cola", "resumen de la bolsa de valores",
        "como va el mercado", "como esta el mercado hoy", "que tal los mercados",
        "precio de {activo}", "como va {activo}", "cuanto vale {activo} hoy", "cotizacion de {activo}",
        "subio o bajo {activo}", "conviene invertir en {activo}",
    ],
    # Compras: busquedas en tiendas y comparacion de precios que da el usuario
    "compras": [
        "donde compro un iphone", "donde puedo comprar una laptop barata", "precio de un iphone 15",
        "cuanto cuesta un iphone", "cuanto cuesta una playstation 5", "ofertas de televisores", "busca audifonos baratos",
        "donde venden zapatillas nike", "quiero comprar una bicicleta", "me conviene comprar en amazon",
        "comparar precios de un celular", "el iphone cuesta 1200 aqui y 900 en amazon",
        "vale 500 aca y 400 en ebay me conviene", "tienda donde comprar una nevera", "descuentos en laptops",
        "donde consigo una tablet", "compras en aliexpress", "me sale mas barato traerlo de afuera",
        "cuanto cuesta traer un celular de amazon", "precio de una refrigeradora", "comprar un reloj samsung",
        "ofertas de celulares", "donde encuentro una consola barata", "quiero un televisor de 55 pulgadas",
        "donde compro {producto}", "precio de {producto}", "ofertas de {producto}",
        "cuanto cuesta {producto} en amazon", "busco {producto} barato", "{producto} cuesta 500 aqui y 400 afuera",
    ],
    # Anime: Kitsu y Jikan (MyAnimeList), sin API key
    "anime": [
        "de que trata naruto", "informacion del anime one piece", "cuantos episodios tiene bleach",
        "de que va attack on titan", "puntuacion de kimetsu no yaiba", "es bueno el anime death note",
        "sinopsis de jujutsu kaisen", "cuando salio dragon ball z", "dime sobre el anime frieren",
        "top anime", "mejores animes de la historia", "recomiendame un anime",
        "animes de esta temporada", "que animes se estrenan ahora", "estrenos de anime",
        "ranking de anime", "animes populares", "busca el anime spy x family",
        "cuantas temporadas tiene haikyuu", "que anime me recomiendas", "datos del anime chainsaw man",
    ],
    "saludo": [
        "hola", "buenas", "buenos dias", "buenas tardes", "buenas noches",
        "hola que tal", "hey", "que mas", "saludos", "holi",
        "hola asistente", "buen dia", "que onda", "hola como estas", "que tal", "que tal todo",
        "hola amigo",
    ],
    "despedida": [
        "adios", "chao", "hasta luego", "nos vemos", "gracias adios",
        "eso es todo", "hasta pronto", "bye", "me voy", "muchas gracias chao",
        "listo gracias", "hasta manana",
        "hasta la vista", "nos vemos luego", "bueno adios", "hasta otra", "cuidate chao",
    ],
    "ayuda": [
        "ayuda", "que puedes hacer", "como funcionas", "que sabes hacer",
        "para que sirves", "como te uso", "necesito ayuda",
        "que preguntas puedo hacerte", "explicame que haces",
        "cuales son tus funciones", "no se como usarte", "instrucciones",
        "como se usa esta app", "como se usa orbi",
        # Orbi hace mas cosas: formas generales de preguntar que sabe hacer
        "en que me puedes ayudar", "que temas conoces", "que otras cosas haces",
        "que mas sabes hacer", "que tipo de preguntas respondes", "como funciona esta app",
    ],
    "otro": [
        "cuentame un chiste", "cuanto es dos mas dos", "raiz cuadrada de 81", "quien descubrio america",
        "que significa resiliencia", "resuelve esta ecuacion",
        "recomiendame una pelicula", "que hora es", "cual es tu nombre",
        "pon musica", "traduce hola al ingles", "quien es el presidente",
        "busca restaurantes cerca", "cual es la capital de francia",
        "me gusta el futbol", "abre youtube", "escribe un poema",
        "como hago arroz",
    ],
}

# Cuantas frases generar por cada plantilla que lleva {lugar}
# Formas extra de pedir cada cosa, halladas con la prueba masiva
# (src/evaluar_comprension.py): verbos como "investiga", "averigua", "buscame",
# frases largas y formas de hablar del dia a dia. No copian las frases de la
# prueba: son patrones generales para que el modelo aprenda la idea.
PLANTILLAS_EXTRA = {
    "compras": [
        "investiga el precio de {producto}", "averigua cuanto cuesta {producto}", "buscame {producto} en oferta",
        "encuentrame {producto} barato", "estoy buscando {producto}", "ando buscando {producto} que no sea caro",
        "quiero comprar {producto} que me recomiendas", "que ofertas hay de {producto}", "hay promociones de {producto}",
        "cuanto sale {producto}", "que precio tiene {producto}", "cual es el precio de {producto}",
        "cuanto vale {producto}", "en cuanto esta {producto}", "donde consigo {producto}",
        "donde venden {producto}", "en que tienda hay {producto}", "me conviene comprar {producto} afuera",
        "necesito {producto} donde lo compro", "quiero ver precios de {producto}", "compara precios de {producto}",
        "busca descuentos de {producto}", "{producto} usado precio", "{producto} nuevo cuanto cuesta",
        "dime que ofertas encuentras de {producto}", "ayudame a conseguir {producto}",
        "vale la pena traer {producto} de estados unidos", "cuanto cuesta traer {producto} por courier",
        "{producto} cuesta 900 aca y 700 afuera con envio de 50", "me lo venden a 300 aqui y en ebay a 250",
        "quiero regalar {producto} donde lo encuentro", "precio de {producto} de segunda mano",
        "tienda online para comprar {producto}", "promociones de black friday", "ofertas del cyber monday",
        # Con palabras de tiempo (que no lo confundan con el pronostico)
        "ofertas de {producto} este fin de semana", "descuentos de hoy en {producto}",
        "promociones de manana en {producto}", "rebajas de fin de ano", "ofertas de la semana en ropa",
    ],
    "bolsa": [
        "como le fue a {activo} en la bolsa", "como cerro {activo}", "cuanto subio {activo}",
        "como cerraron las acciones hoy", "cuanto bajo la bolsa", "que paso con las acciones de {activo}",
        "en que acciones invierto mi dinero", "donde invierto mi plata", "que cripto me recomiendas",
        "cual cripto subio mas hoy", "rendimiento de {activo} este ano", "como van las criptos",
        "acciones de {activo} hoy", "la bolsa subio o bajo", "valor de la accion de {activo}",
    ],
    "deportes": [
        "como salio el partido del {equipo}", "contra quien juega {equipo}", "a que hora juega {equipo}",
        "quien gano el partido del {equipo}", "como va el {equipo} en la tabla", "en que puesto esta {equipo}",
        "cuando es el partido del {equipo}", "marcador del {equipo}", "resultados del futbol de ayer",
        "quien va primero en la liga", "como van las posiciones", "resultados de anoche",
        "que partidos hay hoy", "hay futbol hoy", "como va la champions", "como quedo el derbi",
    ],
    "clima_actual": [
        "sensacion termica en {lugar}", "cuanta humedad hay en {lugar}", "hay viento en {lugar}",
        "esta nublado en {lugar}", "esta nevando en {lugar}", "como anda el clima en {lugar}",
        "que tal el clima en {lugar}", "clima actual en {lugar}", "como esta el clima", "que clima hace",
        "cuantos grados hace", "hace calor", "hace frio", "como esta el tiempo aqui", "que temperatura hace",
        "el clima de hoy en {lugar}", "hay sol en {lugar} ahora",
        # Presente con "llueve" y "la temperatura de" (no son pronostico)
        "llueve ahora en {lugar}", "esta lloviendo ahorita en {lugar}", "llueve en este momento en {lugar}",
        "la temperatura de {lugar}", "temperatura ahorita en {lugar}", "necesito saber el clima de {lugar}",
        "quiero saber cuantos grados hay en {lugar}", "esta cayendo agua en {lugar}",
    ],
    "pronostico": [
        "hay probabilidad de lluvia en {lugar}", "lloverá esta tarde en {lugar}", "como amanece manana en {lugar}",
        "que tiempo hara manana", "va a llover manana", "pronostico de la semana", "como estara el clima el sabado",
        "habra tormenta en {lugar}", "va a granizar en {lugar}", "el clima de la proxima semana en {lugar}",
        "lloverá esta noche", "que temperatura habra manana en {lugar}", "el fin de semana llueve en {lugar}",
    ],
    "paraguas": [
        "me voy a mojar si salgo en {lugar}", "salgo con paraguas", "cargo sombrilla hoy", "llevo sombrilla",
        "conviene llevar paraguas en {lugar}", "necesitare paraguas esta tarde", "me mojo si no llevo paraguas",
        "llevo paraguas o me arriesgo", "sombrilla si o no",
    ],
    "ropa": [
        "que debo vestir en {lugar}", "con que ropa salgo hoy", "que me pongo para salir", "llevo chompa",
        "me pongo short o pantalon", "llevo chaqueta o no", "que ropa llevo de viaje a {lugar}",
        "que me pongo para el frio", "ropa para el calor de {lugar}", "me abrigo o no",
        "que me visto para ir a la playa", "necesito bufanda en {lugar}",
        "recomiendame que ropa usar en {lugar}", "que recomiendas que me ponga en {lugar}",
        "que ropa me recomiendas para {lugar}", "que es mejor ponerse hoy", "ropa adecuada para {lugar} manana",
    ],
    "vuelo": [
        "como llego en avion a {lugar}", "encuentra un descuento para volar a {lugar}",
        "hay ofertas de vuelos a {lugar}", "boletos de avion a {lugar}", "pasaje aereo a {lugar}",
        "aerolineas que vuelan a {lugar}", "vuelo de ida y vuelta a {lugar}", "codigo del aeropuerto de {lugar}",
        "cuanto cuesta el pasaje a {lugar}", "quiero volar a {lugar}", "vuelos en oferta", "tickets de avion",
        "precio del pasaje de avion de {lugar} a {destino}", "cuanto vale un boleto a {lugar}",
        "necesito volar urgente a {lugar}", "que aeropuertos hay en {lugar}",
    ],
    "taxi": [
        "hay taxis seguros en {lugar}", "que app uso para pedir taxi en {lugar}", "transporte privado a {lugar}",
        "consigueme un carro", "pide un cabify", "quiero un indrive", "llamame un taxi", "pideme un uber",
        "cuanto cobra el taxi hasta {lugar}", "necesito que me lleven a {lugar}", "taxi ya",
        # Taxi a un sitio de la ciudad
        "quiero un taxi a {sitio}", "pide un uber a {sitio}", "taxi a {sitio}", "necesito un taxi para ir a {sitio}",
        "pideme un carro hasta {sitio}", "llevame en uber a {sitio}",
    ],
    "transporte": [
        "donde tomo el bus en {lugar}", "parada mas cercana", "donde tomo el metro", "hay trolebus cerca",
        "donde esta la estacion mas cercana", "rutas de bus en {lugar}", "linea de metro en {lugar}",
        "como me muevo en bus por {lugar}", "tranvia en {lugar}", "metrovia cerca", "ecovia cerca de aqui",
        "transporte publico en {lugar}",
        # Como llegar a un sitio de la ciudad (ruta en Google Maps)
        "como llego a {sitio}", "como llegar a {sitio}", "quiero llegar a {sitio}", "quiero ir a {sitio}",
        "como voy a {sitio}", "indicame como llegar a {sitio}", "dame la ruta a {sitio}",
        "como llego a {sitio} desde aqui", "ruta para ir a {sitio} desde mi ubicacion", "donde queda {sitio}",
        "necesito llegar a {sitio}", "ayudame a llegar a {sitio}", "por donde se va a {sitio}",
        "como hago para llegar a {sitio}", "guiame hasta {sitio}",
    ],
    "contabilidad": [
        "cuanto es el 10 por ciento de 50", "cuanto es 200 mas iva", "cuanto es mi decimo tercero si gano 600",
        "decimo cuarto sueldo", "calcula el descuento de 15 por ciento en 40", "cuanto me queda sin iva de 230",
        "utilidad si vendo a 70 y me costo 50", "interes de un ahorro de 3000 al 5 por ciento",
        # Margen y ganancia de un articulo (que "cuesta" no lo lleve a compras)
        "si un articulo me cuesta 20 y lo vendo en 35 cual es mi ganancia", "margen de utilidad",
        "porcentaje de ganancia de algo que compre a 10 y vendi a 14", "calcula el margen de ganancia",
        "cuanto gano si algo me cuesta 8 y lo vendo a 12", "margen de un producto", "utilidad bruta de una venta",
    ],
    "anime": [
        "de que va {anime}", "cuantos capitulos tiene {anime}", "cuantas temporadas tiene {anime}",
        "que puntuacion tiene {anime}", "sinopsis de {anime}", "vale la pena ver {anime}",
        "que anime esta de moda", "cual es el mejor anime", "anime recomendado",
    ],
    "otro": [
        "quien invento el telefono", "cuanto mide el everest", "como se hace una torta", "como se prepara un ceviche",
        "me siento triste", "estoy aburrido", "quien fue simon bolivar", "cuantos anos tiene la tierra",
        "que es la fotosintesis", "cuanto pesa un elefante", "cual es el rio mas largo", "que dia es hoy",
        "dame un consejo de vida", "cuentame algo interesante", "quien escribio don quijote",
        "como se dice gato en ingles", "cual es la capital de japon", "que es la inteligencia artificial",
        "te quiero", "eres un robot", "como estas tu", "que opinas de la politica", "haz mi tarea",
        "escribeme una carta", "cuantos planetas hay", "por que el cielo es azul",
        # "al" que no es un destino (traducciones y conversiones), para no confundirlo con rutas
        "traduce good morning al frances", "pasa este texto al ingles", "traduceme thank you al portugues",
        "como se traduce casa al aleman", "convierte esta frase al italiano", "traduce buenas noches al japones",
        "quien llego primero a la luna", "cuando llego colon a america", "como se va al cielo",
    ],
}

# Nombres de anime para {anime}. Los productos y animes de la prueba masiva no se
# usan en los comodines, para medir si el modelo generaliza.
ANIMES = [
    "bleach", "one punch man", "my hero academia", "tokyo ghoul", "hunter x hunter", "evangelion",
    "cowboy bebop", "fullmetal alchemist", "steins gate", "mob psycho", "vinland saga", "blue lock",
    "oshi no ko", "dandadan", "solo leveling", "sailor moon", "dragon ball", "pokemon", "code geass",
]

# Sitios de una ciudad para {sitio} (rutas y taxis dentro de la ciudad). Con articulo:
# "a el" y "de el" se contraen despues ("al mercado central")
SITIOS = [
    "el mercado central", "el parque el ejido", "el centro comercial el recreo", "el hospital del seguro",
    "la universidad catolica", "el estadio atahualpa", "la terminal de quitumbe", "el museo de la ciudad",
    "la plaza de la independencia", "el hotel quito", "el centro historico", "la basilica",
    "el mercado de iñaquito", "el parque bicentenario", "el zoologico de guayllabamba", "la terminal terrestre",
    "el malecon 2000", "el cerro santa ana", "el parque de las iguanas", "la catedral", "el teleferico",
    "el centro comercial san luis", "la clinica pichincha", "el aeropuerto", "la embajada de españa",
    "el supermaxi de la prensa", "la calle la ronda", "la avenida amazonas", "mi casa", "mi trabajo",
    "el parque metropolitano", "el mirador de guapulo", "el colegio mejia", "la feria de san roque",
]

# Ruido de entrenamiento: muletillas y cortesias (distintas de las de la prueba)
# y errores de tipeo, para que el modelo entienda frases como se escriben de verdad
MULETILLAS = ["oye", "hola", "necesito saber", "una consulta", "una duda", "tengo una duda", "una cosita", "dime", "quiero saber", "me puedes decir",
              "ayudame con esto", "perdon", "buenas", "ok", "hola orbi", "ey", "a ver"]
CORTESIAS = ["por fa", "gracias de antemano", "ahora", "ya", "urgente", "te lo agradezco", "porfis"]

EJEMPLOS_POR_PLANTILLA = 6
EJEMPLOS_SITIO = 3


def _equipos():
    """Nombres de equipos reales (web/datos/equipos.json), en minusculas."""
    ruta = Path(__file__).resolve().parent.parent / "web" / "datos" / "equipos.json"
    # Solo clubes: las selecciones se agregaron despues y el modelo ya las clasifica
    # bien ("cuando juega ecuador"); asi el dataset no cambia sin necesidad
    equipos = [e for e in json.loads(ruta.read_text(encoding="utf-8")) if e[0] != "selecciones"]
    return sorted({n.lower() for e in equipos for n in (e[2], e[3]) if len(n) > 3})


def _activos():
    """Nombres con que se pregunta por acciones, indices y criptos (src/actualizar_bolsa.py)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    import actualizar_bolsa
    return sorted({alias for a in actualizar_bolsa.ACTIVOS for alias in a[3] if len(alias) > 3})


PRODUCTOS = [
    # Tecnologia por marca y modelo (con anos y numeros para no confundirlos con precios)
    "una macbook air m2", "un iphone 14", "un iphone 16 pro", "un samsung galaxy s24",
    "un galaxy a54", "una laptop hp", "una laptop dell", "una laptop asus", "una laptop acer",
    "un portatil gamer", "una computadora de escritorio", "una pc gamer", "un ipad mini",
    "una tablet samsung", "una ps5", "un xbox series s", "un xbox one",
    "una nintendo switch oled", "un control de play", "una tarjeta grafica rtx 4060", "un disco ssd de 1tb",
    "un mouse logitech", "una webcam", "un router wifi", "un smartwatch", "un apple watch", "una galaxy watch",
    "unos airpods pro", "unos audifonos bluetooth", "unos auriculares inalambricos", "un celular xiaomi",
    "un huawei", "un pixel 8", "un motorola edge", "una gopro", "una camara sony",
    "un proyector", "un televisor lg de 65", "una smart tv", "una barra de sonido",
    # Hogar
    "una lavadora", "una secadora", "una cocina de induccion", "una freidora de aire", "una cafetera",
    "un colchon", "un sofa", "un escritorio", "una silla de oficina", "un ventilador", "un aire acondicionado",
    "una plancha", "una olla arrocera", "un horno electrico", "un refrigerador samsung",
    # Ropa, deporte y otros
    "unos zapatos", "unas zapatillas adidas", "unos jeans levis", "una chaqueta north face", "un perfume",
    "unas gafas de sol", "una mochila", "una maleta de viaje", "una guitarra", "un piano electrico",
    "una moto", "un casco de moto", "llantas para carro", "una bicicleta de montana", "una caminadora",
    "pesas", "un juguete lego", "una carriola de bebe", "maquillaje", "un reloj casio",

    "iphone 15", "laptop lenovo", "playstation 5", "audifonos sony", "televisor samsung", "zapatillas nike",
    "tablet", "reloj inteligente", "bicicleta", "refrigeradora", "silla gamer", "camara canon", "airpods",
    "nintendo switch", "impresora", "licuadora", "xiaomi redmi", "macbook air", "monitor de 27 pulgadas",
    "teclado mecanico", "parlante jbl", "aspiradora", "microondas", "celular motorola", "tenis adidas",
]
# Otros comodines (ademas de {lugar}) y la lista con que se rellenan
COMODINES = {"equipo": _equipos, "activo": _activos, "producto": lambda: PRODUCTOS, "anime": lambda: ANIMES,
             "sitio": lambda: SITIOS}


def contraer(texto):
    """'llego a el mercado' -> 'llego al mercado'; 'de el' -> 'del'."""
    return re.sub(r"\bde el\b", "del", re.sub(r"\ba el\b", "al", texto))


def con_tipeo(texto):
    """Un error de tipeo al azar en una palabra de 4 o mas letras (falta, sobra o cambia una letra)."""
    palabras = texto.split(" ")
    largas = [i for i, p in enumerate(palabras) if len(p) >= 4 and p.isalpha()]
    if not largas:
        return texto
    i = random.choice(largas)
    p = palabras[i]
    j = random.randrange(1, len(p) - 1)
    tipo = random.choice(["falta", "sobra", "cambia"])
    if tipo == "falta":
        p = p[:j] + p[j + 1:]
    elif tipo == "sobra":
        p = p[:j] + p[j] + p[j:]
    else:
        p = p[:j] + p[j + 1] + p[j] + p[j + 2:]
    palabras[i] = p
    return " ".join(palabras)


def con_ruido(filas):
    """
    Copias ruidosas de una parte de las filas: muletilla al inicio, cortesia al
    final o un error de tipeo. Saludos, despedidas y ayuda no llevan muletillas
    (un "hola" o un "gracias" extra cambiaria su sentido), solo tipeos.
    """
    salida = []
    for texto, intencion in filas:
        corta = intencion in ("saludo", "despedida", "ayuda")
        # Las frases cortas casi no tienen otra forma de variar: siempre llevan copia
        if not corta and random.random() > 0.5:
            continue
        v = texto
        if not corta and random.random() < 0.5:
            v = f"{random.choice(MULETILLAS)} {v}"
        if not corta and random.random() < 0.3:
            v = f"{v} {random.choice(CORTESIAS)}"
        if v == texto or random.random() < 0.5:
            v = con_tipeo(v)
        if v != texto:
            salida.append((v, intencion))
    return salida


def generar():
    """Devuelve una lista de (texto, intencion) a partir de las plantillas."""
    filas = []
    todas = {i: PLANTILLAS[i] + PLANTILLAS_EXTRA.get(i, []) for i in PLANTILLAS}
    for intencion, plantillas in todas.items():
        for plantilla in plantillas:
            comodin = next((c for c in COMODINES if "{" + c + "}" in plantilla), None)
            if comodin:
                # {equipo}, {activo} o {producto}: varios valores al azar de su lista
                # Los sitios tienen muchas plantillas: menos ejemplos para no desequilibrar las clases
                cuantos = EJEMPLOS_SITIO if comodin == "sitio" else EJEMPLOS_POR_PLANTILLA
                for valor in random.sample(COMODINES[comodin](), cuantos):
                    filas.append((contraer(plantilla.format(**{comodin: valor})), intencion))
            elif "{lugar}" in plantilla:
                # Rellena con varios lugares distintos elegidos al azar;
                # {destino} recibe otro lugar para que la ruta no sea X a X
                for lugar in random.sample(LUGARES, EJEMPLOS_POR_PLANTILLA):
                    destino = random.choice([x for x in LUGARES if x != lugar])
                    filas.append((plantilla.format(lugar=lugar, destino=destino), intencion))
            else:
                # Plantillas sin lugar se repiten para equilibrar las clases
                for _ in range(3):
                    filas.append((plantilla, intencion))
    filas += con_ruido(filas)
    random.shuffle(filas)
    return filas


def palabras_limpias():
    """
    Palabras bien escritas de las plantillas (sin comodines ni tipeos), para
    sugerir "¿quisiste decir ...?" con palabras reales y no con las copias con
    errores que se agregan al entrenamiento. No usa el azar: no cambia el dataset.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    from corregir import normalizar
    textos = [t for i in PLANTILLAS for t in PLANTILLAS[i] + PLANTILLAS_EXTRA.get(i, [])] + MULETILLAS + CORTESIAS
    palabras = set()
    for t in textos:
        sin_comodines = re.sub(r"\{[a-z_]+\}", " ", t)
        palabras.update(p for p in normalizar(sin_comodines).split() if len(p) >= 4 and p.isalpha())
    return sorted(palabras)


if __name__ == "__main__":
    # Diccionario para corregir palabras mal escritas (web/datos/palabras.json)
    ruta_palabras = Path(__file__).resolve().parent.parent / "web" / "datos" / "palabras.json"
    ruta_palabras.write_text(json.dumps(palabras_limpias(), ensure_ascii=False), encoding="utf-8")
    salida = Path(__file__).parent / "intenciones.csv"
    filas = generar()
    with salida.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        escritor.writerow(["texto", "intencion"])
        escritor.writerows(filas)
    # Resumen calculado a partir de los datos generados
    conteo = {}
    for _, intencion in filas:
        conteo[intencion] = conteo.get(intencion, 0) + 1
    print(f"{len(filas)} ejemplos guardados en {salida}")
    for intencion, n in sorted(conteo.items()):
        print(f"  {intencion}: {n}")
