"""Simple rules the models have to beat. Each returns {"1d": p_up, "5d": p_up} for one stock."""


def lean(up):
    return 0.55 if up else 0.45


def both(p):
    return {"1d": p, "5d": p}


def always_up(f):
    return both(0.55)


def momentum(f):
    return both(lean(f["return_5d_pct"] > 0))


def reversal(f):
    return both(lean(f["return_5d_pct"] <= 0))


def indicators(f):
    """A plain signal service: follow the trend, unless RSI says it is stretched."""
    up, rsi = f["vs_50d_average_pct"] > 0, f["rsi_14"]
    if up and rsi < 70:
        return both(0.55)
    if not up and rsi > 30:
        return both(0.45)
    return both(0.5)


ALL = {f.__name__: f for f in (always_up, momentum, reversal, indicators)}
