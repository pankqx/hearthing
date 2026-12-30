"""The locked journal and the two paper accounts, always recomputed from it."""
import json
from datetime import datetime

from desk import config as c
from desk.results import cost
from .rules import CASH, PICKS, SLIPPAGE


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line] if path.exists() else []


def add(path, entry):
    """Append one lock. Nothing already written is changed."""
    if any(e["session"] == entry["session"] for e in read(path)):
        raise ValueError(f"Picks for {entry['session']} are already locked")
    with path.open("a") as f:
        f.write(json.dumps(entry) + "\n")


def replay(entries, name, bars, days):
    """Trade one book at each review's first open. Returns the account and its closed trades."""
    cash, held, closed, missed = float(CASH), {}, [], []
    worth = lambda s, day: held[s][0] * latest(bars[s], day)[1]
    for e in entries:
        session = datetime.fromisoformat(e["session"]).date()
        if session not in days:
            continue
        before = days[days.index(session) - 1]
        for s in [s for s in held if s not in e[name]]:
            if session not in bars[s]:
                missed.append((s, e["session"], "could not be sold"))
                continue
            q, paid = held.pop(s)
            got = q * bars[s][session][0] * (1 - SLIPPAGE)
            # the buying side's charges were taken when it was bought
            fee = cost(0, got, "1d")
            cash += got - fee
            closed.append((s, 100 * ((got - fee) / paid - 1)))
        equity = cash + sum(worth(s, before) for s in held)
        for s in e[name]:
            if s in held or len(held) >= PICKS:
                continue
            if session not in bars.get(s, {}):
                missed.append((s, e["session"], "did not trade"))
                continue
            price = bars[s][session][0] * (1 + SLIPPAGE)
            scale = bars[s][before][3] / bars[s][before][1] if before in bars[s] else 1  # rupees per adjusted rupee
            count = int(min(equity / PICKS, cash * .998) // (price * scale))
            if count < 1:
                missed.append((s, e["session"], "one share costs more than a slot"))
                continue
            spent = count * price * scale
            fee = cost(spent, 0, "1d") - 15.34  # the depository fee is charged on sales only
            cash -= spent + fee
            held[s] = (count * scale, spent + fee)
    last = days[-1]
    return {"value": cash + sum(worth(s, last) for s in held), "cash": cash, "closed": closed, "missed": missed,
            "open": [(s, 100 * (worth(s, last) / paid - 1)) for s, (_, paid) in held.items()]}


def latest(bars, day):
    return bars[max(d for d in bars if d <= day)]


def index(entries, prices):
    """Percent change of the index from the first review's open to the latest close."""
    start = datetime.fromisoformat(entries[0]["session"]).date()
    return 100 * (prices[max(prices)][1] / prices[start][0] - 1) if start in prices else None


def due(entries, session, step, hold):
    """True when `session` is a review: the first ever, or HOLD sessions after the last."""
    return not entries or session >= step(datetime.fromisoformat(entries[-1]["session"]).date(), hold)
