"""Hands-off running. A timer calls tick() every 30 minutes while the computer is on. Each call
does what is due and leaves the rest, so a closed laptop only delays the work."""
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import config as c, journal, market, results, run

UNITS = Path.home() / ".config/systemd/user"
NAMES = ("hearthing-chart.service", "hearthing-desk.service", "hearthing-auto.timer")


def notify(title, text):
    print(f"{title}: {text}", flush=True)
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "--app-name=Hearthing", title, text], capture_output=True)


def state_file():
    return c.JOURNAL.with_name("auto-state.json")


def load():
    try:
        return json.loads(state_file().read_text())
    except (OSError, ValueError):
        return {}


def nice(session):
    return datetime.fromisoformat(session).strftime("%a %-d %b")


def summary(row):
    who = next(n for n in results.MODELS if n in row["forecasts"])
    calls = sorted(row["forecasts"][who].items(), key=lambda x: -abs(x[1]["1d"][0] - .5))
    ups = sum(v["1d"][1] == "UP" for _, v in calls)
    best = ", ".join(f"{s} {v['1d'][1]} {100 * v['1d'][0]:.0f}%" for s, v in calls[:3])
    missing = "" if who == "final" else f" No final call: only {', '.join(row['meeting']['blind'])} answered."
    return f"{ups} UP, {len(calls) - ups} DOWN. Strongest: {best}.{missing}"


def report(rows, outcome):
    """How the final call did on one scored session."""
    f = next(r for r in journal.of("forecast", rows)
             if r["session"] == outcome["session"] and r["protocol"] == c.PROTOCOL)
    calls = [(v["1d"][1], *outcome["open_close"][s]) for s, v in f["forecasts"].get("final", {}).items()]
    right = sum(z > a if call == "UP" else z < a for call, a, z in calls)
    cash = results.paper(rows, f["phase"], "final")["cash"]
    return f"{right} of {len(calls)} calls right. Paper account Rs {cash:,.0f}."


def wait_after(attempts):
    """When the next try is allowed after failed attempts for one session."""
    if not attempts:
        return None
    gap = min(c.RETRY * 2 ** (len(attempts) - 1), timedelta(hours=2))
    return datetime.fromisoformat(attempts[-1]["at"]) + gap


def step(at, clock, meet, state, say):
    added, _ = run.score(lambda: at)
    rows = journal.read()
    live = {r["session"] for r in journal.of("forecast", rows)
            if r["phase"] != "replay" and r["protocol"] == c.PROTOCOL}
    for r in added:
        if r["horizon"] == "1d" and r["session"] in live:
            say(f"Result for {nice(r['session'])}", report(rows, r))

    try:
        session = market.target(at)[0].isoformat()
    except market.MarketError:
        session = None  # the market is open
    if session and session not in live:
        again = wait_after([r for r in journal.of("attempt", rows)
                            if r["session"] == session and r["protocol"] == c.PROTOCOL])
        if again and at < again:
            return
        try:
            row = run.forecast(clock, meet, patient=True)
            say(f"Forecast for {nice(session)}", "Locked too late, so it will not count." if row["late"] else summary(row))
        except (run.RunError, market.MarketError) as e:
            if state.get("problem") != [session, str(e)]:  # say each problem once
                say("Forecast needs attention", f"{e} It will try again by itself.")
                state["problem"] = [session, str(e)]
        return

    if session is None and at.time() >= c.REPLAY_STOPS or at.isoformat() < state.get("replay_after", ""):
        return
    try:
        for _ in range(c.REPLAY_PER_RUN):
            if not run.replay(clock, meet):
                break
            if not run.replay_left(journal.read()):
                say("Past test complete", f"Open http://localhost:{c.PORT} to see it.")
    except (run.RunError, market.MarketError) as e:
        print(e, flush=True)  # usually the usage limit, and the daily forecast matters more
        state["replay_after"] = (at + timedelta(hours=2)).isoformat()


def tick(clock=market.now, meet=run.meeting, say=notify):
    market.ensure_chart()
    market.wait_for_prices()
    state = load()
    try:
        step(clock(), clock, meet, state, say)
    finally:
        state_file().write_text(json.dumps(state))
    return 0


def units(python, path):
    """The systemd files, as {name: text}. % is special to systemd."""
    def service(what, args, folder, extra=""):
        return (f"[Unit]\nDescription=Hearthing {what}\n\n[Service]\nWorkingDirectory={str(folder).replace('%', '%%')}\n"
                f"Environment=\"PATH={path.replace('%', '%%')}\"\nEnvironment=PYTHONUNBUFFERED=1\n"
                f"ExecStart=\"{python.replace('%', '%%')}\" {args}\n{extra}")
    stay = "Restart=always\nRestartSec=60\n\n[Install]\nWantedBy=default.target\n"
    return {
        "hearthing-chart.service": service("live chart", "server.py", c.CHART_DIR, stay),
        "hearthing-desk.service": service("dashboard", "-m desk open", c.ROOT, stay),
        "hearthing-auto.service": service("daily work", "-m desk auto", c.ROOT, "Type=oneshot\n"),
        "hearthing-auto.timer": "[Unit]\nDescription=Hearthing daily work, every 30 minutes\n\n[Timer]\n"
                                "OnCalendar=*:0/30\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n"}


def systemctl(*args):
    done = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)
    if done.returncode:
        raise run.RunError(f"systemctl {' '.join(args)}: {done.stderr.strip()}")


def install():
    import os
    if not shutil.which("systemctl"):
        raise run.RunError("This needs Linux with systemd. RUNBOOK.md shows the commands to run by hand.")
    UNITS.mkdir(parents=True, exist_ok=True)
    for name, text in units(sys.executable, os.environ["PATH"]).items():
        (UNITS / name).write_text(text)
    systemctl("daemon-reload")
    systemctl("enable", "--now", *NAMES)
    systemctl("start", "--no-block", "hearthing-auto.service")
    print(f"\nInstalled. It now runs by itself whenever you are logged in to this computer.\n"
          f"Dashboard: http://localhost:{c.PORT}\nStop it with: python3 -m desk uninstall")
    return 0


def uninstall():
    systemctl("disable", "--now", *NAMES)
    for name in units("", ""):
        (UNITS / name).unlink(missing_ok=True)
    systemctl("daemon-reload")
    print("It no longer runs by itself. Your journal is untouched.")
    return 0
