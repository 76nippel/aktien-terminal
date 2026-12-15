"""Lokales Aktien-Terminal. Start: python app.py  ->  http://127.0.0.1:5000"""
import math
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Timer

import yfinance as yf
from flask import Flask, jsonify, request, send_from_directory

import analysis as A

app = Flask(__name__, static_folder="static")


def clean(o):
    """NaN/inf sind kein gültiges JSON."""
    if isinstance(o, float) and (math.isnan(o) or math.isinf(o)):
        return None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [clean(v) for v in o]
    return o


@app.get("/")
def index():
    return send_from_directory("static", "index.html")


CACHE_SEC = 3600  # Ergebnisse 1 Stunde merken, damit Startseite und Klicks schnell sind
_cache = {}


def analyze_cached(symbol):
    symbol = symbol.upper()
    hit = _cache.get(symbol)
    if hit and time.time() - hit[0] < CACHE_SEC:
        return hit[1], hit[2]
    data, status = analyze_symbol(symbol)
    if status == 200:  # Fehler nicht merken, Yahoo kann kurz weg sein
        _cache[symbol] = (time.time(), data, status)
    return data, status


@app.get("/api/analyze/<symbol>")
def analyze(symbol):
    if request.args.get("fresh"):
        _cache.pop(symbol.upper(), None)
    data, status = analyze_cached(symbol)
    return jsonify(data), status


@app.get("/api/overview")
def overview():
    """Startseite: alle Aktien aus startseite.txt plus Watchlist-Ticker (?extra=A,B) bewerten."""
    if request.args.get("fresh"):
        _cache.clear()
    lines = Path(__file__).with_name("startseite.txt").read_text(encoding="utf-8").splitlines()
    syms = [l.split("#")[0].strip().upper() for l in lines] + request.args.get("extra", "").upper().split(",")
    syms = list(dict.fromkeys(s for s in syms if s))  # Duplikate/Leerzeilen raus, Reihenfolge bleibt
    with ThreadPoolExecutor(4) as pool:  # nur 4 parallel, sonst blockt Yahoo
        results = list(pool.map(analyze_cached, syms))
    rows = [{k: d.get(k) for k in ("symbol", "name", "price", "currency", "change_pct", "total", "signal")}
            for d, status in results if status == 200]
    rows.sort(key=lambda r: -(r["total"] or 0))
    return jsonify({"rows": rows, "failed": [s for s, (_, st) in zip(syms, results) if st != 200]})


def analyze_symbol(symbol):
    t = yf.Ticker(symbol)
    try:
        info = t.info or {}
    except Exception as e:
        return {"error": f"Ticker nicht gefunden oder Yahoo nicht erreichbar: {e}"}, 404
    if not (info.get("currentPrice") or info.get("regularMarketPrice")):
        return {"error": f"Keine Kursdaten für {symbol}"}, 404

    def safe(fn):
        try:
            return fn()
        except Exception:
            return None

    q_inc, q_bal, q_cf = safe(lambda: t.quarterly_income_stmt), safe(lambda: t.quarterly_balance_sheet), safe(lambda: t.quarterly_cashflow)
    inc, bal, cf = safe(lambda: t.income_stmt), safe(lambda: t.balance_sheet), safe(lambda: t.cashflow)
    hist = safe(lambda: t.history(period="2y", auto_adjust=True))
    news = A.parse_news(safe(lambda: t.news))

    q_metrics, q_table = A.quarterly(q_inc, q_bal, q_cf)
    blocks = {
        "quartal": q_metrics,
        "bewertung": A.valuation(info, inc, cf),
        "quant": A.quant(info, hist, inc, bal, cf),
        "news": A.news_block(news),
    }
    scores = {k: A.block_score(v) for k, v in blocks.items()}
    total, signal, reason = A.verdict(scores)

    chart = []
    if hist is not None and not hist.empty:
        chart = [{"d": str(d)[:10], "c": float(c)} for d, c in hist["Close"].dropna().items()]

    return clean({
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"), "industry": info.get("industry"),
        "currency": info.get("currency"), "exchange": info.get("exchange"),
        "price": info.get("currentPrice") or info.get("regularMarketPrice"),
        "change_pct": info.get("regularMarketChangePercent"),
        "market_cap": info.get("marketCap"),
        "high52": info.get("fiftyTwoWeekHigh"), "low52": info.get("fiftyTwoWeekLow"),
        "total": total, "signal": signal, "reason": reason,
        "scores": scores, "blocks": blocks,
        "quarters": q_table, "news": news, "chart": chart,
    }), 200


if __name__ == "__main__":
    Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000)  # nur lokal erreichbar
