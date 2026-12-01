"""Backtest of the Equity Screener's intraday and swing rules.

It replays the real screener day by day over past history. For every session it:
  1. settles the earlier picks that can be settled with the data up to that day,
  2. leaves out repeats exactly as the live screener does,
  3. builds that day's intraday and swing lists with the live build() code,
  4. records the picks as pending trades.
Prices after a day are never visible to that day (no look-ahead).

What it cannot test: news. Historical headlines and exchange filings are not available, so the
lists are built from the technical and sector parts of the rules only.

Settings (environment variables):
  BACKTEST_DAYS    sessions to test, default 500 (about 2 years)
  COST_PCT         round-trip cost as a percent of price, default 0.10
  BACKTEST_PERIOD  how much history to download, default 3y
Outputs: equity_backtest_trades.csv, equity_backtest_summary.txt (and a Telegram message if the
Telegram secrets are set).
"""
import os, sys
import pandas as pd

import equity_screener as ns

OUT_TRADES = "equity_backtest_trades.csv"
OUT_SUMMARY = "equity_backtest_summary.txt"
WARMUP = 90  # sessions needed before the indicators (50-day average etc.) are usable
NOT_TAKEN = ("EXPIRED", "NOFILL")


# ------------------------------------------------------------------ data
def download_history(tickers, period="3y"):
    out = {}
    for i in range(0, len(tickers), 40):
        chunk = tickers[i:i + 40]
        try:
            raw = ns.yf.download(chunk, period=period, interval="1d", group_by="ticker",
                                 auto_adjust=True, threads=True, progress=False)
        except Exception as e:
            print("download error:", e)
            continue
        for t in chunk:
            try:
                df = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
                df = df.dropna(subset=["Close"])
                if len(df) > 60:
                    out[t] = ns.trim(df)
            except Exception:
                pass
    return out


# -------------------------------------------------------------- the replay
def run_backtest(universe, data, nifty, vix, first_date, last_date=None, progress=0):
    """Replay the screener from first_date to last_date. Returns the list of trade rows."""
    dates = [d for d in nifty.index if d >= first_date and (last_date is None or d <= last_date)]
    log = []
    for n, day in enumerate(dates, 1):
        # only what was known at the close of `day`; skip stocks with no bar that day (halted)
        today = {}
        for k, df in data.items():
            s = df.loc[:day]
            if len(s) > 60 and s.index[-1] == day:
                today[k] = s
        if len(today) < 20:
            continue
        log, _ = ns.update_trades(log, today)
        skip_i, skip_s = ns.repeat_filters(log, day)
        idx = {"Nifty 50": ns.index_row("Nifty 50", nifty.loc[:day])}
        if vix is not None and len(vix.loc[:day]) > 60:
            idx["India VIX"] = ns.index_row("India VIX", vix.loc[:day])
        p = ns.build(universe, today, idx, [], day, skip_i, skip_s)
        ns.add_picks(log, p, day, today)
        if progress and n % progress == 0:
            print("  %d / %d sessions, %d trades so far" % (n, len(dates), len(log)))
    # settle whatever can be settled with the full history
    log, _ = ns.update_trades(log, data if last_date is None else {k: v.loc[:last_date] for k, v in data.items()})
    return log


# ------------------------------------------------------------- statistics
def net_r(tr, cost_pct):
    """R multiple after costs (cost is a percent of the fill price, paid once per round trip)."""
    risk = tr["entry"] - tr["sl"]
    if risk <= 0:
        return tr["r"]
    return tr["r"] - cost_pct / 100.0 * tr["fill"] / risk


def _taken(log, kind):
    return [r for r in log if r["kind"] == kind and r["status"] == "closed" and r["result"] not in NOT_TAKEN]


def kind_stats(log, kind, cost_pct):
    rows = [r for r in log if r["kind"] == kind]
    taken = _taken(log, kind)
    s = dict(kind=kind, picked=len(rows), taken=len(taken),
             not_taken=sum(1 for r in rows if r["status"] == "closed" and r["result"] in NOT_TAKEN),
             unfinished=sum(1 for r in rows if r["status"] in ("pending", "open")))
    if not taken:
        return s
    gross = [r["r"] for r in taken]
    net = [net_r(r, cost_pct) for r in taken]
    pct = [(r["exit"] - r["fill"]) / r["fill"] * 100.0 for r in taken]
    wins = [x for x in net if x > 0]
    losses = [x for x in net if x < 0]
    order = sorted(range(len(taken)), key=lambda i: (taken[i]["exit_date"], taken[i]["id"]))
    cum, peak, dd = 0.0, 0.0, 0.0
    for i in order:
        cum += net[i]
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    s.update(win=100.0 * len(wins) / len(net), avg_gross=sum(gross) / len(gross), avg_net=sum(net) / len(net),
             sum_net=sum(net), avg_pct=sum(pct) / len(pct), avg_pct_net=sum(pct) / len(pct) - cost_pct,
             pf=(sum(wins) / -sum(losses)) if losses else float("inf"), dd=dd,
             exits={res: sum(1 for r in taken if r["result"] == res) for res in ("T1", "T2", "SL", "EOD", "TIMEOUT")})
    years = {}
    for r, x in zip(taken, net):
        years.setdefault(r["exit_date"][:4], []).append(x)
    s["years"] = {y: (len(v), sum(v) / len(v)) for y, v in sorted(years.items())}
    return s


def summarize(log, cost_pct, first_date, last_date, sessions, stocks, nifty=None):
    L = ["Backtest | %s to %s | %d sessions, %d stocks" % (
        pd.Timestamp(first_date).strftime("%d %b %Y"), pd.Timestamp(last_date).strftime("%d %b %Y"), sessions, stocks)]
    if nifty is not None:
        w = nifty.loc[first_date:last_date, "Close"]
        if len(w) > 1:
            L.append("Nifty 50 over the same period: %+.1f%%" % ((w.iloc[-1] / w.iloc[0] - 1) * 100))
    L += ["Costs: %.2f%% of price per round trip. R = profit divided by the planned risk (entry minus stop)." % cost_pct, ""]
    for kind in ("intraday", "swing"):
        s = kind_stats(log, kind, cost_pct)
        L.append("%s: %d picks, %d traded" % (kind.upper(), s["picked"], s["taken"]))
        if not s["taken"]:
            L += ["  no completed trades", ""]
            continue
        L.append("  never triggered: %d | still unfinished: %d" % (s["not_taken"], s["unfinished"]))
        L.append("  ended positive: %.0f%% | average %+.2fR before costs, %+.2fR after costs" % (s["win"], s["avg_gross"], s["avg_net"]))
        L.append("  average move %+.2f%% before costs, %+.2f%% after costs" % (s["avg_pct"], s["avg_pct_net"]))
        L.append("  total %+.0fR after costs | profit factor %s | worst drawdown %.0fR" % (
            s["sum_net"], "n/a" if s["pf"] == float("inf") else "%.2f" % s["pf"], s["dd"]))
        L.append("  exits: " + ", ".join("%s %d" % (k, v) for k, v in s["exits"].items() if v))
        L.append("  by year (trades, average R after costs): " + "; ".join(
            "%s: %d, %+.2f" % (y, n, a) for y, (n, a) in s["years"].items()))
        if s["taken"] < 100:
            L.append("  (fewer than 100 trades: too few to trust)")
        L.append("")
    L += ["Read with care:",
          "- No news is included: historical headlines are not available, so only the technical and sector rules are tested.",
          "- It uses today's Nifty 200 list, which flatters the results (stocks that did badly may have left the index).",
          "- Daily bars: if a stop and a target fall in the same day, the stop is assumed first.",
          "- Past results do not promise future results. Not investment advice."]
    return "\n".join(L)


# ------------------------------------------------------------------- main
def main():
    days = int(os.environ.get("BACKTEST_DAYS") or 500)
    cost = float(os.environ.get("COST_PCT") or 0.10)
    period = os.environ.get("BACKTEST_PERIOD") or "3y"
    print("Equity backtest | engine", ns.VERSION, "| days", days, "| cost %", cost, "| history", period)
    universe, src = ns.load_universe()
    print("Universe:", len(universe), "from", src)
    idx_raw = {}
    for _ in range(3):
        need = [t for t in ("^NSEI", "^INDIAVIX") if t not in idx_raw]
        if not need:
            break
        for t in need:
            idx_raw.update(download_history([t], period))
    nifty, vix = idx_raw.get("^NSEI"), idx_raw.get("^INDIAVIX")
    if nifty is None:
        sys.exit("Could not download Nifty 50 history; try again later.")
    data = download_history([s + ".NS" for s in universe], period)
    print("Stocks with data:", len(data), "| Nifty sessions:", len(nifty))
    if len(data) < 50:
        sys.exit("Too few stocks downloaded (%d); try again later." % len(data))
    first_pos = max(WARMUP, len(nifty) - days)
    first, last = nifty.index[first_pos], nifty.index[-1]
    sessions = len(nifty) - first_pos
    if sessions < days:
        print("Note: only %d sessions available after the warm-up (asked for %d)." % (sessions, days))
    log = run_backtest(universe, data, nifty, vix, first, last, progress=50)
    ns.save_log(log, OUT_TRADES)
    text = summarize(log, cost, first, last, sessions, len(data), nifty)
    with open(OUT_SUMMARY, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print("\n" + text)
    if ns.TOKEN and ns.CHAT:
        ns.send_text(text[:3900])


if __name__ == "__main__":
    main()
