"""Sessions and completed daily candles. Nothing here ever returns a candle still forming."""
import json
import subprocess
import sys
import time as clock
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from . import config as c


class MarketError(Exception):
    pass


def now():
    return datetime.now(c.IST)


def is_session(day):
    if day > c.CALENDAR_UNTIL:
        raise MarketError(f"Add the NSE holidays for {day.year} to desk/config.py")
    return day.weekday() < 5 and day not in c.HOLIDAYS


def step(day, n):
    """The session n sessions after (or before) a day."""
    way = 1 if n > 0 else -1
    while n:
        day += timedelta(days=way)
        if is_session(day):
            n -= way
    return day


def target(at):
    """(session to forecast, last completed session), or an error during market hours."""
    day = at.date()
    if is_session(day):
        if at.time() < c.LOCK_BY:
            return day, step(day, -1)
        if at.time() < c.DAY_DONE:
            raise MarketError("Today's session has started, so a forecast for it would be late. "
                              "Run this again after 3:45 PM for the next session.")
    following = step(day, 1)
    return following, step(following, -1)


def deadline(session):
    return datetime.combine(session, c.LOCK_BY, c.IST)


def reachable():
    try:
        urllib.request.urlopen(c.CHART + "/", timeout=3).close()
        return True
    except OSError:
        return False


def ensure_chart():
    """Start the live chart if it is not running. It keeps running afterwards."""
    if reachable():
        return
    subprocess.Popen([sys.executable, "server.py"], cwd=c.CHART_DIR, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(20):
        clock.sleep(0.25)
        if reachable():
            return
    raise MarketError("The live chart did not start. Run: python3 live-chart/server.py")


def wait_for_prices(clock=now, sleep=clock.sleep):
    """Wait until the feed answers. Returns False if it still does not after c.PATIENCE."""
    until = clock() + c.PATIENCE
    while True:
        try:
            daily(c.INDEX, clock())
            return True
        except MarketError:
            if clock() >= until:
                return False
            sleep(15)


def daily(symbol, at):
    """Completed daily candles as {date: (open, high, low, close, volume)}, oldest first."""
    url = f"{c.CHART}/api/candles?" + urllib.parse.urlencode({"symbol": symbol, "frame": "1d"})
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            rows = json.load(r)["candles"]
    except urllib.error.HTTPError as e:
        raise MarketError(f"{symbol}: {json.load(e).get('error', e)}") from None
    except (OSError, ValueError, KeyError) as e:
        raise MarketError(f"{symbol}: the live chart gave no candles ({e})") from None
    return completed(rows, at)


def completed(rows, at):
    out = {}
    for t, *ohlcv in rows:
        day = datetime.fromtimestamp(t, c.IST).date()
        if datetime.combine(day, c.DAY_DONE, c.IST) <= at:
            out[day] = tuple(round(v, 2) for v in ohlcv)
    return out
