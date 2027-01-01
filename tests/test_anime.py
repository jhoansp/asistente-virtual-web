"""Pruebas de anime (src/anime.py) sin red: Kitsu y Jikan son falsos."""

import sys
import unittest
import urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import anime  # noqa: E402

HOY = date(2027, 1, 15)  # invierno

KITSU_FRIEREN = {"data": [{"attributes": {
    "canonicalTitle": "Sousou no Frieren", "titles": {"en": "Frieren: Beyond Journey's End"},
    "startDate": "2023-09-29", "episodeCount": 28, "averageRating": "88.88", "status": "finished",
    "synopsis": "An elf " + "travels far. " * 40, "slug": "sousou-no-frieren"}}]}
JIKAN_FRIEREN = {"data": [{
    "title": "Sousou no Frieren", "title_english": "Frieren: Beyond Journey's End", "year": 2023,
    "episodes": 28, "score": 9.29, "status": "Finished Airing", "synopsis": "An elf.",
    "url": "https://myanimelist.net/anime/52991"}]}


def fuentes(kitsu=None, jikan=None, kitsu_antiguo=None, pedidos=None):
    """API falsa: cada fuente es un dict de respuesta o una excepcion."""
    def obtener(url, parametros):
        if pedidos is not None:
            pedidos.append((url, parametros))
        if url.startswith(anime.KITSU):
            respuesta = kitsu
        elif url.startswith(anime.JIKAN):
            respuesta = jikan
        elif url.startswith(anime.KITSU_ANTIGUO):
            respuesta = kitsu_antiguo
        else:
            raise AssertionError(url)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta if respuesta is not None else {"data": []}
    return obtener


class TestTitulo(unittest.TestCase):
    def test_extraer(self):
        casos = {
            "de qué trata Frieren": "Frieren",
            "cuantos episodios tiene Attack on Titan": "Attack on Titan",
            "informacion del anime One Piece": "One Piece",
            "puntuacion de Kimetsu no Yaiba": "Kimetsu no Yaiba",
            "es bueno Naruto?": "Naruto",
            "oye dime sobre Jujutsu Kaisen por favor": "Jujutsu Kaisen",
            "animes de esta temporada": None,
            "quiero saber de anime": None,
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(anime.extraer_titulo(frase), esperado)


class TestRespuestas(unittest.TestCase):
    def test_buscar_en_kitsu(self):
        respuesta, enlaces = anime.responder("de qué trata Frieren", fuentes(kitsu=KITSU_FRIEREN), HOY)
        self.assertIn("Sousou no Frieren (Frieren: Beyond Journey's End): 2023, 28 episodios, terminado.", respuesta)
        self.assertIn("Puntuación: 8,9/10 en Kitsu", respuesta)
        sinopsis = respuesta.split("Sinopsis (en inglés): ")[1]
        self.assertTrue(sinopsis.endswith("...") and len(sinopsis) <= anime.LARGO_SINOPSIS + 3)
        self.assertEqual(enlaces, [("Ver en Kitsu", "https://kitsu.app/anime/sousou-no-frieren")])

    def test_kitsu_caido_usa_jikan(self):
        caido = urllib.error.URLError("caido")
        respuesta, enlaces = anime.responder("de qué trata Frieren", fuentes(kitsu=caido, jikan=JIKAN_FRIEREN), HOY)
        self.assertIn("Puntuación: 9,3/10 en MyAnimeList", respuesta)
        self.assertEqual(enlaces[0][1], "https://myanimelist.net/anime/52991")

    def test_solo_queda_el_dominio_antiguo(self):
        caido = TimeoutError()
        respuesta, enlaces = anime.responder("de qué trata Frieren",
                                             fuentes(kitsu=caido, jikan=caido, kitsu_antiguo=KITSU_FRIEREN), HOY)
        self.assertIn("en Kitsu", respuesta)
        self.assertEqual(enlaces[0][1], "https://kitsu.io/anime/sousou-no-frieren")

    def test_no_existe_aunque_otra_fuente_falle(self):
        respuesta, _ = anime.responder("info de Xyzqwerty", fuentes(jikan=urllib.error.URLError("x")), HOY)
        self.assertIn("No encontré un anime llamado 'Xyzqwerty'", respuesta)

    def test_todas_caidas_es_error_de_red(self):
        caido = urllib.error.URLError("sin red")
        with self.assertRaises(urllib.error.URLError):
            anime.responder("de qué trata Frieren", fuentes(caido, caido, caido), HOY)

    def test_temporada_segun_el_mes(self):
        pedidos = []
        respuesta, _ = anime.responder("animes de esta temporada", fuentes(kitsu=KITSU_FRIEREN, pedidos=pedidos), HOY)
        self.assertEqual((pedidos[0][1]["filter[season]"], pedidos[0][1]["filter[seasonYear]"]), ("winter", 2027))
        self.assertTrue(respuesta.startswith("Animes más populares de esta temporada (Kitsu):\n1. Sousou no Frieren (2023), 8,9/10"))
        anime.responder("estrenos de anime", fuentes(kitsu=KITSU_FRIEREN, pedidos=pedidos), date(2027, 10, 1))
        self.assertEqual(pedidos[-1][1]["filter[season]"], "fall")

    def test_top(self):
        respuesta, enlaces = anime.responder("top anime", fuentes(kitsu=KITSU_FRIEREN), HOY)
        self.assertTrue(respuesta.startswith("Animes mejor puntuados (Kitsu):"))
        self.assertEqual(enlaces[0][0], "Sousou no Frieren")

    def test_sin_titulo(self):
        self.assertEqual(anime.responder("quiero saber de anime", fuentes(), HOY)[0], anime.AYUDA)


if __name__ == "__main__":
    unittest.main()
