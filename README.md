# Hearthing

A research desk where Claude, ChatGPT and a statistical model each say UP or DOWN for 15 large NSE stocks. It locks their answers before the market opens, and scores them against what happened. Paper money only. Nothing here can place an order.

| Part | What it does | Start it |
|---|---|---|
| `live-chart/` | Live candles and a paper lab for quick manual trials | `python3 live-chart/server.py`, port 8750 |
| `desk/` | The daily forecast, the locked journal, scoring, the paper account and the dashboard | `python3 -m desk open`, port 8760 |
| [sangama](https://github.com/pankqx/sangama) | The meeting between the two models | Called by the desk |
| `research/` | Trains and tests the statistical model | `python3 research/train_maths.py` |
| `docs/` | The public site with a made-up example | GitHub Pages |

- [RUNBOOK.md](RUNBOOK.md): set it up and run it each day
- [RULES.md](RULES.md): how forecasts are scored, and when real money is allowed
- [ARCHITECTURE.md](ARCHITECTURE.md): how the parts fit together and why
- [TASKS.md](TASKS.md): what is done and what comes next

Needs Python 3.10 or newer on Linux or macOS. Tests: `python3 -m unittest`.
