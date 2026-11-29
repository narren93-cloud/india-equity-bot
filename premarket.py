import os, html, datetime as dt
import requests, yfinance as yf, feedparser

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT = os.environ["TELEGRAM_CHAT_ID"]

def send(text):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        data={"chat_id": CHAT, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": True}, timeout=30)
    print(r.status_code, r.text[:200])

def quote(sym):
    try:
        h = yf.Ticker(sym).history(period="10d", interval="1d").dropna()
        if len(h) < 2:
            return None
        a, b = h.iloc[-1], h.iloc[-2]
        return {"close": a["Close"], "high": a["High"], "low": a["Low"],
                "chg": (a["Close"] / b["Close"] - 1) * 100}
    except Exception as e:
        print(sym, e)
        return None

def line(label, q, nd=2):
    if not q:
        return f"{label}: n/a"
    ic = "🟢" if q["chg"] >= 0 else "🔴"
    return f"{ic} {label}: {q['close']:,.{nd}f} ({q['chg']:+.2f}%)"

def pivots(q):
    p = (q["high"] + q["low"] + q["close"]) / 3
    rng = q["high"] - q["low"]
    return {"S2": p - rng, "S1": 2 * p - q["high"], "P": p,
            "R1": 2 * p - q["low"], "R2": p + rng}

def levels(name, q):
    if not q:
        return f"{name}: n/a"
    v = pivots(q)
    return (f"<b>{name}</b> {q['close']:,.0f} ({q['chg']:+.2f}%)\n"
            f"R2 {v['R2']:,.0f} | R1 {v['R1']:,.0f}\n"
            f"Pivot {v['P']:,.0f}\n"
            f"S1 {v['S1']:,.0f} | S2 {v['S2']:,.0f}")

def fii_dii():
    try:
        hdr = {"User-Agent": "Mozilla/5.0", "Accept": "application/json",
               "Referer": "https://www.nseindia.com/"}
        s = requests.Session()
        s.get("https://www.nseindia.com", headers=hdr, timeout=15)
        d = s.get("https://www.nseindia.com/api/fiidiiTradeReact",
                  headers=hdr, timeout=15).json()
        out = []
        for r in d:
            out.append(f"{r.get('category','')}: net {r.get('netValue','?')} Cr ({r.get('date','')})")
        return "\n".join(out) if out else "n/a"
    except Exception as e:
        print("fii", e)
        return "not available (NSE blocked the request)"

def news(n=5):
    feeds = ["https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
             "https://www.moneycontrol.com/rss/marketreports.xml"]
    items = []
    for f in feeds:
        try:
            for e in feedparser.parse(f).entries[:3]:
                items.append(f"• {html.escape(e.title)}")
        except Exception as e:
            print("feed", e)
    return "\n".join(items[:n]) if items else "n/a"

def main():
    today = dt.datetime.utcnow() + dt.timedelta(hours=5, minutes=30)
    nifty, bank = quote("^NSEI"), quote("^NSEBANK")
    vix = quote("^INDIAVIX")
    msg = f"🇮🇳 <b>PRE-MARKET | {today:%a %d %b %Y}</b>\n\n"
    msg += "<b>Yesterday's close</b>\n"
    msg += line("Nifty 50", nifty) + "\n" + line("Bank Nifty", bank) + "\n"
    msg += line("India VIX", vix) + "\n\n"
    msg += "<b>Global cues</b>\n"
    for lab, sym, nd in [("S&P 500", "^GSPC", 0), ("Nasdaq", "^IXIC", 0),
                         ("Nikkei", "^N225", 0), ("Hang Seng", "^HSI", 0),
                         ("Brent", "BZ=F", 2), ("Gold", "GC=F", 0),
                         ("USDINR", "INR=X", 2), ("US10Y", "^TNX", 2),
                         ("DXY", "DX-Y.NYB", 2)]:
        msg += line(lab, quote(sym), nd) + "\n"
    msg += "\n<b>FII / DII (previous session)</b>\n" + fii_dii() + "\n\n"
    msg += "<b>Key levels (pivot based)</b>\n"
    msg += levels("Nifty", nifty) + "\n\n" + levels("Bank Nifty", bank) + "\n\n"
    msg += "<b>Top news</b>\n" + news() + "\n\n"
    msg += "<i>Levels are calculated from the previous day's high, low and close. Not advice.</i>"
    send(msg)

main()
