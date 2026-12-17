"""Lokales Aktien-Terminal. Start: python app.py  ->  http://127.0.0.1:5000 (im Heim-WLAN auch unter PC-IP:5000)"""
import datetime as dt
import hmac
import json
import math
import os
import socket
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import webbrowser
from pathlib import Path
from threading import Lock, Thread, Timer

import pandas as pd
import yfinance as yf
from flask import Flask, Response, jsonify, request, send_from_directory

import analysis as A
import backtest
import microstructure
import quantgraphs as QG
import markets as MK
import paper
import sources

app = Flask(__name__, static_folder="static")

PASSWORT = os.environ.get("APP_PASSWORT")  # nur online gesetzt (Render); lokal ohne Passwort


@app.get("/ping")
def ping():
    """Fuer den Weckdienst: haelt den Gratis-Server bei Render wach. Ohne Passwort, daher nur Zaehler, keine Daten."""
    try:
        import resource  # gibt es nur auf Linux/Mac, nicht auf Windows
        mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:
        mb = "-"
    return (f"ok vorgeladen={len(_cache)}/{len(warm_symbols())} laeuft_seit={int(time.time() - _START) // 60}min "
            f"speicher={mb}MB daten_alter={int(time.time() - _daten_t[0]) // 60 if _daten_t[0] else '-'}min letzter_fehler={_last_err[0][:150]}")


@app.before_request
def passwort_pruefen():
    if not PASSWORT or request.path == "/ping":
        return None
    a = request.authorization
    if a and hmac.compare_digest((a.password or "").encode(), PASSWORT.encode()):
        return None
    return Response("Passwort noetig", 401, {"WWW-Authenticate": 'Basic realm="Clausburg Terminal"'})


@app.errorhandler(404)
@app.errorhandler(500)
def api_error(e):
    """API-Fehler als JSON, damit der Browser eine Meldung statt einer HTML-Seite bekommt."""
    if request.path.startswith("/api/"):
        return jsonify({"error": f"{e.code} {e.name}: {request.path}"}), e.code
    return e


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
_locks = {}
_last_err = [""]
_START = time.time()
_daten_t = [None]


def analyze_cached(symbol, max_age=CACHE_SEC):
    symbol = symbol.upper()
    with _locks.setdefault(symbol, Lock()):  # Vorladen und Browser holen dieselbe Aktie nicht doppelt bei Yahoo
        hit = _cache.get(symbol)
        if hit and time.time() - hit[0] < max_age:
            return hit[1], hit[2]
        data, status = analyze_symbol(symbol)
        if status == 200:  # Fehler nicht merken, Yahoo kann kurz weg sein
            _cache[symbol] = (time.time(), data, status)
        else:
            _last_err[0] = f"{symbol}: {data.get('error')}"
        return data, status


def warm_symbols():
    return start_symbols() + [x for k in MK.ASSETS for x in MK.asset_list(k)["symbols"]]


ONLINE = bool(os.environ.get("RENDER"))  # Render setzt RENDER; Yahoo sperrt dessen Server, Daten kommen von GitHub
DATEN_URL = "https://raw.githubusercontent.com/76nippel/aktien-terminal/daten/daten.json"


def daten_laden(raw):
    """Online: fertige Bewertungen aus GitHub Actions (vorladen.py) uebernehmen, statt selbst bei Yahoo zu fragen."""
    d, now = json.loads(raw), time.time()
    _daten_t[0] = d["t"]
    for s, v in d["cache"].items():
        _cache[s] = (now, v, 200)
    for k, v in d["home"].items():
        _home[k] = (now, v)
    for k, v in d["fx"].items():
        _fx[k] = (now, v)


def _warm_loop():
    """Alle Listen im Hintergrund vorladen und vor Ablauf des Caches erneuern, damit der Browser fertige Ergebnisse bekommt."""
    while True:
        if ONLINE:
            try:
                daten_laden(urllib.request.urlopen(DATEN_URL, timeout=60).read())
            except Exception as e:
                _last_err[0] = f"daten.json: {e}"
                traceback.print_exc()
            time.sleep(5 * 60)
            continue
        try:
            with ThreadPoolExecutor(3) as ex:  # 3 gleichzeitig, mehr bremst Yahoo aus
                list(ex.map(lambda s: analyze_cached(s, max_age=40 * 60), warm_symbols()))
            with app.test_request_context():  # Startseiten-Kacheln gleich mit vorladen
                for route in (markets_route, marketstate_route, yields_route, insiders_route):
                    route()
        except Exception:
            traceback.print_exc()
        time.sleep(5 * 60)


@app.get("/api/analyze/<symbol>")
def analyze(symbol):
    if request.args.get("fresh") and not ONLINE:
        _cache.pop(symbol.upper(), None)
    data, status = analyze_cached(symbol)
    if status == 200:
        data = {**data, "peers": peers(data)}
    return jsonify(data), status


def peers(d):
    """Branchenvergleich: alle schon geladenen Aktien (Startseite, Watchlist, Klicks) aus demselben Sektor."""
    if not d.get("sector"):
        return []
    return [{"symbol": x["symbol"], "name": x["name"], "total": x["total"], "signal": x["signal"], **x.get("ratios", {})}
            for _, x, _ in list(_cache.values()) if x.get("sector") == d["sector"]]


@app.get("/api/overview")
def overview():
    """Startseite: Ticker aus startseite.txt plus Watchlist (?extra=A,B). Bewertet wird im Browser Aktie für Aktie."""
    if request.args.get("fresh") and not ONLINE:
        _cache.clear()
    if request.args.get("list") in MK.ASSETS:  # Reiter FOREX, KRYPTO, ROHSTOFFE
        o = MK.asset_list(request.args["list"])
    else:
        o = {"symbols": start_symbols(request.args.get("extra", ""))}
    # schon vorgeladene Werte gleich mitschicken (nur was die Listen brauchen): eine Anfrage statt 30
    o["ready"] = {s: {k: hit[1].get(k) for k in SUMMARY} for s in o["symbols"]
                  if (hit := _cache.get(s)) and time.time() - hit[0] < CACHE_SEC}
    return jsonify(o)


SUMMARY = ("symbol", "name", "kind", "price", "currency", "change_pct", "market_cap", "total", "signal")


def analyze_symbol(symbol):
    try:
        return _analyze_symbol(symbol)
    except Exception as e:  # eine kaputte Aktie darf die Seite nicht abstürzen lassen
        traceback.print_exc()
        return {"error": f"Fehler bei {symbol}: {e}"}, 500


def _analyze_symbol(symbol):
    t = yf.Ticker(symbol)
    for versuch in range(2):  # Yahoo hakt manchmal kurz: einmal nachfassen
        try:
            info = t.info or {}
            break
        except Exception as e:
            if versuch:
                return {"error": f"Ticker nicht gefunden oder Yahoo nicht erreichbar: {e}"}, 404
            time.sleep(1)
    if not (info.get("currentPrice") or info.get("regularMarketPrice")):
        return {"error": f"Keine Kursdaten für {symbol}"}, 404

    def safe(fn):
        try:
            return fn()
        except Exception:
            return None

    kind = MK.kind_of(symbol)
    if kind != "aktie":  # Devisen, Krypto, Rohstoffe: keine Bilanzen, Bewertung nur aus Kurs, Quant und News
        info["shortName"] = MK.ASSET_NAMES.get(symbol) or (info.get("shortName") or symbol).replace(" USD", "")
        info["longName"] = info["shortName"]
        fin = lambda fn: None
    else:
        fin = safe
    q_inc, q_bal, q_cf = fin(lambda: t.quarterly_income_stmt), fin(lambda: t.quarterly_balance_sheet), fin(lambda: t.quarterly_cashflow)
    inc, bal, cf = fin(lambda: t.income_stmt), fin(lambda: t.balance_sheet), fin(lambda: t.cashflow)
    hist = safe(lambda: t.history(period="2y", auto_adjust=True))
    news = A.parse_news(safe(lambda: t.news))
    cal = fin(lambda: t.calendar)
    extra_news, rec, checks, quellen = sources.gather(symbol, info, q_inc)  # füllt Yahoo-Lücken in info
    news = sources.merge_news(news, extra_news)
    if rec is None and info.get("recommendationMean"):
        r = info["recommendationMean"]  # 1 = starker Kauf … 5 = Verkauf
        rec = A.metric("Analysten-Konsens (Yahoo)", r, A.scale(r, 3.5, 1.8), "num",
                       f"1 = Kaufen … 5 = Verkaufen, {info.get('numberOfAnalystOpinions') or '?'} Analysten")

    q_metrics, q_table = A.quarterly(q_inc, q_bal, q_cf)
    blocks = {
        "quartal": q_metrics if kind == "aktie" else [],
        "bewertung": A.valuation(info, inc, cf) + ([rec] if rec else []) if kind == "aktie" else [],
        "quant": A.quant(info, hist, inc, bal, cf),
        "news": A.news_block(news),
    }
    scores = {k: A.block_score(v) for k, v in blocks.items()}
    total, signal, reason = A.verdict(scores)

    dates = A.dividend_dates(info, cal, dt.date.today())
    chart = []
    if hist is not None and not hist.empty:
        chart = [{"d": str(d)[:10], "c": float(c)} for d, c in hist["Close"].dropna().items()]

    return clean({
        "symbol": symbol, "kind": kind,
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"), "industry": info.get("industry"),
        "currency": info.get("currency"), "exchange": info.get("exchange"),
        "price": info.get("currentPrice") or info.get("regularMarketPrice"),
        "change_pct": info.get("regularMarketChangePercent"),
        "market_cap": info.get("marketCap"),
        "high52": info.get("fiftyTwoWeekHigh"), "low52": info.get("fiftyTwoWeekLow"),
        "total": total, "signal": signal, "reason": reason,
        "scores": scores, "blocks": blocks,
        "quarters": q_table, "news": news, "chart": chart, "checks": checks, "sources": quellen,
        "dates": dates, "entry": A.entry_timing(hist, signal, dates["days_to_earnings"]),
        "facts": {k: info.get(v) for k, v in FACTS.items()},
        "ratios": {"pe": info.get("trailingPE"), "fpe": info.get("forwardPE"), "ev_ebitda": info.get("enterpriseToEbitda"),
                   "pb": info.get("priceToBook"), "sector_pe": A.SECTOR_PE.get(info.get("sector"))},
    }), 200


# Kennzahl-Kacheln der Übersicht: Name im Browser -> Yahoo-Feld
FACTS = {"open": "open", "day_high": "dayHigh", "day_low": "dayLow", "prev_close": "previousClose", "volume": "volume",
         "avg_volume": "averageVolume", "pe": "trailingPE", "fpe": "forwardPE", "peg": "trailingPegRatio", "pb": "priceToBook",
         "beta": "beta", "target_high": "targetHighPrice", "target_mean": "targetMeanPrice", "target_low": "targetLowPrice",
         "analysts": "numberOfAnalystOpinions", "rec": "recommendationKey", "gross_margin": "grossMargins",
         "op_margin": "operatingMargins", "profit_margin": "profitMargins", "roa": "returnOnAssets", "roe": "returnOnEquity",
         "rev_growth": "revenueGrowth", "earn_growth": "earningsGrowth", "shares": "sharesOutstanding", "float": "floatShares",
         "insiders": "heldPercentInsiders", "institutions": "heldPercentInstitutions", "short": "shortPercentOfFloat",
         "employees": "fullTimeEmployees", "website": "website", "country": "country", "summary": "longBusinessSummary"}

# Zeitraum -> (Yahoo-Periode, Balkenbreite, Cache-Sekunden). Yahoo liefert höchstens 1-Minuten-Balken.
RANGES = {"1d": ("1d", "1m", 20), "5d": ("5d", "5m", 60), "1mo": ("1mo", "30m", 300), "6mo": ("6mo", "1d", 3600),
          "1y": ("1y", "1d", 3600), "2y": ("2y", "1d", 3600), "5y": ("5y", "1wk", 3600), "max": ("max", "1mo", 3600)}
_charts = {}


@app.get("/api/chart/<symbol>")
def chart_route(symbol):
    """Kursverlauf für einen Zeitraum (?r=1d … max) oder mit ?r=live nur der aktuelle Kurs für den Live-Ticker."""
    symbol, r = symbol.upper(), request.args.get("r", "1y")
    if r != "live" and r not in RANGES:
        return jsonify({"error": f"Unbekannter Zeitraum {r}"}), 400
    hit = _charts.get((symbol, r))
    if hit and time.time() - hit[0] < (2 if r == "live" else RANGES[r][2]):  # live: alle 2 s neu, schont Yahoo
        return jsonify(hit[1])
    try:
        t = yf.Ticker(symbol)
        if r == "live":
            h = t.history(period="1d", interval="1m")
            meta = getattr(t, "history_metadata", None) or {}
            if not meta.get("regularMarketPrice") and h.empty:
                return jsonify({"error": f"Kein Live-Kurs für {symbol}"}), 404
            out = {"p": meta.get("regularMarketPrice") or float(h["Close"].dropna().iloc[-1]),
                   "t": meta.get("regularMarketTime") or int(h.index[-1].timestamp())}
        else:
            period, interval, _ = RANGES[r]
            h = t.history(period=period, interval=interval, auto_adjust=True)
            h = h[["Open", "High", "Low", "Close"]].dropna() if h is not None and not h.empty else None
            if h is None or h.empty:
                return jsonify({"error": f"Keine Kursdaten für {symbol} ({r})"}), 404
            out = {"pts": [{"t": int(ts.timestamp()), "o": float(o), "h": float(hi), "l": float(lo), "c": float(c)}
                           for ts, o, hi, lo, c in h.itertuples()], "intraday": interval[-1] == "m"}
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"{symbol}: {e}"}), 500
    out = clean(out)
    _charts[(symbol, r)] = (time.time(), out)
    return jsonify(out)


def index_for(symbol):
    return ("^GDAXI", "DAX") if symbol.upper().endswith((".DE", ".F")) else ("^GSPC", "S&P 500")


_bt = {}


@app.get("/api/backtest/<symbol>")
def backtest_route(symbol):
    symbol = symbol.upper()
    hit = _bt.get(symbol)
    if hit and time.time() - hit[0] < CACHE_SEC:
        return jsonify(hit[1])
    d, status = analyze_cached(symbol)
    if status != 200:
        return jsonify(d), status
    try:
        close = yf.Ticker(symbol).history(period="5y", auto_adjust=True)["Close"]
        idx, idx_name = index_for(symbol)
        try:
            bench = yf.Ticker(idx).history(period="5y", auto_adjust=True)["Close"]
        except Exception:
            bench = None
        out = clean({**backtest.run(close, d["scores"], bench), "bench_name": idx_name})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"Backtest fehlgeschlagen: {e}"}), 500
    if not out.get("error"):
        _bt[symbol] = (time.time(), out)
    return jsonify(out)


# ---------- Paper-Trading ----------
PAPER_FILE = Path(__file__).with_name("paper_konto.json")
_paper_lock = Lock()
_fx = {}


_micro = {}


@app.get("/api/micro/<symbol>")
def micro_route(symbol):
    """Mikrostruktur: 30-Minuten-Balken des letzten Monats, sonst Tageskurse eines Jahres."""
    symbol = symbol.upper()
    hit = _micro.get(symbol)
    if hit and time.time() - hit[0] < 15 * 60:
        return jsonify(hit[1])
    try:
        t = yf.Ticker(symbol)
        df = t.history(period="1mo", interval="30m")
        if df is None or len(df) < 30:
            df = t.history(period="1y")
        d = microstructure.analyze(df)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"{symbol}: {e}"}), 500
    if "error" in d:
        return jsonify({"error": f"{symbol}: {d['error']}"}), 404
    d = clean({**d, "symbol": symbol})
    _micro[symbol] = (time.time(), d)
    return jsonify(d)


_qg = {}


def qg_cached(key, fn):
    """Quant-Grafiken 1 Stunde merken; Fehler als JSON statt Server-Fehlerseite."""
    hit = _qg.get(key)
    if hit and time.time() - hit[0] < CACHE_SEC:
        return jsonify(hit[1])
    try:
        d = fn()
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"{key[1]}: {e}"}), 500
    d = clean(d)
    if "error" not in d:
        _qg[key] = (time.time(), d)
    return jsonify(d), 404 if "error" in d else 200


@app.get("/api/volsurface/<symbol>")
def volsurface_route(symbol):
    def run():
        t = yf.Ticker(symbol.upper())
        spot = float(t.history(period="5d")["Close"].dropna().iloc[-1])
        today, chains = dt.date.today(), []
        for exp in list(t.options or [])[:10]:  # die nächsten 10 Verfallstermine
            ch = t.option_chain(exp)
            chains.append(((dt.date.fromisoformat(exp) - today).days, ch.calls, ch.puts))
        return QG.vol_surface(spot, chains)
    return qg_cached(("vol", symbol.upper()), run)


@app.get("/api/montecarlo/<symbol>")
def montecarlo_route(symbol):
    return qg_cached(("mc", symbol.upper()), lambda: QG.monte_carlo(
        yf.Ticker(symbol.upper()).history(period="1y", auto_adjust=True)["Close"].dropna().to_numpy()))


@app.get("/api/corrnet/<symbol>")
def corrnet_route(symbol):
    """Netz aus der Aktie, der Startseiten-Liste und der Watchlist (?extra=A,B)."""
    symbol = symbol.upper()
    lines = Path(__file__).with_name("startseite.txt").read_text(encoding="utf-8").splitlines()
    syms = [l.split("#")[0].strip().upper() for l in lines] + request.args.get("extra", "").upper().split(",")
    syms = list(dict.fromkeys([symbol] + [s for s in syms if s]))[:40]

    def run():
        with ThreadPoolExecutor(8) as ex:  # 30+ Aktien nacheinander laden dauert zu lange
            hist = ex.map(lambda s: yf.Ticker(s).history(period="1y", auto_adjust=True)["Close"], syms)
            closes = pd.DataFrame(dict(zip(syms, hist)))
        closes.index = closes.index.date  # deutsche und US-Börse haben andere Zeitzonen
        return QG.corr_net(closes.groupby(level=0).last(), symbol)
    return qg_cached(("corr", symbol + "|" + ",".join(sorted(syms))), run)


@app.get("/api/fourier/<symbol>")
def fourier_route(symbol):
    return qg_cached(("fft", symbol.upper()), lambda: QG.fourier(
        yf.Ticker(symbol.upper()).history(period="2y", auto_adjust=True)["Close"].dropna().to_numpy()))


def start_symbols(extra=""):
    """Aktien aus startseite.txt plus Watchlist (Komma-Liste), ohne Duplikate."""
    lines = Path(__file__).with_name("startseite.txt").read_text(encoding="utf-8").splitlines()
    syms = [l.split("#")[0].strip().upper() for l in lines] + extra.upper().split(",")
    return list(dict.fromkeys(s for s in syms if s))


_home = {}


def home_cached(key, sec, fn):
    """Startseiten-Daten merken (F5 = ?fresh=1 holt neu); Fehler als JSON."""
    hit = None if request.args.get("fresh") and not ONLINE else _home.get(key)
    if hit and (ONLINE or time.time() - hit[0] < sec):  # online kommen die Kacheln aus daten.json
        return jsonify(hit[1])
    try:
        d = clean(fn())
    except Exception as e:
        traceback.print_exc()
        if key in _home:  # Yahoo gerade nicht erreichbar: lieber den letzten Stand zeigen
            return jsonify(_home[key][1])
        return jsonify({"error": f"{key}: {e}"}), 500
    if "error" not in d:
        _home[key] = (time.time(), d)
    elif key in _home:
        return jsonify(_home[key][1])
    return jsonify(d), 404 if "error" in d else 200


@app.get("/api/markets")
def markets_route():
    """Weltbörsen für Globus und Laufband, 1 Minute gemerkt."""
    def one(sym):
        try:
            return sym, MK.quote(yf.Ticker(sym).history(period="1mo"))
        except Exception:
            return sym, None
    with ThreadPoolExecutor(8) as ex:
        return home_cached("markets", 60, lambda: MK.markets(dict(ex.map(one, MK.SYMBOLS))))


@app.get("/api/marketstate")
def marketstate_route():
    """Volatilität (VIX, Schwankung S&P/DAX) und Marktzyklus-Bahn der letzten 2 Jahre, 15 Minuten gemerkt."""
    def one(item):
        k, sym = item
        try:
            return k, yf.Ticker(sym).history(period="2y")["Close"].dropna().to_numpy()
        except Exception:
            return k, None
    def run():
        with ThreadPoolExecutor(4) as ex:
            return MK.market_state(dict(ex.map(one, MK.VOL_SYMS.items())))
    return home_cached("marketstate", 15 * 60, run)


@app.get("/api/yields")
def yields_route():
    """US-Zinskurve der letzten 2 Jahre: Finanzministerium, sonst Yahoo (nur 4 Laufzeiten)."""
    def run():
        try:
            y, rows = dt.date.today().year, {}
            for year in (y - 1, y):
                rows.update(MK.parse_treasury(sources.fetch(MK.TREASURY.format(y=year))))
            d = MK.yield_grid(rows, source="US-Finanzministerium")
            if "error" not in d:
                return d
        except Exception:
            traceback.print_exc()
        hist = {lab: yf.Ticker(s).history(period="2y")["Close"] for s, lab in MK.YAHOO_YIELDS}
        return MK.yield_grid(MK.yahoo_yield_rows(hist), source="Yahoo (4 Laufzeiten)")
    return home_cached("yields", 6 * 3600, run)


@app.get("/api/insiders")
def insiders_route():
    """Insider-Käufe/-Verkäufe (180 Tage) und Großinvestoren, die aufgestockt haben, für Startseite + Watchlist."""
    syms = start_symbols(request.args.get("extra", ""))
    since = dt.date.today() - dt.timedelta(days=180)

    def one(sym):
        t = yf.Ticker(sym)
        try:
            ins = MK.insider_rows(sym, t.insider_transactions, since)
        except Exception:
            ins = []
        try:
            hold = MK.holder_rows(sym, t.institutional_holders)
        except Exception:
            hold = []
        return ins, hold

    def run():
        with ThreadPoolExecutor(6) as ex:
            res = list(ex.map(one, syms))
        ins = sorted((x for a, _ in res for x in a), key=lambda x: x["date"], reverse=True)
        hold = sorted((x for _, b in res for x in b), key=lambda x: -x["added"] * (x["value"] / x["shares"] if x["shares"] else 0))
        return {"insiders": ins, "holders": hold, "symbols": len(syms)}
    return home_cached("insiders|" + ",".join(syms), 6 * 3600, run)


def fx_usd(cur):
    """1 Einheit Währung = x USD, 1h gemerkt. GBp/ILA (Pence/Agorot) sind 1/100."""
    if not cur or cur == "USD":
        return 1.0
    if cur == "USX":  # US-Cent (z. B. Zucker, Kaffee)
        return 0.01
    base, div = (cur.upper(), 100) if cur in ("GBp", "ILA", "ZAc") else (cur, 1)
    hit = _fx.get(base)
    if not hit or time.time() - hit[0] > CACHE_SEC:
        h = yf.Ticker(f"{base}USD=X").history(period="5d")
        hit = _fx[base] = (time.time(), float(h["Close"].dropna().iloc[-1]))
    return hit[1] / div


GIST_TOKEN = os.environ.get("GIST_TOKEN")  # nur online: Konto zusaetzlich in einem geheimen GitHub-Gist sichern
_gist = {"id": None, "ready": False}


def gist_api(path, body=None, method="GET"):
    req = urllib.request.Request("https://api.github.com" + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {GIST_TOKEN}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "clausburg-terminal"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def gist_pull():
    """Nach einem Neustart: Konto aus dem Gist holen, denn der Gratis-Server verliert dabei seine Dateien."""
    for g in gist_api("/gists?per_page=100"):
        if PAPER_FILE.name in g["files"]:
            _gist["id"] = g["id"]
            PAPER_FILE.write_text(gist_api(f"/gists/{g['id']}")["files"][PAPER_FILE.name]["content"], encoding="utf-8")
            break
    _gist["ready"] = True  # erst jetzt speichern, sonst wuerde ein Netzfehler das Konto mit 1000 $ ueberschreiben


def paper_save(s):
    txt = json.dumps(s)
    PAPER_FILE.write_text(txt, encoding="utf-8")
    if not (GIST_TOKEN and _gist["ready"]):
        return
    try:
        files = {PAPER_FILE.name: {"content": txt}}
        if _gist["id"]:
            gist_api(f"/gists/{_gist['id']}", {"files": files}, "PATCH")
        else:
            _gist["id"] = gist_api("/gists", {"description": "Clausburg Terminal: Paper-Trading-Konto", "public": False,
                                              "files": files}, "POST")["id"]
    except Exception:  # GitHub kurz weg: lokal ist gespeichert, naechster Trade versucht es wieder
        traceback.print_exc()


def paper_load():
    if GIST_TOKEN and not _gist["ready"]:
        try:
            gist_pull()
        except Exception:
            traceback.print_exc()
    try:
        return json.loads(PAPER_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return paper.new_state()


def paper_run():
    """Alle Startseiten-Aktien plus Forex, Krypto, Rohstoffe bewerten, dann einen Handelsdurchlauf machen und speichern."""
    with _paper_lock:
        s = paper_load()
        lines = Path(__file__).with_name("startseite.txt").read_text(encoding="utf-8").splitlines()
        syms = [l.split("#")[0].strip().upper() for l in lines if l.split("#")[0].strip()]
        syms += [x for k in MK.ASSETS for x in MK.asset_list(k)["symbols"]]  # Forex, Krypto, Rohstoffe mit handeln
        quotes = {}
        for sym in dict.fromkeys(syms + list(s["positions"])):  # offene Positionen immer mit bewerten
            d, status = analyze_cached(sym)
            if status != 200 or not d.get("price") or not d.get("signal"):
                continue
            try:
                # Devisenpaare: Kursänderung des Paares zählt, nicht in USD umrechnen
                fx = 1.0 if MK.kind_of(sym) == "forex" else fx_usd(d.get("currency"))
                quotes[sym] = paper.quote_from_analysis(d, fx)
            except Exception:  # Wechselkurs fehlt: Aktie diesmal auslassen
                traceback.print_exc()
        paper.step(s, quotes)
        paper_save(s)
        return s


def _paper_loop():
    time.sleep(60)
    while True:
        s = paper_load()
        if not s["last_run"] or time.time() - s["last_run"] > 55 * 60:  # etwa stündlich handeln
            try:
                paper_run()
            except Exception:
                traceback.print_exc()
        time.sleep(300)


_paper_thread = None


@app.before_request
def paper_autostart():
    global _paper_thread
    if _paper_thread is None and not app.testing:
        _paper_thread = Thread(target=_paper_loop, daemon=True)
        _paper_thread.start()
        Thread(target=_warm_loop, daemon=True).start()


_idx = {}


def paper_out(s):
    """Kontostand + Vergleich: was wären 1000 $ seit Start im S&P 500 bzw. DAX?"""
    out = paper.summary(s)
    out["bench"] = {}
    for sym, name in (("^GSPC", "S&P 500"), ("^GDAXI", "DAX")):
        hit = _idx.get(sym)
        if not hit or time.time() - hit[0] > CACHE_SEC:
            try:
                h = yf.Ticker(sym).history(period="2y")["Close"].dropna()
                hit = _idx[sym] = (time.time(), [(ts.timestamp() + 16 * 3600, float(c)) for ts, c in h.items()])  # ~Börsenschluss
            except Exception:
                continue
        c = paper.bench_curve(s["curve"], hit[1])
        if c:
            out["bench"][name] = {"curve": c, "ret": c[-1] / paper.START - 1}
    return clean(out)


@app.get("/api/paper")
def paper_get():
    return jsonify(paper_out(paper_load()))


@app.post("/api/paper/run")
def paper_run_now():
    return jsonify(paper_out(paper_run()))


@app.post("/api/paper/reset")
def paper_reset():
    with _paper_lock:
        s = paper.new_state()
        paper_save(s)
    return jsonify(paper_out(s))


if __name__ == "__main__":
    with socket.socket() as probe:  # Windows lässt einen zweiten Server auf denselben Port, dann antwortet die alte Version
        if probe.connect_ex(("127.0.0.1", 5000)) == 0:
            print("\n  FEHLER: Das Terminal laeuft schon in einem anderen schwarzen Fenster.")
            print("  Bitte ALLE schwarzen Terminal-Fenster schliessen und start.bat neu starten.\n")
            raise SystemExit(1)
    Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    try:  # eigene WLAN-IP herausfinden; UDP-connect verschickt nichts
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        ip = None
    print("\n  Am PC:      http://127.0.0.1:5000")
    print(f"  Am iPad:    http://{ip}:5000   (gleiches WLAN, PC muss laufen)\n" if ip else "  iPad-Adresse nicht gefunden (kein Netzwerk?)\n")
    # 0.0.0.0 = auch fuer andere Geraete im Heim-WLAN erreichbar; Windows-Firewall nur "Private Netzwerke" erlauben
    app.run(host="0.0.0.0", port=5000)
