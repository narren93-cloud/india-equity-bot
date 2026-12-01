"""Offline checks for equity_backtest.py (run it from the folder that holds both scripts).

Usage:  python test_equity_backtest.py
"""
import sys, types
import numpy as np
import pandas as pd

for _n in ("feedparser", "yfinance"):
    try:
        __import__(_n)
    except ImportError:
        sys.modules[_n] = types.ModuleType(_n)

import equity_backtest as bt
import equity_screener as ns

rng = np.random.default_rng(11)
SECS = ["Information Technology", "Financial Services", "Healthcare"]
U = {"S%02d" % i: {"sec": SECS[i % 3], "name": "Stock%02d Limited" % i} for i in range(30)}
N = 420
IDX = pd.bdate_range(end="2026-11-06", periods=N)


def stock():
    c = 100 * np.cumprod(1 + rng.normal(0.0008, 0.013, N))
    o = c * (1 + rng.normal(0, 0.004, N))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.006, N)))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.006, N)))
    v = rng.integers(1_000_000, 2_000_000, N).astype(float) * (1 + (rng.random(N) < 0.08) * 2)
    return pd.DataFrame({"Open": o, "High": h, "Low": l, "Close": c, "Volume": v}, index=IDX)


DATA = {s + ".NS": stock() for s in U}
NIFTY, VIX = stock(), stock()
FIRST = IDX[N - 160]

CASES = []


def check(label, ok, detail=""):
    CASES.append((label, bool(ok), detail))


log = bt.run_backtest(U, DATA, NIFTY, VIX, FIRST)
check("replay produces both kinds of trades",
      {r["kind"] for r in log} == {"intraday", "swing"}, "kinds %s, %d rows" % ({r["kind"] for r in log}, len(log)))
check("every trade id is unique", len({r["id"] for r in log}) == len(log))
check("no pick is dated before the first test day", all(r["pick_date"] >= FIRST.strftime("%Y-%m-%d") for r in log))

# the same stock is never picked for a swing while an earlier swing in it is still running
overlap = []
for sym in {r["sym"] for r in log}:
    sw = sorted([r for r in log if r["sym"] == sym and r["kind"] == "swing"], key=lambda r: r["pick_date"])
    for a, b in zip(sw, sw[1:]):
        end = a["exit_date"] if a["status"] == "closed" else "9999"
        if b["pick_date"] < end and b["pick_date"] != a["pick_date"]:  # a pick after the exit day's close is fine
            overlap.append((sym, a["pick_date"], end, b["pick_date"]))
check("no swing is repeated while the earlier one is running", not overlap, overlap[:2])

# look-ahead: cutting the data at day T must not change any pick made on or before T
T = IDX[N - 80]
cut = {k: v.loc[:T] for k, v in DATA.items()}
log_cut = bt.run_backtest(U, cut, NIFTY.loc[:T], VIX.loc[:T], FIRST)


def picks(rows, upto):
    return sorted((r["id"], round(r["entry"], 2), round(r["sl"], 2), round(r["t1"], 2)) for r in rows
                  if r["pick_date"] <= upto.strftime("%Y-%m-%d"))


check("picks up to day T do not depend on prices after T (no look-ahead)",
      picks(log, T) == picks(log_cut, T) and len(picks(log, T)) > 10,
      "%d vs %d picks" % (len(picks(log, T)), len(picks(log_cut, T))))

# determinism
log2 = bt.run_backtest(U, DATA, NIFTY, VIX, FIRST)
check("same data gives the same result", picks(log, IDX[-1]) == picks(log2, IDX[-1]))

# cost maths: 2.0R, fill 100, risk 2 -> 0.10% of 100 = 0.10 -> 0.05R
check("cost of 0.10% on a 2R trade with 2% risk is 0.05R",
      abs(bt.net_r(dict(r=2.0, fill=100.0, entry=100.0, sl=98.0), 0.10) - 1.95) < 1e-9)

# statistics on a hand-made log
H = [dict(id="a", kind="swing", status="closed", result="T2", r=3.0, fill=100.0, entry=100.0, sl=98.0, exit=106.0, exit_date="2025-03-01"),
     dict(id="b", kind="swing", status="closed", result="SL", r=-1.0, fill=100.0, entry=100.0, sl=98.0, exit=98.0, exit_date="2025-04-01"),
     dict(id="c", kind="swing", status="closed", result="SL", r=-1.0, fill=100.0, entry=100.0, sl=98.0, exit=98.0, exit_date="2026-01-01"),
     dict(id="d", kind="swing", status="closed", result="EXPIRED", r=None, fill=None, entry=100.0, sl=98.0, exit=None, exit_date="2026-02-01"),
     dict(id="e", kind="swing", status="open", result=None, r=None, fill=100.0, entry=100.0, sl=98.0, exit=None, exit_date=None)]
s = bt.kind_stats(H, "swing", 0.0)
check("statistics: counts", (s["picked"], s["taken"], s["not_taken"], s["unfinished"]) == (5, 3, 1, 1), s)
check("statistics: average, win rate, total, drawdown",
      abs(s["avg_gross"] - 1 / 3) < 1e-9 and abs(s["win"] - 100 / 3) < 1e-9 and s["sum_net"] == 1.0 and s["dd"] == -2.0, s)
check("statistics: profit factor 3 / 2", abs(s["pf"] - 1.5) < 1e-9, s["pf"])
check("statistics: by year", s["years"]["2025"][0] == 2 and s["years"]["2026"][0] == 1, s["years"])

text = bt.summarize(log, 0.10, FIRST, IDX[-1], 160, len(DATA), NIFTY)
check("summary has both sections, the cautions and fits in a Telegram message",
      "INTRADAY" in text and "SWING" in text and "No news is included" in text and "flatters" in text, len(text))
check("summary is under Telegram's limit", len(text) < 3900, len(text))
print(text)
print("-" * 60)

ok_n = 0
for label, ok, detail in CASES:
    ok_n += ok
    print("%s  %s%s" % ("PASS" if ok else "FAIL", label, "" if ok else "   (" + str(detail) + ")"))
print("\n%d / %d passed" % (ok_n, len(CASES)))
sys.exit(0 if ok_n == len(CASES) else 1)
