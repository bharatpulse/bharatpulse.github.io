#!/usr/bin/env python3
"""Builds analysis.json: plain technical readings (RSI, MACD, moving averages, 52-week range)
for popular Indian stocks and indices, from daily prices.

Facts only. No buy/sell opinions. If anything fails, the old analysis.json is kept
and the script still exits cleanly so it never breaks the news update.
"""
import json, sys, time
import urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta

OUT = "analysis.json"
REFRESH_HOURS = 0.8
IST = timezone(timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# (key used on the site, Yahoo symbol, is_index)
WATCH = [
    ("NIFTY", "^NSEI", True), ("SENSEX", "^BSESN", True), ("BANKNIFTY", "^NSEBANK", True),
    ("RELIANCE", "RELIANCE.NS", False), ("TCS", "TCS.NS", False), ("HDFCBANK", "HDFCBANK.NS", False),
    ("ICICIBANK", "ICICIBANK.NS", False), ("INFY", "INFY.NS", False), ("SBIN", "SBIN.NS", False),
    ("BHARTIARTL", "BHARTIARTL.NS", False), ("ITC", "ITC.NS", False), ("LT", "LT.NS", False),
    ("HINDUNILVR", "HINDUNILVR.NS", False), ("KOTAKBANK", "KOTAKBANK.NS", False),
    ("AXISBANK", "AXISBANK.NS", False), ("BAJFINANCE", "BAJFINANCE.NS", False),
    ("MARUTI", "MARUTI.NS", False), ("SUNPHARMA", "SUNPHARMA.NS", False),
    ("TATASTEEL", "TATASTEEL.NS", False), ("NTPC", "NTPC.NS", False), ("ONGC", "ONGC.NS", False),
    ("WIPRO", "WIPRO.NS", False), ("HCLTECH", "HCLTECH.NS", False), ("ASIANPAINT", "ASIANPAINT.NS", False),
    ("ADANIENT", "ADANIENT.NS", False), ("ADANIPORTS", "ADANIPORTS.NS", False),
    ("POWERGRID", "POWERGRID.NS", False), ("M_M", "M&M.NS", False), ("TITAN", "TITAN.NS", False),
    ("ULTRACEMCO", "ULTRACEMCO.NS", False), ("NESTLEIND", "NESTLEIND.NS", False),
    ("COALINDIA", "COALINDIA.NS", False),
    # a few more people search for
    ("ETERNAL", "ETERNAL.NS", False), ("PAYTM", "PAYTM.NS", False), ("NYKAA", "NYKAA.NS", False),
    ("DMART", "DMART.NS", False), ("IRCTC", "IRCTC.NS", False), ("LICI", "LICI.NS", False),
    ("JIOFIN", "JIOFIN.NS", False), ("SWIGGY", "SWIGGY.NS", False), ("TATAPOWER", "TATAPOWER.NS", False),
    ("BAJAJ_AUTO", "BAJAJ-AUTO.NS", False), ("INDUSINDBK", "INDUSINDBK.NS", False),
    ("HINDALCO", "HINDALCO.NS", False), ("IOC", "IOC.NS", False), ("VEDL", "VEDL.NS", False),
]


def fresh_enough():
    try:
        with open(OUT, encoding="utf-8") as f:
            d = json.load(f)
        age = datetime.now(timezone.utc) - datetime.fromisoformat(d["generated"])
        return age < timedelta(hours=REFRESH_HOURS) and len(d["items"]) > 5 and d.get("v") == 2
    except Exception:
        return False


def get_chart(ysym):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(ysym, safe="") + "?range=1y&interval=1d")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    err = None
    for _ in range(2):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except Exception as e:
            err = e
            time.sleep(2)
    raise err


def parse(j):
    res = j["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    rows = []
    for t, c, h, l, v in zip(res["timestamp"], q["close"], q["high"], q["low"], q["volume"]):
        if c is None:
            continue
        rows.append((t, c, h if h is not None else c, l if l is not None else c, v or 0))
    return rows


def sma(vals, n):
    return sum(vals[-n:]) / n if len(vals) >= n else None


def ema_series(vals, n):
    out = [None] * len(vals)
    if len(vals) < n:
        return out
    k = 2 / (n + 1)
    e = sum(vals[:n]) / n
    out[n - 1] = e
    for i in range(n, len(vals)):
        e = vals[i] * k + e * (1 - k)
        out[i] = e
    return out


def rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def macd(closes):
    e12, e26 = ema_series(closes, 12), ema_series(closes, 26)
    line = [a - b for a, b in zip(e12, e26) if a is not None and b is not None]
    if len(line) < 9:
        return None
    sig = ema_series(line, 9)
    if sig[-1] is None:
        return None
    return line[-1], sig[-1], line[-1] - sig[-1]


def ret(closes, bars):
    if len(closes) <= bars:
        return None
    return (closes[-1] / closes[-1 - bars] - 1) * 100


def join_and(items):
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def build_facts(d):
    u = d["unit"]
    out = [f"Last price {u}{d['close']:,.2f} ({d['chg1d']:+.2f}% on the day), as of {d['asof']}."]
    above, below = [], []
    for n in (20, 50, 200):
        v = d.get(f"sma{n}")
        if v is not None:
            (above if d["close"] > v else below).append(f"{n}-day")
    if above:
        out.append(f"Price is above its {join_and(above)} average{'s' if len(above) > 1 else ''}.")
    if below:
        out.append(f"Price is below its {join_and(below)} average{'s' if len(below) > 1 else ''}.")
    if d.get("rsi") is not None:
        out.append(f"RSI (14) is {d['rsi']:.1f}: {d['rsiZone']}.")
    if d.get("macd") is not None:
        pos = "above" if d["macd"] > d["signal"] else "below"
        out.append(f"The MACD line is {pos} its signal line.")
    if d.get("fromHi") is not None:
        if d["fromHi"] > -0.05:
            out.append("Price is at its 52-week high.")
        else:
            out.append(f"Price is {abs(d['fromHi']):.1f}% below its 52-week high.")
    return out


def analyse(rows, is_index):
    closes = [r[1] for r in rows]
    highs = [r[2] for r in rows]
    lows = [r[3] for r in rows]
    vols = [r[4] for r in rows]
    if len(closes) < 30:
        return None
    last = closes[-1]
    d = {
        "unit": "" if is_index else "₹",
        "asof": datetime.fromtimestamp(rows[-1][0], IST).strftime("%d %b %Y"),
        "close": round(last, 2),
        "chg1d": round((last / closes[-2] - 1) * 100, 2),
    }
    for key, bars in (("ret1m", 21), ("ret6m", 126)):
        v = ret(closes, bars)
        d[key] = None if v is None else round(v, 2)
    for n in (20, 50, 200):
        v = sma(closes, n)
        d[f"sma{n}"] = None if v is None else round(v, 2)
    r = rsi(closes)
    if r is not None:
        d["rsi"] = round(r, 1)
        if r >= 70:
            d["rsiZone"] = "above 70, which is conventionally called the overbought zone"
        elif r <= 30:
            d["rsiZone"] = "below 30, which is conventionally called the oversold zone"
        else:
            d["rsiZone"] = "between 30 and 70, the neutral range"
    m = macd(closes)
    if m:
        d["macd"], d["signal"], d["hist"] = (round(x, 2) for x in m)
    window = min(len(closes), 252)
    hi, lo = max(highs[-window:]), min(lows[-window:])
    d["hi52"], d["lo52"] = round(hi, 2), round(lo, 2)
    d["fromHi"] = round((last / hi - 1) * 100, 2)
    # during market hours today's volume is only partial, so compare the last completed session instead
    now = datetime.now(IST)
    partial = datetime.fromtimestamp(rows[-1][0], IST).date() == now.date() and (now.hour, now.minute) < (15, 45)
    v = vols[:-1] if partial else vols
    avg_vol = sum(v[-21:-1]) / 20 if len(v) >= 21 else 0
    d["volRatio"] = round(v[-1] / avg_vol, 2) if avg_vol > 0 and v[-1] > 0 and not is_index else None
    d["facts"] = build_facts(d)
    return d


def main():
    if fresh_enough():
        print("analysis.json is recent, skipping")
        return
    items = {}
    for key, ysym, is_index in WATCH:
        try:
            d = analyse(parse(get_chart(ysym)), is_index)
            if d:
                items[key] = d
        except Exception as e:
            print(f"SKIP {key} ({ysym}): {e}", file=sys.stderr)
        time.sleep(0.4)
    if len(items) < 5:
        print(f"Only {len(items)} symbols worked, keeping the old analysis.json", file=sys.stderr)
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"generated": datetime.now(timezone.utc).isoformat(), "v": 2, "items": items},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"Wrote analysis for {len(items)}/{len(WATCH)} symbols")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"fetch_analysis failed: {e}", file=sys.stderr)
