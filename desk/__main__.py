"""python3 -m desk <command>"""
import shutil
import subprocess
import sys

from . import auto, backtest, config as c, journal, market, results, run

HELP = """python3 -m desk <command>

  install    Check everything, then run by itself from now on (Linux).
  uninstall  Stop running by itself.
  check      Is everything installed, signed in and up to date?
  brief      Show the brief for the next session. Asks no model, costs nothing.
  forecast   Ask both models and lock the forecast for the next session.
  replay     Test both models on the next past session they cannot remember.
  score      Score every forecast whose prices are in.
  results    Print the scoreboard.
  baseline   Test the simple rules on the last four years.
  auto       Do whatever is due now. The timer runs this every 30 minutes.
  open       Start the dashboard at http://localhost:8760"""


def pct(x, digits=1):
    return "-" if x is None else f"{100 * x:.{digits}f}%"


def check():
    good = True

    def line(ok, text, fix=""):
        nonlocal good
        good &= ok
        print(("ok    " if ok else "FIX   ") + text + ("" if ok else f"\n      {fix}"))
    line(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]}", "Install Python 3.10 or newer")
    line((c.SANGAMA_DIR / "council.py").exists(), f"sangama at {c.SANGAMA_DIR}",
         "git clone https://github.com/pankqx/sangama next to hearthing")
    for tool, status, login in (("claude", ["claude", "auth", "status"], "claude auth login"),
                                ("codex", ["codex", "login", "status"], "codex login")):
        if not shutil.which(tool):
            line(False, f"{tool} is not installed", "See RUNBOOK.md, First time")
            continue
        ok = subprocess.run(status, capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
        line(ok, f"{tool} is signed in" if ok else f"{tool} is not signed in", f"Run: {login}")
    try:
        market.ensure_chart()
        session, pack, _ = run.prepare(market.now())
        line(True, f"prices for {len(pack['stocks'])} stocks, ready to forecast {session}")
    except (market.MarketError, run.RunError) as e:
        line(False, "prices", str(e))
    try:
        line(True, f"journal has {len(journal.read())} records and no edits")
    except journal.JournalError as e:
        line(False, str(e), "Restore journal.jsonl from a backup")
    return 0 if good else 1


def forecast():
    market.ensure_chart()
    print("Asking both models. This can take several minutes.", flush=True)
    row = run.forecast()
    for step, error in row["meeting"]["errors"].items():
        print(f"Missing {step}: {error}")
    if row["late"]:
        print("Too late: this was locked after 9:00 AM, so it will not be scored.")
    print(f"Locked {row['session']} ({row['phase']}) at {row['locked']}\n")
    who = [n for n in results.MODELS if n in row["forecasts"]]
    if not who:
        return 1
    print(f"{'':12}" + "".join(f"{n:>16}" for n in who))
    for s in row["forecasts"][who[0]]:
        print(f"{s:12}" + "".join(
            "{:>10.2f} {:<5}".format(*row["forecasts"][n][s]["1d"]) for n in who))
    return 1 if row["meeting"]["errors"] else 0


def score():
    market.ensure_chart()
    added, problems = run.score()
    for r in added:
        print(f"Scored {r['session']} over {r['horizon']}")
    for p in problems:
        print(f"Waiting: {p}")
    if not added and not problems:
        print("Nothing new to score.")
    return show()


def show():
    rows = journal.read()
    for phase in c.PHASES:
        for h in c.HORIZONS:
            lines = results.table(rows, phase, h)
            if not lines[0]["sessions"]:
                continue
            print(f"\n{phase}, {h}, {lines[0]['sessions']} sessions")
            print(f"{'':16}{'calls':>7}{'missing':>9}{'right':>8}{'brier':>8}{'net/trade':>11}{'strong':>8}{'right':>8}")
            for x in lines:
                brier = "-" if x["brier"] is None else f"{x['brier']:.3f}"
                net = "-" if x["net_pct"] is None else f"{x['net_pct']:+.2f}%"
                print(f"{x['who']:16}{x['calls']:>7}{x['missing']:>9}{pct(x['hit_rate']):>8}{brier:>8}{net:>11}"
                      f"{x['strong_calls']:>8}{pct(x['strong_hit_rate']):>8}")
    return 0


def replay():
    market.ensure_chart()
    row = run.replay()
    print(f"Tested {row['session']}, {len(run.replay_left(journal.read()))} left" if row else "The past test is complete.")
    return 0


def install():
    if check():
        print("\nNot installed. Fix the lines above, then run this again.")
        return 1
    return auto.install()


def baseline():
    market.ensure_chart()
    first, last, lines = backtest.run()
    print(f"{first} to {last}, {len(c.UNIVERSE)} stocks\n{'':14}{'':4}{'calls':>7}{'right':>8}{'net/trade':>11}")
    for x in lines:
        print(f"{x['rule']:14}{x['horizon']:4}{x['calls']:>7}{pct(x['hit_rate']):>8}{x['net_pct']:>+10.2f}%")
    return 0


def show_brief():
    import json
    market.ensure_chart()
    print(json.dumps(run.prepare(market.now())[1], indent=1))
    return 0


def open_desk():
    from . import web
    market.ensure_chart()
    return web.serve()


COMMANDS = {"install": install, "uninstall": auto.uninstall, "auto": auto.tick, "replay": replay,
            "check": check, "brief": show_brief, "forecast": forecast, "score": score,
            "results": show, "baseline": baseline, "open": open_desk}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        sys.exit(HELP)
    try:
        sys.exit(COMMANDS[sys.argv[1]]())
    except (market.MarketError, run.RunError, journal.JournalError) as e:
        sys.exit(f"Stopped: {e}")
