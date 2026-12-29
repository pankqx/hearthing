# Runbook

## First time

Put both repositories side by side:

```
mkdir -p ~/Projects/workstation && cd ~/Projects/workstation
git clone https://github.com/pankqx/hearthing
git clone https://github.com/pankqx/sangama
```

Sign in to both models with your subscriptions. No API key is needed.

```
npm install -g @anthropic-ai/claude-code @openai/codex
claude auth login
codex login
```

For the Upstox feed, put `UPSTOX_TOKEN=...` in `hearthing/live-chart/.env`. Without it the chart uses Yahoo.

Then check everything:

```
cd hearthing
python3 -m desk check
```

Every line should say ok. Go on to the next section.

## Let it run by itself

```
python3 -m desk install
```

This is the only setup. From then on, whenever you are logged in to the computer, it checks every 30 minutes and does what is due:

| When | What it does |
|---|---|
| After 3:45 PM | Scores the day, then locks the forecast for the next session |
| If a model fails | Tries again by itself, and tells you once |
| The rest of the time | Works through the test on past sessions, two in each run. It pauses from 1:00 PM on trading days, so the daily forecast has model allowance left |

You get a desktop notification for each forecast and each result. The dashboard is always at http://localhost:8760.

**The one thing it needs:** the computer must be on and logged in, with internet, for about half an hour some time between 3:45 PM and 9:00 AM. If it was closed at 3:45 PM, it catches up when you open it, and waits up to 5 minutes for the internet.

To see what it has been doing: `journalctl --user -u hearthing-auto`. To stop it: `python3 -m desk uninstall`.

## By hand

```
python3 -m desk score      # score what has finished
python3 -m desk forecast   # ask both models, lock the next session
python3 -m desk results    # print the scoreboard
```

Each forecast makes four model calls, two to each model, on your subscription limits.

After updating with `git pull`, run `python3 -m desk install` again.

## When something goes wrong

| Message | What to do |
|---|---|
| Today's session has started | Too late for today. Run it after 3:45 PM for the next session |
| The newest completed candle is ... expected ... | The feed is behind, or a holiday is missing from `desk/config.py`. Compare with the live chart |
| Missing blind.gpt or blind.claude | Usually signed out or out of usage. Run `python3 -m desk check`. That session stays recorded as missing |
| Already locked | Nothing to do. Each session gets one forecast |
| The journal was changed after it was written | Restore `journal.jsonl` from a backup |

## Keep safe

- `journal.jsonl` is your research data and is not in Git. **Copy it somewhere else every week.**
- Never commit `.env`, keys or the journal. Both repositories are public.
- Each December, add the next year's NSE holidays to `desk/config.py`. The desk stops rather than guess.

## Paying for API keys instead

Only needed if the subscriptions run out or end. In the shell that runs the desk:

```
pip install openai
export OPENAI_API_KEY=...  SANGAMA_GPT_ROUTE=openai
```

For Claude: `pip install anthropic`, `ANTHROPIC_API_KEY` and `SANGAMA_CLAUDE_ROUTE=anthropic`. Set a monthly spending limit in the provider's console first.
