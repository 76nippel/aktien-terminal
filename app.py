"""Lokales Aktien-Terminal. Start: python app.py  ->  http://127.0.0.1:5000"""
import math
import webbrowser
from threading import Timer

import yfinance as yf
from flask import Flask, jsonify, send_from_directory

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


@app.get("/api/analyze/<symbol>")
def analyze(symbol):
    t = yf.Ticker(symbol.upper())
    try:
        info = t.info or {}
    except Exception as e:
        return jsonify({"error": f"Ticker nicht gefunden oder Yahoo nicht erreichbar: {e}"}), 404
    if not (info.get("currentPrice") or info.get("regularMarketPrice")):
        return jsonify({"error": f"Keine Kursdaten für {symbol.upper()}"}), 404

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

    return jsonify(clean({
        "symbol": symbol.upper(),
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
    }))


if __name__ == "__main__":
    Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000)  # nur lokal erreichbar
