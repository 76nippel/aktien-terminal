"""Laeuft bei GitHub Actions (.github/workflows/daten.yml): bewertet alle Listen und schreibt daten.json.

Yahoo sperrt die Server von Render, die von GitHub aber nicht. Die Online-Version liest deshalb diese Datei.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import app as A

syms = A.warm_symbols()
with ThreadPoolExecutor(4) as ex:
    list(ex.map(A.analyze_cached, syms))
with A.app.test_request_context():
    for route in (A.markets_route, A.marketstate_route, A.yields_route, A.insiders_route):
        route()
for cur in {d.get("currency") for _, d, _ in A._cache.values()}:
    try:
        A.fx_usd(cur)
    except Exception as e:
        print("Wechselkurs fehlt:", cur, e)

out = {"t": time.time(), "cache": {s: v[1] for s, v in A._cache.items()},
       "home": {k: v[1] for k, v in A._home.items()}, "fx": {k: v[1] for k, v in A._fx.items()}}
json.dump(out, open(sys.argv[1] if len(sys.argv) > 1 else "daten.json", "w"), separators=(",", ":"))
print(f"{len(out['cache'])} von {len(syms)} bewertet, Kacheln: {list(out['home'])}, Fehler zuletzt: {A._last_err[0]}")
if len(out["cache"]) < len(syms) // 2:
    sys.exit("Zu wenig Daten, alte Datei bleibt stehen")
