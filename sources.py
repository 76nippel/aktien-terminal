"""Zusatzquellen neben Yahoo: mehr News, Analystenmeinung und ein Abgleich der Zahlen.

Kostenlos und ohne Schlüssel: Google-News-RSS (alle Aktien), SEC EDGAR (offizielle US-Quartalszahlen).
Optional mit kostenlosem Schlüssel: Finnhub (Kurs, KGV, KBV, Beta, Analysten, News) über die Umgebungsvariable
FINNHUB_KEY oder die Datei finnhub_key.txt neben app.py. Fällt eine Quelle aus, läuft alles mit Yahoo weiter.
"""
import datetime as dt
import email.utils
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import analysis as A

UA = "Clausburg-Terminal/1.0 (privates Analyse-Tool)"  # SEC verlangt einen eigenen User-Agent
TIMEOUT = 6
KEY_FILE = Path(__file__).with_name("finnhub_key.txt")
_cik = {}


def fetch(url):
    """Einziger Netzzugriff dieses Moduls (im Test ersetzt). Liefert Text."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8", "replace")


def finnhub_key():
    k = os.environ.get("FINNHUB_KEY")
    if not k and KEY_FILE.exists():
        k = KEY_FILE.read_text(encoding="utf-8-sig").strip()
    return k or None


# ---------- Google News (ohne Schlüssel) ----------

def news_query(name, symbol):
    base = re.sub(r"[,.]|\b(Inc|Corp|Corporation|Co|AG|SE|plc|Ltd|N\.?V|S\.?A|Holdings?|Group|KGaA|& Co)\b", " ", name or "")
    base = " ".join(base.split()) or symbol.split(".")[0]
    stock = "" if "=" in symbol or symbol.upper().endswith(("-USD", "-EUR")) else " stock"  # Devisen, Rohstoffe, Krypto
    return f'"{base}"{stock} when:14d'


def parse_google_news(xml_text, limit=15):
    out = []
    for it in ET.fromstring(xml_text).iter("item"):
        title, src = it.findtext("title") or "", it.findtext("source") or ""
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3]
        try:
            date = email.utils.parsedate_to_datetime(it.findtext("pubDate")).strftime("%Y-%m-%d %H:%M")
        except Exception:
            date = ""
        out.append({"title": title, "summary": "", "source": src or "Google News", "url": it.findtext("link"),
                    "date": date, "sentiment": A.headline_sentiment(title)})
        if len(out) >= limit:
            break
    return out


def google_news(name, symbol):
    q = urllib.parse.quote(news_query(name, symbol))
    return parse_google_news(fetch(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"))


# ---------- SEC EDGAR (ohne Schlüssel, nur US-Aktien) ----------

def sec_cik(symbol):
    if not _cik:
        for c in json.loads(fetch("https://www.sec.gov/files/company_tickers.json")).values():
            _cik[c["ticker"].upper()] = c["cik_str"]
    return _cik.get(symbol.upper().replace(".", "-"))


def sec_quarters(units):
    """XBRL-Werte -> {Stichtag: Wert} nur für echte Quartale (ca. 3 Monate), zuletzt eingereichte Zahl gewinnt."""
    out = {}
    for u in sorted(units, key=lambda u: u.get("filed", "")):
        if u.get("start") and 80 <= (dt.date.fromisoformat(u["end"]) - dt.date.fromisoformat(u["start"])).days <= 100:
            out[u["end"]] = u["val"]
    return out


def sec_facts(symbol):
    if "." in symbol and not symbol.upper().endswith((".A", ".B")):
        return None  # Börsenkürzel wie SAP.DE: keine SEC-Firma
    cik = sec_cik(symbol)
    if not cik:
        return None
    out = {}
    for key, tags in {"revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
                      "net_income": ["NetIncomeLoss"]}.items():
        for tag in tags:
            try:
                units = json.loads(fetch(f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/{tag}.json"))["units"]["USD"]
            except Exception:
                continue
            q = sec_quarters(units)
            if q:
                out[key] = q
                break
    return out or None


# ---------- Finnhub (optional, kostenloser Schlüssel) ----------

def finnhub(symbol, key):
    def get(path, **p):
        return json.loads(fetch(f"https://finnhub.io/api/v1/{path}?" + urllib.parse.urlencode({**p, "symbol": symbol, "token": key})))
    today = dt.date.today()
    out = {"quote": get("quote").get("c") or None, "metric": get("stock/metric", metric="all").get("metric") or {}}
    rec = get("stock/recommendation")
    out["rec"] = rec[0] if rec else None
    news = get("company-news", **{"from": str(today - dt.timedelta(days=14)), "to": str(today)})
    out["news"] = [{"title": n["headline"], "summary": A.short_summary(n.get("summary")), "source": n.get("source") or "Finnhub",
                    "url": n.get("url"), "date": dt.datetime.fromtimestamp(n["datetime"]).strftime("%Y-%m-%d %H:%M"),
                    "sentiment": A.headline_sentiment(n["headline"] + " " + (n.get("summary") or ""))}
                   for n in news[:15] if n.get("headline")]
    return out


# ---------- Zusammenführen ----------

def merge_news(*lists, limit=30):
    """Dubletten raus (die erste Liste gewinnt, Yahoo hat Zusammenfassungen), dann neueste zuerst."""
    seen, out = set(), []
    for n in (n for l in lists for n in l or []):
        k = re.sub(r"\W", "", n["title"].lower())[:60]
        if k and k not in seen:
            seen.add(k)
            out.append(n)
    return sorted(out, key=lambda n: n.get("date") or "", reverse=True)[:limit]


def check(field, yahoo, other, source, tol):
    """Ein Abgleich-Eintrag: weichen Yahoo und die andere Quelle um mehr als tol voneinander ab?"""
    diff = A.growth(yahoo, other) if yahoo is not None and other else None
    return {"field": field, "yahoo": yahoo, "other": other, "source": source, "diff": diff,
            "ok": None if diff is None else abs(diff) <= tol}


def gather(symbol, info, q_inc):
    """Holt alle Zusatzquellen parallel. Füllt fehlende Yahoo-Werte in `info` auf.
    Rückgabe: (zusätzliche News, Analysten-Kennzahl oder None, Abgleich-Liste, Quellenstatus)."""
    key = finnhub_key()
    jobs = {"Google News": lambda: google_news(info.get("shortName") or info.get("longName"), symbol),
            "SEC EDGAR": lambda: sec_facts(symbol)}
    if key and "=" not in symbol and not symbol.upper().endswith(("-USD", "-EUR")):  # Finnhub-Kurse nur für Aktien
        jobs["Finnhub"] = lambda: finnhub(symbol, key)
    with ThreadPoolExecutor(len(jobs)) as ex:
        futs = {k: ex.submit(f) for k, f in jobs.items()}
    res, status = {}, []
    for k, f in futs.items():
        try:
            res[k] = f.result()
            status.append({"name": k, "ok": True, "note": "keine Daten für diese Aktie" if not res[k] else ""})
        except Exception as e:
            status.append({"name": k, "ok": False, "note": str(e)[:120]})
    if not key:
        status.append({"name": "Finnhub", "ok": None, "note": "aus (kein Schlüssel)"})

    checks, rec_metric = [], None
    fh = res.get("Finnhub") or {}
    m = fh.get("metric") or {}
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if fh:
        checks.append(check("Kurs", price, fh.get("quote"), "Finnhub", 0.02))
        checks.append(check("KGV", info.get("trailingPE"), m.get("peTTM"), "Finnhub", 0.15))
        # Lücken bei Yahoo mit Finnhub füllen
        for y, f in [("trailingPE", "peTTM"), ("priceToBook", "pbQuarterly"), ("beta", "beta")]:
            if info.get(y) is None and m.get(f) is not None:
                info[y] = m[f]
        r = fh.get("rec")
        if r:
            n = sum(r.get(x, 0) for x in ("strongBuy", "buy", "hold", "sell", "strongSell"))
            net = A.ratio(r.get("strongBuy", 0) + r.get("buy", 0) - r.get("sell", 0) - r.get("strongSell", 0), n)
            rec_metric = A.metric("Analysten-Konsens (Finnhub)", net, A.scale(net, -0.2, 0.6), "pct",
                                  f"{r.get('strongBuy', 0) + r.get('buy', 0)} Kaufen · {r.get('hold', 0)} Halten · "
                                  f"{r.get('sell', 0) + r.get('strongSell', 0)} Verkaufen ({r.get('period', '')})")
    sec = res.get("SEC EDGAR") or {}
    if q_inc is not None and not q_inc.empty:
        end = str(q_inc.columns[0])[:10]
        for field, row, key_, tol in [("Umsatz letztes Quartal", "Total Revenue", "revenue", 0.03),
                                      ("Nettogewinn letztes Quartal", "Net Income", "net_income", 0.05)]:
            if end in sec.get(key_, {}):
                checks.append(check(field, A.val(q_inc, row), sec[key_][end], f"SEC ({end})", tol))
    news = (res.get("Google News") or []) + (fh.get("news") or [])
    return news, rec_metric, [c for c in checks if c["other"]], status
