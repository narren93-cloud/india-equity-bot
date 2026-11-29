import os, io, datetime as dt
import numpy as np
import pandas as pd
import requests
import yfinance as yf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

BG, PANEL, PANEL2 = "#0d1117", "#161b22", "#1c232d"
TXT, DIM = "#e6edf3", "#8b949e"
GREEN, RED, AMBER, BLUE = "#3fb950", "#f85149", "#d29922", "#58a6ff"

NSE_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv"

# Used only if the Nifty 200 list cannot be downloaded (about 90 liquid stocks)
FALLBACK = """
TCS,Information Technology
INFY,Information Technology
HCLTECH,Information Technology
WIPRO,Information Technology
TECHM,Information Technology
LTIM,Information Technology
PERSISTENT,Information Technology
COFORGE,Information Technology
MPHASIS,Information Technology
HDFCBANK,Financial Services
ICICIBANK,Financial Services
SBIN,Financial Services
KOTAKBANK,Financial Services
AXISBANK,Financial Services
INDUSINDBK,Financial Services
BAJFINANCE,Financial Services
BAJAJFINSV,Financial Services
HDFCLIFE,Financial Services
SBILIFE,Financial Services
SHRIRAMFIN,Financial Services
BANKBARODA,Financial Services
PNB,Financial Services
CANBK,Financial Services
FEDERALBNK,Financial Services
CHOLAFIN,Financial Services
MUTHOOTFIN,Financial Services
PFC,Financial Services
RECLTD,Financial Services
RELIANCE,Oil Gas & Consumable Fuels
ONGC,Oil Gas & Consumable Fuels
BPCL,Oil Gas & Consumable Fuels
IOC,Oil Gas & Consumable Fuels
COALINDIA,Oil Gas & Consumable Fuels
GAIL,Oil Gas & Consumable Fuels
NTPC,Power
POWERGRID,Power
TATAPOWER,Power
MARUTI,Automobile and Auto Components
M&M,Automobile and Auto Components
BAJAJ-AUTO,Automobile and Auto Components
EICHERMOT,Automobile and Auto Components
HEROMOTOCO,Automobile and Auto Components
TVSMOTOR,Automobile and Auto Components
ASHOKLEY,Automobile and Auto Components
HINDUNILVR,Fast Moving Consumer Goods
ITC,Fast Moving Consumer Goods
NESTLEIND,Fast Moving Consumer Goods
BRITANNIA,Fast Moving Consumer Goods
TATACONSUM,Fast Moving Consumer Goods
DABUR,Fast Moving Consumer Goods
GODREJCP,Fast Moving Consumer Goods
TATASTEEL,Metals & Mining
JSWSTEEL,Metals & Mining
HINDALCO,Metals & Mining
VEDL,Metals & Mining
JINDALSTEL,Metals & Mining
NMDC,Metals & Mining
SUNPHARMA,Healthcare
CIPLA,Healthcare
DRREDDY,Healthcare
DIVISLAB,Healthcare
APOLLOHOSP,Healthcare
LUPIN,Healthcare
TORNTPHARM,Healthcare
ZYDUSLIFE,Healthcare
LT,Construction
SIEMENS,Capital Goods
ABB,Capital Goods
BHEL,Capital Goods
HAL,Capital Goods
BEL,Capital Goods
CUMMINSIND,Capital Goods
TITAN,Consumer Durables
HAVELLS,Consumer Durables
DIXON,Consumer Durables
VOLTAS,Consumer Durables
ULTRACEMCO,Construction Materials
GRASIM,Construction Materials
AMBUJACEM,Construction Materials
SHREECEM,Construction Materials
BHARTIARTL,Telecommunication
INDUSTOWER,Telecommunication
ASIANPAINT,Consumer Durables
PIDILITIND,Chemicals
SRF,Chemicals
UPL,Chemicals
DLF,Realty
GODREJPROP,Realty
LODHA,Realty
TRENT,Consumer Services
DMART,Consumer Services
ADANIENT,Metals & Mining
ADANIPORTS,Services
INDIGO,Services
"""

SHORT = {
    "Financial Services": "Financials", "Information Technology": "IT",
    "Oil Gas & Consumable Fuels": "Oil & Gas",
    "Automobile and Auto Components": "Auto",
    "Fast Moving Consumer Goods": "FMCG", "Metals & Mining": "Metals",
    "Capital Goods": "Cap Goods", "Consumer Durables": "Cons Durables",
    "Construction Materials": "Cement", "Telecommunication": "Telecom",
    "Consumer Services": "Cons Services",
}


def short(s):
    return SHORT.get(s, str(s)[:14])


def ist_now():
    return dt.datetime.utcnow() + dt.timedelta(hours=5, minutes=30)


# ------------------------------------------------------------------ data
def from_df(d):
    d.columns = [str(c).strip() for c in d.columns]
    return {str(r["Symbol"]).strip(): str(r["Industry"]).strip()
            for _, r in d.iterrows()}


def load_universe():
    if os.path.exists("nifty200.csv"):
        try:
            u = from_df(pd.read_csv("nifty200.csv"))
            if len(u) > 50:
                return u, "nifty200.csv (your file)"
        except Exception as e:
            print("nifty200.csv problem:", e)
    try:
        r = requests.get(NSE_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        u = from_df(pd.read_csv(io.StringIO(r.text)))
        if len(u) > 50:
            return u, "NSE Nifty 200 list"
    except Exception as e:
        print("NSE list download failed:", e)
    u = {}
    for line in FALLBACK.strip().splitlines():
        s, sec = line.split(",")
        u[s.strip()] = sec.strip()
    return u, "built-in fallback list (%d stocks)" % len(u)


def trim(df):
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    df = df.copy()
    df.index = idx.normalize()
    now = ist_now()
    # drop today's partial bar if the market is still open or not closed yet
    if len(df) and df.index[-1].date() == now.date() and now.time() < dt.time(15, 45):
        df = df.iloc[:-1]
    return df


def download(tickers):
    out = {}
    for i in range(0, len(tickers), 40):
        chunk = tickers[i:i + 40]
        try:
            raw = yf.download(chunk, period="1y", interval="1d", group_by="ticker",
                              auto_adjust=True, threads=True, progress=False)
        except Exception as e:
            print("download error:", e)
            continue
        for t in chunk:
            try:
                df = raw[t] if isinstance(raw.columns, pd.MultiIndex) else raw
                df = df.dropna(subset=["Close"])
                if len(df) > 60:
                    out[t] = trim(df)
            except Exception:
                pass
    return out


def enrich(df):
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    d = pd.DataFrame({"c": c, "h": h, "l": l, "v": v})
    d["sma20"] = c.rolling(20).mean()
    d["sma50"] = c.rolling(50).mean()
    delta = c.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + up / dn)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d["vavg"] = v.rolling(20).mean()
    d["hh20"] = h.rolling(20).max().shift(1)
    d["chg"] = c.pct_change() * 100
    d["chg5"] = (c / c.shift(5) - 1) * 100
    return d


# ------------------------------------------------------------- screening
def check_intraday(sym, sec, d):
    x = d.iloc[-1]
    rng = x.h - x.l
    if rng <= 0 or x.vavg <= 0:
        return None
    pos = (x.c - x.l) / rng
    volx = x.v / x.vavg
    if x.chg >= 1.0 and volx >= 1.5 and pos >= 0.75 and x.c > x.sma20:
        entry = x.h * 1.001
        risk = 0.5 * x.atr
        return dict(sym=sym, sec=short(sec), entry=entry, sl=entry - risk,
                    t1=entry + 2 * risk, t2=None,
                    why="Vol %.1fx | %+.1f%% | closed near high" % (volx, x.chg),
                    score=volx + x.chg * 0.5 + pos)
    return None


def check_swing(sym, sec, d):
    x = d.iloc[-1]
    if x.vavg <= 0 or pd.isna(x.hh20):
        return None
    volx = x.v / x.vavg
    ok = (x.c > x.sma20 > x.sma50 and 50 <= x.rsi <= 70
          and x.c <= 1.08 * x.sma20 and x.c >= 0.97 * x.hh20 and volx >= 1.0)
    if not ok:
        return None
    entry = x.h * 1.001
    swing_low = d["l"].iloc[-5:].min()
    sl = max(swing_low, entry - 2 * x.atr)
    if sl >= entry * 0.995:
        sl = entry - 1.5 * x.atr
    risk = entry - sl
    if risk <= 0 or risk / entry > 0.08:
        return None
    return dict(sym=sym, sec=short(sec), entry=entry, sl=sl,
                t1=entry + 2 * risk, t2=entry + 3 * risk,
                why="RSI %d | trend up | near 20d high" % x.rsi,
                score=(x.c / x.hh20) + 0.3 * volx)


def index_row(name, df):
    d = enrich(df)
    x = d.iloc[-1]
    return dict(name=name, close=x.c, chg=x.chg, sma20=x.sma20, sma50=x.sma50,
                date=d.index[-1])


def build(universe, data, idx):
    intraday, swing, rows = [], [], []
    for sym, sec in universe.items():
        df = data.get(sym + ".NS")
        if df is None:
            continue
        d = enrich(df).dropna(subset=["sma50", "atr", "rsi"])
        if len(d) < 30:
            continue
        x = d.iloc[-1]
        rows.append((short(sec), x.chg, x.chg5))
        r = check_intraday(sym, sec, d)
        if r:
            intraday.append(r)
        r = check_swing(sym, sec, d)
        if r:
            swing.append(r)
    sectors = (pd.DataFrame(rows, columns=["sec", "chg", "chg5"])
               .groupby("sec").agg(chg=("chg", "mean"), chg5=("chg5", "mean"),
                                   n=("chg", "size")))
    sectors = sectors[sectors["n"] >= 2].sort_values("chg", ascending=False)
    nifty = idx.get("Nifty 50")
    vix = idx.get("India VIX")
    bias, bcol = "NEUTRAL", AMBER
    if nifty:
        if nifty["close"] > nifty["sma20"] and nifty["close"] > nifty["sma50"]:
            bias, bcol = "BULLISH", GREEN
        elif nifty["close"] < nifty["sma20"] and nifty["close"] < nifty["sma50"]:
            bias, bcol = "WEAK", RED
    if vix and vix["close"] >= 20:
        bias += " | HIGH VIX"
    intraday = sorted(intraday, key=lambda r: -r["score"])[:3 if bias.startswith("WEAK") else 5]
    swing = sorted(swing, key=lambda r: -r["score"])[:5]
    return dict(intraday=intraday, swing=swing, sectors=sectors, idx=idx,
                bias=bias, bcol=bcol, n=len(rows))


# ------------------------------------------------------------- dashboard
def fp(x):
    return "{:,.1f}".format(x) if x >= 1000 else "{:,.2f}".format(x)


def draw(p, date_txt):
    W = 1080
    sec = p["sectors"]
    ns = min(len(sec), 12)
    rows_i = max(len(p["intraday"]), 1)
    rows_s = max(len(p["swing"]), 1)
    H = 100 + 120 + 70 + 30 * ns + 90 + 50 * rows_i + 90 + 50 * rows_s + 90
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    def T(x, y, s, size=12, color=TXT, weight="normal", ha="left"):
        ax.text(x, y, s, fontsize=size, color=color, fontweight=weight,
                ha=ha, va="center")

    def R(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="none"))

    y = 0
    R(0, 0, W, 80, PANEL)
    T(30, 40, "NSE EQUITY DASHBOARD", 22, TXT, "bold")
    T(W - 30, 30, date_txt, 12, DIM, ha="right")
    T(W - 30, 54, "Nifty 200 technical screen", 11, DIM, ha="right")

    y = 100
    cards = []
    for nm in ["Nifty 50", "Bank Nifty", "India VIX"]:
        i = p["idx"].get(nm)
        if i:
            col = GREEN if i["chg"] >= 0 else RED
            if nm == "India VIX":
                col = RED if i["chg"] >= 0 else GREEN
            cards.append((nm, fp(i["close"]), "%+.2f%%" % i["chg"], col))
        else:
            cards.append((nm, "n/a", "", DIM))
    cards.append(("Market bias", p["bias"].split(" | ")[0],
                  " | ".join(p["bias"].split(" | ")[1:]), p["bcol"]))
    cw = (W - 60 - 3 * 12) / 4
    for k, (a, b, c, col) in enumerate(cards):
        x0 = 30 + k * (cw + 12)
        R(x0, y, cw, 100, PANEL)
        T(x0 + 14, y + 22, a, 11, DIM)
        T(x0 + 14, y + 55, b, 20, TXT, "bold")
        T(x0 + 14, y + 82, c, 13, col, "bold")

    y = 240
    T(30, y, "SECTOR STRENGTH  (avg of Nifty 200 stocks, last session)", 12, BLUE, "bold")
    y += 30
    cx, scale = 560, 200
    mx = max(float(sec["chg"].abs().max()), 0.5) if ns else 1
    for nm, r in list(sec.iterrows())[:ns]:
        T(30, y + 12, nm, 12)
        w = r["chg"] / mx * scale
        col = GREEN if r["chg"] >= 0 else RED
        R(cx if w >= 0 else cx + w, y + 3, abs(w), 18, col)
        T(W - 30, y + 12, "%+.2f%%   5d %+.1f%%" % (r["chg"], r["chg5"]), 12,
          col, "bold", "right")
        y += 30
    y += 20

    def table(title, rows, y, cols, last_label):
        T(30, y, title, 12, BLUE, "bold")
        y += 28
        R(20, y, W - 40, 28, PANEL2)
        for name, x, ha in cols:
            T(x, y + 14, name, 10, DIM, "bold", ha)
        y += 32
        if not rows:
            R(20, y, W - 40, 44, PANEL)
            T(36, y + 22, "No setup met the rules today", 12, DIM)
            return y + 50 + 24
        for k, r in enumerate(rows):
            R(20, y, W - 40, 46, PANEL if k % 2 == 0 else PANEL2)
            T(36, y + 16, r["sym"], 13, TXT, "bold")
            T(36, y + 34, r["sec"], 10, DIM)
            T(190, y + 23, r["why"], 10, DIM)
            T(600, y + 23, fp(r["entry"]), 12, TXT, "bold", "right")
            T(690, y + 23, fp(r["sl"]), 12, RED, "bold", "right")
            T(790, y + 23, fp(r["t1"]), 12, GREEN, "bold", "right")
            if r["t2"]:
                T(890, y + 23, fp(r["t2"]), 12, GREEN, "bold", "right")
            y += 50
        return y + 24

    cols_i = [("STOCK", 36, "left"), ("WHY", 190, "left"), ("ENTRY", 600, "right"),
              ("SL", 690, "right"), ("TARGET", 790, "right")]
    cols_s = [("STOCK", 36, "left"), ("WHY", 190, "left"), ("ENTRY", 600, "right"),
              ("SL", 690, "right"), ("T1", 790, "right"), ("T2", 890, "right")]
    y = table("INTRADAY WATCHLIST  (buy above entry)", p["intraday"], y, cols_i, "")
    y = table("SWING WATCHLIST  (3 to 15 days)", p["swing"], y, cols_s, "")

    T(30, y + 8, "Levels use daily ATR and the previous day's high/low. Technical screen only: "
      "news and corporate-action tags come next.", 9, DIM)
    T(30, y + 28, "A filter to save time, not a recommendation. Confirm in the market. "
      "Not investment advice.", 9, DIM)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return buf


def caption(p, date_txt):
    L = ["Nifty 200 screen | " + date_txt, "Market: " + p["bias"]]
    if len(p["sectors"]):
        top = p["sectors"].head(3)
        L.append("Top sectors: " + ", ".join("%s %+.1f%%" % (i, r["chg"])
                                             for i, r in top.iterrows()))
    L.append("Intraday: " + (", ".join(r["sym"] for r in p["intraday"]) or "none"))
    L.append("Swing: " + (", ".join(r["sym"] for r in p["swing"]) or "none"))
    return "\n".join(L)[:1000]


# ---------------------------------------------------------------- telegram
def send_photo(buf, cap):
    r = requests.post("https://api.telegram.org/bot%s/sendPhoto" % TOKEN,
                      data={"chat_id": CHAT, "caption": cap},
                      files={"photo": ("dashboard.png", buf, "image/png")}, timeout=60)
    print("sendPhoto", r.status_code, r.text[:200])
    return r.ok


def send_text(text):
    r = requests.post("https://api.telegram.org/bot%s/sendMessage" % TOKEN,
                      data={"chat_id": CHAT, "text": text}, timeout=30)
    print("sendMessage", r.status_code, r.text[:200])


def main():
    universe, src = load_universe()
    print("Universe:", len(universe), "from", src)
    idx_raw = download(["^NSEI", "^NSEBANK", "^INDIAVIX"])
    idx = {}
    for nm, t in [("Nifty 50", "^NSEI"), ("Bank Nifty", "^NSEBANK"), ("India VIX", "^INDIAVIX")]:
        if t in idx_raw:
            idx[nm] = index_row(nm, idx_raw[t])
    data = download([s + ".NS" for s in universe])
    print("Stocks with data:", len(data))
    if len(data) < 20:
        send_text("Equity screener: price data not available right now (%d stocks)." % len(data))
        return
    p = build(universe, data, idx)
    last = idx["Nifty 50"]["date"] if "Nifty 50" in idx else ist_now()
    date_txt = "%s | data as of %s" % (ist_now().strftime("%a %d %b %Y"),
                                        last.strftime("%d %b"))
    buf = draw(p, date_txt)
    with open("dashboard.png", "wb") as f:
        f.write(buf.getvalue())
    buf.seek(0)
    if not send_photo(buf, caption(p, date_txt)):
        send_text(caption(p, date_txt))


if __name__ == "__main__":
    main()
