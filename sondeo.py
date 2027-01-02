# Sondeo temporal: preguntas reales contra Wikimedia, 1 consulta por segundo y respetando Retry-After
import sys, time, urllib.error
from datetime import date
sys.path.insert(0, "src")
import clima, wikipedia
n = [0, 0]
def g(url, p):
    for _ in range(4):
        time.sleep(1); n[0] += 1
        try: return clima.obtener_json_http(url, p)
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            n[1] += 1; time.sleep(min(int(e.headers.get("retry-after") or 5), 60) + 1)
    raise OSError("limite")
for q in open("frases.txt", encoding="utf-8").read().splitlines():
    d = wikipedia.detectar(q)
    try: r = wikipedia.responder(d, g, date.today()) if d else None
    except Exception as e: r = repr(e)
    print(f"# {q}  {d}\n{r[0] if isinstance(r, tuple) else r}\n   {r[1] if isinstance(r, tuple) else ''}", flush=True)
print("consultas", n)
