"""python3 -m picker rank | lock SYMBOL... --why "..." | score"""
import argparse
import os
import sys
from datetime import date
from pathlib import Path

from desk import config as c
from desk.market import MarketError, deadline, now, step, target
from . import book, feed, rules

JOURNAL = Path(os.environ.get("PICKER_JOURNAL", c.ROOT / "picker-journal.jsonl"))


def ranked(at):
    session, signal = target(at)
    bars, days, ordinary, failed = feed.market(at)
    if days[-1] != signal:
        raise ValueError(f"Latest prices are from {days[-1]}, expected {signal}")
    return session, signal, rules.rank(bars, days, ordinary), failed


def main():
    p = argparse.ArgumentParser(prog="picker", description=__doc__)
    p.add_argument("what", choices=("rank", "lock", "score"))
    p.add_argument("symbols", nargs="*", help="the checked list, five symbols from the top 25")
    p.add_argument("--why", default="", help="why the checked list differs from the rule")
    a, at = p.parse_args(), now()
    entries = book.read(JOURNAL)
    if a.what == "score":
        if not entries:
            return print("Nothing is locked yet")
        bars, days, _, _ = feed.market(at)
        for name in ("rule", "checked"):
            r = book.replay(entries, name, bars, days)
            print(f"{name}: Rs {r['value']:,.0f} (cash {r['cash']:,.0f})")
            for label in ("open", "closed"):
                print(f"  {label}:", ", ".join(f"{s} {x:+.1f}%" for s, x in r[label]) or "none")
            if r["missed"]:
                print("  missed:", r["missed"])
        change = book.index(entries, feed.history(feed.INDEX, at))
        return print("Nifty 500:", "not started" if change is None else f"{change:+.1f}%")

    session, signal, order, failed = ranked(at)
    review = book.due(entries, session, step, rules.HOLD)
    if a.what == "rank":
        print(f"Prices to {signal}. Next session {session}. Review due: {'yes' if review else 'no'}. "
              f"No prices for: {', '.join(failed) or 'none'}")
        for i, (s, score) in enumerate(order[:25], 1):
            print(f"{i:2d} {s:12s} {score:.2f}")
        return print("rule picks:", *rules.choose(order, entries[-1]["rule"] if entries else []))
    top = [s for s, _ in order[:25]]
    if not review:
        raise ValueError(f"The next review is {step(date.fromisoformat(entries[-1]["session"]), rules.HOLD)}")
    if len(set(a.symbols)) != rules.PICKS or not set(a.symbols) <= set(top) or not a.why:
        raise ValueError("Give five different symbols from the top 25, and --why")
    if now() >= deadline(session):
        raise ValueError("Too late: the session is about to open")
    book.add(JOURNAL, {"protocol": rules.PROTOCOL, "locked": now().isoformat(timespec="seconds"),
                       "signal": str(signal), "session": str(session),
                       "rule": rules.choose(order, entries[-1]["rule"] if entries else []),
                       "checked": a.symbols, "why": a.why, "top": order[:25]})
    print(f"Locked for {session}. Next review {step(session, rules.HOLD)}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, MarketError, OSError) as e:
        sys.exit(str(e))
