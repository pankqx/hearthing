"""Scores and the paper account, always recomputed from the journal."""
import random
import sys
from statistics import mean

from . import config as c

sys.path.append(str(c.CHART_DIR))
from lab import cost  # noqa: E402  the paper lab's Zerodha charges, so both agree

MODELS = ("claude", "gpt", "blind_average", "team")


def after_costs(call, entry, exit_, value, overnight=False):
    """Percent return of one paper trade after charges and slippage."""
    qty = value / entry
    if call == "UP":
        buy, sell = entry * (1 + c.SLIPPAGE), exit_ * (1 - c.SLIPPAGE)
    else:
        buy, sell = exit_ * (1 + c.SLIPPAGE), entry * (1 - c.SLIPPAGE)
    fees = cost(qty * buy, qty * sell, "1d" if overnight else "intraday")
    return 100 * (qty * (sell - buy) - fees) / value


def usable(rows, phase):
    """Forecasts that count: locked in time, right phase."""
    return {r["session"]: r for r in rows
            if r["type"] == "forecast" and r["phase"] == phase and not r["late"]}


def table(rows, phase, horizon):
    """One line per forecaster. Every scheduled forecast stays in the denominator."""
    asked = usable(rows, phase)
    outcomes = {r["session"]: r["open_close"] for r in rows
                if r["type"] == "outcome" and r["horizon"] == horizon and r["session"] in asked}
    names = list(dict.fromkeys([*MODELS, *(n for f in asked.values() for n in f["forecasts"])]))
    out = []
    for who in names:
        scheduled = answered = calls = hits = 0
        brier, daily = [], []
        for session, moves in sorted(outcomes.items()):
            given = asked[session]["forecasts"].get(who, {})
            nets = []
            for symbol in (s["symbol"] for s in asked[session]["brief"]["stocks"]):
                scheduled += 1
                if symbol not in given:
                    continue
                answered += 1
                p, call = given[symbol][horizon]
                entry, exit_ = moves[symbol]
                brier.append((p - (exit_ > entry)) ** 2)
                if call == "PASS":
                    continue
                calls += 1
                hits += (exit_ > entry) if call == "UP" else (exit_ < entry)
                if horizon == "1d" or call == "UP":  # a stock cannot be sold short overnight
                    nets.append(after_costs(call, entry, exit_, c.PAPER_CASH / c.PAPER_POSITIONS, horizon != "1d"))
            if nets:
                daily.append(mean(nets))
        out.append({"who": who, "sessions": len(outcomes), "scheduled": scheduled,
                    "missing": scheduled - answered, "calls": calls,
                    "coverage": calls / scheduled if scheduled else None,
                    "hit_rate": hits / calls if calls else None,
                    "brier": mean(brier) if brier else None,
                    "net_pct": mean(daily) if daily else None,
                    "net_range": spread(daily) if horizon == "1d" else None})
    return out


def spread(days, draws=2000):
    """90% range for the average day. Days are resampled whole, because stocks move together."""
    if len(days) < 10:
        return None
    rng = random.Random(7)
    means = sorted(mean(rng.choices(days, k=len(days))) for _ in range(draws))
    return [means[int(draws * .05)], means[int(draws * .95)]]


def paper(rows, phase, who):
    """A Rs 10,000 intraday account: the strongest calls each day, whole shares, no borrowing."""
    cash, line, halted = c.PAPER_CASH, [], None
    outcomes = {r["session"]: r["open_close"] for r in rows if r["type"] == "outcome" and r["horizon"] == "1d"}
    for session, f in sorted(usable(rows, phase).items()):
        if session not in outcomes:
            continue
        trades = []
        if not halted:
            picks = [(abs(v["1d"][0] - .5), s, v["1d"][1]) for s, v in f["forecasts"].get(who, {}).items()
                     if v["1d"][1] != "PASS"]
            budget = cash / c.PAPER_POSITIONS
            for _, symbol, call in sorted(picks, key=lambda x: (-x[0], x[1])):
                entry, exit_ = outcomes[session][symbol]
                qty = int(budget // (entry * (1 + c.SLIPPAGE)))
                if qty:  # skip a stock whose single share costs more than the budget
                    gain = after_costs(call, entry, exit_, qty * entry) * qty * entry / 100
                    trades.append({"symbol": symbol, "call": call, "qty": qty, "gain": round(gain, 2)})
                if len(trades) == c.PAPER_POSITIONS:
                    break
            cash = round(cash + sum(t["gain"] for t in trades), 2)
            if cash <= c.PAPER_CASH * c.STOP_AT:
                halted = session
        line.append({"session": session, "cash": cash, "trades": trades})
    return {"who": who, "cash": cash, "halted": halted, "line": line}


def holding(rows, phase):
    """Rs 10,000 in the Nifty over the same sessions, before charges."""
    counted = usable(rows, phase)
    days = sorted((r["session"], r["open_close"][c.INDEX]) for r in rows
                  if r["type"] == "outcome" and r["horizon"] == "1d" and r["session"] in counted)
    return [{"session": s, "cash": round(c.PAPER_CASH * close / days[0][1][0], 2)} for s, (_, close) in days]
