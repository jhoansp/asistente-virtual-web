"""
Guarda en web/datos/divisas.json las tasas del dia de las monedas que conoce
Orbi (src/utilidades.py). Es el respaldo por si currency-api no responde, y lo
que se usa sin conexion. Sin API keys.

Uso: python src/actualizar_divisas.py
"""

import json
import sys
from datetime import datetime, timezone

import clima
import utilidades


def resumir(datos, monedas=utilidades.MONEDAS):
    """{"date", "usd"} solo con las monedas conocidas; ValueError si falta alguna o no es un numero positivo."""
    tasas = {}
    for codigo in sorted(monedas):
        valor = datos["usd"].get(codigo)
        if not isinstance(valor, (int, float)) or valor <= 0:
            raise ValueError(f"tasa no valida para {codigo}: {valor!r}")
        tasas[codigo] = valor
    return {"fuente": "currency-api (CC0), unidades por dolar", "date": datos["date"], "usd": tasas}


def main():
    try:
        resumen = resumir(clima.obtener_json_http(utilidades.URL_DIVISAS, {}))
    except (OSError, ValueError, KeyError, AttributeError) as error:
        print(f"No se actualizo divisas.json: {type(error).__name__}: {error}")
        return 1
    resumen["actualizado"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    utilidades.RUTA_DIVISAS.write_text(json.dumps(resumen, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"divisas.json: {len(resumen['usd'])} monedas al {resumen['date']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
