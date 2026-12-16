"""Offline-Selbsttest mit erfundenen Daten (kein Internet nötig): python test_offline.py"""
import numpy as np
import pandas as pd

import analysis as A
import backtest
import app as appmod
import paper as P

appmod.app.testing = True  # kein Hintergrund-Trading im Test

Q = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"])
Y = pd.to_datetime(["2025-12-31", "2024-12-31"])


class FakeTicker:
    def __init__(self, sym):
        self.info = {"currentPrice": 100.0, "longName": "Testfirma AG", "currency": "EUR", "marketCap": 50e9,
                     "sharesOutstanding": 5e8, "trailingPE": 18, "forwardPE": 15, "pegRatio": 1.2, "priceToBook": 3,
                     "enterpriseToEbitda": 11, "trailingEps": 5.5, "bookValue": 33, "earningsGrowth": 0.12,
                     "targetMeanPrice": 120, "beta": 1.1, "regularMarketChangePercent": 0.8,
                     "sector": "Technology", "dividendRate": 2.0, "payoutRatio": 0.3}
        self.calendar = {"Earnings Date": [__import__("datetime").date(2099, 1, 30)], "Ex-Dividend Date": __import__("datetime").date(2026, 5, 2)}
        self.quarterly_income_stmt = pd.DataFrame(
            {d: [r, r * 0.45, r * 0.15, e] for d, r, e in zip(Q, [12e9, 11.5e9, 11e9, 10.8e9, 10e9], [1.4, 1.3, 1.2, 1.2, 1.1])},
            index=["Total Revenue", "Gross Profit", "Net Income", "Diluted EPS"])
        self.quarterly_balance_sheet = pd.DataFrame({Q[0]: [20e9, 30e9, 15e9, 9e9]},
                                                    index=["Total Debt", "Stockholders Equity", "Current Assets", "Current Liabilities"])
        self.quarterly_cashflow = pd.DataFrame({Q[0]: [2.2e9, 1.9e9]}, index=["Operating Cash Flow", "Free Cash Flow"])
        self.income_stmt = pd.DataFrame({Y[0]: [44e9, 20e9, 6.5e9, 8e9], Y[1]: [40e9, 17e9, 5.5e9, 7e9]},
                                        index=["Total Revenue", "Gross Profit", "Net Income", "Operating Income"])
        self.balance_sheet = pd.DataFrame(
            {Y[0]: [80e9, 10e9, 15e9, 9e9, 5e8, 30e9, 45e9, 6e9], Y[1]: [78e9, 11e9, 14e9, 9.5e9, 5.1e8, 26e9, 46e9, 4.5e9]},
            index=["Total Assets", "Long Term Debt", "Current Assets", "Current Liabilities", "Ordinary Shares Number",
                   "Retained Earnings", "Total Liabilities Net Minority Interest", "Working Capital"])
        self.cashflow = pd.DataFrame({Y[0]: [8e9, 7e9]}, index=["Operating Cash Flow", "Free Cash Flow"])
        self.news = [{"content": {"title": "Testfirma beats estimates, raises guidance", "pubDate": "2026-12-14T10:00:00Z",
                                  "summary": "<p>Testfirma reported record revenue.</p> Shares rose 5% after hours.",
                                  "provider": {"displayName": "Wire"}, "canonicalUrl": {"url": "https://example.com"}}},
                     {"title": "Regulator opens probe into <script>Testfirma</script>", "publisher": "X", "link": "https://example.com",
                      "providerPublishTime": 1765700000}]

    def history(self, **_):
        idx = pd.bdate_range(end="2026-12-14", periods=500)
        rng = np.random.default_rng(1)
        c = 70 * np.exp(np.cumsum(rng.normal(0.0008, 0.015, 500)))
        return pd.DataFrame({"Open": c * 0.995, "High": c * 1.01, "Low": c * 0.985, "Close": c}, index=idx)


# Einzelfunktionen
assert A.headline_sentiment("Company beats and surges") == 1
assert A.headline_sentiment("Shares plunge after lawsuit") == -1
assert A.scale(5, 0, 10) == 0.5 and A.scale(20, 10, 0) == 0.0
assert A.verdict({"quartal": 80, "bewertung": 20, "quant": 90, "news": 90})[1] == "BEOBACHTEN"  # teuer -> kein Kauf
assert A.verdict({"quartal": None, "bewertung": None, "quant": None, "news": None})[1] == "KEINE DATEN"
assert A.dcf_value(-1, 1, 0.1) is None and A.dcf_value(1e9, 1e8, 0.05) > 0

# Zusatzquellen ohne Internet: feste Antworten je Adresse
import json, os
import sources as S
RSS = """<rss><channel><item><title>Testfirma beats estimates, raises guidance - Reuters</title><link>https://g.example/1</link>
<pubDate>Mon, 15 Dec 2026 08:00:00 GMT</pubDate><source url="https://reuters.com">Reuters</source></item>
<item><title>Testfirma shares plunge on fraud probe - Bloomberg</title><link>https://g.example/2</link>
<pubDate>Tue, 16 Dec 2026 08:00:00 GMT</pubDate><source url="https://b.com">Bloomberg</source></item></channel></rss>"""
SEC_Q = lambda v: json.dumps({"units": {"USD": [{"start": "2026-07-01", "end": "2026-09-30", "val": v, "filed": "2026-10-30"},
                                                 {"start": "2026-01-01", "end": "2026-09-30", "val": 9 * v, "filed": "2026-10-30"}]}})
FAKE = {"news.google.com": RSS, "company_tickers": json.dumps({"0": {"cik_str": 42, "ticker": "TEST"}}),
        "CIK0000000042/us-gaap/RevenueFromContract": SEC_Q(12.1e9), "NetIncomeLoss": SEC_Q(1.5e9),
        "finnhub.io/api/v1/quote": '{"c": 100.5}', "stock/metric": '{"metric": {"peTTM": 18.4}}',
        "stock/recommendation": '[{"strongBuy": 5, "buy": 10, "hold": 4, "sell": 1, "strongSell": 0, "period": "2026-12-01"}]',
        "company-news": '[{"headline": "Testfirma wins big contract", "summary": "", "source": "FH", "url": "u", "datetime": 1765800000}]'}
def fake_fetch(url):
    for k, v in FAKE.items():
        if k in url:
            return v
    raise OSError("404 " + url)
S.fetch = fake_fetch
os.environ["FINNHUB_KEY"] = "test"

# Kompletter API-Durchlauf mit Fake-Ticker
appmod.yf.Ticker = FakeTicker
r = appmod.app.test_client().get("/api/analyze/test")
d = r.get_json()
assert r.status_code == 200, d
assert d["signal"] in ("KAUFEN", "BEOBACHTEN", "NICHT KAUFEN") and 0 <= d["total"] <= 100
assert all(v is not None for v in d["scores"].values()), d["scores"]
by_title = {n["title"]: n for n in d["news"]}
assert by_title["Testfirma beats estimates, raises guidance"]["summary"] == "Testfirma reported record revenue."
assert by_title["Regulator opens probe into <script>Testfirma</script>"]["summary"] == ""
assert len(A.short_summary("wort " * 100)) <= 182
assert d["facts"]["pe"] == 18 and d["facts"]["summary"] is None
assert len(d["quarters"]) == 5 and len(d["chart"]) == 500
E = d["entry"]  # Einstieg: Zone, Stop unter Einstieg, Ziel 2:1
assert E["status"] and E["zone_lo"] <= E["zone_hi"] and len(E["checks"]) == 5, E
assert E["entry"] is None or (E["stop"] < E["entry"] < E["target"] and abs((E["target"] - E["entry"]) - 2 * (E["entry"] - E["stop"])) < 1e-6)
import numpy as np, pandas as pd
up = pd.Series(np.linspace(50, 100, 300)); hh = pd.DataFrame({"High": up * 1.01, "Low": up * 0.99, "Close": up})
assert A.entry_timing(hh, "KAUFEN")["status"] == "AUF RÜCKSETZER WARTEN"  # stur steigend -> RSI 100, heiß gelaufen
assert A.entry_timing(hh, "KAUFEN", 3)["status"] == "WARTEN"
assert A.entry_timing(hh[::-1].reset_index(drop=True), "KAUFEN")["status"] == "NICHT EINSTEIGEN"  # Abwärtstrend
assert A.entry_timing(hh[:30], "KAUFEN") is None
# Zusatzquellen: Google-Dublette entfernt, neueste News zuerst, Abgleich mit SEC und Finnhub
titles = [n["title"] for n in d["news"]]
assert len(titles) == 4 and titles[0] == "Testfirma shares plunge on fraud probe" and titles.count("Testfirma beats estimates, raises guidance") == 1, titles
ck = {c["field"]: c for c in d["checks"]}
assert ck["Kurs"]["ok"] and ck["KGV"]["ok"] and ck["Umsatz letztes Quartal"]["ok"], ck
assert ck["Nettogewinn letztes Quartal"]["ok"] is False  # Yahoo 1,8 Mrd vs. SEC 1,5 Mrd -> Warnung
assert {s["name"]: s["ok"] for s in d["sources"]} == {"Google News": True, "SEC EDGAR": True, "Finnhub": True}
assert any(m["name"] == "Analysten-Konsens (Finnhub)" and abs(m["value"] - 0.7) < 1e-9 for m in d["blocks"]["bewertung"])
assert S.news_query("Apple Inc.", "AAPL") == '"Apple" stock when:14d' and S.sec_facts("SAP.DE") is None
print("OK Zusatzquellen", [(c["field"], round(c["diff"], 3)) for c in d["checks"]])
print("OK", d["signal"], d["total"], d["scores"])

# Dividende/Termine, Branchenvergleich
import datetime
assert abs(d["dates"]["div_yield"] - 0.02) < 1e-9 and d["dates"]["next_earnings"] == "2099-01-30" and d["dates"]["ex_div"] == "2026-05-02"
assert A.dividend_dates({}, None, datetime.date.today())["next_earnings"] is None
assert d["ratios"]["sector_pe"] == 32 and d["peers"][0]["symbol"] == "TEST" and d["peers"][0]["pe"] == 18
kgv = {m["name"]: m for m in d["blocks"]["bewertung"]}
assert abs(kgv["KGV / Branchen-KGV"]["value"] - 18 / 32) < 1e-9 and kgv["KGV (trailing)"]["score"] == 1.0  # 0,56x Branche -> volle Punkte
assert A.pe_score(18, None, 40, 12) < 1 and A.pe_score(-5, 20, 40, 12) is None

# Backtest über die API (Fake-Kurse, 500 Tage)
b = appmod.app.test_client().get("/api/backtest/test").get_json()
assert "error" not in b, b
assert b["all"]["days"] == 500 - 252 - 20 and sum(x["days"] for x in b["signals"].values()) == b["all"]["days"]
assert b["bench_name"] == "S&P 500" and "bench" in b and len(b["curve"]) > 50 and b["strategy"]["max_dd"] <= 0
assert backtest.run(pd.Series([1.0] * 100, index=pd.bdate_range("2020-01-01", periods=100)), {})["error"]
print("OK Backtest", {k: v["days"] for k, v in b["signals"].items()}, "Strategie", round(b["strategy"]["ret"], 3), "Halten", round(b["hold"]["ret"], 3))

# Startseite: Tickerliste aus startseite.txt + Watchlist, ohne Duplikate
o = appmod.app.test_client().get("/api/overview?extra=xyz,sap.de").get_json()
assert len(o["symbols"]) >= 30 and o["symbols"].count("SAP.DE") == 1 and "XYZ" in o["symbols"], o
# Absturz bei einer Aktie -> saubere JSON-Fehlermeldung statt Server-Fehlerseite
appmod.yf.Ticker = lambda s: 1 / 0
r = appmod.app.test_client().get("/api/analyze/kaputt")
assert r.status_code == 500 and "KAPUTT" in r.get_json()["error"]
print("OK Startseite", len(o["symbols"]), "Aktien")

# Passwortschutz (nur online aktiv): ohne/falsches Passwort 401, richtiges Passwort kommt durch
appmod.PASSWORT = "geheim"
c = appmod.app.test_client()
assert c.get("/").status_code == 401
assert c.get("/", auth=("x", "falsch")).status_code == 401
assert c.get("/", auth=("egal", "geheim")).status_code == 200
assert c.get("/ping").status_code == 200  # Weckdienst braucht kein Passwort
appmod.PASSWORT = None
print("OK Passwortschutz")

# Paper-Trading: Kauf nach Score, Positionsgröße nach Risiko, Hebel-Grenze, Stop-Loss, Kursziel, Trailing
DAY = 86400
q = lambda price, sig="KAUFEN", total=80, sp=0.05: {"price": price, "signal": sig, "total": total, "name": "X", "trend_ok": True, "stop_pct": sp}
s = P.new_state(0)
quotes = {f"S{i}": q(100, total=70 + i) for i in range(8)}
quotes["BAD"] = q(100, "BEOBACHTEN", 99)
P.step(s, quotes, now=DAY)
assert set(s["positions"]) == {"S7", "S6", "S5", "S4", "S3"}, s["positions"].keys()  # nur die 5 besten KAUFEN
p0 = s["positions"]["S7"]
assert abs(p0["qty"] * 100 - 1000 * P.RISK / 0.05) < 1e-6  # 1,5% Risiko / 5% Stop = 300 $
assert abs(p0["stop"] - 95) < 1e-9 and abs(p0["target"] - 110) < 1e-9
assert P.summary(s)["leverage"] <= P.MAX_LEV + 1e-9 and s["cash"] < 0  # mit Hebel gekauft
# S7 faellt auf Stop, S6 erreicht Ziel, S5 steigt +6% -> Trailing-Stop zieht nach, S4 Signal weg
quotes.update(S7=q(94), S6=q(111), S5=q(106), S4=q(100, "NICHT KAUFEN"))
P.step(s, quotes, now=2 * DAY)
why = {t["symbol"]: t["why"] for t in s["trades"]}
assert why == {"S7": "STOP-LOSS", "S6": "KURSZIEL", "S4": "SIGNAL NICHT KAUFEN"}, why
assert abs(s["positions"]["S5"]["stop"] - 101) < 1e-9  # 106 - 5 Risiko
assert "S7" not in s["positions"] and "S2" in s["positions"]  # Cooldown, Nachkauf aus der Liste
assert abs(P.equity(s) - s["curve"][-1]["eq"]) < 1e-9 and s["trades"][0]["pnl"] < 0
t0 = s["trades"][0]
assert abs(t0["pnl"] - (t0["qty"] * (t0["exit"] - t0["entry"]) - 2 * P.FEE)) < 1e-9 and P.FEE == 1.0  # 1 $ je Kauf und Verkauf
P.step(s, quotes, now=40 * DAY)
assert {t["why"] for t in s["trades"]} >= {"HALTEDAUER"}
st = P.summary(s)["stats"]
assert st["reasons"]["STOP-LOSS"] == 1 and st["profit_factor"] > 0 and st["worst"]["symbol"] == "S7" and st["max_dd"] <= 0
bc = P.bench_curve([{"t": 10, "eq": 1}, {"t": 30, "eq": 1}], [(5, 100.0), (20, 110.0)])
assert bc == [1000.0, 1100.0], bc
# Drawdown-Bremse: Konto weit unter Höchststand -> nichts Neues kaufen
s2 = P.new_state(0); s2["peak"] = 2000
P.step(s2, {"A": q(50)}, now=DAY)
assert not s2["positions"]
assert P.STOP_MIN <= P.stop_pct([100, 101, 99, 100]) <= P.STOP_MAX
assert P.quote_from_analysis({"price": 10, "signal": "KAUFEN", "chart": [{"c": 9}] * 60}, 1.1)["trend_ok"]
# API: Konto lesen, zuruecksetzen (Datei in Temp-Ordner)
import tempfile, pathlib
appmod.PAPER_FILE = pathlib.Path(tempfile.mkdtemp()) / "konto.json"
c = appmod.app.test_client()
pg = c.get("/api/paper").get_json()
assert pg["equity"] == 1000 and "bench" in pg and pg["stats"]["max_dd"] == 0
assert c.post("/api/paper/reset").get_json()["cash"] == 1000
print("OK Paper-Trading")

# Quant-Mikrostruktur: 30-Minuten-Balken, 20 Handelstage
import microstructure as M
idx = pd.DatetimeIndex([t for d in pd.bdate_range("2026-11-16", periods=20) for t in pd.date_range(d + pd.Timedelta(hours=15.5), periods=13, freq="30min")])
rng = np.random.default_rng(7)
cl = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, len(idx))))
op = np.r_[100, cl[:-1]]
bars = pd.DataFrame({"Open": op, "High": np.maximum(op, cl) * 1.002, "Low": np.minimum(op, cl) * 0.998, "Close": cl,
                     "Volume": rng.integers(1e5, 1e6, len(idx))}, index=idx)
m = M.analyze(bars)
assert m["intraday"] and len(m["sessions"]) == 20 and len(m["surface"]) == 20 and len(m["surface"][0]) == M.BINS
assert abs(sum(map(sum, m["surface"])) - bars["Volume"].sum()) < 1e3  # kein Volumen geht verloren
k = m["metrics"]
assert k["va_low"] <= k["poc"] <= k["va_high"] and bars["Low"].min() <= k["vwap"] <= bars["High"].max()
assert -1 <= k["flow_imbalance"] <= 1 and 0 <= k["vpin"] <= 1 and k["cs_spread"] >= 0 and k["realized_vol"] > 0
assert M.analyze(bars.head(10))["error"]
appmod.yf.Ticker = lambda s: type("T", (), {"history": lambda self, **kw: bars})()
r = appmod.app.test_client().get("/api/micro/test")
assert r.status_code == 200 and r.get_json()["symbol"] == "TEST", r.get_json()
print("OK Mikrostruktur", {x: round(y, 4) for x, y in k.items() if isinstance(y, float)})

# Kurs-Chart je Zeitraum und Live-Kurs
appmod.yf.Ticker = FakeTicker
c = appmod.app.test_client()
j = c.get("/api/chart/test?r=max").get_json()
assert len(j["pts"]) == 500 and not j["intraday"] and all(p["l"] <= min(p["o"], p["c"]) <= max(p["o"], p["c"]) <= p["h"] for p in j["pts"]) and j["pts"][0]["t"] < j["pts"][-1]["t"], j
assert c.get("/api/chart/test?r=10s").status_code == 400
FakeTicker.history_metadata = {"regularMarketPrice": 101.25, "regularMarketTime": 1765900000}
j = c.get("/api/chart/test?r=live").get_json()
assert j == {"p": 101.25, "t": 1765900000}, j
print("OK Kurs-Chart", len(appmod.RANGES), "Zeitraeume + live")

# Quant-Grafiken: Volatilitäts-Oberfläche, Monte-Carlo, Korrelations-Netz
import quantgraphs as QG
ch = lambda iv: (pd.DataFrame({"strike": [80, 90, 100, 110, 120], "impliedVolatility": iv}),) * 2
vs = QG.vol_surface(100, [(30, *ch([.4, .3, .25, .22, .24])), (90, *ch([.35, .28, .24, .22, .23]))])
assert vs["days"] == [30, 90] and len(vs["iv"][0]) == len(QG.MONEY) and abs(vs["atm"][0] - 0.25) < 1e-9 and vs["iv"][0][0] == 0.4
assert QG.vol_surface(100, [])["error"]
mc = QG.monte_carlo(70 * np.exp(np.cumsum(np.random.default_rng(1).normal(0.0005, 0.015, 300))))
assert len(mc["bands"]) == 5 and len(mc["bands"][0]) == 126 and all(a <= b for a, b in zip(mc["bands"][0], mc["bands"][4]))
assert 0 <= mc["p_up"] <= 1 and 0 < mc["var95"] < 1 and QG.monte_carlo([1.0] * 10)["error"]
base = np.random.default_rng(2).normal(0, 0.01, (250, 1))
rets = np.hstack([base + np.random.default_rng(i + 10).normal(0, 0.01 * (i + 1), (250, 1)) for i in range(6)])
cn = QG.corr_net(pd.DataFrame(100 * np.exp(np.cumsum(rets, 0)), columns=list("ABCDEF")), "A")
assert len(cn["pos"]) == 6 and len(cn["pos"][0]) == 3 and cn["nearest"][0]["symbol"] == "B" and max(map(abs, sum(cn["pos"], []))) <= 1
c = appmod.app.test_client()
assert c.get("/api/montecarlo/test").status_code == 200 and c.get("/api/corrnet/test").get_json()["me"] == "TEST"
assert c.get("/api/volsurface/test").status_code in (404, 500)  # Fake-Ticker hat keine Optionen
print("OK Quant-Grafiken", round(mc["p_up"], 2), cn["nearest"][0])

# Unbekannte API-Adresse -> JSON-Fehler statt HTML-Seite
r = appmod.app.test_client().get("/api/gibtsnicht")
assert r.status_code == 404 and "gibtsnicht" in r.get_json()["error"]
assert appmod.app.test_client().get("/gibtsnicht").status_code == 404
print("OK API-Fehler als JSON")

# Startseite neu: Weltbörsen, Zinskurve, Insider, Fourier
import markets as MK
h = pd.DataFrame({"Close": [100.0, 102.0]}, index=pd.bdate_range("2026-12-14", periods=2))
qt = MK.quote(h)
assert abs(qt["chg"] - 0.02) < 1e-9 and MK.quote(h.head(1)) is None
mk = MK.markets({"^GDAXI": qt, "EURUSD=X": {"p": 1.1, "chg": 0, "spark": []}})
assert [g["name"] for g in mk["globe"]] == ["DAX"] and mk["eurusd"] == 1.1 and {t["name"] for t in mk["tape"]} == {"DAX", "EUR/USD"}
CSV = "Date,\"1 Mo\",\"3 Mo\",\"2 Yr\",\"10 Yr\",\"30 Yr\"\n" + "\n".join(
    f"{d:%m/%d/%Y},4.{i % 10},4.1,3.9,4.{(i * 3) % 10},4.8" for i, d in enumerate(pd.bdate_range("2025-01-01", periods=300)[::-1]))
rows = MK.parse_treasury(CSV + "\nkaputt,x")
assert len(rows) == 300 and rows["2025-01-01"]["2J"] == 3.9
yg = MK.yield_grid(rows)
assert yg["mats"] == ["1M", "3M", "2J", "10J", "30J"] and yg["dates"][-1] == max(rows) and len(yg["grid"]) == 60 and len(yg["grid"][0]) == 5
assert yg["spread_10_2"] == yg["now"]["10J"] - 3.9 and MK.yield_grid({})["error"]
it = pd.DataFrame({"Start Date": pd.to_datetime(["2026-12-01", "2026-11-01", "2020-01-01", "2026-12-02"]), "Insider": ["COOK TIMOTHY D"] * 4,
                   "Position": ["CEO"] * 4, "Text": ["Purchase at price 10", "Sale at price 12", "Purchase at price 1", "Stock Gift"],
                   "Shares": [100, 50, 1, 5], "Value": [1000, 600, 1, None]})
ir = MK.insider_rows("AAPL", it, datetime.date(2026, 6, 1))
assert [(r["type"], r["name"]) for r in ir] == [("KAUF", "Cook Timothy D"), ("VERKAUF", "Cook Timothy D")], ir
ih = pd.DataFrame({"Date Reported": pd.to_datetime(["2026-09-30"] * 3), "Holder": ["Vanguard", "Blackrock", "X"], "pctHeld": [0.09, 0.07, 0.01],
                   "Shares": [1100, 500, 10], "Value": [11000, 5000, 100], "pctChange": [0.1, -0.02, None]})
hr = MK.holder_rows("AAPL", ih)
assert len(hr) == 1 and hr[0]["holder"] == "Vanguard" and abs(hr[0]["added"] - 100) < 1e-6 and MK.holder_rows("X", None) == []
t = np.arange(500)
ff = QG.fourier(100 * np.exp(0.0005 * t + 0.05 * np.cos(2 * np.pi * t / 50) + 0.01 * np.random.default_rng(3).normal(size=500)))
assert abs(ff["cycles"][0]["days"] - 50) < 1.5 and 3 < ff["cycles"][0]["amp"] < 7 and len(ff["spectrum"]) == 32, ff["cycles"]
assert len(ff["wave"]) == 250 + 60 and QG.fourier([1.0] * 50)["error"]
c50 = ff["cycles"][0]  # bei t=499 steht cos(2πt/50) kurz vor dem Hoch (t=500): steigend, Hoch in ~1 Tag
assert c50["rising"] and c50["to_high"] < 3 and abs(c50["to_low"] - 26) < 3, c50

class FakeT2:
    def __init__(self, s): self.s = s
    def history(self, **kw): return h if "^" in self.s or "=" in self.s or "-" in self.s or ".SS" in self.s else FakeTicker(self.s).history()
    insider_transactions, institutional_holders = it, ih
appmod.yf.Ticker = FakeT2
appmod.sources.fetch = lambda url: CSV
c = appmod.app.test_client()
j = c.get("/api/markets").get_json()
assert len(j["globe"]) == len(MK.GLOBE) and len(j["tape"]) == len(MK.TAPE), j
j = c.get("/api/yields").get_json()
assert j["source"] == "US-Finanzministerium" and len(j["mats"]) == 5, j
j = c.get("/api/insiders?extra=AAPL").get_json()
assert j["symbols"] == 30 and {x["type"] for x in j["insiders"]} <= {"KAUF", "VERKAUF"} and j["holders"][0]["holder"] == "Vanguard", {k: (v if k == "symbols" else v[:2]) for k, v in j.items()}
assert c.get("/api/fourier/test").get_json()["cycles"]
print("OK Startseite neu: Globus", len(MK.GLOBE), "Börsen, Zinskurve, Insider", len(j["insiders"]), "Fourier", round(ff["cycles"][0]["days"], 1), "Tage")

# Marktlage: VIX-Urteil, Schwankung, Marktzyklus
rng = np.random.default_rng(5)
calm = 100 * np.exp(np.cumsum(rng.normal(0.0006, 0.006, 500)))
ms = MK.market_state({"vix": np.r_[np.full(400, 20.0), np.full(100, 13.0)], "vix3m": np.full(500, 15.0), "spx": calm, "dax": calm})
assert ms["level"] == "RUHIG" and ms["vix_pct"] == 0 and abs(ms["term"] - 15 / 13) < 1e-9, ms["level"]
assert 0.05 < ms["spx"]["rv"] < 0.15 and ms["spx"]["phase"][0] in ("RUHIGER AUFSCHWUNG", "SEITWÄRTS / SCHWÄCHE") and len(ms["spx"]["pts"][0]) == 3
crash = np.r_[calm, calm[-1] * np.exp(np.cumsum(rng.normal(-0.01, 0.03, 60)))]
assert MK.regime_path(crash)["phase"][0] in ("BÄRENMARKT", "KORREKTUR / STRESS", "ABSCHWUNG")
assert MK.market_state({"vix": np.full(500, 35.0)})["level"] == "PANIK" and MK.market_state({})["error"]
appmod.yf.Ticker = FakeTicker  # 500 Tageskurse für VIX, S&P und DAX
j = appmod.app.test_client().get("/api/marketstate").get_json()
assert j["level"] and j["spx"]["pts"], j.keys()
print("OK Marktlage", ms["level"], ms["spx"]["phase"][0], "| Crash:", MK.regime_path(crash)["phase"][0])

# Reiter FOREX, KRYPTO, ROHSTOFFE: Listen und Bewertung ohne Bilanz
assert [MK.kind_of(s) for s in ("EURUSD=X", "BTC-USD", "GC=F", "SAP.DE", "BRK-B")] == ["forex", "krypto", "rohstoff", "aktie", "aktie"]
c = appmod.app.test_client()
for k in MK.ASSETS:
    o = c.get(f"/api/overview?list={k}").get_json()
    assert len(o["symbols"]) >= 10 and set(o["groups"]) == set(o["symbols"]), k
appmod.yf.Ticker = FakeTicker
d = c.get("/api/analyze/btc-usd").get_json()
assert d["kind"] == "krypto" and d["name"] == "Bitcoin" and d["scores"]["quartal"] is None and d["scores"]["bewertung"] is None, d["scores"]
assert d["signal"] in ("KAUFEN", "BEOBACHTEN", "NICHT KAUFEN") and "Fundamentaldaten" not in d["reason"] and not d["quarters"]
assert S.news_query("Gold", "GC=F") == '"Gold" when:14d' and c.get("/api/analyze/test").get_json()["kind"] == "aktie"
print("OK Forex/Krypto/Rohstoffe", {k: len(MK.asset_list(k)["symbols"]) for k in MK.ASSETS}, d["signal"], d["total"])

# Vorladen: gleichzeitige Anfragen fuer dieselbe Aktie gehen nur einmal zu Yahoo
import threading
import time
calls, orig = [], appmod.analyze_symbol
appmod.analyze_symbol = lambda s: (calls.append(s), time.sleep(0.2), ({"symbol": s}, 200))[2]
appmod._cache.pop("DOPPELT", None)
ts = [threading.Thread(target=appmod.analyze_cached, args=("doppelt",)) for _ in range(5)]
[t.start() for t in ts]; [t.join() for t in ts]
assert calls == ["DOPPELT"], calls
assert "SAP.DE" in appmod.warm_symbols() and "BTC-USD" in appmod.warm_symbols()
appmod.analyze_symbol = orig
print("OK Vorladen")

# Paper-Konto online im Gist: nach Neustart zurueckholen, danach jede Aenderung hochladen
gists, aufrufe = {}, []
def fake_gist(path, body=None, method="GET"):
    aufrufe.append((method, path))
    if method == "POST":
        gists["g1"] = body["files"]; return {"id": "g1"}
    if method == "PATCH":
        gists["g1"] = body["files"]; return {}
    if path.startswith("/gists?"):
        return [{"id": k, "files": v} for k, v in gists.items()]
    return {"files": gists[path.split("/")[-1]]}
appmod.gist_api, appmod.GIST_TOKEN = fake_gist, "x"
appmod.PAPER_FILE.unlink(missing_ok=True); appmod._gist.update(id=None, ready=False)
s = appmod.paper_load(); s["cash"] = 1234.5; appmod.paper_save(s)   # erstes Speichern legt den Gist an
assert ("POST", "/gists") in aufrufe and gists
appmod.PAPER_FILE.unlink(); appmod._gist.update(id=None, ready=False)  # Neustart: Datei weg
assert appmod.paper_load()["cash"] == 1234.5
s["cash"] = 99; appmod.paper_save(s); assert aufrufe[-1] == ("PATCH", "/gists/g1")
appmod.PAPER_FILE.unlink(); appmod._gist.update(id=None, ready=False)
appmod.gist_api = lambda *a, **k: 1 / 0  # GitHub nicht erreichbar: nichts ueberschreiben
appmod.paper_save(appmod.paper_load()); assert '"cash": 99' in gists["g1"][appmod.PAPER_FILE.name]["content"]
appmod.GIST_TOKEN = None
print("OK Paper-Konto im Gist")

# Startseite: vorgeladene Werte kommen gleich mit der Liste, /ping zeigt den Stand
appmod._cache["SAP.DE"] = (time.time(), {"symbol": "SAP.DE", "name": "SAP", "signal": "KAUFEN", "total": 70, "blocks": {}}, 200)
o = appmod.app.test_client().get("/api/overview").get_json()
assert o["ready"]["SAP.DE"]["signal"] == "KAUFEN" and "blocks" not in o["ready"]["SAP.DE"], o["ready"]
assert "ready" in appmod.app.test_client().get("/api/overview?list=krypto").get_json()
p = appmod.app.test_client().get("/ping").get_data(as_text=True)
assert p.startswith("ok vorgeladen="), p
print("OK Liste sofort:", p)

# Online (Render): fertige Daten aus GitHub uebernehmen
appmod.daten_laden(json.dumps({"t": time.time() - 600, "cache": {"ZZZ": {"symbol": "ZZZ", "signal": "KAUFEN"}},
                               "home": {"markets": {"x": 1}}, "fx": {"EUR": 1.1}}))
assert appmod.analyze_cached("zzz")[0]["signal"] == "KAUFEN" and appmod.fx_usd("EUR") == 1.1
assert "daten_alter=10min" in appmod.app.test_client().get("/ping").get_data(as_text=True)
print("OK Daten von GitHub")
