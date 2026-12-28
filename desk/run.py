"""The two daily jobs: lock a forecast before the open, score it after the close."""
import json
import subprocess
import sys
from datetime import timedelta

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
        candles = {d: v for d, v in market.daily(symbol, at).items() if d <= as_of}
        if not candles or max(candles) != as_of:
            raise RunError(f"{symbol}: the newest completed candle is {max(candles, default='missing')}, "
                           f"expected {as_of}. Try later, or check desk/config.py for a missed holiday.")
        if len(candles) <= brief.NEEDED:
            raise RunError(f"{symbol} has under {brief.NEEDED} days of history")
        return [candles[d] for d in sorted(candles)]
    index = rows(c.INDEX)
    return session, brief.build(session, as_of, index, {s: rows(s) for s in c.UNIVERSE})


def locked_sessions(rows):
    return {r["session"] for r in journal.of("forecast", rows)}


def forecast(clock=market.now, meet=meeting, patient=False):
    """Lock the next session. With patient=True a failed model is recorded as an attempt and
    left for a later try, until c.ATTEMPTS is reached or the deadline is too close for another."""
    session, pack = prepare(clock())
    rows = journal.read()
    if session.isoformat() in locked_sessions(rows):
        raise RunError(f"The forecast for {session} is already locked. Each session gets one.")
    met = meet(pack)
    if patient and met["errors"]:
        tries = sum(r["session"] == session.isoformat() for r in journal.of("attempt", rows)) + 1
        again = tries < c.ATTEMPTS and clock() + 3 * c.RETRY < market.deadline(session)
        if not met["blind"] or again:
            at = clock().isoformat(timespec="seconds")
            journal.append({"type": "attempt", "session": session.isoformat(), "at": at,
                            "meeting": met}, ("type", "session", "at"))
    if not met["blind"]:  # nothing to lock, so the session can be tried again
        raise RunError("Neither model answered, so nothing was locked. "
                       + " ".join(f"{k}: {v}." for k, v in met["errors"].items()))
    if patient and met["errors"] and again:
        raise RunError("One model did not answer. " + " ".join(f"{k}: {v}." for k, v in met["errors"].items()))
    locked = clock()
    row = record(session, "study" if session >= c.STUDY_START else "rehearsal", locked,
                 locked >= market.deadline(session), pack, met)
    if not journal.append(row, ("type", "session")):
        raise RunError(f"Another run locked {session} first. This one was not saved.")
    return row


def record(session, phase, locked, late, pack, met):
    return {"type": "forecast", "protocol": c.PROTOCOL, "session": session.isoformat(), "phase": phase,
            "locked": locked.isoformat(timespec="seconds"), "late": late,
            "brief": pack, "meeting": met, "forecasts": forecasts(pack, met)}


def replay_left(rows):
    done, day, out = locked_sessions(rows), c.REPLAY[0], []
    while day <= c.REPLAY[1]:
        if day.isoformat() not in done:
            out.append(day)
        day = market.step(day, 1)
    return out


def replay(clock=market.now, meet=meeting):
    """Forecast the next past session as if it were that morning. Both models must answer."""
    left = replay_left(journal.read())
    if not left:
        return None
    session, pack = prepare(market.deadline(left[0]) - timedelta(minutes=30))
    met = meet(pack)
    if met["errors"]:
        raise RunError("Past test paused. " + " ".join(f"{k}: {v}." for k, v in met["errors"].items()))
    row = record(session, "replay", clock(), False, pack, met)
    journal.append(row, ("type", "session"))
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
