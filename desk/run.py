"""The two daily jobs: lock a forecast before the open, score it after the close."""
import json
import subprocess
import sys

from . import baselines, brief, config as c, journal, market


class RunError(Exception):
    pass


def meeting(pack):
    """Hand the brief to sangama and get both models' answers back."""
    if not (c.SANGAMA_DIR / "council.py").exists():
        raise RunError(f"sangama is not at {c.SANGAMA_DIR}. Clone it next to hearthing.")
    done = subprocess.run([sys.executable, "council.py"], cwd=c.SANGAMA_DIR, text=True,
                          input=json.dumps(pack), capture_output=True)
    if done.returncode:
        raise RunError(f"sangama failed: {done.stderr.strip()[-300:]}")
    return json.loads(done.stdout)


def call(p):
    return "UP" if p >= c.CALL_AT else "DOWN" if p <= round(1 - c.CALL_AT, 6) else "PASS"


def forecasts(pack, met):
    """Every forecaster in one shape: {who: {symbol: {"1d": [p, call], "5d": [p, call]}}}."""
    def solo(answer):
        return {s: {h: [f[f"p_up_{h}"], call(f[f"p_up_{h}"])] for h in c.HORIZONS}
                for s, f in answer["forecasts"].items()}

    def joint(rows):
        return {s: {h: [f[f"p_up_{h}"], f[f"call_{h}"]] for h in c.HORIZONS} for s, f in rows.items()}
    out = {name: solo(a) for name, a in met["blind"].items()}
    if "blind_average" in met:
        out["blind_average"] = joint(met["blind_average"])
    if "team" in met:
        out["team"] = joint(met["team"])
    for name, rule in baselines.ALL.items():
        out[name] = {f["symbol"]: {h: [p, call(p)] for h, p in rule(f).items()} for f in pack["stocks"]}
    return out


def prepare(at):
    """The brief for the next session. Stops if any stock's newest candle is not the expected one."""
    session, as_of = market.target(at)

    def rows(symbol):
        candles = market.daily(symbol, at)
        if not candles or max(candles) != as_of:
            raise RunError(f"{symbol}: the newest completed candle is {max(candles, default='missing')}, "
                           f"expected {as_of}. Try later, or check desk/config.py for a missed holiday.")
        if len(candles) <= brief.NEEDED:
            raise RunError(f"{symbol} has under {brief.NEEDED} days of history")
        return [candles[d] for d in sorted(candles)]
    index = rows(c.INDEX)
    return session, brief.build(session, as_of, index, {s: rows(s) for s in c.UNIVERSE})


def forecast(clock=market.now, meet=meeting):
    session, pack = prepare(clock())
    if any(r["session"] == session.isoformat() for r in journal.of("forecast", journal.read())):
        raise RunError(f"The forecast for {session} is already locked. Each session gets one.")
    met = meet(pack)
    if not met["blind"]:  # nothing to lock, so the session can be tried again
        raise RunError("Neither model answered, so nothing was locked. "
                       + " ".join(f"{k}: {v}." for k, v in met["errors"].items()))
    locked = clock()
    row = {"type": "forecast", "protocol": c.PROTOCOL, "session": session.isoformat(),
           "phase": "study" if session >= c.STUDY_START else "rehearsal",
           "locked": locked.isoformat(timespec="seconds"), "late": locked >= market.deadline(session),
           "brief": pack, "meeting": met, "forecasts": forecasts(pack, met)}
    if not journal.append(row, ("type", "session")):
        raise RunError(f"Another run locked {session} first. This one was not saved.")
    return row


def score(clock=market.now):
    """Record what happened for every forecast whose last candle is now complete."""
    at, rows, cache, added, problems = clock(), journal.read(), {}, [], []
    done = {(r["session"], r["horizon"]) for r in journal.of("outcome", rows)}
    today = at.date()
    for f in journal.of("forecast", rows):
        start = today.fromisoformat(f["session"])
        for h, n in c.HORIZONS.items():
            end = market.step(start, n - 1) if n > 1 else start
            if (f["session"], h) in done or at < at.combine(end, c.DAY_DONE, c.IST):
                continue
            moves = {}
            try:
                for s in (c.INDEX, *(x["symbol"] for x in f["brief"]["stocks"])):
                    if s not in cache:
                        cache[s] = market.daily(s, at)
                    if start not in cache[s] or end not in cache[s]:
                        raise market.MarketError(f"{s}: no candle for {start} or {end} yet")
                    moves[s] = [cache[s][start][0], cache[s][end][3]]
            except market.MarketError as e:
                problems.append(f"{f['session']} {h}: {e}")
                continue
            row = {"type": "outcome", "session": f["session"], "horizon": h, "exit_session": end.isoformat(),
                   "scored": at.isoformat(timespec="seconds"), "open_close": moves}
            if journal.append(row, ("type", "session", "horizon")):
                added.append(row)
    return added, problems
