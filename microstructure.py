"""Quant-Mikrostruktur aus Intraday-Balken (Yahoo hat kein Orderbuch, deshalb Schätzer aus OHLCV).

surface: Volumen je Handelstag (x) und Preisstufe (y) -> 3D-Volumenprofil-Landschaft.
flow:    dasselbe als Netto-Kaufdruck (Bulk Volume Classification, Easley/López de Prado/O'Hara 2012).
"""
import math

import numpy as np
import pandas as pd

BINS = 40


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def analyze(df, bins=BINS):
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df = df[df["Volume"] > 0]
    if len(df) < 30:
        return {"error": "Zu wenige Intraday-Daten für die Mikrostruktur."}
    o, h, l, c, v = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close", "Volume"))
    intraday = (df.index[1] - df.index[0]) < pd.Timedelta(days=1)
    keys = df.index.date if intraday else df.index.to_period("W").start_time.date  # Tage, sonst Wochen
    sessions = sorted(set(keys))
    si = np.searchsorted(np.array(sessions), np.array(keys))

    # Bulk Volume Classification: Kaufanteil je Balken = Phi(Kursänderung / Schwankung)
    dp = np.diff(c, prepend=o[0])
    sd = dp.std() or 1.0
    buy = np.array([phi(x / sd) for x in dp])
    signed = v * (2 * buy - 1)

    # Volumen gleichmäßig über die Spanne High..Low jedes Balkens verteilen
    lo, hi = l.min(), h.max()
    if hi <= lo:
        return {"error": "Kurs hat sich nicht bewegt, kein Profil möglich."}
    edges = np.linspace(lo, hi, bins + 1)
    vol = np.zeros((len(sessions), bins))
    flow = np.zeros((len(sessions), bins))
    for k in range(len(c)):
        a = min(int((l[k] - lo) / (hi - lo) * bins), bins - 1)
        b = min(int((h[k] - lo) / (hi - lo) * bins), bins - 1)
        n = b - a + 1
        vol[si[k], a:b + 1] += v[k] / n
        flow[si[k], a:b + 1] += signed[k] / n

    mid = (edges[:-1] + edges[1:]) / 2
    prof = vol.sum(0)
    poc = int(prof.argmax())
    # Value Area: 70 % des Volumens rund um den POC
    va_lo = va_hi = poc
    while prof[va_lo:va_hi + 1].sum() < 0.7 * prof.sum():
        up = prof[va_hi + 1] if va_hi + 1 < bins else -1
        dn = prof[va_lo - 1] if va_lo > 0 else -1
        if up >= dn:
            va_hi += 1
        else:
            va_lo -= 1

    r = np.diff(np.log(c))
    turnover = (c * v)[1:]
    cov = np.cov(np.diff(c)[1:], np.diff(c)[:-1])[0, 1]
    roll = 2 * math.sqrt(-cov) / c.mean() if cov < 0 else 0.0  # Roll (1984): Spread aus negativer Autokorrelation
    # Corwin-Schultz (2012): Spread aus High/Low zweier aufeinanderfolgender Balken
    k2 = 3 - 2 * math.sqrt(2)
    beta = np.log(h[:-1] / l[:-1]) ** 2 + np.log(h[1:] / l[1:]) ** 2
    gamma = np.log(np.maximum(h[:-1], h[1:]) / np.minimum(l[:-1], l[1:])) ** 2
    alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / k2 - np.sqrt(gamma / k2)
    cs = np.clip(2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha)), 0, None).mean()
    # Kyle-Lambda: Kursänderung in % je 1 Mio. Stück Netto-Kauf (Regression)
    x = signed[1:] / 1e6
    lam = float(np.polyfit(x, r * 100, 1)[0]) if x.std() > 0 else None
    # Varianz-Quotient (Lo/MacKinlay): <1 Rückkehr zum Mittel, >1 Trend
    q = 4
    rq = np.log(c[q:] / c[:-q])
    vr = float(rq.var() / (q * r.var())) if r.var() > 0 else None
    bars_per_year = 252 * (len(c) / len(sessions)) if intraday else 52 * len(c) / len(sessions)
    vpin = [float(np.abs(signed[si == s]).sum() / v[si == s].sum()) for s in range(len(sessions))]
    svwap = [float((c[si == s] * v[si == s]).sum() / v[si == s].sum()) for s in range(len(sessions))]

    return {
        "intraday": bool(intraday),
        "sessions": [str(s) for s in sessions],
        "prices": [float(p) for p in mid],
        "surface": vol.round(0).tolist(),
        "flow": flow.round(0).tolist(),
        "session_vwap": svwap,
        "vpin": vpin,
        "last": float(c[-1]),
        "metrics": {
            "vwap": float((c * v).sum() / v.sum()),
            "poc": float(mid[poc]),
            "va_low": float(edges[va_lo]),
            "va_high": float(edges[va_hi + 1]),
            "roll_spread": float(roll),
            "cs_spread": float(cs),
            "amihud": float((np.abs(r) / turnover).mean() * 1e9),
            "kyle_lambda": lam,
            "variance_ratio": vr,
            "vpin": vpin[-1],
            "flow_imbalance": float(signed.sum() / v.sum()),
            "realized_vol": float(r.std() * math.sqrt(bars_per_year)),
            "bars": len(c),
        },
    }
