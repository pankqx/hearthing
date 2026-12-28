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

## Each trading day

Do both any time between 3:45 PM and 9:00 AM the next trading day. The brief uses completed days only, so the evening is as good as the morning.

```
python3 -m desk score      # score what has finished
python3 -m desk forecast   # ask both models, lock the next session
```

To look at the results: `python3 -m desk open`, then http://localhost:8760.

Each forecast makes four model calls, two to each model, on your subscription limits.

## Run it automatically

**Do this only after deciding what happens to Claude Duet's 9:15 predictions.** Two jobs would do the same work twice, and 9:15 is after the market opens.

`crontab -e`, on a computer set to Indian time that is on at 4:30 PM:

```
30 16 * * 1-5 cd ~/Projects/workstation/hearthing && PATH=$HOME/.local/bin:/usr/local/bin:$PATH && (python3 -m desk score; python3 -m desk forecast) >> desk.log 2>&1
```

If `claude`, `codex` or `node` is somewhere else (`which claude codex node`), add that folder to `PATH`. A missed evening can be run by hand before 9:00 AM.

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
