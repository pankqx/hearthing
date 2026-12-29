"""The picking rule. Pure functions, so the past test and the live picks can be checked against each other."""
from statistics import mean, median, stdev

PROTOCOL = "picker-1"
PICKS = 5
HOLD = 10            # sessions between reviews, two weeks
KEEP = 20            # a held stock stays while it ranks this high
CASH = 10_000
SLIPPAGE = 0.0015    # each side. Smaller stocks have wider spreads than the desk's 15
LIQUID = (51, 500)   # rank by traded value: skips the giants and the thinly traded
PRICE = (50, 2000)   # Rs 2,000 is one slot of a Rs 10,000 account, and shares are whole

# Members on 2 October 2026, after BSE replaced Wipro. Check again after each index review.
NIFTY50 = frozenset("""AXISBANK BAJFINANCE BAJAJFINSV BSE HDFCBANK HDFCLIFE ICICIBANK JIOFIN KOTAKBANK SBILIFE
SHRIRAMFIN SBIN HCLTECH INFY TCS TECHM BAJAJ-AUTO EICHERMOT M&M MARUTI TMPV APOLLOHOSP CIPLA DRREDDY MAXHEALTH
SUNPHARMA ADANIENT COALINDIA GRASIM HINDALCO JSWSTEEL LT ONGC RELIANCE TATASTEEL ULTRACEMCO ADANIPORTS ASIANPAINT
BEL BHARTIARTL ETERNAL HINDUNILVR INDIGO ITC NESTLEIND NTPC POWERGRID TATACONSUM TITAN TRENT""".split())


def smooth(bars):
    """Remove overnight gaps no ordinary NSE stock can make: demergers and splits the feed missed."""
    out, k = {}, 1.0
    days = sorted(bars, reverse=True)
    for day, before in zip(days, days[1:] + [None]):
        o, c, value, raw = bars[day]
        out[day] = (o * k, c * k, value, raw)
        if before and bars[before][3] >= 20:
            gap = o / bars[before][1]
            if gap < .795 or gap > 1.3:
                k *= gap
    return out


def signals(bars, days):
    """(traded value, price, 12-month momentum, 6-month momentum), both per unit of volatility, or None."""
    row = [bars.get(d) for d in days[-253:]]
    if len(row) < 253 or not all((row[-1], row[-22], row[-127], row[-253])):
        return None
    values = [b[2] for b in row[-60:] if b]
    moves = [b[1] / a[1] - 1 for a, b in zip(row[-127:], row[-126:]) if a and b]
    if len(values) < 50 or len(moves) < 110 or not stdev(moves):
        return None
    vol = stdev(moves)
    return (median(values), row[-1][3], (row[-22][1] / row[-253][1] - 1) / vol, (row[-22][1] / row[-127][1] - 1) / vol)


def rank(market, days, ordinary):
    """[(symbol, score)], best first. `market` is {symbol: bars}, `ordinary` the symbols in the normal EQ series."""
    values, found = [], {}
    for symbol, bars in market.items():
        recent = [bars[d][2] for d in days[-60:] if d in bars]
        if len(recent) >= 50:
            values.append((median(recent), symbol))
        if s := signals(bars, days):
            found[symbol] = s
    liquid = {s for _, s in sorted(values, reverse=True)[LIQUID[0] - 1:LIQUID[1]]}
    pool = {s: f for s, f in found.items() if s in liquid and s in ordinary and PRICE[0] <= f[1] <= PRICE[1]}
    if len(pool) < 100:
        raise ValueError(f"Only {len(pool)} stocks could be ranked, so the price data looks incomplete")
    score = dict.fromkeys(pool, 0.0)
    for i in (2, 3):
        column = [f[i] for f in pool.values()]
        m, sd = mean(column), stdev(column)
        for s, f in pool.items():
            score[s] += (f[i] - m) / sd
    return sorted(((s, v) for s, v in score.items() if s not in NIFTY50), key=lambda x: -x[1])


def choose(ranked, held):
    """Keep held stocks that still rank in the top KEEP, then fill the free places from the top."""
    order = [s for s, _ in ranked]
    kept = [s for s in held if s in order[:KEEP]]
    return kept + [s for s in order if s not in kept][:PICKS - len(kept)]
