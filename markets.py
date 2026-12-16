"""Startseite: Weltbörsen für Globus und Laufband, US-Zinskurve, Insider- und Großinvestoren-Käufe."""
import csv
import datetime as dt
import io

import numpy as np
import pandas as pd

# Börsen auf dem Globus: Index, Name, Stadt, Breite, Länge
GLOBE = [("^GDAXI", "DAX", "Frankfurt", 50.11, 8.68), ("^STOXX50E", "Euro Stoxx 50", "Brüssel", 50.85, 4.35),
         ("^FTSE", "FTSE 100", "London", 51.51, -0.13), ("^FCHI", "CAC 40", "Paris", 48.86, 2.35),
         ("^SSMI", "SMI", "Zürich", 47.37, 8.54), ("^GSPC", "S&P 500", "New York", 40.71, -74.01),
         ("^IXIC", "Nasdaq", "New York", 40.76, -73.98), ("^GSPTSE", "TSX", "Toronto", 43.65, -79.38),
         ("^BVSP", "Bovespa", "São Paulo", -23.55, -46.63), ("^MXX", "IPC", "Mexiko-Stadt", 19.43, -99.13),
         ("^N225", "Nikkei 225", "Tokio", 35.68, 139.69), ("^HSI", "Hang Seng", "Hongkong", 22.32, 114.17),
         ("000001.SS", "Shanghai", "Shanghai", 31.23, 121.47), ("^KS11", "KOSPI", "Seoul", 37.57, 126.98),
         ("^BSESN", "Sensex", "Mumbai", 19.08, 72.88), ("^AXJO", "ASX 200", "Sydney", -33.87, 151.21),
         ("^STI", "STI", "Singapur", 1.29, 103.85), ("^J203.JO", "JSE", "Johannesburg", -26.2, 28.05)]
# Laufband: Indizes plus Krypto, Rohstoffe, Devisen, Zinsen
TAPE = [("^GDAXI", "DAX"), ("^GSPC", "S&P 500"), ("^IXIC", "NASDAQ"), ("^DJI", "DOW JONES"), ("^STOXX50E", "EURO STOXX 50"),
        ("^N225", "NIKKEI"), ("^HSI", "HANG SENG"), ("BTC-USD", "BITCOIN"), ("ETH-USD", "ETHEREUM"), ("GC=F", "GOLD"),
        ("SI=F", "SILBER"), ("BZ=F", "ÖL BRENT"), ("EURUSD=X", "EUR/USD"), ("^TNX", "US 10J ZINS"), ("^VIX", "VIX ANGST")]
SYMBOLS = list(dict.fromkeys([g[0] for g in GLOBE] + [t[0] for t in TAPE]))


def quote(hist):
    """Letzter Kurs und Änderung zum Vortag aus Tageskursen (die heutige Zeile ist während des Handels live)."""
    c = hist["Close"].dropna()
    if len(c) < 2:
        return None
    return {"p": float(c.iloc[-1]), "chg": float(c.iloc[-1] / c.iloc[-2] - 1), "spark": [float(x) for x in c.iloc[-20:]]}


def markets(quotes):
    """quotes: {Symbol: quote()} -> Globus-Punkte und Laufband."""
    globe = [{"sym": s, "name": n, "city": c, "lat": la, "lon": lo, **quotes[s]} for s, n, c, la, lo in GLOBE if quotes.get(s)]
    tape = [{"sym": s, "name": n, **quotes[s]} for s, n in TAPE if quotes.get(s)]
    return {"globe": globe, "tape": tape, "eurusd": (quotes.get("EURUSD=X") or {}).get("p")}


# ---------- US-Zinskurve (US-Finanzministerium, ohne Schlüssel; sonst Yahoo mit 4 Laufzeiten) ----------
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all"
            "?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
MATS = [("1 Mo", "1M"), ("3 Mo", "3M"), ("6 Mo", "6M"), ("1 Yr", "1J"), ("2 Yr", "2J"), ("3 Yr", "3J"),
        ("5 Yr", "5J"), ("7 Yr", "7J"), ("10 Yr", "10J"), ("20 Yr", "20J"), ("30 Yr", "30J")]
YAHOO_YIELDS = [("^IRX", "3M"), ("^FVX", "5J"), ("^TNX", "10J"), ("^TYX", "30J")]


def parse_treasury(text):
    """CSV des Finanzministeriums -> {Datum: {Laufzeit: Rendite}}."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        try:
            d = dt.datetime.strptime(r["Date"], "%m/%d/%Y").date().isoformat()
            out[d] = {lab: float(r[col]) for col, lab in MATS if r.get(col)}
        except (KeyError, ValueError):
            continue
    return out


def yield_grid(rows, step=5, source=""):
    """{Datum: {Laufzeit: Rendite}} -> Raster Zeit (x) × Laufzeit (y) für die 3D-Fläche, jeder 5. Handelstag."""
    days = sorted(rows)
    mats = [lab for _, lab in MATS if all(lab in rows[d] for d in days[-5:])] or [lab for _, lab in YAHOO_YIELDS]
    days = [d for d in days if all(m in rows[d] for m in mats)]
    if len(days) < 10:
        return {"error": "Keine Zinsdaten erreichbar."}
    pick = days[::-1][::step][::-1]  # vom neuesten Tag rückwärts, damit heute immer drin ist
    last, year = rows[pick[-1]], rows[pick[-53]] if len(pick) > 52 else rows[pick[0]]
    return {"dates": pick, "mats": mats, "grid": [[rows[d][m] for m in mats] for d in pick], "source": source,
            "now": last, "year_ago": year, "spread_10_2": last["10J"] - last["2J"] if "2J" in last and "10J" in last else None}


def yahoo_yield_rows(histories):
    """{Laufzeit: Close-Serie} von Yahoo -> {Datum: {Laufzeit: Rendite}}."""
    df = pd.DataFrame({lab: h for lab, h in histories.items()})
    df.index = [str(i)[:10] for i in df.index]
    return {d: {k: float(v) for k, v in r.items() if pd.notna(v)} for d, r in df.groupby(level=0).last().iterrows()}


# ---------- Insider (Vorstände, Aufsichtsräte) und Großinvestoren (Fonds, Banken) ----------

def insider_rows(sym, df, since):
    """Yahoo insider_transactions -> nur echte Käufe und Verkäufe ab Datum since."""
    out = []
    if df is None or df.empty:
        return out
    for _, r in df.iterrows():
        text = str(r.get("Text") or "")
        kind = "KAUF" if text.startswith("Purchase") else "VERKAUF" if text.startswith("Sale") else None
        d = r.get("Start Date")
        if not kind or pd.isna(d) or d.date() < since:
            continue
        num = lambda v: None if pd.isna(v) else float(v)
        out.append({"symbol": sym, "date": d.date().isoformat(), "name": str(r.get("Insider") or "").title(),
                    "position": str(r.get("Position") or ""), "type": kind, "shares": num(r.get("Shares")),
                    "value": num(r.get("Value")), "text": text})
    return out


def holder_rows(sym, df):
    """Yahoo institutional_holders -> Großinvestoren, die zuletzt aufgestockt haben (pctChange > 0)."""
    out = []
    if df is None or df.empty or "pctChange" not in df:
        return out
    for _, r in df.iterrows():
        ch = r.get("pctChange")
        if pd.isna(ch) or ch <= 0:
            continue
        d = r.get("Date Reported")
        shares = float(r.get("Shares") or 0)
        out.append({"symbol": sym, "holder": str(r.get("Holder")), "date": None if pd.isna(d) else d.date().isoformat(),
                    "pct_change": float(ch), "pct_held": None if pd.isna(r.get("pctHeld")) else float(r.get("pctHeld")),
                    "shares": shares, "value": float(r.get("Value") or 0),
                    "added": shares - shares / (1 + float(ch))})  # neu gekaufte Stück
    return out


# ---------- Marktlage: wie volatil ist der Markt, und wo steht er im Marktzyklus? ----------
VOL_SYMS = {"vix": "^VIX", "vix3m": "^VIX3M", "spx": "^GSPC", "dax": "^GDAXI"}
VIX_LEVELS = [(15, "RUHIG", "Wenig Angst, Kurse schwanken kaum."), (20, "NORMAL", "Übliche Schwankung."),
              (30, "VOLATIL", "Erhöhte Nervosität, größere Tagesausschläge."), (1e9, "PANIK", "Starke Angst, sehr große Ausschläge.")]


def realized_vol(close, n=20):
    r = np.diff(np.log(np.asarray(close, float)))
    return float(r[-n:].std() * np.sqrt(252)) if len(r) >= n else None


def regime_path(close, n=20):
    """Zustandsraum je Woche: 20-Tage-Rendite, 20-Tage-Schwankung (p.a.), Abstand zum Hoch -> 3D-Bahn + Phase."""
    c = pd.Series(np.asarray(close, float))
    r = np.log(c).diff()
    mom, vol, dd = c.pct_change(n), r.rolling(n).std() * np.sqrt(252), c / c.cummax() - 1
    df = pd.DataFrame({"mom": mom, "vol": vol, "dd": dd}).dropna().iloc[::-1].iloc[::5].iloc[::-1]  # wöchentlich, heute drin
    pts = df.round(4).values.tolist()
    m, v, d = pts[-1] if pts else (None, None, None)
    if not pts:
        phase = None
    elif d < -0.2:
        phase = ("BÄRENMARKT", "Mehr als 20 % unter dem Hoch.")
    elif d < -0.1 and v > 0.25:
        phase = ("KORREKTUR / STRESS", "Deutlich unter dem Hoch bei hoher Schwankung.")
    elif m > 0 and v < 0.18:
        phase = ("RUHIGER AUFSCHWUNG", "Kurse steigen bei niedriger Schwankung, typisch für Bullenmärkte.")
    elif m > 0:
        phase = ("NERVÖSER AUFSCHWUNG", "Kurse steigen, aber mit kräftigen Schwankungen.")
    elif v < 0.18:
        phase = ("SEITWÄRTS / SCHWÄCHE", "Leichte Verluste bei ruhigem Markt.")
    else:
        phase = ("ABSCHWUNG", "Fallende Kurse mit hoher Schwankung.")
    return {"pts": pts, "phase": phase}


def market_state(closes):
    """closes: {key: Close-Array} aus VOL_SYMS -> Volatilitäts-Urteil + Marktzyklus-Bahnen für S&P 500 und DAX."""
    vix = closes.get("vix")
    if vix is None or len(vix) < 30:
        return {"error": "Keine VIX-Daten erreichbar."}
    v = float(vix[-1])
    level = next((name, txt) for lim, name, txt in VIX_LEVELS if v < lim)
    v3 = closes.get("vix3m")
    out = {"vix": v, "vix_pct": float((np.asarray(vix) < v).mean()), "vix_hist": [float(x) for x in vix[-252:]],
           "level": level[0], "level_text": level[1], "term": float(v3[-1] / v) if v3 is not None and len(v3) else None}
    for k, name in (("spx", "S&P 500"), ("dax", "DAX")):
        c = closes.get(k)
        if c is None or len(c) < 60:
            continue
        rv = [realized_vol(c[:i]) for i in range(len(c) - 251, len(c) + 1) if i > 21]
        out[k] = {"name": name, "rv": rv[-1], "rv_pct": float((np.array(rv) < rv[-1]).mean()), **regime_path(c)}
    return out


# ---------- Reiter FOREX, KRYPTO, ROHSTOFFE: Listen wie startseite.txt, nur fest im Code ----------
ASSETS = {
    "forex": [("HAUPTWÄHRUNGEN", [("EURUSD=X", "EUR/USD"), ("GBPUSD=X", "GBP/USD"), ("USDJPY=X", "USD/JPY"), ("USDCHF=X", "USD/CHF"),
                                  ("AUDUSD=X", "AUD/USD"), ("USDCAD=X", "USD/CAD"), ("NZDUSD=X", "NZD/USD")]),
              ("EURO-KREUZE", [("EURGBP=X", "EUR/GBP"), ("EURJPY=X", "EUR/JPY"), ("EURCHF=X", "EUR/CHF"), ("EURAUD=X", "EUR/AUD")]),
              ("SCHWELLENLÄNDER", [("USDCNY=X", "USD/CNY"), ("USDTRY=X", "USD/TRY"), ("USDMXN=X", "USD/MXN"), ("USDINR=X", "USD/INR")])],
    "krypto": [("GROSSE COINS", [("BTC-USD", "Bitcoin"), ("ETH-USD", "Ethereum"), ("SOL-USD", "Solana"), ("XRP-USD", "XRP"), ("BNB-USD", "BNB")]),
               ("ALTCOINS", [("ADA-USD", "Cardano"), ("DOGE-USD", "Dogecoin"), ("AVAX-USD", "Avalanche"), ("DOT-USD", "Polkadot"),
                             ("LINK-USD", "Chainlink"), ("LTC-USD", "Litecoin"), ("TRX-USD", "Tron")])],
    "rohstoffe": [("EDELMETALLE", [("GC=F", "Gold"), ("SI=F", "Silber"), ("PL=F", "Platin"), ("PA=F", "Palladium"), ("HG=F", "Kupfer")]),
                  ("ENERGIE", [("CL=F", "Öl WTI"), ("BZ=F", "Öl Brent"), ("NG=F", "Erdgas"), ("RB=F", "Benzin")]),
                  ("AGRAR", [("ZW=F", "Weizen"), ("ZC=F", "Mais"), ("ZS=F", "Sojabohnen"), ("KC=F", "Kaffee"), ("CC=F", "Kakao"), ("SB=F", "Zucker")])],
}
ASSET_NAMES = {s: n for groups in ASSETS.values() for _, items in groups for s, n in items}


def kind_of(symbol):
    """aktie, forex, krypto oder rohstoff, an der Yahoo-Endung erkannt."""
    s = symbol.upper()
    return "forex" if s.endswith("=X") else "rohstoff" if s.endswith("=F") else \
        "krypto" if s.endswith(("-USD", "-EUR")) else "aktie"


def asset_list(kind):
    groups = ASSETS[kind]
    return {"symbols": [s for _, items in groups for s, _ in items], "groups": {s: g for g, items in groups for s, _ in items}}
