"""Pruebas del monitor de fuentes (src/monitor_fuentes.py) con red falsa."""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

import monitor_fuentes as m  # noqa: E402

AHORA = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)
FUENTES = [("Clima", "A", "https://a", {}, m._tiene("current", "t")),
           ("Anime", "B", "https://b", {}, m._tiene("data")),
           ("Anime", "C", "https://c", {}, m._tiene("data"))]


def red(respuestas):
    """Red falsa: devuelve la respuesta de cada url, o lanza si es una excepcion."""
    def obtener(url, parametros):
        r = respuestas[url]
        if isinstance(r, Exception):
            raise r
        return r
    return obtener


class TestMonitor(unittest.TestCase):
    def test_todo_bien(self):
        filas, caidos, informe = m.revisar(red({"https://a": {"current": {"t": 20}}, "https://b": {"data": [1]},
                                                "https://c": {"data": [1]}}), AHORA, FUENTES, [], pausa=0)
        self.assertEqual(caidos, [])
        self.assertIn(f"Las {len(FUENTES)} fuentes responden bien", informe)

    def test_respaldo_no_tumba_el_grupo(self):
        _, caidos, informe = m.revisar(red({"https://a": {"current": {"t": 20}}, "https://b": OSError("caida"),
                                            "https://c": {"data": [1]}}), AHORA, FUENTES, [], pausa=0)
        self.assertEqual(caidos, [])
        self.assertIn("1 de 3 fuentes fallaron", informe)
        self.assertIn("| Anime | B | FALLA |", informe)

    def test_grupo_caido_y_forma_cambiada(self):
        _, caidos, informe = m.revisar(red({"https://a": {"otra": 1}, "https://b": {"data": []},
                                            "https://c": OSError("caida")}), AHORA, FUENTES, [], pausa=0)
        self.assertEqual(caidos, ["Clima", "Anime"])
        self.assertIn("la respuesta cambió de forma", informe)
        self.assertIn("respuesta sin los datos esperados", informe)

    def test_reintento(self):
        llamadas = []

        def obtener(url, parametros):
            llamadas.append(url)
            if len(llamadas) == 1:
                raise OSError("ocupado")
            return {"data": [1]}
        self.assertEqual(m.revisar_fuente("https://b", {}, m._tiene("data"), obtener, pausa=0)[:2],
                         (True, "ok al reintentar"))

    def test_copias(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta)
            (ruta / "nueva.json").write_text(json.dumps({"actualizado": "2027-01-01T04:52Z"}))
            (ruta / "vieja.json").write_text(json.dumps({"actualizado": "2026-12-25"}))
            (ruta / "rota.json").write_text("{}")
            self.assertTrue(m.revisar_copia(ruta / "nueva.json", "actualizado", AHORA)[0])
            self.assertFalse(m.revisar_copia(ruta / "vieja.json", "actualizado", AHORA)[0])
            self.assertIn("no se pudo leer", m.revisar_copia(ruta / "rota.json", "actualizado", AHORA)[1])

    def test_fuentes_reales_bien_formadas(self):
        # Cada fuente real tiene grupo, nombre, url https y comprobador
        for grupo, nombre, url, parametros, comprobar in m.FUENTES:
            with self.subTest(nombre=nombre):
                self.assertTrue(url.startswith("https://") and grupo and nombre and callable(comprobar))
                self.assertIsInstance(parametros, dict)


if __name__ == "__main__":
    unittest.main()
