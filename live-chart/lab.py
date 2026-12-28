"""Paper lab: blind forecasts by two models, scored on real candles.

How a trial stays honest:
- The models see six completed closes per stock, rescaled to start at 100, with no names.
- The server keeps the inputs and the lock time. The page cannot change either.
- Entry is the open of the first candle that starts AFTER the picks are locked.
  Exit is the close of the sixth candle, so nothing already visible is scored.
- A trial whose candles are missing is marked void with the reason, never guessed.
"""
import json
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
JOURNAL = Path(__file__).resolve().parent / "lab-journal.jsonl"
KEYS, MODELS, CHOICES = "ABC", ("Astra", "Opus"), ("A", "B", "C", "PASS", "SKIP")
STEPS = 6
BUDGET = 10_000
SECONDS = {"5m": 300, "15m": 900, "1d": 86400}
WORDS = {"5m": "5 minute", "15m": "15 minute", "1d": "daily"}
LOCK_WITHIN = {"5m": 15 * 60, "15m": 45 * 60, "1d": 12 * 3600}
OPEN, CLOSE = 9 * 3600 + 15 * 60, 15 * 3600 + 30 * 60
DAY_DONE = 15 * 3600 + 45 * 60  # closing auction is over and the daily close is final

pending = {}
_lock = threading.Lock()
now = time.time


class LabError(Exception):
    pass


def ist(t):
    return datetime.fromtimestamp(t, IST)


def midnight(t):
    return int(ist(t).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def session(rows, frame):
    """Regular-session candles only. The closing auction is not a normal candle."""
    if frame == "1d":
        return rows
    return [r for r in rows if OPEN <= r[0] - midnight(r[0]) < CLOSE]


def done_at(t, frame):
    return t + (DAY_DONE if frame == "1d" else SECONDS[frame])


def prepare(symbols, frame, candles):
    symbols = [str(s).strip().upper() for s in symbols]
    if frame not in SECONDS:
        raise LabError("Pick 5 minute, 15 minute or daily candles.")
    if len(symbols) != 3 or len(set(symbols)) != 3 or not all(symbols):
        raise LabError("Enter three different NSE stocks.")
    t = now()
    if frame != "1d":
        last_lock = midnight(t) + CLOSE - STEPS * SECONDS[frame]
        if t >= last_lock:
            raise LabError(f"A {WORDS[frame]} trial needs six more candles before 3:30 PM, so it must start "
                           f"before {ist(last_lock):%-I:%M %p}. Use daily candles, or try on the next trading day.")
    series, times, source = [], None, ""
    for s in symbols:
        out = candles(s, frame)
        source = out["source"]
        rows = [r for r in session(out["candles"], frame) if done_at(r[0], frame) + 15 <= t][-STEPS:]
        stamps = [r[0] for r in rows]
        if len(rows) < STEPS:
            raise LabError(f"{s} has fewer than six completed candles.")
        if frame != "1d":
            if t - done_at(stamps[-1], frame) > 2 * SECONDS[frame]:
                raise LabError(f"The newest completed candle for {s} is from {ist(stamps[-1]):%-d %b, %-I:%M %p}. "
                               "The market is shut or the feed is delayed, so this trial would not be fair.")
            if stamps[-1] - stamps[0] != (STEPS - 1) * SECONDS[frame]:
                raise LabError(f"{s} does not have six candles in a row today yet. "
                               f"Try again {'after 9:45 AM' if frame == '5m' else 'after 10:45 AM'}.")
        if times is not None and stamps != times:
            raise LabError("The three stocks do not have candles at the same times. Try again in a moment.")
        if rows[-1][4] > BUDGET:
            raise LabError(f"One share of {s} costs more than the ₹{BUDGET:,} budget.")
        times = stamps
        series.append([round(r[4], 2) for r in rows])
    trial = {"id": secrets.token_hex(5), "symbols": symbols, "frame": frame, "source": source,
             "times": times, "closes": series, "prepared": int(t)}
    with _lock:
        for old in [k for k, v in pending.items() if t - v["prepared"] > 86400]:
            del pending[old]
        pending[trial["id"]] = trial
    return {**trial, "prompt": prompt(trial), "lock_by": int(t) + LOCK_WITHIN[frame]}


def prompt(trial):
    lines = "\n".join(f"{k}: " + ", ".join(f"{100 * v / c[0]:.3f}" for v in c)
                      for k, c in zip(KEYS, trial["closes"]))
    return (f"Paper experiment, no real money. Below are six consecutive {WORDS[trial['frame']]} closes for three "
            f"anonymous stocks, each rescaled to start at 100.\n\n{lines}\n\n"
            "One stock can be bought at the open of the next candle and is sold at the close of the sixth candle "
            "from there. Costs apply. Choose the one with the best expected return after costs, or PASS to stay in "
            "cash. Use only these numbers and do not look anything up.\n\n"
            "Start your answer with exactly one line: PICK: A, PICK: B, PICK: C or PICK: PASS. "
            "Then give your reasoning and the main risk in under 60 words.")


def momentum(closes):
    gains = [c[-1] / c[0] - 1 for c in closes]
    return KEYS[gains.index(max(gains))] if max(gains) > 0 else "PASS"


def lock(trial_id, picks, notes):
    t = now()
    with _lock:
        trial = pending.get(trial_id)
        if not trial:
            raise LabError("This trial is no longer open. Prepare a new one.")
        if any(picks.get(m) not in CHOICES for m in MODELS):
            raise LabError("Choose A, B, C, PASS or SKIP for each model.")
        if all(picks[m] == "SKIP" for m in MODELS):
            raise LabError("Record at least one model's pick.")
        frame = trial["frame"]
        late = t - trial["prepared"] > LOCK_WITHIN[frame]
        if frame != "1d":
            late = late or t >= midnight(trial["prepared"]) + CLOSE - STEPS * SECONDS[frame]
        elif not late:
            # Another day must not have opened or closed since the prompt was made.
            late = any(trial["prepared"] < midnight(t) - back + edge <= t
                       for edge in (OPEN, DAY_DONE) for back in (0, 86400))
        if late:
            del pending[trial_id]
            raise LabError("Too much time has passed since the prompt was made, so newer prices are already out. "
                           "Prepare a new trial.")
        row = {**trial, "locked": int(t),
               "picks": {**{m: picks[m] for m in MODELS}, "Momentum": momentum(trial["closes"])},
               "notes": {m: str(notes.get(m) or "")[:5000] for m in MODELS}}
        append({"type": "trial", **row})
        del pending[trial_id]
    return row


def append(row):
    with JOURNAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def journal():
    trials = {}
    if JOURNAL.exists():
        for line in JOURNAL.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            kind = row.pop("type")
            if kind == "trial":
                trials[row["id"]] = row
            elif row["id"] in trials:
                trials[row["id"]]["result"] = row
    return list(trials.values())


def cost(buy, sell, frame):
    """Zerodha charges for NSE equity, from zerodha.com/charges on 28 Dec 2026."""
    turnover = buy + sell
    exchange, sebi = turnover * 0.0000307, turnover * 0.000001
    if frame == "1d":  # held overnight, so delivery
        brokerage, stt, stamp, dp = 0, turnover * 0.001, buy * 0.00015, 15.34
    else:
        brokerage = min(buy * 0.0003, 20) + min(sell * 0.0003, 20)
        stt, stamp, dp = sell * 0.00025, buy * 0.00003, 0
    return brokerage + stt + stamp + dp + exchange + sebi + 0.18 * (brokerage + exchange + sebi)


def due(trial):
    """When the last candle should be complete. For daily trials, the earliest possible day."""
    f = trial["frame"]
    if f == "1d":
        return midnight(first_slot(trial)) + (STEPS - 1) * 86400 + DAY_DONE
    return first_slot(trial) + STEPS * SECONDS[f]


def first_slot(trial):
    t, f = trial["locked"], trial["frame"]
    if f == "1d":
        return midnight(t) if t < midnight(t) + OPEN else midnight(t) + 86400
    return (t // SECONDS[f] + 1) * SECONDS[f]


def score(trial, candles):
    """The result row, or None while candles are still to come."""
    f, t, start = trial["frame"], now(), first_slot(trial)
    if t < due(trial) + 120:
        return None
    void = lambda why: {"id": trial["id"], "scored": int(t), "void": why}
    legs, times = [], None
    for s in trial["symbols"]:
        rows = [r for r in session(candles(s, f)["candles"], f)
                if r[0] >= start and done_at(r[0], f) + 120 <= t]
        if f == "1d":
            rows = rows[:STEPS]
            if len(rows) < STEPS:
                return None if t - start < 21 * 86400 else void(f"{s} has missing daily candles")
        else:
            wanted = [start + i * SECONDS[f] for i in range(STEPS)]
            rows = [r for r in rows if r[0] in wanted]
            if [r[0] for r in rows] != wanted:
                # Give a slow feed time to catch up before giving up on the trial.
                return None if t - due(trial) < 3600 else void(f"{s} has missing candles")
        if times is not None and [r[0] for r in rows] != times:
            return void("The three stocks did not trade on the same days")
        times = [r[0] for r in rows]
        legs.append((rows[0][1], rows[-1][4]))
    pnl = {}
    for who, pick in trial["picks"].items():
        if pick == "SKIP":
            pnl[who] = None
        elif pick == "PASS":
            pnl[who] = 0
        else:
            entry, exit_ = legs[KEYS.index(pick)]
            qty = int(BUDGET // entry)
            pnl[who] = round(qty * (exit_ - entry) - cost(qty * entry, qty * exit_, f), 2) if qty else 0
    return {"id": trial["id"], "scored": int(t), "entry_time": times[0], "exit_time": times[-1],
            "entry": [round(a, 2) for a, _ in legs], "exit": [round(b, 2) for _, b in legs], "pnl": pnl}


def board(candles, feed_error):
    """Every trial, after scoring any that have come due."""
    problem = ""
    with _lock:
        trials = journal()
        for trial in trials:
            if "result" in trial:
                continue
            trial["due"] = due(trial)
            try:
                result = score(trial, candles)
            except feed_error as e:
                problem = str(e)
                continue
            if result:
                append({"type": "result", **result})
                trial["result"] = result
    return {"trials": trials[::-1], "problem": problem}
