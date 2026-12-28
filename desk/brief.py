"""The one brief both models read. It holds derived figures only, never raw prices:
market data licences do not let us pass prices to third parties, and a model that sees
no price level has less to recognise from its training."""
from statistics import mean, pstdev

NEEDED = 200


def change(closes, n):
    return round(100 * (closes[-1] / closes[-1 - n] - 1), 2)


def rsi(closes, n=14):
    """Wilder's RSI over the last 200 closes."""
    moves = [b - a for a, b in zip(closes[-NEEDED:], closes[-NEEDED + 1:])]
    up, down = mean(max(m, 0) for m in moves[:n]), mean(max(-m, 0) for m in moves[:n])
    for m in moves[n:]:
        up, down = (up * (n - 1) + max(m, 0)) / n, (down * (n - 1) + max(-m, 0)) / n
    return round(100 * up / (up + down), 1) if up + down else 50.0


def figures(rows):
    """rows: completed (open, high, low, close, volume), oldest first."""
    o, h, l, cl, v = zip(*rows)
    year = cl[-250:]
    days = [100 * (b / a - 1) for a, b in zip(cl[-21:], cl[-20:])]
    ranges = [max(h[i], cl[i - 1]) - min(l[i], cl[i - 1]) for i in range(-14, 0)]
    out = {f"return_{n}d_pct": change(cl, n) for n in (1, 5, 20, 60)}
    out |= {f"vs_{n}d_average_pct": round(100 * (cl[-1] / mean(cl[-n:]) - 1), 2) for n in (20, 50, 200)}
    out |= {
        "rsi_14": rsi(cl),
        "average_true_range_14d_pct": round(100 * mean(ranges) / cl[-1], 2),
        "daily_volatility_20d_pct": round(pstdev(days), 2),
        "place_in_1y_range_pct": round(100 * (cl[-1] - min(year)) / ((max(year) - min(year)) or 1), 1),
        "last_5_daily_returns_pct": [round(d, 2) for d in days[-5:]],
        "last_open_to_close_pct": round(100 * (cl[-1] / o[-1] - 1), 2),
        "last_close_place_in_day_range_pct": round(100 * (cl[-1] - l[-1]) / ((h[-1] - l[-1]) or 1), 1),
        "share_of_up_sessions_250d_pct": round(100 * mean(b > a for a, b in zip(o[-250:], year)), 1),
    }
    if v[-1] and mean(v[-21:-1]):  # the index feed often has no volume
        out["volume_vs_20d_average"] = round(v[-1] / mean(v[-21:-1]), 2)
    return out


def build(session, as_of, index_rows, stock_rows):
    """stock_rows: {symbol: rows ending at as_of}."""
    index = figures(index_rows)
    stocks = []
    for symbol, rows in stock_rows.items():
        f = figures(rows)
        f["return_20d_vs_nifty_pct"] = round(f["return_20d_pct"] - index["return_20d_pct"], 2)
        stocks.append({"symbol": symbol, **f})
    return {"session": session.isoformat(), "data_until_close_of": as_of.isoformat(),
            "weekday": session.strftime("%A"),
            "nifty_50": index, "stocks": stocks,
            "stocks_above_50d_average": sum(s["vs_50d_average_pct"] > 0 for s in stocks)}
