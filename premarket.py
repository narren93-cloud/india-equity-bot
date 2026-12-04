import os, re, time, html, datetime as dt
import requests, yfinance as yf, feedparser

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

NSE_HDR = {"User-Agent": "Mozilla/5.0", "Accept": "application/json",
           "Referer": "https://www.nseindia.com/"}
NSE_NAMES = {"^NSEI": "NIFTY 50", "^NSEBANK": "NIFTY BANK", "^INDIAVIX": "INDIA VIX"}


def post(text, html_mode=True):
    data = {"chat_id": CHAT, "text": text, "disable_web_page_preview": True}
    if html_mode:
        data["parse_mode"] = "HTML"
    r = requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", data=data, timeout=30)
    print(r.status_code, r.text[:200])
    return r.status_code == 200


def send(text):
    # if Telegram rejects the formatting, send the same text again without it
    if not post(text):
        post(html.unescape(re.sub(r"<[^>]+>", "", text)), html_mode=False)


# ------------------------------------------------------------------ prices
def quote(sym):
    try:
        h = yf.Ticker(sym).history(period="10d", interval="1d").dropna()
        if len(h) < 2:
            return None
        a, b = h.iloc[-1], h.iloc[-2]
        return {"close": a["Close"], "high": a["High"], "low": a["Low"],
                "chg": (a["Close"] / b["Close"] - 1) * 100, "date": h.index[-1].date()}
    except Exception as e:
        print(sym, e)
        return None


def nse_get(path, tries=3, pause=5):
    """NSE blocks GitHub's servers now and then, so try a few times with a fresh session."""
    last = None
    for i in range(tries):
        try:
            s = requests.Session()
            s.get("https://www.nseindia.com", headers=NSE_HDR, timeout=15)
            return s.get("https://www.nseindia.com/api/" + path, headers=NSE_HDR, timeout=15).json()
        except Exception as e:
            last = e
            if i < tries - 1:
                time.sleep(pause)
    raise last


_nse_indices = None


def nse_quote(sym):
    """The official NSE figure for an Indian index; used when Yahoo has not published yesterday yet."""
    global _nse_indices
    try:
        if _nse_indices is None:
            _nse_indices = nse_get("allIndices").get("data", [])
        for r in _nse_indices:
            if r.get("index") == NSE_NAMES[sym]:
                return {"close": float(r["last"]), "high": float(r["high"]), "low": float(r["low"]),
                        "chg": float(r["percentChange"]), "date": None, "source": "NSE"}
    except Exception as e:
        print("nse index", sym, e)
    return None


def prev_session(today):
    """The weekday before `today` (holidays are not known here)."""
    d = today.date() - dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


def index_quote(sym, today):
    q = quote(sym)
    need = prev_session(today)
    if q and q["date"] >= need:
        return q
    n = nse_quote(sym)
    if n:
        return n
    if q:
        q["stale"] = True  # shown with a warning rather than passed off as yesterday's close
    return q


INDICES = ("^NSEI", "^NSEBANK", "^INDIAVIX")


def fresh_indices(today, tries=11, pause=300):
    """Yahoo sometimes publishes yesterday's Indian index data an hour late. Wait for it (up to about
    50 minutes) instead of posting the day before's numbers; after that, post with the warning."""
    for i in range(tries):
        out = {s: index_quote(s, today) for s in INDICES}
        if all(q and not q.get("stale") for q in out.values()) or i == tries - 1:
            return out
        print("Index data is not up to date yet (try %d of %d); waiting %d seconds" % (i + 1, tries, pause))
        time.sleep(pause)


def stale_note(q):
    return f" ⚠ data of {q['date']:%d %b}" if q and q.get("stale") else ""


def line(label, q, nd=2):
    label = html.escape(label, quote=False)
    if not q:
        return f"{label}: n/a"
    chg = round(float(q["chg"]), 2) + 0.0  # + 0.0 turns -0.0 into 0.0
    ic = "⚪" if chg == 0 else "🟢" if chg > 0 else "🔴"
    shown = "0.00%" if chg == 0 else f"{chg:+.2f}%"
    return f"{ic} {label}: {q['close']:,.{nd}f} ({shown}){stale_note(q)}"


def pivots(q):
    p = (q["high"] + q["low"] + q["close"]) / 3
    rng = q["high"] - q["low"]
    return {"S2": p - rng, "S1": 2 * p - q["high"], "P": p,
            "R1": 2 * p - q["low"], "R2": p + rng}


def levels(name, q):
    if not q:
        return f"{name}: n/a"
    v = pivots(q)
    return (f"<b>{name}</b> {q['close']:,.0f} ({q['chg']:+.2f}%){stale_note(q)}\n"
            f"R2 {v['R2']:,.0f} | R1 {v['R1']:,.0f}\n"
            f"Pivot {v['P']:,.0f}\n"
            f"S1 {v['S1']:,.0f} | S2 {v['S2']:,.0f}")


# ------------------------------------------------------- flows and headlines
def fii_dii():
    try:
        d = nse_get("fiidiiTradeReact")
        out = []
        for r in d:
            out.append(f"{r.get('category','')}: net {r.get('netValue','?')} Cr ({r.get('date','')})")
        return "\n".join(out) if out else "n/a"
    except Exception as e:
        print("fii", e)
        return "not available (NSE blocked the request)"


def tidy(title):
    """Feeds sometimes escape their titles twice (S&amp;amp;P, day&amp;#39;s): undo that, then escape once for Telegram."""
    t = title or ""
    t = re.sub(r"(?<=\w)#(\d{2,5});", lambda m: chr(int(m.group(1))), t)  # "day#39;s" lost its ampersand at the source
    for _ in range(3):
        u = html.unescape(t)
        if u == t:
            break
        t = u
    return html.escape(" ".join(t.split()), quote=False)


def news(n=5):
    feeds = ["https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
             "https://www.moneycontrol.com/rss/marketreports.xml"]
    items = []
    for f in feeds:
        try:
            for e in feedparser.parse(f).entries[:3]:
                items.append(f"• {tidy(e.title)}")
        except Exception as e:
            print("feed", e)
    return "\n".join(items[:n]) if items else "n/a"


def build_message(today, nifty, bank, vix, globals_, fii, headlines):
    msg = f"🇮🇳 <b>PRE-MARKET | {today:%a %d %b %Y}</b>\n\n"
    msg += "<b>Yesterday's close</b>\n"
    msg += line("Nifty 50", nifty) + "\n" + line("Bank Nifty", bank) + "\n"
    msg += line("India VIX", vix) + "\n\n"
    msg += "<b>Global cues</b>\n"
    for lab, q, nd in globals_:
        msg += line(lab, q, nd) + "\n"
    msg += "\n<b>FII / DII (previous session)</b>\n" + fii + "\n\n"
    msg += "<b>Key levels (pivot based)</b>\n"
    msg += levels("Nifty", nifty) + "\n\n" + levels("Bank Nifty", bank) + "\n\n"
    msg += "<b>Top news</b>\n" + headlines + "\n\n"
    msg += "<i>Levels are calculated from the previous day's high, low and close. Not advice.</i>"
    return msg


def main():
    if not TOKEN or not CHAT:
        raise SystemExit("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are not set")
    today = dt.datetime.utcnow() + dt.timedelta(hours=5, minutes=30)
    idx = fresh_indices(today)
    nifty, bank, vix = idx["^NSEI"], idx["^NSEBANK"], idx["^INDIAVIX"]
    globals_ = [(lab, quote(sym), nd) for lab, sym, nd in [
        ("S&P 500", "^GSPC", 0), ("Nasdaq", "^IXIC", 0), ("Nikkei", "^N225", 0),
        ("Hang Seng", "^HSI", 0), ("Brent", "BZ=F", 2), ("Gold", "GC=F", 0),
        ("USDINR", "INR=X", 2), ("US10Y", "^TNX", 2), ("DXY", "DX-Y.NYB", 2)]]
    for name, q in (("Nifty", nifty), ("Bank Nifty", bank), ("VIX", vix)):
        if q:
            print(name, "source:", q.get("source", "Yahoo"), "| date:", q.get("date"), "| stale:", bool(q.get("stale")))
    send(build_message(today, nifty, bank, vix, globals_, fii_dii(), news()))


if __name__ == "__main__":
    main()
