"""Backtest: wie hätten die Kaufsignale einer Aktie in den letzten Jahren abgeschnitten?

Rein (kein Netzwerk). Yahoo liefert keine alten Bilanzen, darum:
- Quant/Technik wird Tag für Tag nur aus den Kursen bis zu diesem Tag neu berechnet (ehrlich, ohne Blick in die Zukunft),
- Quartalszahlen und Bewertung gehen mit dem heutigen Stand ein (das schönt das Ergebnis etwas), News fehlen.
Gehandelt wird mit denselben Regeln wie beim Paper-Trading.
"""
import pandas as pd

import analysis as A
import paper as P

WARMUP = 252   # 1 Jahr Vorlauf für Momentum und 200-Tage-Linie
FWD = 20       # Trefferquote: Kurs 20 Handelstage (~1 Monat) nach dem Signal


def naive(s):
    s = s.dropna()
    if getattr(s.index, "tz", None) is not None:
        s.index = s.index.tz_localize(None)
    s.index = s.index.normalize()
    return s[~s.index.duplicated(keep="last")]


def max_dd(vals):
    peak, dd = vals[0], 0.0
    for v in vals:
        peak = max(peak, v)
        dd = min(dd, v / peak - 1)
    return dd


def run(close, fixed, bench=None):
    """close: Schlusskurse (Series, Tage). fixed: {"quartal": .., "bewertung": ..} von heute. bench: Index-Schlusskurse."""
    close = naive(close)
    if len(close) < WARMUP + FWD + 10:
        return {"error": "Zu wenig Kurshistorie für einen Backtest (mindestens etwa 1,5 Jahre nötig)."}
    s = P.new_state(close.index[WARMUP].timestamp())
    sigs, eq = [], []
    for i in range(WARMUP, len(close)):
        part = close.iloc[i - WARMUP: i + 1]
        q = A.block_score(A.quant({}, pd.DataFrame({"Close": part}), None, None, None))
        total, sig, _ = A.verdict({"quartal": fixed.get("quartal"), "bewertung": fixed.get("bewertung"), "quant": q, "news": None})
        price = float(part.iloc[-1])
        quote = {"price": price, "signal": sig, "total": total, "name": "", "stop_pct": P.stop_pct(list(part.iloc[-16:])),
                 "trend_ok": price > float(part.iloc[-50:].mean())}
        P.step(s, {"X": quote}, now=close.index[i].timestamp())
        sigs.append(sig)
        eq.append(P.equity(s))

    days = close.index[WARMUP:]
    px = close.iloc[WARMUP:].tolist()
    fwd = [px[i + FWD] / px[i] - 1 for i in range(len(px) - FWD)]

    def sig_stats(name):
        r = [f for f, g in zip(fwd, sigs) if name is None or g == name]
        return {"days": len(r), "avg": sum(r) / len(r) if r else None, "hit": sum(x > 0 for x in r) / len(r) if r else None}

    hold = [P.START * p / px[0] for p in px]
    out = {
        "from": str(days[0].date()), "to": str(days[-1].date()), "fwd_days": FWD,
        "signals": {k: sig_stats(k) for k in ("KAUFEN", "BEOBACHTEN", "NICHT KAUFEN")}, "all": sig_stats(None),
        "strategy": {"ret": eq[-1] / P.START - 1, "max_dd": max_dd(eq), "trades": len(s["trades"]),
                     "winrate": sum(t["pnl"] > 0 for t in s["trades"]) / len(s["trades"]) if s["trades"] else None},
        "hold": {"ret": hold[-1] / P.START - 1, "max_dd": max_dd(hold)},
        "trades": s["trades"][-30:],
    }
    step = max(1, len(days) // 300)  # Kurve auf ~300 Punkte ausdünnen
    out["curve"] = [{"d": str(days[i].date()), "eq": eq[i], "hold": hold[i]} for i in range(0, len(days), step)]
    if bench is not None and len(bench.dropna()):
        b = naive(bench).reindex(days, method="ffill").bfill().tolist()
        out["bench"] = {"ret": b[-1] / b[0] - 1, "max_dd": max_dd(b)}
        for p, i in zip(out["curve"], range(0, len(days), step)):
            p["bench"] = P.START * b[i] / b[0]
    return out
