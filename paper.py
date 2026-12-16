"""Paper-Trading: automatisches Swingtrading mit Spielgeld (1000 $), nur simuliert.

Rein (kein Netzwerk): step() bekommt den Kontostand und aktuelle Kurse/Signale und gibt den neuen Stand zurück.
Konto in USD; Kurse anderer Währungen rechnet app.py vorher in USD um.
"""
import time

START = 1000.0
RISK = 0.015         # max. 1,5% des Kontos Verlust je Trade, wenn der Stop greift
MAX_POS = 5          # höchstens 5 Werte gleichzeitig (Aktien, Devisen, Krypto, Rohstoffe)
MAX_LEV = 2.0        # Hebel: alle Positionen zusammen höchstens 2x Kontowert
STOP_X = 2.5         # Stop-Abstand = 2,5 x durchschnittliche Tagesbewegung ...
STOP_MIN, STOP_MAX = 0.04, 0.12  # ... aber zwischen 4% und 12%
CRV = 2.0            # Kursziel = 2 x Stop-Abstand (Chance/Risiko 2:1)
MAX_DAYS = 30        # Swing: spätestens nach 30 Tagen verkaufen
FEE = 1.0            # 1 $ Gebühr je Order (Kauf und Verkauf je 1 $)
MARGIN_RATE = 0.06   # 6% Zinsen p.a. auf geliehenes Geld (negatives Cash)
DD_STOP = 0.80       # Konto unter 80% vom Höchststand: keine neuen Käufe
COOLDOWN = 3 * 86400  # nach Verkauf 3 Tage nicht wieder dieselbe Aktie kaufen
DAY = 86400


def new_state(now=None):
    now = now or time.time()
    return {"cash": START, "positions": {}, "trades": [], "curve": [], "peak": START, "last_run": None, "created": now}


def stop_pct(closes):
    """Stop-Abstand aus der Schwankung der letzten 15 Tage (wie ATR, nur mit Schlusskursen)."""
    c = [x for x in closes[-16:] if x]
    moves = [abs(b / a - 1) for a, b in zip(c, c[1:])]
    if not moves:
        return STOP_MAX
    return min(STOP_MAX, max(STOP_MIN, STOP_X * sum(moves) / len(moves)))


def quote_from_analysis(d, fx):
    """Antwort von /api/analyze + Wechselkurs (1 Einheit Währung = fx USD) -> Kursdaten fürs Trading."""
    closes = [p["c"] for p in d.get("chart") or []]
    sma50 = sum(closes[-50:]) / 50 if len(closes) >= 50 else None
    return {"price": d["price"] * fx, "signal": d["signal"], "total": d.get("total"), "name": d.get("name"),
            "trend_ok": sma50 is not None and d["price"] > sma50, "stop_pct": stop_pct(closes)}


def equity(s):
    return s["cash"] + sum(p["qty"] * p["last"] for p in s["positions"].values())


def _sell(s, sym, price, why, now):
    p = s["positions"].pop(sym)
    s["cash"] += p["qty"] * price - FEE
    pnl = p["qty"] * (price - p["entry"]) - 2 * FEE
    s["trades"].append({"symbol": sym, "name": p["name"], "qty": p["qty"], "entry": p["entry"], "exit": price,
                        "opened": p["opened"], "closed": now, "pnl": pnl, "pnl_pct": price / p["entry"] - 1, "why": why})


def step(s, quotes, now=None):
    """Ein Handelsdurchlauf. quotes: {symbol: quote_from_analysis(...)}. Ändert und liefert s."""
    now = now or time.time()
    if s["last_run"] and s["cash"] < 0:  # Zinsen fürs Hebel-Geld
        s["cash"] -= -s["cash"] * MARGIN_RATE * (now - s["last_run"]) / (365 * DAY)

    # 1) Offene Positionen prüfen: Stop-Loss, Kursziel, Signal weg, zu lange gehalten
    for sym, p in list(s["positions"].items()):
        q = quotes.get(sym)
        if not q:
            continue  # keine Daten: Position bleibt, nächster Durchlauf prüft wieder
        price = p["last"] = q["price"]
        if price > p["high"]:  # Trailing-Stop: Stop wandert mit, sobald 1R im Plus
            p["high"] = price
            risk = p["entry"] - p["stop0"]
            if price >= p["entry"] + risk:
                p["stop"] = max(p["stop"], price - risk)
        why = (("TRAILING-STOP" if p["stop"] > p["stop0"] else "STOP-LOSS") if price <= p["stop"] else "KURSZIEL" if price >= p["target"] else
               "SIGNAL NICHT KAUFEN" if q["signal"] == "NICHT KAUFEN" else
               "HALTEDAUER" if now - p["opened"] >= MAX_DAYS * DAY else None)
        if why:
            _sell(s, sym, price, why, now)

    # 2) Neue Käufe: beste KAUFEN-Signale im Aufwärtstrend, Größe nach Risiko
    eq = equity(s)
    s["peak"] = max(s["peak"], eq)
    recent = {t["symbol"] for t in s["trades"] if now - t["closed"] < COOLDOWN}
    if eq > 0 and eq >= DD_STOP * s["peak"]:
        cands = sorted((x for x in quotes.items() if x[1]["signal"] == "KAUFEN" and x[1]["trend_ok"]
                        and x[0] not in s["positions"] and x[0] not in recent),
                       key=lambda x: -(x[1]["total"] or 0))
        for sym, q in cands:
            if len(s["positions"]) >= MAX_POS:
                break
            exposure = sum(p["qty"] * p["last"] for p in s["positions"].values())
            size = min(eq * RISK / q["stop_pct"], eq * MAX_LEV / MAX_POS, eq * MAX_LEV - exposure)
            if size < 10:  # unter 10 $ lohnt nicht
                break
            price = q["price"]
            s["cash"] -= size + FEE
            stop = price * (1 - q["stop_pct"])
            s["positions"][sym] = {"name": q["name"], "qty": size / price, "entry": price, "last": price, "high": price,
                                   "stop": stop, "stop0": stop, "target": price * (1 + CRV * q["stop_pct"]),
                                   "opened": now, "score": q["total"]}

    eq = equity(s)
    s["peak"] = max(s["peak"], eq)
    s["curve"] = (s["curve"] + [{"t": now, "eq": eq}])[-2000:]
    s["last_run"] = now
    return s


def stats(s):
    """Auswertung der abgeschlossenen Trades und der Kontokurve."""
    t = s["trades"]
    win = [x["pnl"] for x in t if x["pnl"] > 0]
    loss = [x["pnl"] for x in t if x["pnl"] <= 0]
    eq = [p["eq"] for p in s["curve"]] or [START]
    peak, mdd = eq[0], 0.0
    for v in eq:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    reasons = {}
    for x in t:
        reasons[x["why"]] = reasons.get(x["why"], 0) + 1
    return {"avg_win": sum(win) / len(win) if win else None, "avg_loss": sum(loss) / len(loss) if loss else None,
            "profit_factor": sum(win) / -sum(loss) if loss and sum(loss) < 0 else None,
            "best": max(t, key=lambda x: x["pnl_pct"]) if t else None, "worst": min(t, key=lambda x: x["pnl_pct"]) if t else None,
            "avg_days": sum(x["closed"] - x["opened"] for x in t) / len(t) / DAY if t else None,
            "max_dd": mdd, "reasons": reasons}


def bench_curve(curve, closes):
    """Index-Verlauf auf die Kontokurve legen: was wären 1000 $ im Index seit Start? closes: [(zeit, kurs)] aufsteigend."""
    if not curve or not closes:
        return []
    def at(t):  # letzter Schlusskurs bis Zeitpunkt t
        c = closes[0][1]
        for ct, v in closes:
            if ct > t:
                break
            c = v
        return c
    base = at(curve[0]["t"])
    return [START * at(p["t"]) / base for p in curve]


def summary(s):
    """Für die Oberfläche: Kennzahlen dazurechnen."""
    eq = equity(s)
    exposure = sum(p["qty"] * p["last"] for p in s["positions"].values())
    wins = [t for t in s["trades"] if t["pnl"] > 0]
    return {**s, "equity": eq, "start": START, "pnl": eq - START, "pnl_pct": eq / START - 1,
            "exposure": exposure, "leverage": exposure / eq if eq > 0 else None,
            "drawdown": eq / s["peak"] - 1, "stats": stats(s), "winrate": len(wins) / len(s["trades"]) if s["trades"] else None,
            "rules": {"risk": RISK, "max_pos": MAX_POS, "max_lev": MAX_LEV, "crv": CRV, "max_days": MAX_DAYS,
                      "stop_min": STOP_MIN, "stop_max": STOP_MAX, "fee": FEE, "margin_rate": MARGIN_RATE, "dd_stop": DD_STOP}}
