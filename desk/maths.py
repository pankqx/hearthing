"""The statistical forecaster. A ridge logistic regression, trained once by
research/train_maths.py on prices up to 30 October 2026 and then left alone, so it has never
seen a session it is tested on. Here it only needs a weighted sum."""
import json
from math import exp
from pathlib import Path
from statistics import mean

from . import brief

WEIGHTS = Path(__file__).with_name("maths_weights.json")


def inputs(rows, index, weekday):
    """Every number the model uses, by name. rows: completed candles, oldest first.
    index: brief.figures() of the Nifty for the same day."""
    out = {k: v for k, v in brief.figures(rows).items() if not isinstance(v, list)}
    out.setdefault("volume_vs_20d_average", 1)
    last = rows[-21:]
    gaps = [100 * (b[0] / a[3] - 1) for a, b in zip(last, last[1:])]
    days = [100 * (r[3] / r[0] - 1) for r in last[1:]]
    out |= {"gap_1d": gaps[-1], "gap_20d": mean(gaps), "open_to_close_5d": sum(days[-5:]),
            "open_to_close_20d": mean(days)}
    out |= {f"nifty_{k}": v for k, v in index.items()
            if not isinstance(v, list) and k != "volume_vs_20d_average"}
    return out | {f"weekday_{i}": float(weekday == i) for i in range(4)}


def forecast(session, index_rows, stock_rows):
    """{symbol: {"1d": p_up, "5d": p_up}}"""
    models = json.loads(WEIGHTS.read_text())["horizons"]
    index = brief.figures(index_rows)
    out = {}
    for symbol, rows in stock_rows.items():
        x = inputs(rows, index, session.weekday())
        out[symbol] = {}
        for h, m in models.items():
            score = m["intercept"] + sum(w * (x[k] - centre) / scale for k, (w, centre, scale) in m["terms"].items())
            out[symbol][h] = round(1 / (1 + exp(-score)), 4)
    return out
