#!/usr/bin/env python3
"""Local live chart for NSE stocks. Research only: it cannot place orders.

Run:  python3 server.py      then open http://localhost:8750 (chart)
                             or http://localhost:8750/lab (paper lab)
Needs Python 3.9+ and nothing else.

Data source is Yahoo Finance unless a .env file next to this script holds
UPSTOX_TOKEN=<read-only analytics token>. No sample data is ever substituted:
if the feed fails, the page says so.
"""
import gzip
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import lab

HERE = Path(__file__).resolve().parent
IST = timezone(timedelta(hours=5, minutes=30))
YAHOO = os.environ.get("YAHOO_BASE", "https://query1.finance.yahoo.com")
UPSTOX = os.environ.get("UPSTOX_BASE", "https://api.upstox.com")
UPSTOX_LIST = os.environ.get(
    "UPSTOX_INSTRUMENTS",
    "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz")

# chart symbol -> (Yahoo symbol, Upstox instrument key)
INDICES = {
    "NIFTY 50": ("^NSEI", "NSE_INDEX|Nifty 50"),
    "BANK NIFTY": ("^NSEBANK", "NSE_INDEX|Nifty Bank"),
}
# timeframe -> Yahoo (interval, range), Upstox (unit, interval, days of history)
FRAMES = {
    "1m": (("1m", "5d"), ("minutes", 1, 6)),
    "5m": (("5m", "1mo"), ("minutes", 5, 27)),
    "15m": (("15m", "1mo"), ("minutes", 15, 27)),
    "1h": (("60m", "3mo"), ("hours", 1, 85)),
    "1d": (("1d", "5y"), ("days", 1, 365 * 5)),
}


SYMBOL = re.compile(r"[A-Z0-9&-]{1,20}")


class FeedError(Exception):
    pass


def setting(name):
    if os.environ.get(name):
        return os.environ[name].strip()
    env = HERE / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name:
                return value.strip().strip("'\"")
    return ""


def fetch(url, headers=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0", "Accept": "application/json", **(headers or {})})
    host = urllib.parse.urlsplit(url).hostname
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        hint = {401: "the token is missing, wrong or expired",
                403: "access was refused",
                404: "it does not know this symbol",
                429: "too many requests, it will retry"}.get(e.code, "request failed")
        raise FeedError(f"{host} answered {e.code}: {hint}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise FeedError(f"Could not reach {host} ({getattr(e, 'reason', e)})") from None


_cache, _lock = {}, threading.Lock()


def cached(key, seconds, make):
    """Share one upstream answer between tabs and polls. Failures are not kept."""
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < seconds:
            return hit[1]
    value = make()
    with _lock:
        _cache[key] = (time.time(), value)
        for old in [k for k, v in _cache.items() if time.time() - v[0] > 86400]:
            del _cache[old]
    return value


# ---------- Yahoo ----------

def yahoo(symbol, frame):
    ysym = INDICES[symbol][0] if symbol in INDICES else symbol + ".NS"
    interval, span = FRAMES[frame][0]
    url = (f"{YAHOO}/v8/finance/chart/{urllib.parse.quote(ysym, safe='')}"
           f"?interval={interval}&range={span}&includePrePost=false")
    try:
        result = json.loads(fetch(url))["chart"]["result"][0]
        meta = result["meta"]
        stamps = result.get("timestamp") or []
        q = result["indicators"]["quote"][0]
    except (KeyError, IndexError, TypeError, ValueError):
        raise FeedError("Yahoo sent an answer this app does not understand") from None
    rows = {}
    for i, t in enumerate(stamps):
        o, h, l, c = (q[k][i] for k in ("open", "high", "low", "close"))
        if None in (o, h, l, c):
            continue  # Yahoo leaves gaps for minutes without a trade
        t = bar_start(t, frame)
        v = (q.get("volume") or [0] * len(stamps))[i] or 0
        if t in rows:
            # The newest entry is a snapshot stamped with the trade's own second.
            # It belongs to the candle that is forming, not to a new one.
            _, o, high, low, _, vol = rows[t]
            h, l, v = max(h, high), min(l, low), max(v, vol)
        rows[t] = [t, o, h, l, c, v]
    return {
        "candles": drop_placeholders([rows[t] for t in sorted(rows)]),
        "price": meta.get("regularMarketPrice"),
        "price_time": meta.get("regularMarketTime"),
        "name": meta.get("longName") or meta.get("shortName") or symbol,
        "source": "Yahoo Finance",
    }


def bar_start(t, frame):
    d = datetime.fromtimestamp(t, IST)
    day = int(d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    if frame == "1d":
        return day
    size = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600}[frame]
    opened = day + 9 * 3600 + 15 * 60  # hourly candles run from 9:15, not from the hour
    return opened + (t - opened) // size * size


def drop_placeholders(rows):
    """Both feeds add flat, zero-volume bars after 15:30 that no one traded in.
    They would mislead a model, so they go. The closing auction trade has volume and stays."""
    def fake(t, o, h, l, c, v):
        d = datetime.fromtimestamp(t, IST)
        return (d.hour, d.minute) >= (15, 30) and not v and o == h == l == c
    return [r for r in rows if not fake(*r)]


# ---------- Upstox ----------

def upstox_instruments():
    def load():
        data = json.loads(gzip.decompress(fetch(UPSTOX_LIST)))
        return {d["trading_symbol"]: (d["instrument_key"], d.get("name") or d["trading_symbol"])
                for d in data if d.get("segment") == "NSE_EQ" and d.get("trading_symbol")}
    return cached("instruments", 12 * 3600, load)


def upstox_rows(path, token):
    body = json.loads(fetch(f"{UPSTOX}/v3/historical-candle/{path}",
                            {"Authorization": f"Bearer {token}"}))
    return {int(datetime.fromisoformat(c[0]).timestamp()): c[1:6]
            for c in body["data"]["candles"]}


def upstox(symbol, frame, token):
    if symbol in INDICES:
        key, name = INDICES[symbol][1], symbol
    else:
        found = upstox_instruments().get(symbol)
        if not found:
            raise FeedError(f"Upstox has no NSE stock called {symbol}")
        key, name = found
    unit, n, days = FRAMES[frame][1]
    k = urllib.parse.quote(key, safe="")
    today = datetime.now(IST).date()
    start = today - timedelta(days=days)
    try:
        rows = dict(cached(("past", key, frame, today), 900, lambda: upstox_rows(
            f"{k}/{unit}/{n}/{today}/{start}", token)))
        rows.update(upstox_rows(f"intraday/{k}/{unit}/{n}", token))
        now = rows if frame == "1d" else upstox_rows(f"intraday/{k}/days/1", token)
        day = [[t, *now[t]] for t in sorted(now)]
    except (KeyError, TypeError, ValueError):
        raise FeedError("Upstox sent an answer this app does not understand") from None
    candles = drop_placeholders([[t, *rows[t]] for t in sorted(rows)])
    # Today's daily candle carries the official close, which the minute candles can miss.
    last = day or candles
    return {"candles": candles, "price": last[-1][4] if last else None,
            # Upstox gives the candle's start, not the time of the last trade.
            "price_time": None, "name": name, "source": "Upstox"}


# ---------- HTTP ----------

def candles(symbol, frame):
    token = setting("UPSTOX_TOKEN")
    if token:
        out = cached(("u", symbol, frame), 2, lambda: upstox(symbol, frame, token))
    else:
        out = cached(("y", symbol, frame), 10, lambda: yahoo(symbol, frame))
    if not out["candles"]:
        raise FeedError(f"No candles for {symbol} on this timeframe")
    return {**out, "symbol": symbol, "frame": frame, "poll_seconds": 5 if token else 15}


class Handler(BaseHTTPRequestHandler):
    FILES = {"/": ("index.html", "text/html; charset=utf-8"),
             "/lab": ("lab.html", "text/html; charset=utf-8"),
             "/lightweight-charts.js": ("lightweight-charts.js", "text/javascript")}

    def send(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        """Only this computer may use the app, whatever name a web page gives it."""
        return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")

    def do_POST(self):
        # The Origin check stops other websites from writing to the journal.
        if not self.local() or self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.send(403, {"error": "Open this page as http://localhost"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > 50_000:
                return self.send(413, {"error": "That is too long"})
            q = json.loads(self.rfile.read(size))
            if self.path == "/api/lab/prepare":
                for s in q["symbols"]:
                    if not SYMBOL.fullmatch(str(s).strip().upper()):
                        raise lab.LabError(f"{s or 'An empty box'} is not an NSE stock symbol. Example: RELIANCE")
                return self.send(200, lab.prepare(q["symbols"], q["frame"], candles))
            if self.path == "/api/lab/lock":
                return self.send(200, lab.lock(q["id"], q["picks"], q["notes"]))
            self.send(404, {"error": "Not found"})
        except (lab.LabError, FeedError) as e:
            self.send(400, {"error": str(e)})
        except (KeyError, TypeError, ValueError, AttributeError):
            self.send(400, {"error": "That request was incomplete"})

    def do_GET(self):
        if not self.local():
            return self.send(403, {"error": "Open this page as http://localhost"})
        url = urllib.parse.urlsplit(self.path)
        if url.path in self.FILES:
            name, kind = self.FILES[url.path]
            return self.send(200, (HERE / "static" / name).read_bytes(), kind)
        if url.path == "/api/lab/trials":
            return self.send(200, lab.board(candles, FeedError))
        if url.path != "/api/candles":
            return self.send(404, {"error": "Not found"})
        q = dict(urllib.parse.parse_qsl(url.query))
        symbol, frame = q.get("symbol", "").strip().upper(), q.get("frame", "5m")
        if symbol not in INDICES and not SYMBOL.fullmatch(symbol):
            return self.send(400, {"error": "That is not an NSE symbol. Example: RELIANCE"})
        if frame not in FRAMES:
            return self.send(400, {"error": "Unknown timeframe"})
        try:
            self.send(200, candles(symbol, frame))
        except FeedError as e:
            self.send(502, {"error": str(e)})

    def log_message(self, *a):
        pass


def main():
    port = int(os.environ.get("PORT", "8750"))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as e:
        sys.exit(f"Port {port} is not available ({e}). Try: PORT=8751 python3 server.py")
    print(f"Live chart: http://localhost:{port}   Paper lab: http://localhost:{port}/lab   "
          f"(source: {'Upstox' if setting('UPSTOX_TOKEN') else 'Yahoo Finance'}, Ctrl+C to stop)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
