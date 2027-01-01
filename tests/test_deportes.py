"""Pruebas de deportes (src/deportes.py) sin red: ESPN y TheSportsDB son falsos."""

import json
import sys
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import actualizar_deportes  # noqa: E402
import deportes  # noqa: E402

ESPN_REAL = json.loads((RAIZ / "tests" / "datos" / "deportes_espn.json").read_text(encoding="utf-8"))
EQUIPOS = deportes.cargar_equipos()
ZONA = "America/Guayaquil"


def red(respuestas, caidos=()):
    """obtener_json falso: respuestas grabadas; las URL que empiezan por algo de 'caidos' fallan."""
    def obtener(url, parametros):
        if any(url.startswith(c) for c in caidos):
            raise urllib.error.URLError("caido")
        clave = url + "?" + urllib.parse.urlencode(parametros)
        if clave not in respuestas:
            raise AssertionError(f"pedido inesperado: {clave}")
        return respuestas[clave]
    return obtener


TSDB = {
    f"{deportes.TSDB}/searchteams.php?t=Barcelona": {"teams": [{"idTeam": "133739", "strTeam": "Barcelona"}]},
    f"{deportes.TSDB}/eventslast.php?id=133739": {"results": [{
        "strHomeTeam": "Barcelona", "strAwayTeam": "Real Sociedad", "intHomeScore": "3", "intAwayScore": "0",
        "strTimestamp": "2026-12-19T20:00:00", "dateEvent": "2026-12-19"}]},
    f"{deportes.TSDB}/eventsnext.php?id=133739": {"events": [{
        "strHomeTeam": "Espanyol", "strAwayTeam": "Barcelona", "intHomeScore": None, "intAwayScore": None,
        "strTimestamp": "2027-01-02T20:00:00", "dateEvent": "2027-01-02"}]},
}


class TestBusqueda(unittest.TestCase):
    def test_equipos(self):
        casos = {
            "como quedo el Barcelona": "Barcelona", "como le fue al barcelona de guayaquil": "Barcelona SC",
            "Barcelona SC": "Barcelona SC", "¿Cómo quedó el BARÇA?": "Barcelona", "ultimo partido del Real Madrid": "Real Madrid",
            "cuando juega Liga de Quito": "Liga de Quito", "la LDU": "Liga de Quito", "el psg": "Paris Saint-Germain",
            "como van los Lakers": "Los Angeles Lakers", "juega el Inter de Milan": "Internazionale",
            "tabla de la liga española": None, "hola": None, "la liga nacional": None,
            # Con articulo y la palabra "como" (que es tambien un equipo de Italia)
            "a que hora juega el madrid": "Real Madrid", "contra quien juega el city": "Manchester City",
            "la champions como va": None,
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                equipo = deportes.buscar_equipo(frase, EQUIPOS)
                self.assertEqual(equipo[2] if equipo else None, esperado)

    def test_ligas(self):
        casos = {"tabla de la liga española": "esp.1", "resultados de la premier": "eng.1", "la NBA": "nba",
                 "tabla de la liga ecuatoriana": "ecu.1", "partidos de la champions": "uefa.champions",
                 "copa libertadores": "conmebol.libertadores", "hola": None,
                 # "de la liga mx" contiene "la liga": gana Liga MX
                 "tabla de posiciones de la liga mx": "mex.1", "la champions como va": "uefa.champions"}
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(deportes.buscar_liga(frase), esperado)

    def test_archivo_de_equipos(self):
        self.assertGreater(len(EQUIPOS), 300)
        for e in EQUIPOS:
            self.assertIn(e[0], deportes.LIGAS)
            self.assertTrue(e[1].isdigit() and e[2] and e[3])
        # Los alias apuntan a equipos que existen
        nombres = {e[2] for e in EQUIPOS}
        for alias, nombre in deportes.ALIAS_EQUIPOS.items():
            self.assertIn(nombre, nombres, alias)


class TestCopia(unittest.TestCase):
    COPIA = {"actualizado": "2027-01-01T05:17Z", "ligas": {
        "esp.1/tabla": ESPN_REAL[f"{deportes.ESPN_TABLAS}/soccer/esp.1/standings?"]}}

    def test_espn_caido_usa_la_copia(self):
        r, _ = deportes.responder("tabla de la liga española", red({}, caidos=[deportes.ESPN_TABLAS]),
                                  zona=ZONA, copia=lambda: self.COPIA)
        self.assertIn("1. Barcelona, 51 pts (18 PJ)", r)
        self.assertTrue(r.endswith("Fuente: copia de ESPN del 01/01/2027 (ESPN no respondió ahora)."))

    def test_espn_y_thesportsdb_caidos_usa_el_calendario_de_la_copia(self):
        calendario = {"events": [
            {"date": "2026-12-19T20:00Z", "competitions": [{"status": {"type": {"state": "post"}}, "competitors": [
                {"homeAway": "home", "score": "3", "team": {"displayName": "Barcelona"}},
                {"homeAway": "away", "score": "0", "team": {"displayName": "Real Sociedad"}}]}]},
            {"date": "2026-12-20T20:00Z", "competitions": [{"status": {"type": {"state": "post"}}, "competitors": [
                {"homeAway": "home", "score": "1", "team": {"displayName": "Sevilla"}},
                {"homeAway": "away", "score": "1", "team": {"displayName": "Girona"}}]}]},
            {"date": "2027-01-02T20:00Z", "competitions": [{"status": {"type": {"state": "pre"}}, "competitors": [
                {"homeAway": "home", "score": "0", "team": {"displayName": "Espanyol"}},
                {"homeAway": "away", "score": "0", "team": {"displayName": "Barcelona"}}]}]}]}
        copia = {"actualizado": "2027-01-01T05:17Z", "ligas": {"esp.1/calendario": calendario}}
        r, _ = deportes.responder("como quedo el Barcelona", red({}, caidos=[deportes.ESPN, deportes.TSDB]),
                                  zona=ZONA, copia=lambda: copia)
        self.assertIn("Último partido (sáb 19 dic): Barcelona 3-0 Real Sociedad, ganó Barcelona.", r)
        self.assertIn("Próximo: Espanyol vs Barcelona, sáb 2 ene 15:00.", r)
        self.assertNotIn("Sevilla", r)
        self.assertTrue(r.endswith("Fuente: copia de ESPN del 01/01/2027 (ESPN no respondió ahora)."))

    def test_calendario_del_actualizador(self):
        from datetime import datetime, timezone
        ahora = datetime(2027, 1, 1, 5, 17, tzinfo=timezone.utc)
        self.assertEqual(actualizar_deportes._meses(ahora), ["202612", "202701", "202702"])
        pedidos = []

        def espn(url, parametros):
            pedidos.append(parametros.get("dates"))
            # El mismo partido llega en dos meses (se guarda una vez); uno viejo queda fuera
            return {"events": [
                {"id": "1", "date": "2026-12-30T20:00Z", "competitions": [{"competitors": [
                    {"homeAway": "home", "team": {"displayName": "A"}}, {"homeAway": "away", "team": {"displayName": "B"}}]}]},
                {"id": "2", "date": "2026-11-01T20:00Z", "competitions": [{"competitors": [
                    {"homeAway": "home", "team": {"displayName": "C"}}, {"homeAway": "away", "team": {"displayName": "D"}}]}]}]}
        datos = actualizar_deportes.calendario("url", espn, ahora)
        self.assertEqual(pedidos, ["202612", "202701", "202702"])
        self.assertEqual([e["date"] for e in datos["events"]], ["2026-12-30T20:00Z"])

    def test_sin_copia_de_esa_liga_es_error_de_red(self):
        with self.assertRaises(urllib.error.URLError):
            deportes.responder("tabla de la premier", red({}, caidos=[deportes.ESPN_TABLAS]),
                               zona=ZONA, copia=lambda: self.COPIA)

    def test_actualizador(self):
        def espn(url, parametros):
            for clave, valor in ESPN_REAL.items():
                if clave.startswith(url):
                    return valor
            return {"events": []} if "scoreboard" in url else {"children": []}
        from datetime import datetime, timezone
        nuevo = actualizar_deportes.actualizar(espn, datetime(2027, 1, 1, 5, 17, tzinfo=timezone.utc))
        self.assertEqual(nuevo["actualizado"], "2027-01-01T05:17Z")
        # Las selecciones no son una liga: en la copia solo tienen calendario
        ligas_reales = [l for l, info in deportes.LIGAS.items() if not info.get("solo_equipos")]
        self.assertEqual(len(nuevo["ligas"]), 3 * len(ligas_reales) + 1)
        self.assertIn("selecciones/calendario", nuevo["ligas"])
        # Lo recortado se lee igual que la respuesta completa
        r_vivo, _ = deportes.responder("tabla de la NBA", red(ESPN_REAL), zona=ZONA, copia=None)
        r_copia, _ = deportes.responder("tabla de la NBA", red({}, caidos=[deportes.ESPN_TABLAS]),
                                        zona=ZONA, copia=lambda: nuevo)
        self.assertEqual(r_vivo.rsplit("\n", 1)[0], r_copia.rsplit("\n", 1)[0])

    def test_actualizador_no_escribe_si_falla_mucho(self):
        def caido(url, parametros):
            raise urllib.error.URLError("caido")
        with self.assertRaises(SystemExit):
            actualizar_deportes.actualizar(caido)

    def test_archivo_publicado(self):
        copia = deportes.cargar_copia()
        self.assertIsNotNone(copia)
        self.assertGreaterEqual(len(copia["ligas"]), int(0.8 * 3 * len(deportes.LIGAS)))


class TestFechas(unittest.TestCase):
    def test_formatos(self):
        f = deportes.leer_fecha("2027-01-02T20:00Z")
        self.assertEqual(deportes.texto_fecha(f, ZONA), "sáb 2 ene 15:00")
        self.assertEqual(deportes.texto_fecha(f), "sáb 2 ene 20:00 (UTC)")
        self.assertEqual(deportes.texto_fecha(deportes.leer_fecha("2027-01-02T20:00:00"), ZONA, con_hora=False), "sáb 2 ene")
        # Cruce de dia por la zona horaria
        self.assertEqual(deportes.texto_fecha(deportes.leer_fecha("2027-01-01T03:30Z"), ZONA), "jue 31 dic 22:30")


class TestRespuestas(unittest.TestCase):
    def test_equipo_con_espn(self):
        r, enlaces = deportes.responder("como quedo el Barcelona", red(ESPN_REAL), zona=ZONA, copia=None)
        self.assertIn("Último partido (sáb 19 dic): Barcelona 3-0 Real Sociedad, ganó Barcelona.", r)
        self.assertIn("Próximo: Espanyol vs Barcelona, sáb 2 ene 15:00.", r)
        self.assertTrue(r.endswith("Fuente: ESPN."))
        self.assertEqual(enlaces, [("Barcelona en ESPN", "https://www.espn.com/soccer/team/_/id/83")])

    def test_espn_caido_usa_thesportsdb(self):
        r, _ = deportes.responder("como quedo el Barcelona", red(TSDB, caidos=[deportes.ESPN]), zona=ZONA)
        self.assertIn("Barcelona 3-0 Real Sociedad, ganó Barcelona.", r)
        self.assertIn("Próximo: Espanyol vs Barcelona, sáb 2 ene 15:00.", r)
        self.assertTrue(r.endswith("Fuente: TheSportsDB."))

    def test_espn_sin_partidos_usa_thesportsdb(self):
        vacio = {f"{deportes.ESPN}/soccer/esp.1/teams/83/schedule?": {"events": []},
                 f"{deportes.ESPN}/soccer/esp.1/teams/83/schedule?fixture=true": {"events": []}}
        r, _ = deportes.responder("como quedo el Barcelona", red({**vacio, **TSDB}), zona=ZONA)
        self.assertTrue(r.endswith("Fuente: TheSportsDB."))

    def test_todas_caidas_es_error_de_red(self):
        with self.assertRaises(urllib.error.URLError):
            deportes.responder("como quedo el Barcelona", red({}, caidos=[deportes.ESPN, deportes.TSDB]),
                               zona=ZONA, copia=None)

    def test_partido_por_jugar_sin_marcador(self):
        r, _ = deportes.responder("resultados de la premier", red(ESPN_REAL), zona=ZONA)
        self.assertNotIn("0-0", r)
        self.assertIn(" vs ", r)

    def test_tabla_y_puesto_en_otro_grupo(self):
        r, _ = deportes.responder("en que posicion esta el Deportivo Cuenca", red(ESPN_REAL), zona=ZONA)
        self.assertIn("Deportivo Cuenca va en el puesto 1 (Grupo 3).", r)
        self.assertIn("... 1. Deportivo Cuenca, 54 pts (40 PJ)", r)
        r, _ = deportes.responder("tabla de la liga española", red(ESPN_REAL), zona=ZONA)
        self.assertIn("1. Barcelona, 51 pts (18 PJ)", r)
        self.assertEqual(r.count(" pts "), deportes.FILAS_TABLA)

    def test_tabla_nba_por_conferencia(self):
        r, _ = deportes.responder("tabla de la NBA", red(ESPN_REAL), zona=ZONA)
        self.assertIn("Conferencia Este:", r)
        self.assertIn("Conferencia Oeste:", r)

    def test_sin_equipo_ni_liga_no_usa_la_red(self):
        self.assertEqual(deportes.responder("hola", red({}), zona=ZONA)[0], deportes.AYUDA)


if __name__ == "__main__":
    unittest.main()
