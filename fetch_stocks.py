#!/usr/bin/env python3
"""Downloads NSE's public list of listed companies and writes stocks.json.

If the download fails, the old stocks.json (if any) is kept and the script still exits cleanly,
so it never breaks the news update.
"""
import csv, io, json, sys
import urllib.request
from datetime import datetime, timezone, timedelta

URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
OUT = "stocks.json"
REFRESH_DAYS = 7


def fresh_enough():
    try:
        with open(OUT, encoding="utf-8") as f:
            d = json.load(f)
        age = datetime.now(timezone.utc) - datetime.fromisoformat(d["generated"])
        return age < timedelta(days=REFRESH_DAYS) and len(d["stocks"]) > 500
    except Exception:
        return False


def download():
    req = urllib.request.Request(URL, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        "Accept": "text/csv,*/*",
        "Referer": "https://www.nseindia.com/",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig", errors="replace")


def main():
    if fresh_enough():
        print("stocks.json is recent, skipping download")
        return
    try:
        text = download()
        stocks, seen = [], set()
        for row in csv.DictReader(io.StringIO(text)):
            row = {(k or "").strip().upper(): (v or "").strip() for k, v in row.items()}
            sym, name = row.get("SYMBOL"), row.get("NAME OF COMPANY")
            if sym and name and sym not in seen:
                seen.add(sym)
                stocks.append([sym, name])
        if len(stocks) < 500:
            raise ValueError(f"only {len(stocks)} rows, looks wrong")
        stocks.sort(key=lambda x: x[1])
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump({"generated": datetime.now(timezone.utc).isoformat(), "stocks": stocks},
                      f, ensure_ascii=False, separators=(",", ":"))
        print(f"Wrote {len(stocks)} companies to {OUT}")
    except Exception as e:
        print(f"Could not update stocks list: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
