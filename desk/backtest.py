"""How the simple rules did in the past. Only the rules: a model may remember old prices from
its training, so testing it on past dates would flatter it."""
from statistics import mean, stdev

from . import baselines, brief, config as c, market
from .results import after_costs
from .run import call


def run(at=None):
    at = at or market.now()
    data = {s: market.daily(s, at) for s in c.UNIVERSE}
    days = sorted(set.intersection(*(set(d) for d in data.values())))
    tally = {n: {h: {"hits": [], "net": []} for h in c.HORIZONS} for n in baselines.ALL}
    for i in range(brief.NEEDED + 1, len(days) - max(c.HORIZONS.values()) + 1):
        today = {n: {h: ([], []) for h in c.HORIZONS} for n in baselines.ALL}
        for d in data.values():
            f = brief.figures([d[x] for x in days[max(0, i - 251):i]])
            entry = d[days[i]][0]
            for name, rule in baselines.ALL.items():
                for h, p in rule(f).items():
                    side, exit_ = call(p), d[days[i + c.HORIZONS[h] - 1]][3]
                    if side == "PASS":
                        continue
                    hits, nets = today[name][h]
                    hits.append(exit_ > entry if side == "UP" else exit_ < entry)
                    if h == "1d" or side == "UP":
                        nets.append(after_costs(side, entry, exit_, c.PAPER_CASH / c.PAPER_POSITIONS, h != "1d"))
        for name in tally:
            for h, (hits, nets) in today[name].items():
                if hits:
                    tally[name][h]["hits"].append((sum(hits), len(hits)))
                if nets:
                    tally[name][h]["net"].append(mean(nets))
    first, last = days[brief.NEEDED + 1], days[-1]
    out = []
    for name, by in tally.items():
        for h, t in by.items():
            out.append({"rule": name, "horizon": h, "calls": sum(n for _, n in t["hits"]),
                        "hit_rate": sum(x for x, _ in t["hits"]) / sum(n for _, n in t["hits"]),
                        "daily_hit_sd": stdev(x / n for x, n in t["hits"]),
                        "net_pct": mean(t["net"])})
    return first, last, out
