"""Daily prices for every NSE share from Yahoo, with no key."""
import gzip
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from desk import config as c
from .rules import smooth

LIST = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/"
INDEX = "^CRSLDX"  # Nifty 500


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            return urllib.request.urlopen(request, timeout=30).read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 + 4 * attempt)


def shares():
    """{symbol: series} for company shares. Funds, bonds and rights entitlements are left out."""
    return {x["trading_symbol"]: x["instrument_type"] for x in json.loads(gzip.decompress(get(LIST)))
            if x.get("segment") == "NSE_EQ" and x.get("instrument_type") in ("EQ", "BE")
            and str(x.get("isin", "")).startswith("INE") and x["isin"][7:9] == "01"}


def parse(result, at):
    """{date: (open, close, traded value, price in rupees that day)}, completed sessions only."""
    q = result["indicators"]["quote"][0]
    splits = [(datetime.fromtimestamp(s["date"], c.IST).date(), s["numerator"] / s["denominator"])
              for s in (result.get("events") or {}).get("splits", {}).values()]
    out = {}
    for t, o, close, volume in zip(result.get("timestamp") or [], q["open"], q["close"], q["volume"]):
        day = datetime.fromtimestamp(t, c.IST).date()
        if not o or not close or datetime.combine(day, c.DAY_DONE, c.IST) > at:
            continue
        raw = close
        for when, ratio in splits:
            if day < when:
                raw *= ratio
        out[day] = (o, close, close * (volume or 0), raw)
    return out


def history(symbol, at):
    end = int(at.timestamp())
    url = CHART + urllib.parse.quote(symbol) + f"?period1={end - 500 * 86400}&period2={end}&interval=1d&events=split"
    return parse(json.loads(get(url))["chart"]["result"][0], at)


def market(at):
    """({symbol: bars}, sessions, ordinary symbols, symbols that failed)"""
    listed, failed = shares(), []

    def one(symbol):
        try:
            return symbol, smooth({d: b for d, b in history(symbol + ".NS", at).items() if b[2]})
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            failed.append(symbol)
            return symbol, {}

    with ThreadPoolExecutor(6) as pool:
        bars = dict(pool.map(one, listed))
    if len(failed) > len(listed) * .02:
        raise ValueError(f"Prices failed for {len(failed)} of {len(listed)} stocks. Try again later")
    count = {}
    for b in bars.values():
        for d in b:
            count[d] = count.get(d, 0) + 1
    # a real session has most of the market trading
    days = sorted(d for d, n in count.items() if n > .3 * len(listed))
    return bars, days, {s for s, kind in listed.items() if kind == "EQ"}, sorted(failed)
