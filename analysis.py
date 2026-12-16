"""Bewertungslogik: Quartalszahlen, Bewertung, Quant-Kennzahlen und News -> Kaufsignal.

Alle Funktionen hier sind rein (keine Netzwerkzugriffe), damit sie testbar sind.
Eingaben sind pandas-DataFrames im Format von yfinance (Zeilen = Posten, Spalten = Stichtage, neueste zuerst).
"""
import datetime as dt
import math
import re
import numpy as np
import pandas as pd


# ---------- Hilfsfunktionen ----------

def val(df, row, col=0):
    """Wert aus einem yfinance-Statement; None wenn nicht vorhanden."""
    if df is None or df.empty or row not in df.index or col >= df.shape[1]:
        return None
    v = df.loc[row].iloc[col]
    return None if pd.isna(v) else float(v)


def first(df, rows, col=0):
    for r in rows:
        v = val(df, r, col)
        if v is not None:
            return v
    return None


def ratio(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def growth(new, old):
    return (new - old) / abs(old) if new is not None and old not in (None, 0) else None


def scale(x, bad, good):
    """Lineare Punktzahl 0..1 zwischen 'bad' und 'good' (funktioniert auch absteigend)."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    t = (x - bad) / (good - bad)
    return max(0.0, min(1.0, t))


def metric(name, value, score, fmt="num", note=""):
    return {"name": name, "value": value, "score": score, "fmt": fmt, "note": note}


def block_score(metrics):
    s = [m["score"] for m in metrics if m["score"] is not None]
    return round(100 * sum(s) / len(s)) if s else None


# ---------- 1) Quartalszahlen ----------

def quarterly(q_inc, q_bal, q_cf):
    rev = [val(q_inc, "Total Revenue", i) for i in range(5)]
    ni = [val(q_inc, "Net Income", i) for i in range(5)]
    eps = [first(q_inc, ["Diluted EPS", "Basic EPS"], i) for i in range(5)]
    gp = [val(q_inc, "Gross Profit", i) for i in range(5)]

    rev_yoy = growth(rev[0], rev[4])           # letztes Quartal vs. Vorjahresquartal
    rev_qoq = growth(rev[0], rev[1])
    eps_yoy = growth(eps[0], eps[4])
    gm_now, gm_prev = ratio(gp[0], rev[0]), ratio(gp[4], rev[4])
    net_margin = ratio(ni[0], rev[0])
    fcf = first(q_cf, ["Free Cash Flow"])
    ocf = first(q_cf, ["Operating Cash Flow"])
    debt = first(q_bal, ["Total Debt", "Long Term Debt"]) or 0.0
    equity = first(q_bal, ["Stockholders Equity", "Common Stock Equity"])
    cur_ratio = ratio(first(q_bal, ["Current Assets"]), first(q_bal, ["Current Liabilities"]))
    de = ratio(debt, equity) if equity and equity > 0 else None

    m = [
        metric("Umsatzwachstum YoY", rev_yoy, scale(rev_yoy, -0.05, 0.20), "pct", "letztes Quartal vs. Vorjahresquartal"),
        metric("Umsatzwachstum QoQ", rev_qoq, scale(rev_qoq, -0.05, 0.05), "pct"),
        metric("EPS-Wachstum YoY", eps_yoy, scale(eps_yoy, -0.10, 0.25), "pct"),
        metric("Bruttomarge", gm_now, scale(gm_now, 0.15, 0.60), "pct"),
        metric("Bruttomarge Δ YoY", None if gm_now is None or gm_prev is None else gm_now - gm_prev,
               None if gm_now is None or gm_prev is None else scale(gm_now - gm_prev, -0.03, 0.03), "pct"),
        metric("Nettomarge", net_margin, scale(net_margin, 0.0, 0.25), "pct"),
        metric("Free Cashflow (Q)", fcf, None if fcf is None else (1.0 if fcf > 0 else 0.0), "money"),
        metric("FCF / Gewinn", ratio(fcf, ni[0]), scale(ratio(fcf, ni[0]), 0.5, 1.1), "num", "Gewinnqualität"),
        metric("Verschuldung (D/E)", de, scale(de, 2.0, 0.3), "num"),
        metric("Current Ratio", cur_ratio, scale(cur_ratio, 0.8, 1.8), "num"),
    ]
    if ocf is not None and fcf is None:
        m[6] = metric("Operativer Cashflow (Q)", ocf, 1.0 if ocf > 0 else 0.0, "money")

    table = []
    for i in range(min(5, q_inc.shape[1] if q_inc is not None and not q_inc.empty else 0)):
        table.append({
            "date": str(q_inc.columns[i])[:10],
            "revenue": rev[i], "gross_profit": gp[i], "net_income": ni[i], "eps": eps[i],
            "net_margin": ratio(ni[i], rev[i]),
        })
    return m, table


# ---------- 2) Bewertung ----------

def dcf_value(fcf, shares, growth_rate, discount=0.09, terminal=0.025, years=10):
    """Einfaches 2-Phasen-DCF auf Free Cashflow je Aktie."""
    if not fcf or not shares or fcf <= 0 or shares <= 0:
        return None
    g = max(-0.05, min(growth_rate if growth_rate is not None else 0.05, 0.20))
    pv, cf = 0.0, fcf
    for y in range(1, years + 1):
        g_y = g + (terminal - g) * (y - 1) / (years - 1)   # Wachstum läuft linear auf terminal aus
        cf *= 1 + g_y
        pv += cf / (1 + discount) ** y
    tv = cf * (1 + terminal) / (discount - terminal)
    pv += tv / (1 + discount) ** years
    return pv / shares


# Typisches KGV je Yahoo-Sektor, damit das KGV gegen die Branche statt absolut bewertet wird.
# shortcut: feste Richtwerte (grob, große US/EU-Werte 2025/26), bei Bedarf hier anpassen
SECTOR_PE = {"Technology": 32, "Communication Services": 22, "Consumer Cyclical": 24, "Consumer Defensive": 22,
             "Healthcare": 22, "Financial Services": 15, "Industrials": 24, "Energy": 13, "Basic Materials": 18,
             "Utilities": 18, "Real Estate": 30}


def pe_score(pe, sector_pe, bad, good):
    """KGV-Punkte: relativ zur Branche (0,7x Branche = voll, 1,6x = null), ohne Branche absolut."""
    if not pe or pe <= 0:
        return None
    return scale(pe / sector_pe, 1.6, 0.7) if sector_pe else scale(pe, bad, good)


def valuation(info, inc, cf):
    sector_pe = SECTOR_PE.get(info.get("sector"))
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    pe, fpe = info.get("trailingPE"), info.get("forwardPE")
    peg = info.get("trailingPegRatio") or info.get("pegRatio")
    pb, ev_ebitda = info.get("priceToBook"), info.get("enterpriseToEbitda")
    mcap, shares = info.get("marketCap"), info.get("sharesOutstanding")
    eps, bvps = info.get("trailingEps"), info.get("bookValue")

    fcf = first(cf, ["Free Cash Flow"])
    fcf_yield = ratio(fcf, mcap)
    g = info.get("earningsGrowth") or info.get("revenueGrowth")
    intrinsic = dcf_value(fcf, shares, g)
    mos = ratio(intrinsic - price, intrinsic) if intrinsic and price else None
    graham = math.sqrt(22.5 * eps * bvps) if eps and bvps and eps > 0 and bvps > 0 else None
    target = info.get("targetMeanPrice")
    upside = growth(target, price) if target and price else None

    m = [
        metric("KGV (trailing)", pe, pe_score(pe, sector_pe, 40, 12) if pe and pe > 0 else (0.0 if pe else None), "num",
               f"bewertet gegen Branchen-KGV ~{sector_pe}" if sector_pe else "Branche unbekannt: absolut bewertet"),
        metric("KGV (forward)", fpe, pe_score(fpe, sector_pe and sector_pe * 0.85, 35, 10), "num"),  # Forward-KGV liegt meist ~15% tiefer
        metric("KGV / Branchen-KGV", ratio(pe, sector_pe) if pe and pe > 0 else None, None, "num", "1,0 = Branchenschnitt, darunter günstiger"),
        metric("PEG", peg, scale(peg, 2.5, 0.8) if peg and peg > 0 else None, "num"),
        metric("KBV", pb, scale(pb, 8, 1.5) if pb and pb > 0 else None, "num"),
        metric("EV/EBITDA", ev_ebitda, scale(ev_ebitda, 25, 8) if ev_ebitda and ev_ebitda > 0 else None, "num"),
        metric("FCF-Rendite", fcf_yield, scale(fcf_yield, 0.0, 0.07), "pct"),
        metric("DCF-Wert je Aktie", intrinsic, None, "price", "9% Diskont, 2,5% Endwachstum"),
        metric("Sicherheitsmarge (DCF)", mos, scale(mos, -0.30, 0.30), "pct"),
        metric("Graham-Zahl", graham, scale(ratio(graham, price), 0.5, 1.2) if graham and price else None, "price",
               "√(22,5 · EPS · Buchwert)"),
        metric("Analysten-Kursziel Upside", upside, scale(upside, -0.05, 0.25), "pct"),
    ]
    return m


def dividend_dates(info, cal, today):
    """Dividende und nächste Termine. cal = yfinance Ticker.calendar (dict mit date-Werten), today = datetime.date."""
    cal = cal if isinstance(cal, dict) else {}
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    rate = info.get("dividendRate") or info.get("trailingAnnualDividendRate")
    as_date = lambda ts: dt.datetime.fromtimestamp(ts).date() if isinstance(ts, (int, float)) else ts
    earn = sorted(d for d in cal.get("Earnings Date") or [] if d >= today)
    if not earn and info.get("earningsTimestamp") and as_date(info["earningsTimestamp"]) >= today:
        earn = [as_date(info["earningsTimestamp"])]
    ex = cal.get("Ex-Dividend Date") or as_date(info.get("exDividendDate"))
    return {"div_rate": rate, "div_yield": ratio(rate, price), "payout": info.get("payoutRatio"),
            "ex_div": str(ex) if ex else None, "div_date": str(cal["Dividend Date"]) if cal.get("Dividend Date") else None,
            "next_earnings": str(earn[0]) if earn else None, "days_to_earnings": (earn[0] - today).days if earn else None,
            "eps_estimate": cal.get("Earnings Average")}


# ---------- 3) Quant ----------

def piotroski(inc, bal, cf):
    """Piotroski F-Score (0-9) aus den letzten zwei Jahresabschlüssen."""
    if inc is None or inc.empty or inc.shape[1] < 2 or bal is None or bal.shape[1] < 2:
        return None
    ta = [first(bal, ["Total Assets"], i) for i in (0, 1)]
    ni = [val(inc, "Net Income", i) for i in (0, 1)]
    ocf = first(cf, ["Operating Cash Flow"])
    roa = [ratio(ni[i], ta[i]) for i in (0, 1)]
    ltd = [first(bal, ["Long Term Debt"], i) or 0.0 for i in (0, 1)]
    cr = [ratio(first(bal, ["Current Assets"], i), first(bal, ["Current Liabilities"], i)) for i in (0, 1)]
    sh = [first(bal, ["Ordinary Shares Number", "Share Issued"], i) for i in (0, 1)]
    gm = [ratio(val(inc, "Gross Profit", i), val(inc, "Total Revenue", i)) for i in (0, 1)]
    at = [ratio(val(inc, "Total Revenue", i), ta[i]) for i in (0, 1)]

    checks = [
        roa[0] is not None and roa[0] > 0,
        ocf is not None and ocf > 0,
        None not in roa and roa[0] > roa[1],
        ocf is not None and ni[0] is not None and ocf > ni[0],
        None not in ta and ltd[0] / ta[0] <= ltd[1] / ta[1],
        None not in cr and cr[0] > cr[1],
        None not in sh and sh[0] <= sh[1],
        None not in gm and gm[0] > gm[1],
        None not in at and at[0] > at[1],
    ]
    return sum(bool(c) for c in checks)


def altman_z(info, bal, inc):
    ta = first(bal, ["Total Assets"])
    if not ta:
        return None
    wc = first(bal, ["Working Capital"])
    if wc is None:
        ca, cl = first(bal, ["Current Assets"]), first(bal, ["Current Liabilities"])
        wc = ca - cl if ca is not None and cl is not None else None
    re = first(bal, ["Retained Earnings"])
    ebit = first(inc, ["EBIT", "Operating Income"])
    tl = first(bal, ["Total Liabilities Net Minority Interest", "Total Liabilities"])
    rev = first(inc, ["Total Revenue"])
    mcap = info.get("marketCap")
    if None in (wc, re, ebit, tl, rev, mcap) or tl == 0:
        return None
    return 1.2 * wc / ta + 1.4 * re / ta + 3.3 * ebit / ta + 0.6 * mcap / tl + 1.0 * rev / ta


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return float((100 - 100 / (1 + rs)).iloc[-1])


def quant(info, hist, inc, bal, cf):
    close = hist["Close"].dropna() if hist is not None and not hist.empty else pd.Series(dtype=float)
    m = []
    f = piotroski(inc, bal, cf)
    m.append(metric("Piotroski F-Score", f, None if f is None else scale(f, 3, 8), "int", "0-9, ≥7 stark"))
    z = altman_z(info, bal, inc)
    m.append(metric("Altman Z-Score", z, scale(z, 1.8, 3.0), "num", "<1,8 Pleiterisiko, >3 sicher"))

    if len(close) > 60:
        ret = close.pct_change().dropna()
        last = float(close.iloc[-1])
        sma50 = float(close.rolling(50).mean().iloc[-1])
        sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else None
        mom = float(close.iloc[-21] / close.iloc[-252] - 1) if len(close) >= 252 else None
        vol = float(ret[-252:].std() * math.sqrt(252))
        sharpe = float((ret[-252:].mean() * 252 - 0.03) / vol) if vol else None
        peak = close[-252:].cummax()
        mdd = float((close[-252:] / peak - 1).min())
        r = rsi(close)
        trend = None if sma200 is None else (1.0 if last > sma50 > sma200 else 0.5 if last > sma200 else 0.0)
        m += [
            metric("Momentum 12-1M", mom, scale(mom, -0.10, 0.30), "pct"),
            metric("Trend SMA50/200", {1.0: "AUFWÄRTS", 0.5: "SEITWÄRTS", 0.0: "ABWÄRTS"}.get(trend), trend, "text",
                   f"Kurs {last:.2f} / SMA50 {sma50:.2f} / SMA200 {sma200:.2f}" if sma200 else ""),
            metric("RSI (14)", r, 1 - abs(r - 50) / 50 if r < 70 else scale(r, 85, 70), "num", ">70 überkauft, <30 überverkauft"),
            metric("Volatilität p.a.", vol, scale(vol, 0.60, 0.20), "pct"),
            metric("Sharpe Ratio 1J", sharpe, scale(sharpe, -0.5, 1.5), "num"),
            metric("Max Drawdown 1J", mdd, scale(mdd, -0.45, -0.10), "pct"),
        ]
    beta = info.get("beta")
    m.append(metric("Beta", beta, scale(abs(beta - 1), 1.0, 0.0) if beta is not None else None, "num"))
    return m


def entry_timing(hist, signal, days_to_earnings=None):
    """Wann einsteigen? Regelbasierte Schätzung aus Tageskursen: Kaufzone am 20-Tage-Schnitt, Stop 2 ATR, Ziel 2:1.
    Keine Prognose, nur Swing-Trading-Faustregeln (Trend, Rücksetzer, RSI, Termine)."""
    if hist is None or hist.empty or len(hist) < 60:
        return None
    h = hist.dropna(subset=["High", "Low", "Close"])
    c, hi, lo = h["Close"], h["High"], h["Low"]
    last = float(c.iloc[-1])
    tr = pd.concat([hi - lo, (hi - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    sma20, sma50 = float(c.rolling(20).mean().iloc[-1]), float(c.rolling(50).mean().iloc[-1])
    sma200 = float(c.rolling(200).mean().iloc[-1]) if len(c) >= 200 else None
    r = rsi(c)
    r = 100.0 if math.isnan(r) else r  # nie ein Minustag -> RSI 100
    breakout = float(hi.iloc[-21:-1].max())  # 20-Tage-Hoch ohne heute
    zone_lo, zone_hi = max(sma50, sma20 - atr), sma20 + 0.5 * atr
    trend = last > sma50 and (sma200 is None or sma50 > sma200)
    checks = [
        ("Gesamtsignal KAUFEN", signal == "KAUFEN"),
        ("Aufwärtstrend (Kurs > SMA50 > SMA200)", trend),
        ("Kurs in der Kaufzone (nahe SMA20)", zone_lo <= last <= zone_hi),
        ("RSI nicht überkauft (< 70)", r < 70),
        ("Keine Quartalszahlen in den nächsten 7 Tagen", days_to_earnings is None or days_to_earnings > 7),
    ]
    if signal == "NICHT KAUFEN" or not trend:
        status, text, entry = "NICHT EINSTEIGEN", "Kein Aufwärtstrend oder zu viele Warnsignale: erst wenn der Kurs wieder über SMA50 steigt und das Signal besser wird.", None
    elif days_to_earnings is not None and days_to_earnings <= 7:
        status, text, entry = "WARTEN", f"Quartalszahlen in {days_to_earnings} Tagen: erst die Kursreaktion danach abwarten.", zone_hi
    elif r >= 70 or last > zone_hi + atr:
        status, text, entry = "AUF RÜCKSETZER WARTEN", "Kurs ist heiß gelaufen: Kauf-Limit in der Kaufzone setzen statt hinterherzukaufen.", zone_hi
    elif last > zone_hi:
        status, text, entry = "LIMIT SETZEN", "Kurs knapp über der Kaufzone: Limit-Order am oberen Rand der Zone.", zone_hi
    elif signal == "KAUFEN":
        status, text, entry = "JETZT EINSTEIGEN", "Aufwärtstrend und Kurs in der Kaufzone: guter Einstieg laut Regeln.", last
    else:
        status, text, entry = "BEREIT", "Chart passt, aber Gesamtsignal nur BEOBACHTEN: Einstieg, sobald es auf KAUFEN springt.", last
    stop = target = None
    if entry:
        stop = max(entry - 2 * atr, 0.0)
        target = entry + 2 * (entry - stop)
    return {"status": status, "text": text, "entry": entry, "zone_lo": zone_lo, "zone_hi": zone_hi, "stop": stop,
            "target": target, "breakout": breakout, "atr": atr, "rsi": r, "price": last,
            "checks": [{"name": n, "ok": bool(ok)} for n, ok in checks]}


# ---------- 4) News ----------

POS = {"beat", "beats", "surge", "surges", "soar", "soars", "record", "upgrade", "upgraded", "outperform",
       "raises", "raised", "growth", "strong", "profit", "rally", "jumps", "gain", "gains", "bullish", "buy",
       "tops", "exceeds", "partnership", "approval", "approved", "expands", "dividend", "buyback", "wins",
       "steigt", "rekord", "gewinn", "kaufen", "hebt", "übertrifft", "stark", "wachstum"}
NEG = {"miss", "misses", "plunge", "plunges", "falls", "fall", "drop", "drops", "downgrade", "downgraded",
       "lawsuit", "probe", "investigation", "cut", "cuts", "weak", "loss", "losses", "slump", "bearish", "sell",
       "warning", "warns", "recall", "fraud", "layoffs", "decline", "declines", "tumbles", "sinks", "fine",
       "fällt", "verlust", "warnung", "senkt", "klage", "schwach", "einbruch", "verkaufen"}


def headline_sentiment(text):
    words = [w.strip(".,:;!?\"'()").lower() for w in text.split()]
    p = sum(w in POS for w in words)
    n = sum(w in NEG for w in words)
    return 0 if p == n else (1 if p > n else -1)


def short_summary(text, limit=180):
    """Kurzfassung: HTML entfernen, erster Satz, max. `limit` Zeichen."""
    text = " ".join(re.sub(r"<[^>]+>", " ", text or "").split())
    first = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit].rsplit(" ", 1)[0] + " …"


def parse_news(raw):
    """yfinance liefert je nach Version zwei Formate; beide werden unterstützt."""
    out = []
    for item in raw or []:
        c = item.get("content", item)
        title = c.get("title")
        if not title:
            continue
        prov = c.get("provider")
        url = (c.get("canonicalUrl") or {}).get("url") or c.get("link")
        date = c.get("pubDate") or c.get("providerPublishTime")
        if isinstance(date, (int, float)):
            date = pd.Timestamp(date, unit="s").isoformat()
        summary = c.get("summary") or c.get("description") or ""
        out.append({
            "title": title,
            "summary": short_summary(summary),
            "source": prov.get("displayName") if isinstance(prov, dict) else c.get("publisher"),
            "url": url, "date": str(date or "")[:16].replace("T", " "),
            "sentiment": headline_sentiment(title + " " + summary),
        })
    return out


def news_block(news):
    if not news:
        return [metric("News-Stimmung", None, None, "num", "keine News gefunden")]
    s = sum(n["sentiment"] for n in news) / len(news)
    pos = sum(n["sentiment"] > 0 for n in news)
    neg = sum(n["sentiment"] < 0 for n in news)
    return [
        metric("News-Stimmung (-1..+1)", s, scale(s, -0.4, 0.4), "num", f"{len(news)} Schlagzeilen"),
        metric("Positiv / Negativ", f"{pos} / {neg}", scale(pos - neg, -3, 3), "text"),
    ]


# ---------- Gesamturteil ----------

WEIGHTS = {"quartal": 0.30, "bewertung": 0.30, "quant": 0.25, "news": 0.15}


def verdict(blocks):
    """blocks: dict name -> score (0..100 oder None). Fehlende Blöcke werden herausgerechnet."""
    present = {k: v for k, v in blocks.items() if v is not None}
    if not present:
        return None, "KEINE DATEN", "Für diesen Ticker wurden keine Daten gefunden."
    w = sum(WEIGHTS[k] for k in present)
    total = round(sum(WEIGHTS[k] * v for k, v in present.items()) / w)
    # Harte Bremsen: sehr teure oder fundamental schwache Aktie nie als KAUFEN markieren
    capped = (blocks.get("bewertung") is not None and blocks["bewertung"] < 30) or \
             (blocks.get("quartal") is not None and blocks["quartal"] < 30)
    if blocks.get("quartal") is None and blocks.get("bewertung") is None:  # Devisen, Krypto, Rohstoffe: keine Bilanz
        if total >= 65:
            return total, "KAUFEN", "Trend, Quant-Kennzahlen und News sprechen insgesamt für einen Einstieg."
        if total >= 45:
            return total, "BEOBACHTEN", "Gemischtes Bild bei Trend und News: auf besseren Einstieg warten."
        return total, "NICHT KAUFEN", "Abwärtstrend, hohe Schwankung oder schlechte News."
    if total >= 65 and not capped:
        return total, "KAUFEN", "Fundamentaldaten, Bewertung und Markttechnik sprechen insgesamt für einen Einstieg."
    if total >= 45:
        why = " Bewertung oder Quartalszahlen sind zu schwach für ein Kaufsignal." if capped and total >= 65 else ""
        return total, "BEOBACHTEN", "Gemischtes Bild: Watchlist, auf besseren Einstieg oder Zahlen warten." + why
    return total, "NICHT KAUFEN", "Zu viele Warnsignale bei Zahlen, Bewertung oder Kursverlauf."
