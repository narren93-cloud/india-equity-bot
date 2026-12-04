import os, io, re, csv, time, html, datetime as dt
import urllib.parse as up
import numpy as np
import pandas as pd
import requests
import feedparser
import yfinance as yf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

VERSION = "v3.4"
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")

BG, PANEL, PANEL2 = "#0d1117", "#161b22", "#1c232d"
TXT, DIM = "#e6edf3", "#8b949e"
GREEN, RED, AMBER, BLUE = "#3fb950", "#f85149", "#d29922", "#58a6ff"

NSE_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

# Used only if the Nifty 200 list cannot be downloaded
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

MANUAL = {
    "LT": ["l&t", "larsen & toubro", "larsen and toubro"],
    "M&M": ["mahindra & mahindra", "mahindra and mahindra"],
    "SBIN": ["state bank of india", "sbi"],
    "HINDUNILVR": ["hindustan unilever", "hul"],
    "TCS": ["tata consultancy"],
    "INFY": ["infosys"],
    "RELIANCE": ["reliance industries"],
    "BHARTIARTL": ["bharti airtel", "airtel"],
    "KOTAKBANK": ["kotak mahindra bank", "kotak bank"],
    "SUNPHARMA": ["sun pharma", "sun pharmaceutical"],
    "DRREDDY": ["dr reddy", "dr. reddy"],
    "ULTRACEMCO": ["ultratech cement", "ultratech"],
    "BAJAJ-AUTO": ["bajaj auto"],
    "POWERGRID": ["power grid"],
    "HDFCBANK": ["hdfc bank"],
    "ICICIBANK": ["icici bank"],
    "AXISBANK": ["axis bank"],
}


def short(s):
    return SHORT.get(s, str(s)[:14])


def ist_now():
    return dt.datetime.utcnow() + dt.timedelta(hours=5, minutes=30)


def clean(s):
    return re.sub(r"[^\x20-\x7E\u20B9\u2018-\u201D\u2013\u2014]", "", str(s)).strip()


# ------------------------------------------------------------------ data
def from_df(d):
    d.columns = [str(c).strip() for c in d.columns]
    nm = "Company Name" if "Company Name" in d.columns else None
    return {str(r["Symbol"]).strip():
            {"sec": str(r["Industry"]).strip(),
             "name": str(r[nm]).strip() if nm else ""}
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
        r = requests.get(NSE_URL, headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
        u = from_df(pd.read_csv(io.StringIO(r.text)))
        if len(u) > 50:
            return u, "NSE Nifty 200 list"
    except Exception as e:
        print("NSE list download failed:", e)
    u = {}
    for line in FALLBACK.strip().splitlines():
        s, sec = line.split(",")
        u[s.strip()] = {"sec": sec.strip(), "name": ""}
    return u, "built-in fallback list (%d stocks)" % len(u)


def trim(df):
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    df = df.copy()
    df.index = idx.normalize()
    now = ist_now()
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
    up_ = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + up_ / dn)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d["vavg"] = v.rolling(20).mean()
    d["hh20"] = h.rolling(20).max().shift(1)
    d["chg"] = c.pct_change() * 100
    d["chg5"] = (c / c.shift(5) - 1) * 100
    return d


# ------------------------------------------------------- news matching
def name_aliases(sym, name):
    out = set()
    bad_end = re.compile(r"(\b(of|and|&|for|the)|&)$")
    generic2 = {"bank", "finance", "financial", "power", "energy", "steel", "motors", "life",
                "general", "insurance", "oil", "gas", "petroleum", "industries", "international",
                "india", "indian", "national", "limited", "capital", "housing", "technologies"}
    if name:
        n = re.sub(r"\(.*?\)", " ", name.lower())
        n = re.sub(r"[.,]", " ", n)
        n = re.sub(r"\b(limited|ltd|private|pvt)\b", " ", n)
        n = re.sub(r"\s+", " ", n).strip()
        out.add(n)
        m = re.sub(r"\b(industries|industry|corporation|corp|company|co|india|enterprises|enterprise|services)\b", " ", n)
        m = re.sub(r"\s+", " ", m).strip()
        if len(m) >= 6 and not bad_end.search(m):
            out.add(m)
        words = n.split()
        if len(words) >= 3:
            two = " ".join(words[:2])
            if len(two) >= 8 and not bad_end.search(two) and words[1] not in generic2:
                out.add(two)
    return {a for a in out if len(a) >= 4} | set(MANUAL.get(sym, []))



ALLOW5 = {"titan", "trent", "dixon", "bosch", "cipla", "lupin", "dabur"}
REMOVE = ["south indian bank", "central bank of india", "city union bank", "punjab & sind bank",
          "tamilnad mercantile", "waaree renewable", "waaree rtl", "reliance power", "reliance infra", "reliance infrastructure",
          "reliance capital", "reliance communications", "supreme court", "tata motors finance",
          "bajaj housing", "hdfc life"]
ROUNDUP = re.compile(r"(stocks? to (watch|buy)|to watch this week|investors should watch|stocks in news|"
                     r"stocks? in focus|\btop \d+|\b\d+ (stocks|corporate actions|shares)|market wrap|"
                     r"buzzing stocks|stock picks|results today|earnings today|"
                     r"(record dates?|ex[- ]dates?|stocks?|corporate actions?|dividends?)[^.]{0,30}\b(next|this) week\b|"
                     r"\bupcoming (stock )?(split|bonus|dividend|ipo)s?\b)", re.I)
STOP1 = {"reliance", "indian", "bharat", "hindustan", "state", "national", "general",
         "united", "first", "power", "steel", "tata", "bajaj", "mahindra", "hdfc",
         "icici", "adani", "aditya", "jindal", "godrej", "larsen", "life", "kotak",
         "axis", "sun", "punjab", "union", "central", "oil", "gujarat", "mangalore",
         "max", "new", "global", "india", "jsw", "hero", "grasim", "tech"}


def make_matcher(universe):
    alias = {}
    bad = set()
    first = {}
    for sym, u in universe.items():
        w = re.sub(r"[^a-z0-9& ]", " ", (u.get("name") or "").lower()).split()
        if w:
            first.setdefault(w[0], []).append(sym)
    for sym, u in universe.items():
        al = name_aliases(sym, u.get("name", ""))
        w = re.sub(r"[^a-z0-9& ]", " ", (u.get("name") or "").lower()).split()
        if w and w[0] in ALLOW5 and len(first[w[0]]) == 1:
            al.add(w[0])
        for a in al:
            if a in alias and alias[a] != sym:
                bad.add(a)
            alias[a] = sym
    for a in bad:
        alias.pop(a, None)
    name_re = None
    if alias:
        pat = "|".join(re.escape(a) for a in sorted(alias, key=len, reverse=True))
        name_re = re.compile(r"(?<![a-z0-9&])(" + pat + r")(?![a-z0-9&])")
    syms = [s for s in universe if len(s) >= 3]
    sym_re = None
    if syms:
        pat = "|".join(re.escape(s) for s in sorted(syms, key=len, reverse=True))
        sym_re = re.compile(r"(?<![A-Za-z0-9&])(" + pat + r")(?![A-Za-z0-9&])")
    exact, clash = {}, set()
    for sym, u in universe.items():
        k = norm_name(u.get("name", ""))
        if len(k) >= 4:
            if k in exact and exact[k] != sym:
                clash.add(k)
            exact[k] = sym
    for k in clash:
        exact.pop(k, None)
    return {"alias": alias, "name_re": name_re, "sym_re": sym_re, "exact": exact}


def strip_noise(text):
    for ph in REMOVE:
        text = re.sub(re.escape(ph), " " * len(ph), text, flags=re.I)
    return text


def norm_name(n):
    n = re.sub(r"\(.*?\)", " ", (n or "").lower())
    n = re.sub(r"[.,]", " ", n)
    n = re.sub(r"\b(limited|ltd|private|pvt|the)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def match_bse(name, mt):
    """BSE gives the full company name: look it up exactly (before the noise filter, which would
    blank out names such as 'HDFC Life')."""
    return mt["exact"].get(norm_name(name))


def match_all(text, mt):
    """All universe stocks named in the text, as {symbol: position}."""
    text = strip_noise(text)
    found = {}
    if mt["name_re"]:
        for mm in mt["name_re"].finditer(text.lower()):
            found.setdefault(mt["alias"][mm.group(1)], mm.start())
    if mt["sym_re"]:
        for mm in mt["sym_re"].finditer(text):
            found.setdefault(mm.group(1), mm.start())
    return found


def match_stock(text, mt, with_pos=False):
    found = match_all(text, mt)
    if not found or len(found) > 2:
        return (None, -1) if with_pos else None
    s = min(found, key=found.get)
    return (s, found[s]) if with_pos else s


# --------------------------------------------------- news classification
RANK = {"Low": 0, "Medium": 1, "High": 2}
NUMRE = re.compile(r"(\d[\d,]*\.?\d*)\s*(%|per ?cent)")
AMTRE = re.compile(r"(\u20b9|rs\.?|inr)\s*[\d,\.]+|\b[\d,\.]+\s*(crore|cr|lakh crore|billion|million|bn|mn)\b", re.I)

NEG = [
    (r"\b(sebi|ed|cbi|income tax)\b[^.]{0,50}\b(probe|penalty|fine[sd]?|notice|raid|search|bars?|show[- ]cause|order against)\b", "Regulatory"),
    (r"\b(fraud|default(s|ed)?|insolvency|bankruptcy|nclt|raid[s]?|warning letter|import alert|recall[s]?|fire at|shutdown)\b", "Negative event"),
    (r"\b(ceo|cfo|managing director|chairman)\b[^.]{0,40}\b(resigns?|resignation|cessation|quits|steps down)\b|\b(resigns?|resignation|cessation|quits|steps down)\b[^.]{0,40}\b(ceo|cfo|managing director|chairman)\b", "Top exit"),
    (r"\b(downgrad\w*|cuts? (target|rating)|target (price )?cut|sell rating|underperform|underweight)\b", "Downgrade"),
    (r"\b(net )?(profit|pat|earnings|income|revenue|ebitda|sales)\b[^.]{0,40}\b(falls?|fell|drops?|dropped|declines?|declined|slumps?|slumped|plunges?|plunged|dips?|dipped|down|decreases?|shrinks?|misses)\b", "Weak results"),
    (r"\b(net loss|loss widens|reports? loss|posts? loss|swings? to (a )?loss)\b", "Weak results"),
    # only real pledge events: "release/revocation of pledge" is not bad news, "pledges Rs 100 crore" is a donation
    (r"\b(invocation|invoked?|invoking)\b[^.]{0,30}\bpledg\w*|\bpledg\w*[^.]{0,30}\b(invoked|invocation)\b|\bcreation of (a )?pledge\b|\bpledg(e|ed|es|ing) (of )?(equity |promoter )?shares\b", "Promoter pledge"),
    (r"\b(cancel\w*|terminat\w*|scrapp?ed|revok\w*)\b[^.]{0,40}\b(orders?|contracts?|licen[cs]es?)\b|\b(orders?|contracts?|licen[cs]es?)\b[^.]{0,40}\b(cancel\w*|terminat\w*|scrapp?ed|revok\w*)\b", "Order cancelled"),
    (r"\b(epfo|pf|gst|customs|cci|nclt|tax|rbi|sebi)\b[^.]{0,40}\b(orders?|notices?|demands?|penalty|fine[sd]?|violations?)\b|\b(orders?|demands?|notices?)\b[^.]{0,30}\b(penalty|violations?|fine|dues|recovery|show[- ]cause)\b", "Regulatory"),
]
POS = [
    (r"bagging/receiving of orders", "Order"),
    (r"\b(stock split|share split|sub[- ]?division|split of (equity )?shares?)\b", "Split"),
    (r"\bbonus (issue|shares?)\b", "Bonus"),
    (r"\bbuy[- ]?back\b", "Buyback"),
    (r"\b(bags?|bagged|bagging|wins?|won|secures?|secured|receives?|received|receiving|receipt of|lands?|gets?|awarded|clinches?|inks?|signs?)\b[^.]{0,70}\b(orders?|contracts?|projects?|loa|loi|letter of (award|acceptance|intent)|work order)\b", "Order"),
    (r"\b(net profit|profit after tax|pat|net income|profit|revenue|ebitda|earnings|sales)\b[^.]{0,40}\b(rises?|rose|jumps?|jumped|surges?|surged|soars?|climbs?|grows?|grew|up|doubles?|spikes?|zooms?|increases?|beats?)\b|\bbeats? (estimates|expectations)\b|\brecord (profit|revenue|sales|quarterly)\b", "Results"),
    (r"\b(declares?|announces?|recommends?|approves?|payout)\b[^.]{0,40}\bdividend\b|\bdividend\b[^.]{0,40}\b(record date|per (equity )?share|rs\.?|\u20b9)", "Dividend"),
    (r"\b(upgrade[sd]?|raises? target|target (price )?(raised|hiked)|initiates? coverage|outperform|overweight|buy rating|retain buy|maintains buy)\b", "Upgrade"),
    (r"\b(usfda|fda|dcgi|cdsco)\b[^.]{0,40}\b(approv\w*|nod|clearance)\b|\b(gets?|receives?) (approval|nod)\b", "Approval"),
    (r"\bpromoters? (buys?|acquires?|increases? stake|picks? up)\b", "Promoter buy"),
    (r"\b(capacity expansion|expansion|capex|new plant|commissions?|commissioned|acquires?|acquisition|joint venture|invests?)\b", "Expansion"),
]
NEG_C = [(re.compile(a), b) for a, b in NEG]
POS_C = [(re.compile(a), b) for a, b in POS]
BASE = {"Split": "High", "Bonus": "High", "Buyback": "High", "Dividend": "Medium",
        "Upgrade": "Medium", "Approval": "Medium", "Promoter buy": "Medium",
        "Expansion": "Medium"}


USD_INR = 88.0        # rough rate, only used to bucket order sizes
ORDER_HIGH_CR = 500   # Rs crore: orders at or above this are "High"
ORDER_MED_CR = 100    # at or above this "Medium", below it "Low"

# Boilerplate that merely mentions regulators or contains trigger words; blanked out before matching
BOILER = re.compile(
    r"sebi\s*\([^)]*\)(\s*regulations?)?(,?\s*\d{4})?"
    r"|sebi\s+(lodr|listing)\b[a-z ]{0,30}"
    r"|regulations?\s*\d+[a-z]?(\(\d+\))?(\([a-z]\))?"
    r"|notice\s+of\s+(the\s+)?(\d+\w*\s+)?(annual general meeting|extra[- ]?ordinary general meeting|agm|egm|postal ballot|board meeting|record date|book closure)"
    r"|newspaper (publication|advertisement)s?"
    r"|trading window"
    r"|profit[- ]?(booking|taking)", re.I)
# Words that turn an apparent win/approval into the opposite or into a rumour
NEGATE = re.compile(r"\b(fails? to|failed to|unable to|loses?|lost|denies|denied|rejects?|rejected|"
                    r"cancel\w*|terminat\w*|scrapp?ed|rumou?rs?|reports? of|clarif\w*)\b")
RES_RX = next(rx for rx, ty in POS_C if ty == "Results")
INR_AMT = re.compile(r"(?<![a-z])(?:\u20b9|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*"
                     r"(lakh crore|crore|cr|lakh|lac|million|mn|billion|bn)?(?![a-z])")
CR_AMT = re.compile(r"(?<![\d.,])([\d,]+(?:\.\d+)?)\s*(lakh crore|crore|cr)(?![a-z])")
USD_AMT = re.compile(r"(?:\$|us\$|usd)\s*([\d,]+(?:\.\d+)?)\s*(million|mn|billion|bn)(?![a-z])")


def _num(x):
    try:
        return float(x.replace(",", ""))
    except ValueError:
        return None


def amount_cr(t):
    """Largest money amount in the lower-case text, in Rs crore. None if nothing readable."""
    vals = []
    for mm in INR_AMT.finditer(t):
        n, u = _num(mm.group(1)), mm.group(2)
        k = {"lakh crore": 100000.0, "crore": 1.0, "cr": 1.0, "lakh": 0.01, "lac": 0.01,
             "million": 0.1, "mn": 0.1, "billion": 100.0, "bn": 100.0}.get(u)
        if n is not None and k is not None:
            vals.append(n * k)
    for mm in CR_AMT.finditer(t):
        n = _num(mm.group(1))
        if n is not None:
            vals.append(n * (100000.0 if mm.group(2) == "lakh crore" else 1.0))
    for mm in USD_AMT.finditer(t):
        n = _num(mm.group(1))
        if n is not None:
            vals.append(n * (1000.0 if mm.group(2) in ("billion", "bn") else 1.0) * USD_INR / 10.0)
    return max(vals) if vals else None


def classify(text, src):
    """Returns (direction, type, strength, trigger_position) or None."""
    t = text.lower()
    if "action(s) taken or orders passed" in t:
        return None  # generic NSE category, direction unknown
    tp = re.sub(r"(?<=\d)\.(?=\d)", "_", t)  # keep decimals like 1.25 from ending a sentence
    tp = BOILER.sub(lambda mm: " " * len(mm.group(0)), tp)  # same length, so positions still line up with t
    neg = nm = pos = pm = None
    for rx, ty in NEG_C:
        mm = rx.search(tp)
        if mm:
            neg, nm = ty, mm
            break
    for rx, ty in POS_C:
        mm = rx.search(tp)
        if mm:
            pos, pm = ty, mm
            break
    if neg and pos == "Results" and neg == "Weak results":
        return None  # mixed results headline
    if neg:
        return "neg", neg, "Medium", nm.start()
    if not pos:
        return None
    if pos != "Results" and NEGATE.search(tp, max(0, pm.start() - 40), pm.end()):
        return None  # "fails to win", "denies", "reports of" ...
    pct = [float(mm.group(1).replace(",", "")) for mm in NUMRE.finditer(t)]
    has_amt = bool(AMTRE.search(t))
    if pos == "Order":
        cr = amount_cr(t)
        if cr is None:
            s = "Medium"
        else:
            s = "High" if cr >= ORDER_HIGH_CR else "Medium" if cr >= ORDER_MED_CR else "Low"
    elif pos == "Results":
        near = []  # growth figure that follows each profit/revenue phrase, not any % in the text
        for mm in RES_RX.finditer(tp):
            n = NUMRE.search(t, mm.end(), mm.end() + 60)
            if n:
                near.append(float(n.group(1).replace(",", "")))
        g = max(near) if near else (max(pct) if pct else 0)
        s = "High" if g >= 20 else "Medium" if g >= 10 else "Low"
    elif pos == "Expansion":
        s = "Medium" if has_amt else "Low"
    else:
        s = BASE[pos]
    if src == "News":
        cap = "Medium" if (has_amt or pct or pos in ("Split", "Bonus", "Buyback")) else "Low"
        s = s if RANK[s] <= RANK[cap] else cap
    return "pos", pos, s, pm.start()


QTR = re.compile(r"\bq([1-4])\s*[-']?\s*fy\s*[-']?\s*(\d{2,4})", re.I)


def latest_quarter(d):
    best_ = None
    for y in (d.year - 1, d.year):
        for m, q in ((3, 4), (6, 1), (9, 2), (12, 3)):
            end = dt.datetime(y, m, 30 if m in (6, 9) else 31)
            fy = (y if m <= 3 else y + 1) % 100
            if end <= d - dt.timedelta(days=10):
                key = fy * 4 + q
                best_ = key if best_ is None else max(best_, key)
    return best_


def stale_quarter(text, now):
    m = QTR.search(text)
    if not m:
        return False
    fy = int(m.group(2)) % 100
    return fy * 4 + int(m.group(1)) < latest_quarter(now)


# ----------------------------------------------------------- fetchers
def fetch_nse(days=6, tries=3, pause=5):
    items = []
    for attempt in range(tries):
        try:
            hdr = {"User-Agent": UA, "Accept": "application/json,*/*",
                   "Accept-Language": "en-US,en;q=0.9",
                   "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements"}
            s = requests.Session()
            s.get("https://www.nseindia.com", headers=hdr, timeout=15)
            to = ist_now()
            fr = to - dt.timedelta(days=days)
            url = ("https://www.nseindia.com/api/corporate-announcements?index=equities"
                   "&from_date=%s&to_date=%s" % (fr.strftime("%d-%m-%Y"), to.strftime("%d-%m-%Y")))
            data = s.get(url, headers=hdr, timeout=30).json()
            if isinstance(data, dict):
                data = data.get("data", [])
            for r in data:
                try:
                    when = dt.datetime.strptime(r.get("an_dt", "")[:20].strip(), "%d-%b-%Y %H:%M:%S")
                except Exception:
                    when = ist_now()
                text = clean("%s. %s" % (r.get("desc", ""), r.get("attchmntText", "")))
                items.append(dict(sym=str(r.get("symbol", "")).strip(), text=text,
                                  src="NSE", when=when, link=""))
            if items:
                break
        except Exception as e:
            print("NSE announcements failed (try %d of %d):" % (attempt + 1, tries), str(e)[:150])
        if attempt < tries - 1:
            time.sleep(pause)
    print("NSE announcements:", len(items))
    return items


def fetch_bse(days=6):
    items = []
    try:
        hdr = {"User-Agent": UA, "Referer": "https://www.bseindia.com/",
               "Origin": "https://www.bseindia.com", "Accept": "application/json,*/*"}
        to = ist_now()
        fr = to - dt.timedelta(days=days)
        for page in range(1, 4):
            params = {"pageno": page, "strCat": "-1", "strPrevDate": fr.strftime("%Y%m%d"),
                      "strScrip": "", "strSearch": "P", "strToDate": to.strftime("%Y%m%d"),
                      "strType": "C", "subcategory": "-1"}
            r = requests.get("https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w",
                             params=params, headers=hdr, timeout=30)
            rows = r.json().get("Table", [])
            if not rows:
                break
            for x in rows:
                try:
                    when = dt.datetime.fromisoformat(str(x.get("NEWS_DT", ""))[:19])
                except Exception:
                    when = ist_now()
                text = clean("%s. %s. %s" % (x.get("SLONGNAME", ""), x.get("CATEGORYNAME", ""),
                                             x.get("HEADLINE") or x.get("NEWSSUB") or ""))
                items.append(dict(sym=None, name=clean(x.get("SLONGNAME", "")), text=text,
                                  src="BSE", when=when, link=""))
    except Exception as e:
        print("BSE announcements failed:", str(e)[:150])
    print("BSE announcements:", len(items))
    return items


NEWS_QUERIES = [
    "bags order worth crore", "wins order crore company", "secures contract worth crore",
    "net profit rises quarter results", "profit jumps Q2 results", "stock split record date",
    "bonus issue record date", "interim dividend record date", "buyback board approves",
    "target price raised upgrade buy", "capacity expansion capex announces",
    "USFDA approval receives", "net profit falls quarter", "SEBI order penalty company",
    "downgrade cuts target price",
]


def strip_publisher(title, pub):
    """Google News titles end with ' - Publisher'; drop exactly that so a publisher name is never
    mistaken for a company."""
    suf = " - " + pub
    return title[:-len(suf)].rstrip() if pub and title.endswith(suf) else title


def fetch_news():
    items, status, blocked_in_a_row = [], {}, 0
    hdr = {"User-Agent": UA, "Accept": "application/rss+xml,application/xml,text/xml,*/*",
           "Accept-Language": "en-IN,en;q=0.9"}
    for q in NEWS_QUERIES:
        try:
            url = ("https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en"
                   % up.quote(q + " when:5d"))
            r = None
            for attempt in range(3):
                r = requests.get(url, headers=hdr, timeout=20)
                if r.status_code not in (429, 503):
                    break
                time.sleep(5 * (attempt + 1))
            status[r.status_code] = status.get(r.status_code, 0) + 1
            if r.status_code != 200:
                blocked_in_a_row += 1
                if blocked_in_a_row >= 3:
                    print("Google News keeps refusing; skipping the remaining queries")
                    break
                continue
            blocked_in_a_row = 0
            feed = feedparser.parse(r.content)
            for e in feed.entries[:40]:
                tp = e.get("published_parsed")
                when = (dt.datetime(*tp[:6]) + dt.timedelta(hours=5, minutes=30)) if tp else ist_now()
                pub = clean((e.get("source") or {}).get("title", ""))
                items.append(dict(sym=None, text=strip_publisher(clean(e.get("title", "")), pub), src="News",
                                  when=when, link=e.get("link", "")))
        except Exception as e:
            status["error"] = status.get("error", 0) + 1
            print("news query failed:", q, str(e)[:100])
    print("News HTTP statuses:", status)
    print("News headlines:", len(items))
    return items


NEWS_WAITS = 3     # when NSE and Google News both answer nothing, wait and try again this many times
NEWS_WAIT = 300    # seconds between those tries


def fetch_all():
    raw = fetch_nse() + fetch_bse() + fetch_news()
    for n in range(NEWS_WAITS):
        if any(r["src"] in ("NSE", "News") for r in raw):
            break
        print("No NSE announcements and no news; waiting %d seconds, then trying again (%d of %d)"
              % (NEWS_WAIT, n + 1, NEWS_WAITS))
        time.sleep(NEWS_WAIT)
        raw = fetch_nse() + fetch_bse() + fetch_news()
    return raw


ORDER_VERB = re.compile(r"\b(bags?|bagged|bagging|wins?|won|secures?|secured|receives?|received|lands?|gets?|awarded|clinches?|inks?|signs?)\b")


def tag_items(raw, mt, universe):
    groups = {}
    now = ist_now()
    for it in raw:
        found = {}
        if it["src"] == "NSE":
            sym = it["sym"] if it["sym"] in universe else None
        elif it["src"] == "BSE":
            sym = match_bse(it.get("name", ""), mt) or match_stock(it.get("name", ""), mt)
        else:
            if ROUNDUP.search(it["text"]) or "?" in it["text"]:  # a question is speculation, not news
                continue
            found = match_all(it["text"], mt)
            if not found or len(found) > 2:
                continue
            sym = min(found, key=found.get)
        if not sym:
            continue
        c = classify(it["text"], it["src"])
        if not c:
            continue
        direction, ty, st, trig = c
        if found and len(found) == 2 and ty in ("Upgrade", "Downgrade"):
            # "HSBC downgrades Tata Steel": a stock right after the rating verb is the one rated; otherwise the
            # first stock named is the subject ("Tata Steel's deal prompts HSBC to downgrade")
            after = {k: v for k, v in found.items() if 0 < v - trig <= 30}
            sym = min(after, key=after.get) if after else min(found, key=found.get)
        elif found and (len(found) == 2 or (ty == "Order" and direction == "pos")):
            # the stock named just before the trigger phrase is the subject of the news
            before = {k: v for k, v in found.items() if v <= trig}
            if before:
                sym = max(before, key=before.get)
            elif ty == "Order" and direction == "pos":
                continue  # the stock only appears after the verb: it is the customer, not the winner
        if ty == "Results" and stale_quarter(it["text"], now):
            continue
        tl = it["text"].lower()
        reminder = (ty in ("Split", "Bonus", "Dividend") and (
            (it["src"] in ("NSE", "BSE") and bool(re.match(r"\s*record date", tl)))
            or bool(re.search(r"\b(sets?|fix(es|ed)?)\b[^.]{0,40}record date|record dates? (on|is|for)\b|record date[^.]{0,30}\bnears?\b|in focus as record date", tl))))
        if reminder and RANK[st] > RANK["Medium"]:
            st = "Medium"
        rec = dict(sym=sym, dir=direction, type=ty, strength=st, text=it["text"],
                   src=it["src"], when=it["when"], link=it["link"], reminder=reminder)
        groups.setdefault((sym, direction, ty), []).append(rec)
    out, order = [], {"NSE": 0, "BSE": 1, "News": 2}
    for recs in groups.values():
        top = dict(max(recs, key=lambda r: (RANK[r["strength"]], r["when"])))
        top["src"] = "+".join(sorted({r["src"] for r in recs}, key=lambda x: order.get(x, 9)))  # e.g. NSE+News
        if not top["link"]:
            top["link"] = next((r["link"] for r in recs if r["link"]), "")
        top["n"] = len(recs)
        out.append(top)
    return out


# ------------------------------------------------------------- levels
def intraday_levels(x):
    entry = x.h * 1.001
    risk = 0.5 * x.atr
    return entry, entry - risk, entry + 2 * risk


def check_intraday(x):
    rng = x.h - x.l
    if rng <= 0 or x.vavg <= 0:
        return None
    pos = (x.c - x.l) / rng
    volx = x.v / x.vavg
    if x.chg >= 1.0 and volx >= 1.5 and pos >= 0.75 and x.c > x.sma20:
        return "Vol %.1fx | %+.1f%% | closed near high" % (volx, x.chg), volx + x.chg * 0.5 + pos
    return None


def swing_levels(d, x):
    entry = x.h * 1.001
    swing_low = d["l"].iloc[-5:].min()
    sl = max(swing_low, entry - 2 * x.atr)
    if sl >= entry * 0.995:
        sl = entry - 1.5 * x.atr
    risk = entry - sl
    if risk <= 0 or risk / entry > 0.06:
        return None
    return entry, sl, entry + 2 * risk, entry + 3 * risk


def check_swing(x):
    if x.vavg <= 0 or pd.isna(x.hh20):
        return None
    volx = x.v / x.vavg
    ok = (x.c > x.sma20 > x.sma50 and 50 <= x.rsi <= 70
          and x.c <= 1.08 * x.sma20 and x.c >= 0.97 * x.hh20 and volx >= 1.0)
    if ok:
        return "RSI %d | trend up | near 20d high" % x.rsi, (x.c / x.hh20) + 0.3 * volx
    return None


def index_row(name, df):
    d = enrich(df)
    x = d.iloc[-1]
    return dict(name=name, close=x.c, chg=x.chg, chg5=x.chg5, sma20=x.sma20,
                sma50=x.sma50, date=d.index[-1])


# ------------------------------------------------------------ build
def best(items, cutoff, trade=True):
    c = [i for i in items if i["when"] >= cutoff and i["strength"] in ("High", "Medium")
         and not (trade and i["type"] == "Dividend")]
    if not c:
        return None
    return sorted(c, key=lambda i: (-RANK[i["strength"]], -i["when"].timestamp()))[0]


def trig_text(it):
    return "%s | %s: %s" % (it["type"], it["strength"], it["text"][:62])


def build(universe, data, idx, items, last_date, skip_intraday=(), skip_swing=()):
    cut_fresh = pd.Timestamp(last_date).to_pydatetime() + dt.timedelta(hours=9)
    cut_swing = pd.Timestamp(last_date).to_pydatetime() - dt.timedelta(days=4)
    pos, neg = {}, {}
    for it in items:
        if it["when"] < cut_swing:
            continue
        (pos if it["dir"] == "pos" else neg).setdefault(it["sym"], []).append(it)

    nifty = idx.get("Nifty 50")
    vix = idx.get("India VIX")
    n_chg = nifty["chg"] if nifty else 0
    n_chg5 = nifty["chg5"] if nifty else 0

    rows, stocks = [], []
    for sym, u in universe.items():
        df = data.get(sym + ".NS")
        if df is None:
            continue
        d = enrich(df).dropna(subset=["sma50", "atr", "rsi"])
        if len(d) < 30:
            continue
        x = d.iloc[-1]
        rows.append((short(u["sec"]), x.chg, x.chg5))
        stocks.append((sym, short(u["sec"]), d, x))
    sectors = (pd.DataFrame(rows, columns=["sec", "chg", "chg5"])
               .groupby("sec").agg(chg=("chg", "mean"), chg5=("chg5", "mean"), n=("chg", "size")))
    sectors = sectors[sectors["n"] >= 2].sort_values("chg", ascending=False)

    news_count = {}
    for sym, its in pos.items():
        u = universe.get(sym)
        if u and any(i["strength"] in ("High", "Medium") for i in its):
            s = short(u["sec"])
            news_count[s] = news_count.get(s, 0) + 1
    sectors["news"] = [news_count.get(s, 0) for s in sectors.index]

    bias, bcol = "NEUTRAL", AMBER
    if nifty:
        if nifty["close"] > nifty["sma20"] and nifty["close"] > nifty["sma50"]:
            bias, bcol = "BULLISH", GREEN
        elif nifty["close"] < nifty["sma20"] and nifty["close"] < nifty["sma50"]:
            bias, bcol = "WEAK", RED
    sub = "Last day %+.2f%%" % n_chg if nifty else ""
    if vix and vix["close"] >= 20:
        sub += " | HI VIX"

    intraday, swing, avoid = [], [], []
    for sym, sec, d, x in stocks:
        if sym in neg:
            n = sorted(neg[sym], key=lambda i: -i["when"].timestamp())[0]
            avoid.append((sym, n["type"], n["text"], n["when"]))
            continue
        sc, sc5 = sectors["chg"].get(sec), sectors["chg5"].get(sec)
        s_ok = sc is not None and sc >= n_chg
        s5_ok = sc5 is not None and sc5 >= n_chg5
        pf = best([i for i in pos.get(sym, []) if not i.get("reminder")], cut_fresh)
        ps = best(pos.get(sym, []), cut_swing)

        # ---- intraday (skip stocks that already ran more than 5%)
        if x.chg <= 5 and sym not in skip_intraday:
            ti = check_intraday(x)
            trend = x.c > x.sma50 and x.chg5 > -5
            comps = (1 if pf else 0) + (1 if ti else 0) + (1 if s_ok else 0)
            if comps >= 2 and (ti or (pf and trend)):
                e, sl, t1 = intraday_levels(x)
                intraday.append(dict(
                    sym=sym, sec=sec, entry=e, sl=sl, t1=t1, t2=None,
                    conv="A" if comps == 3 else "B",
                    trig=trig_text(pf) if pf else "No fresh news | technical + sector",
                    why=ti[0] if ti else "Trend up | RSI %d" % x.rsi,
                    score=comps * 10 + (RANK[pf["strength"]] * 3 if pf else 0) + (ti[1] if ti else 0)))

        # ---- swing
        ts = check_swing(x)
        trend2 = x.c > x.sma20 > x.sma50 and 45 <= x.rsi <= 72 and x.c <= 1.10 * x.sma20
        comps = (1 if ps else 0) + (1 if ts else 0) + (1 if s5_ok else 0)
        if comps >= 2 and (ts or (ps and trend2)) and x.chg <= 6 and sym not in skip_swing:
            lv = swing_levels(d, x)
            if lv:
                e, sl, t1, t2 = lv
                swing.append(dict(
                    sym=sym, sec=sec, entry=e, sl=sl, t1=t1, t2=t2,
                    conv="A" if comps == 3 else "B",
                    trig=trig_text(ps) if ps else "No fresh news | technical + sector",
                    why=ts[0] if ts else "Trend up | RSI %d" % x.rsi,
                    score=comps * 10 + (RANK[ps["strength"]] * 3 if ps else 0) + (ts[1] if ts else 0)))

    cap_i = 3 if bias == "WEAK" else 5
    intraday = sorted(intraday, key=lambda r: -r["score"])[:cap_i]
    swing = sorted(swing, key=lambda r: -r["score"])[:5]

    newsrows = []
    for sym, its in pos.items():
        u = universe.get(sym)
        if not u or sym in neg:
            continue
        b = best(its, cut_swing, trade=False)
        if b:
            newsrows.append(dict(sym=sym, sec=short(u["sec"]), **{k: b[k] for k in ("type", "strength", "text", "when", "src", "link")}))
    newsrows = sorted(newsrows, key=lambda r: (-RANK[r["strength"]], -r["when"].timestamp()))[:10]
    return dict(intraday=intraday, swing=swing, sectors=sectors, idx=idx, bias=bias,
                bsub=sub, bcol=bcol, news=newsrows, avoid=avoid[:10], n=len(rows),
                n_items=len(items))


# ------------------------------------------------------------- dashboard
def fp(x):
    return "{:,.0f}".format(x) if x >= 1000 else "{:,.2f}".format(x)


def block_h(n, row):
    return 28 + 32 + max(n, 1) * row + 24


def draw(p, date_txt):
    W = 1080
    sec = p["sectors"]
    ns = min(len(sec), 12)
    H = (270 + 30 * ns + 20 + block_h(len(p["intraday"]), 56) + block_h(len(p["swing"]), 56)
         + block_h(len(p["news"]), 42) + 90 + 70)
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    def T(x, y, s, size=12, color=TXT, weight="normal", ha="left"):
        ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, ha=ha, va="center")

    def R(x, y, w, h, color):
        ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor="none"))

    R(0, 0, W, 80, PANEL)
    T(30, 40, "NSE EQUITY DASHBOARD", 22, TXT, "bold")
    T(W - 30, 30, date_txt, 12, DIM, ha="right")
    T(W - 30, 54, "Nifty 200 | technicals + news + sector | " + VERSION, 11, DIM, ha="right")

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
    cards.append(("Market bias", p["bias"], p["bsub"], p["bcol"]))
    cw = (W - 60 - 3 * 12) / 4
    for k, (a, b, c, col) in enumerate(cards):
        x0 = 30 + k * (cw + 12)
        R(x0, y, cw, 100, PANEL)
        T(x0 + 14, y + 22, a, 11, DIM)
        T(x0 + 14, y + 55, b, 20, TXT, "bold")
        T(x0 + 14, y + 82, c, 12, col, "bold")

    y = 240
    T(30, y, "SECTOR STRENGTH  (avg of Nifty 200 stocks, last session)", 12, BLUE, "bold")
    y += 30
    cx, scale = 600, 190
    mx = max(float(sec["chg"].abs().max()), 0.5) if ns else 1
    for nm, r in list(sec.iterrows())[:ns]:
        T(30, y + 12, nm, 12)
        if r["news"]:
            T(185, y + 12, "%d news" % r["news"], 10, AMBER, "bold")
        w = r["chg"] / mx * scale
        col = GREEN if r["chg"] >= 0 else RED
        R(cx if w >= 0 else cx + w, y + 3, abs(w), 18, col)
        T(W - 30, y + 12, "%+.2f%%   5d %+.1f%%" % (r["chg"], r["chg5"]), 12, col, "bold", "right")
        y += 30
    y += 20

    def conv_badge(x, y, c):
        R(x, y, 30, 24, GREEN if c == "A" else AMBER)
        T(x + 15, y + 12, c, 12, BG, "bold", "center")

    def trade_table(title, rows, y, two_targets):
        T(30, y, title, 12, BLUE, "bold")
        y += 28
        R(20, y, W - 40, 28, PANEL2)
        for name, x, ha in [("STOCK", 36, "left"), ("TRIGGER / WHY", 190, "left"), ("ENTRY", 705, "right"),
                            ("SL", 795, "right"), ("T1", 885, "right"), ("T2", 970, "right"), ("CONV", 1015, "center")]:
            if name == "T2" and not two_targets:
                continue
            T(x, y + 14, name, 10, DIM, "bold", ha)
        y += 32
        if not rows:
            R(20, y, W - 40, 44, PANEL)
            T(36, y + 22, "No stock met the rules today", 12, DIM)
            return y + 56 + 24 - 12
        for k, r in enumerate(rows):
            R(20, y, W - 40, 52, PANEL if k % 2 == 0 else PANEL2)
            T(36, y + 18, r["sym"], 13, TXT, "bold")
            T(36, y + 38, r["sec"], 10, DIM)
            T(190, y + 18, r["trig"][:56], 10, TXT)
            T(190, y + 38, r["why"], 9, DIM)
            T(705, y + 26, fp(r["entry"]), 12, TXT, "bold", "right")
            T(795, y + 26, fp(r["sl"]), 12, RED, "bold", "right")
            T(885, y + 26, fp(r["t1"]), 12, GREEN, "bold", "right")
            if r["t2"]:
                T(970, y + 26, fp(r["t2"]), 12, GREEN, "bold", "right")
            conv_badge(1000, y + 14, r["conv"])
            y += 56
        return y + 24

    y = trade_table("INTRADAY WATCHLIST  (buy above entry)", p["intraday"], y, False)
    y = trade_table("SWING WATCHLIST  (3 to 15 days)", p["swing"], y, True)

    T(30, y, "POSITIVE NEWS & CORPORATE ACTIONS  (Nifty 200, since last session)", 12, BLUE, "bold")
    y += 28
    R(20, y, W - 40, 28, PANEL2)
    for name, x in [("STOCK", 36), ("TYPE", 190), ("STRENGTH", 300), ("HEADLINE", 400)]:
        T(x, y + 14, name, 10, DIM, "bold")
    y += 32
    if not p["news"]:
        R(20, y, W - 40, 40, PANEL)
        T(36, y + 20, "No positive triggers found (news sources may be unavailable)", 12, DIM)
        y += 42
    for k, r in enumerate(p["news"]):
        R(20, y, W - 40, 38, PANEL if k % 2 == 0 else PANEL2)
        T(36, y + 14, r["sym"], 12, TXT, "bold")
        T(36, y + 29, r["sec"], 9, DIM)
        T(190, y + 19, r["type"], 11, TXT)
        T(300, y + 19, r["strength"], 11, GREEN if r["strength"] == "High" else AMBER, "bold")
        T(400, y + 19, r["text"][:78], 10, DIM)
        y += 42
    y += 24

    T(30, y + 6, "AVOID (negative news):", 11, RED, "bold")
    av = ", ".join("%s (%s)" % a[:2] for a in p["avoid"]) or "none found"
    T(250, y + 6, av[:82], 10, DIM)
    if len(av) > 82:
        T(250, y + 22, av[82:164], 10, DIM)
    T(30, y + 40, "Levels use daily ATR and the previous day's high/low. Conviction A = news + chart + sector agree; "
      "B = two of three.", 9, DIM)
    T(30, y + 58, "A filter to save time, not a recommendation. Confirm in the market. Not investment advice.", 9, DIM)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return buf


def caption(p, date_txt, notes=()):
    L = ["Nifty 200 screen | " + date_txt,
         "Market: %s%s" % (p["bias"], " (%s)" % p["bsub"] if p["bsub"] else "")]
    if len(p["sectors"]):
        top = p["sectors"].head(3)
        L.append("Top sectors: " + ", ".join("%s %+.1f%%" % (i, r["chg"]) for i, r in top.iterrows()))
    L.append("Intraday: " + (", ".join("%s (%s)" % (r["sym"], r["conv"]) for r in p["intraday"]) or "none"))
    L.append("Swing: " + (", ".join("%s (%s)" % (r["sym"], r["conv"]) for r in p["swing"]) or "none"))
    L += list(notes)
    return "\n".join(L)[:1000]


def news_message(p):
    """Returns a list of Telegram HTML messages, each cut only between whole lines."""
    L = []
    if p["news"]:
        L.append("<b>Positive triggers</b>")
        for r in p["news"]:
            t = html.escape(r["text"][:140])
            if r["link"]:
                t = '<a href="%s">%s</a>' % (html.escape(r["link"], quote=True), t)
            L.append("\u2022 <b>%s</b> [%s | %s | %s | %s] %s" % (
                r["sym"], r["type"], r["strength"], r["src"], r["when"].strftime("%d %b"), t))
    if p["avoid"]:
        L.append("")
        L.append("<b>Avoid (check the headline):</b>")
        for a in p["avoid"]:
            L.append("\u2022 <b>%s</b> [%s | %s] %s" % (a[0], a[1], a[3].strftime("%d %b"), html.escape(a[2][:110])))
    msgs, cur = [], ""
    for line in L:
        if cur and len(cur) + len(line) + 1 > 3500:
            msgs.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        msgs.append(cur)
    return msgs


# ------------------------------------------------------------- trade log
TRADE_LOG = os.environ.get("EQUITY_TRADE_LOG", "equity_trade_log.csv")
INTRADAY_COOLDOWN_DAYS = 3   # a stock picked for intraday within this many calendar days is not listed again
SWING_TRIGGER_SESSIONS = 5   # a swing entry must trigger within this many sessions, or it expires
SWING_MAX_HOLD = 15          # sessions to hold after entry; then closed at that day's close
MAX_GAP_RISK = 1.0           # a stock that opens more than this many risks above the entry is not chased
LOG_COLS = ["id", "pick_date", "kind", "sym", "sec", "conv", "trig", "entry", "sl", "t1", "t2",
            "ref_close", "status", "fill_date", "fill", "exit_date", "exit", "result", "r",
            "t1_hit", "held", "last_date", "last_close"]
NUM_COLS = ("entry", "sl", "t1", "t2", "ref_close", "fill", "exit", "r", "last_close")


def load_log(path=None):
    path = path or TRADE_LOG
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for c in LOG_COLS:
                if r.get(c) == "":
                    r[c] = None
            for c in NUM_COLS:
                r[c] = float(r[c]) if r.get(c) not in (None, "") else None
            r["held"] = int(float(r["held"])) if r.get("held") not in (None, "") else 0
            r["t1_hit"] = r.get("t1_hit") == "1"
            rows.append(r)
    return rows


def save_log(rows, path=None):
    path = path or TRADE_LOG
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LOG_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            o = {}
            for c in LOG_COLS:
                v = r.get(c)
                o[c] = "" if v is None else ("1" if v is True else "0" if v is False else v)
            w.writerow(o)
    os.replace(tmp, path)


def _px(x, k):
    return None if x is None else round(x / k, 2)


def simulate(tr, bars, k=1.0):
    """Walk the completed sessions after the pick date and work out what happened to one trade.

    Assumptions (daily bars cannot show the order of events inside a day):
    - entry is a buy-stop: filled at the entry price, or at the open if the stock gaps above it;
      a gap of more than MAX_GAP_RISK risks above the entry (or past the target) is skipped as NOFILL;
    - if the stop and the target are both inside one bar, the stop is assumed to come first;
    - on the day the entry triggers after opening below it, the day's low is assumed to have come
      before the fill, so only a close at or under the stop counts as stopped out that day;
    - intraday trades are over after the first session (target, stop, or the close);
    - swing trades end at the final target (T2), the stop, or after SWING_MAX_HOLD sessions.
    Levels are scaled by k so that split-adjusted price history still lines up; prices that are
    returned are converted back to the scale the pick was made in.
    Returns the fields to update on the log row."""
    entry, sl, t1 = tr["entry"] * k, tr["sl"] * k, tr["t1"] * k
    t2 = tr["t2"] * k if tr.get("t2") else None
    intraday = tr["kind"] == "intraday"
    final = t1 if intraday else t2
    risk = entry - sl
    window = 1 if intraday else SWING_TRIGGER_SESSIONS
    filled, fill, fill_day, held, t1_hit, n = False, None, None, 0, False, 0
    day, c = None, None

    def done(result, exit_px, exit_day):
        out = dict(status="closed", result=result, exit_date=exit_day, exit=_px(exit_px, k),
                   t1_hit=t1_hit or result == "T1", held=held, last_date=exit_day, last_close=_px(c, k))
        if fill is not None:
            out.update(fill_date=fill_day, fill=_px(fill, k), r=round((exit_px - fill) / risk, 2))
        return out

    for d, b in bars.iterrows():
        n += 1
        o, h, l, c = float(b["Open"]), float(b["High"]), float(b["Low"]), float(b["Close"])
        day = d.strftime("%Y-%m-%d")
        first = False
        if not filled:
            if h < entry:
                if n >= window:
                    return done("EXPIRED", None, day)
                continue
            fill, fill_day, first = (o if o >= entry else entry), day, True
            if fill >= final or fill - entry > MAX_GAP_RISK * risk:  # gapped away: nobody would chase that
                fill = None
                return done("NOFILL", None, day)
            filled = True
        held += 1
        if first and o < entry:
            stopped, stop_px = c <= sl, sl
        else:
            stopped, stop_px = l <= sl, min(o, sl)
        if stopped:
            return done("SL", stop_px, day)
        if h >= t1:
            t1_hit = True
        if final is not None and h >= final:
            return done("T1" if intraday else "T2", max(o, final), day)
        if intraday:
            return done("EOD", c, day)
        if held >= SWING_MAX_HOLD:
            return done("TIMEOUT", c, day)
    out = dict(status="open" if filled else "pending", held=held, t1_hit=t1_hit)
    if day:
        out.update(last_date=day, last_close=_px(c, k))
    if filled:
        out.update(fill_date=fill_day, fill=_px(fill, k))
    return out


def update_trades(log, data):
    """Resolve every pending/open trade against the price data. Returns (log, trades closed this run).
    Each unresolved trade is replayed from its pick date, so a missed run changes nothing."""
    closed = []
    for tr in log:
        if tr["status"] not in ("pending", "open"):
            continue
        df = data.get(tr["sym"] + ".NS")
        if df is None:
            continue
        pdt = pd.Timestamp(tr["pick_date"])
        bars = df.loc[df.index > pdt, ["Open", "High", "Low", "Close"]]
        k = 1.0
        if tr.get("ref_close") and pdt in df.index:
            k = float(df["Close"].loc[pdt]) / tr["ref_close"]  # splits/bonuses re-scale old prices
            if not 0.05 < k < 20:
                k = 1.0
        tr.update(simulate(tr, bars, k))
        if tr["status"] == "closed":
            closed.append(tr)
    return log, closed


def repeat_filters(log, last):
    """Stocks to leave out of today's lists: swing trades still running, and recent intraday picks.
    Today's own picks (pick date == last session) are not filtered, so a re-run gives the same lists."""
    last = pd.Timestamp(last).normalize()
    skip_i, skip_s = set(), set()
    for tr in log:
        pdt = pd.Timestamp(tr["pick_date"])
        if pdt >= last:
            continue
        if tr["kind"] == "swing" and tr["status"] in ("pending", "open"):
            skip_s.add(tr["sym"])
        if tr["kind"] == "intraday" and (last - pdt).days <= INTRADAY_COOLDOWN_DAYS:
            skip_i.add(tr["sym"])
    return skip_i, skip_s


def add_picks(log, p, last, data):
    """Record today's watchlist as pending trades. Returns how many were new."""
    last = pd.Timestamp(last).normalize()
    d = last.strftime("%Y-%m-%d")
    have = {r["id"] for r in log}
    added = 0
    for kind in ("intraday", "swing"):
        for r in p[kind]:
            tid = "%s|%s|%s" % (d, kind, r["sym"])
            if tid in have:
                continue
            df = data.get(r["sym"] + ".NS")
            ref = float(df["Close"].loc[last]) if df is not None and last in df.index else None
            log.append(dict(id=tid, pick_date=d, kind=kind, sym=r["sym"], sec=r["sec"], conv=r["conv"],
                            trig=r["trig"][:60], entry=round(r["entry"], 2), sl=round(r["sl"], 2),
                            t1=round(r["t1"], 2), t2=round(r["t2"], 2) if r["t2"] else None,
                            ref_close=round(ref, 2) if ref else None, status="pending", held=0, t1_hit=False))
            added += 1
    return added


def _d(s):
    return pd.Timestamp(s).strftime("%d %b")


def _line_closed(r):
    who = "%s %s" % (r["sym"], r["kind"])
    res = r["result"]
    if res == "EXPIRED":
        return "\u2022 %s: entry above %s never triggered" % (who, fp(r["entry"]))
    if res == "NOFILL":
        return "\u2022 %s: opened too far above the entry, no trade" % who
    lab = {"T1": "target 1 hit", "T2": "target 2 hit", "SL": "stopped out",
           "EOD": "closed at the day's close", "TIMEOUT": "closed after %d sessions" % r["held"]}[res]
    when = _d(r["fill_date"]) if r["fill_date"] == r["exit_date"] else "%s to %s" % (_d(r["fill_date"]), _d(r["exit_date"]))
    return "\u2022 %s: %s, %+.1fR (%s)" % (who, lab, r["r"], when)


def _line_open(r):
    who = "%s %s" % (r["sym"], r["kind"])
    if r["status"] == "pending" and r["kind"] == "intraday":
        return "\u2022 %s: no price data yet for the session after the pick (picked %s)" % (who, _d(r["pick_date"]))
    if r["status"] == "pending":
        return "\u2022 %s: waiting for a move above %s (picked %s)" % (who, fp(r["entry"]), _d(r["pick_date"]))
    risk = r["entry"] - r["sl"]
    now = ""
    if r.get("last_close") and r.get("fill") and risk > 0:
        now = ", last %s (%+.1fR)" % (fp(r["last_close"]), (r["last_close"] - r["fill"]) / risk)
    tgt = "T1 %s" % fp(r["t1"]) + (", T2 %s" % fp(r["t2"]) if r.get("t2") else "")
    return "\u2022 %s: in since %s at %s%s | stop %s, %s%s" % (
        who, _d(r["fill_date"]), fp(r["fill"]), now, fp(r["sl"]), tgt, " | T1 touched" if r["t1_hit"] else "")


def track_record(log):
    out = []
    for kind in ("intraday", "swing"):
        mine = [r for r in log if r["kind"] == kind and r["status"] == "closed"]
        taken = [r for r in mine if r["result"] not in ("EXPIRED", "NOFILL")][-50:]
        skipped = len(mine) - len([r for r in mine if r["result"] not in ("EXPIRED", "NOFILL")])
        if not taken:
            continue
        pos = sum(1 for r in taken if r["r"] > 0)
        s = "%s: %d trade%s, %d%% ended positive, average %+.2fR" % (
            kind, len(taken), "" if len(taken) == 1 else "s", round(100.0 * pos / len(taken)),
            sum(r["r"] for r in taken) / len(taken))
        if kind == "swing":
            s += ", target 1 touched in %d%%" % round(100.0 * sum(1 for r in taken if r["t1_hit"]) / len(taken))
        if skipped:
            s += ", %d not taken (never triggered, or opened too far above the entry)" % skipped
        if len(taken) < 10:
            s += " (too few to judge yet)"
        out.append(s)
    return out


def trade_report(log, closed, last):
    """Plain-text Telegram message: what closed, what is still running, and the running record."""
    last_s = pd.Timestamp(last).strftime("%Y-%m-%d")
    live = [r for r in log if r["status"] in ("pending", "open") and r["pick_date"] < last_s]
    if not closed and not live:
        return ""
    L = []
    waiting = [r for r in live if r["status"] == "pending"]
    live = [r for r in live if r["status"] != "pending"]
    if closed:
        L.append("Closed since the last run:")
        L += [_line_closed(r) for r in closed[:12]]
        if len(closed) > 12:
            L.append("... and %d more" % (len(closed) - 12))
    if live:
        if L:
            L.append("")
        L.append("Still running:")
        L += [_line_open(r) for r in live[:15]]
        if len(live) > 15:
            L.append("... and %d more" % (len(live) - 15))
    if waiting:
        if L:
            L.append("")
        L.append("Waiting for entry:")
        L.append("; ".join(("%s above %s (%s)" % (r["sym"], fp(r["entry"]), _d(r["pick_date"]))) if r["kind"] == "swing"
                           else ("%s intraday: no price data yet" % r["sym"]) for r in waiting[:25]))
        if len(waiting) > 25:
            L.append("... and %d more" % (len(waiting) - 25))
    rec = track_record(log)
    if rec:
        L += ["", "Track record (closed trades, last 50 per type):"] + rec
    L += ["", "Simulated on daily bars: if a stop and a target fall in the same day the stop is assumed first. "
          "Not investment advice."]
    return ("Trade log | %s\n\n" % pd.Timestamp(last).strftime("%d %b") + "\n".join(L))[:3900]


# ---------------------------------------------------------------- telegram
def send_photo(buf, cap):
    r = requests.post("https://api.telegram.org/bot%s/sendPhoto" % TOKEN,
                      data={"chat_id": CHAT, "caption": cap},
                      files={"photo": ("equity_dashboard.png", buf, "image/png")}, timeout=60)
    print("sendPhoto", r.status_code, r.text[:200])
    return r.ok


def send_text(text, html_mode=False):
    data = {"chat_id": CHAT, "text": text, "disable_web_page_preview": True}
    if html_mode:
        data["parse_mode"] = "HTML"
    r = requests.post("https://api.telegram.org/bot%s/sendMessage" % TOKEN, data=data, timeout=30)
    print("sendMessage", r.status_code, r.text[:200])
    if html_mode and not r.ok:
        plain = html.unescape(re.sub(r"<[^>]+>", "", text))
        r = requests.post("https://api.telegram.org/bot%s/sendMessage" % TOKEN,
                          data={"chat_id": CHAT, "text": plain, "disable_web_page_preview": True}, timeout=30)
        print("sendMessage (plain retry)", r.status_code, r.text[:120])


def main():
    print("Version:", VERSION)
    universe, src = load_universe()
    print("Universe:", len(universe), "from", src)
    idx_raw = {}
    for attempt in range(3):
        need = [t for t in ["^NSEI", "^NSEBANK", "^INDIAVIX"] if t not in idx_raw]
        if not need:
            break
        for t in need:
            idx_raw.update(download([t]))
    print("Index data:", sorted(idx_raw))
    idx = {}
    for nm, t in [("Nifty 50", "^NSEI"), ("Bank Nifty", "^NSEBANK"), ("India VIX", "^INDIAVIX")]:
        if t in idx_raw:
            idx[nm] = index_row(nm, idx_raw[t])
    data = download([s + ".NS" for s in universe])
    print("Stocks with data:", len(data))
    if len(data) < 20:
        send_text("Equity screener: price data not available right now (%d stocks)." % len(data))
        return
    mt = make_matcher(universe)
    raw = fetch_all()
    items = tag_items(raw, mt, universe)
    notes = []
    if not any(r["src"] == "NSE" for r in raw):
        notes.append("\u26a0 No NSE announcements today (NSE did not answer): news triggers are incomplete.")
    if not any(r["src"] == "News" for r in raw):
        notes.append("\u26a0 No news headlines today (Google News did not answer): news triggers are missing.")
    print("Tagged items:", len(items), "positive:", sum(1 for i in items if i["dir"] == "pos"))
    print("Confirmed by exchange + news:", sum(1 for i in items if "News" in i["src"] and i["src"] != "News"))
    if "Nifty 50" in idx:
        last = idx["Nifty 50"]["date"]
    else:
        last = pd.Series([df.index[-1] for df in data.values()]).mode()[0]
    tlog, closed_now, skip_i, skip_s, log_ok = [], [], set(), set(), False
    try:
        tlog = load_log()
        tlog, closed_now = update_trades(tlog, data)
        skip_i, skip_s = repeat_filters(tlog, last)
        log_ok = True
        print("Trade log: %d rows | closed this run: %d | repeats left out: %d intraday, %d swing"
              % (len(tlog), len(closed_now), len(skip_i), len(skip_s)))
    except Exception as e:
        print("trade log (load/update) failed, picks will not be recorded this run:", repr(e))
    p = build(universe, data, idx, items, last, skip_i, skip_s)
    if log_ok:
        try:
            added = add_picks(tlog, p, last, data)
            save_log(tlog)
            print("Trade log saved: %d rows (+%d new picks)" % (len(tlog), added))
        except Exception as e:
            print("trade log (save) failed:", repr(e))
            log_ok = False
    date_txt = "%s | data as of %s" % (ist_now().strftime("%a %d %b %Y"), last.strftime("%d %b"))
    buf = draw(p, date_txt)
    with open("equity_dashboard.png", "wb") as f:
        f.write(buf.getvalue())
    buf.seek(0)
    if not send_photo(buf, caption(p, date_txt, notes)):
        send_text(caption(p, date_txt, notes))
    for m in news_message(p):
        send_text(m, html_mode=True)
    if log_ok:
        try:
            rep = trade_report(tlog, closed_now, last)
            if rep:
                send_text(rep)
        except Exception as e:
            print("trade report failed:", repr(e))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("FATAL:", repr(e))
        try:
            send_text("Equity screener error (%s): %s" % (VERSION, str(e)[:200]))
        except Exception:
            pass
        raise
