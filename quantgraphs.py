"""Quant-Grafiken der Aktien-Ansicht: Volatilitäts-Oberfläche, Monte-Carlo-Fächer, Korrelations-Netz."""
import numpy as np
import pandas as pd

MONEY = np.linspace(0.7, 1.3, 25)  # Strike / Kurs


def vol_surface(spot, chains):
    """chains: [(Tage bis Verfall, calls-DataFrame, puts-DataFrame)] -> implizite Vola je Laufzeit (x) und Strike (y)."""
    rows, days = [], []
    for d, calls, puts in chains:
        # nur Optionen aus dem Geld: Puts unter dem Kurs, Calls darüber (die sind liquider und sauberer bepreist)
        o = pd.concat([puts[puts["strike"] < spot], calls[calls["strike"] >= spot]])
        o = o[(o["impliedVolatility"] > 0.01) & (o["impliedVolatility"] < 3)].sort_values("strike")
        if len(o) < 4 or d <= 0:
            continue
        m = o["strike"].to_numpy() / spot
        rows.append(np.interp(MONEY, m, o["impliedVolatility"].to_numpy()))  # außen flach fortgeschrieben
        days.append(int(d))
    if len(rows) < 2:
        return {"error": "Keine Optionsdaten (gibt es meist nur für US-Aktien)."}
    z = np.array(rows)
    return {"days": days, "money": MONEY.round(3).tolist(), "iv": z.round(4).tolist(),
            "atm": [float(r[np.abs(MONEY - 1).argmin()]) for r in rows]}


def monte_carlo(close, days=126, n=2000, seed=7):
    """Kurspfade als geometrische Brownsche Bewegung mit Rendite und Schwankung des letzten Jahres."""
    r = np.diff(np.log(np.asarray(close, float)[-253:]))
    if len(r) < 60:
        return {"error": "Zu wenig Kursdaten für die Simulation."}
    mu, sd, s0 = r.mean(), r.std(), float(close[-1])
    steps = np.random.default_rng(seed).normal(mu, sd, (n, days))  # mu ist schon die Log-Rendite je Tag
    paths = s0 * np.exp(np.cumsum(steps, axis=1))
    end = paths[:, -1]
    q = np.percentile(paths, [5, 25, 50, 75, 95], axis=0)
    return {"s0": s0, "days": days, "bands": q.round(2).tolist(), "samples": paths[:40].round(2).tolist(),
            "p_up": float((end > s0).mean()), "median": float(np.median(end)),
            "var95": float(1 - np.percentile(end, 5) / s0), "mu_year": float(mu * 252), "vol_year": float(sd * np.sqrt(252))}


def corr_net(closes, symbol):
    """closes: DataFrame Datum x Ticker. Aktien als Punkte im Raum, Abstand = sqrt(2·(1−Korrelation)), per klassischem MDS."""
    ret = np.log(closes).diff().dropna(how="all")
    ret = ret.loc[:, ret.count() > 120].dropna()
    if symbol not in ret.columns or ret.shape[1] < 4:
        return {"error": "Zu wenige Vergleichsaktien für das Netz."}
    c = ret.corr().to_numpy()
    d2 = 2 * (1 - c)
    k = len(c)
    j = np.eye(k) - 1 / k
    b = -j @ d2 @ j / 2
    w, v = np.linalg.eigh(b)
    top = np.argsort(w)[::-1][:3]
    pos = v[:, top] * np.sqrt(np.clip(w[top], 0, None))
    pos /= np.abs(pos).max(axis=0).clip(1e-9)  # jede Achse auf -1..1, sonst klumpen die Kugeln
    syms = list(ret.columns)
    i = syms.index(symbol)
    near = sorted(((float(c[i, x]), syms[x]) for x in range(k) if x != i), reverse=True)
    return {"symbols": syms, "pos": pos.round(4).tolist(), "corr": c.round(3).tolist(), "me": symbol,
            "nearest": [{"symbol": s, "corr": r} for r, s in near[:5]], "farthest": [{"symbol": s, "corr": r} for r, s in near[-3:]]}
