"""Offline-Selbsttest mit erfundenen Daten (kein Internet nötig): python test_offline.py"""
import numpy as np
import pandas as pd

import analysis as A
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
                     "targetMeanPrice": 120, "beta": 1.1, "regularMarketChangePercent": 0.8}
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
        return pd.DataFrame({"Close": 70 * np.exp(np.cumsum(rng.normal(0.0008, 0.015, 500)))}, index=idx)


# Einzelfunktionen
assert A.headline_sentiment("Company beats and surges") == 1
assert A.headline_sentiment("Shares plunge after lawsuit") == -1
assert A.scale(5, 0, 10) == 0.5 and A.scale(20, 10, 0) == 0.0
assert A.verdict({"quartal": 80, "bewertung": 20, "quant": 90, "news": 90})[1] == "BEOBACHTEN"  # teuer -> kein Kauf
assert A.verdict({"quartal": None, "bewertung": None, "quant": None, "news": None})[1] == "KEINE DATEN"
assert A.dcf_value(-1, 1, 0.1) is None and A.dcf_value(1e9, 1e8, 0.05) > 0

# Kompletter API-Durchlauf mit Fake-Ticker
appmod.yf.Ticker = FakeTicker
r = appmod.app.test_client().get("/api/analyze/test")
d = r.get_json()
assert r.status_code == 200, d
assert d["signal"] in ("KAUFEN", "BEOBACHTEN", "NICHT KAUFEN") and 0 <= d["total"] <= 100
assert all(v is not None for v in d["scores"].values()), d["scores"]
assert d["news"][0]["summary"] == "Testfirma reported record revenue." and d["news"][1]["summary"] == ""
assert len(A.short_summary("wort " * 100)) <= 182
assert len(d["quarters"]) == 5 and len(d["news"]) == 2 and len(d["chart"]) == 500
print("OK", d["signal"], d["total"], d["scores"])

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
P.step(s, quotes, now=40 * DAY)
assert {t["why"] for t in s["trades"]} >= {"HALTEDAUER"}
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
assert c.get("/api/paper").get_json()["equity"] == 1000
assert c.post("/api/paper/reset").get_json()["cash"] == 1000
print("OK Paper-Trading")
