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
EJEMPLOS_POR_PLANTILLA = 6


def _equipos():
    """Nombres de equipos reales (web/datos/equipos.json), en minusculas."""
    ruta = Path(__file__).resolve().parent.parent / "web" / "datos" / "equipos.json"
    equipos = json.loads(ruta.read_text(encoding="utf-8"))
    return sorted({n.lower() for e in equipos for n in (e[2], e[3]) if len(n) > 3})


def _activos():
    """Nombres con que se pregunta por acciones, indices y criptos (src/actualizar_bolsa.py)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
    import actualizar_bolsa
    return sorted({alias for a in actualizar_bolsa.ACTIVOS for alias in a[3] if len(alias) > 3})


PRODUCTOS = [
    "iphone 15", "laptop lenovo", "playstation 5", "audifonos sony", "televisor samsung", "zapatillas nike",
    "tablet", "reloj inteligente", "bicicleta", "refrigeradora", "silla gamer", "camara canon", "airpods",
    "nintendo switch", "impresora", "licuadora", "xiaomi redmi", "macbook air", "monitor de 27 pulgadas",
    "teclado mecanico", "parlante jbl", "aspiradora", "microondas", "celular motorola", "tenis adidas",
]
# Otros comodines (ademas de {lugar}) y la lista con que se rellenan
COMODINES = {"equipo": _equipos, "activo": _activos, "producto": lambda: PRODUCTOS}


def generar():
    """Devuelve una lista de (texto, intencion) a partir de las plantillas."""
    filas = []
    for intencion, plantillas in PLANTILLAS.items():
        for plantilla in plantillas:
            comodin = next((c for c in COMODINES if "{" + c + "}" in plantilla), None)
            if comodin:
                # {equipo}, {activo} o {producto}: varios valores al azar de su lista
                for valor in random.sample(COMODINES[comodin](), EJEMPLOS_POR_PLANTILLA):
                    filas.append((plantilla.format(**{comodin: valor}), intencion))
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
    random.shuffle(filas)
    return filas


if __name__ == "__main__":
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
