#!/usr/bin/env python3
"""Trains desk/maths_weights.json and shows how each kind of model did on years it had not seen.

    pip install numpy "scikit-learn<1.14"
    python3 research/train_maths.py

Data: daily candles since 2009 from Yahoo Finance, held in memory only. Every row uses what was
known the evening before. Nothing after CUTOFF is read, so the test on past sessions stays fair.
"""
import json
import sys
import urllib.parse
import urllib.request
import warnings
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from desk import brief, config as c, maths  # noqa: E402

CUTOFF = date(2026, 10, 30)
FIRST_TEST, STEP = 1260, 252  # five years of training first, then retrain once a year


def candles(symbol):
    name = "^NSEI" if symbol == c.INDEX else symbol + ".NS"
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(name, safe="")
           + f"?interval=1d&period1=1230768000&period2={int(datetime.now().timestamp())}")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as r:
        data = json.load(r)["chart"]["result"][0]
    q, out = data["indicators"]["quote"][0], {}
    for i, t in enumerate(data["timestamp"]):
        prices = [q[k][i] for k in ("open", "high", "low", "close")]
        day = datetime.fromtimestamp(t, c.IST).date()
        if None not in prices and min(prices) > 0 and day <= CUTOFF:
            out[day] = (*(round(p, 2) for p in prices), q["volume"][i] or 0)
    return out


def examples(job):
    stock, index, days = job
    out = []
    for i in range(251, len(days)):
        before = days[i - 251:i]
        x = maths.inputs([stock[d] for d in before], brief.figures([index[d] for d in before]), days[i].weekday())
        entry = stock[days[i]][0]
        out.append((i, x, *(100 * (stock[days[i + n - 1]][3] / entry - 1) if i + n <= len(days) else np.nan
                            for n in c.HORIZONS.values())))
    return out


def logistic(strength):
    warnings.filterwarnings("ignore", category=FutureWarning)  # newer releases rename C
    return lambda: make_pipeline(StandardScaler(), LogisticRegression(C=strength, max_iter=1000))


CANDIDATES = {"logistic": logistic(1e-4),
              "boosted trees": lambda: HistGradientBoostingClassifier(
                  max_iter=60, learning_rate=.03, max_leaf_nodes=8, min_samples_leaf=200, random_state=0),
              "long-run share": None}


def walk_forward(make, x, move, day, gap):
    """Only the past is used for each year. Returns hit rate, Brier, and the two strongest calls a day."""
    p = np.full(len(day), np.nan)
    for start in range(FIRST_TEST, day.max() + 1, STEP):
        train = (day < start - gap) & ~np.isnan(move)
        test = (day >= start) & (day < start + STEP)
        up = move[train] > 0
        p[test] = up.mean() if make is None else make().fit(x[train], up).predict_proba(x[test])[:, 1]
    ok = ~np.isnan(p) & ~np.isnan(move)
    p, move, day = p[ok], move[ok], day[ok]
    side = np.where(p > .5, 1, -1)
    best = []
    for d in np.unique(day):
        here = np.flatnonzero(day == d)
        here = here[np.argsort(-abs(p[here] - .5), kind="stable")[:c.PAPER_POSITIONS]]
        best.append((side[here] * move[here]).mean())
    return (np.sign(move) == side).mean(), ((p - (move > 0)) ** 2).mean(), np.mean(best), np.std(best) / len(best) ** .5


def main():
    symbols = (c.INDEX, *c.UNIVERSE)
    with ThreadPoolExecutor(4) as pool:
        data = dict(zip(symbols, pool.map(candles, symbols)))
    days = sorted(set.intersection(*(set(d) for d in data.values())))
    with ProcessPoolExecutor() as pool:
        rows = [r for part in pool.map(examples, [(data[s], data[c.INDEX], days) for s in c.UNIVERSE]) for r in part]
    names = list(rows[0][1])
    day = np.array([r[0] for r in rows]) - 251
    x = np.array([[r[1][k] for k in names] for r in rows])
    saved = {"trained_until": CUTOFF.isoformat(), "from": days[0].isoformat(), "examples": len(rows), "horizons": {}}
    for j, (h, n) in enumerate(c.HORIZONS.items()):
        move = np.array([r[2 + j] for r in rows])
        for name, make in CANDIDATES.items():
            hit, brier, best, error = walk_forward(make, x, move, day, n)
            error *= n ** .5  # five-day results overlap
            print(f"{h} {name:15} right {100 * hit:.1f}%  brier {brier:.4f}  "
                  f"two strongest a day {best:+.3f}% before costs (error {error:.3f})", flush=True)
        ok = ~np.isnan(move)
        model = CANDIDATES["logistic"]().fit(x[ok], move[ok] > 0)
        scaler, fit = model[0], model[1]
        saved["horizons"][h] = {"intercept": round(float(fit.intercept_[0]), 6), "terms": {
            k: [round(float(v), 6) for v in (w, m, s)] for k, w, m, s in zip(names, fit.coef_[0], scaler.mean_, scaler.scale_)}}
    maths.WEIGHTS.write_text(json.dumps(saved, indent=1) + "\n")
    print(f"Saved {maths.WEIGHTS.name}: {len(rows)} examples, {days[0]} to {days[-1]}")


if __name__ == "__main__":
    main()
