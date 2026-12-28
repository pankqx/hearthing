# Architecture

## One forecast, start to finish

```
live-chart  ->  desk: brief  ->  sangama: meeting  ->  desk: journal  ->  desk: score  ->  dashboard
 prices         derived           1 blind               locked before      after 3:45 PM
                figures only      2 challenge           9:00 AM
                                  3 team
```

1. **Prices.** The desk reads completed daily candles from the live chart's API. If any stock's newest candle is not from the last session, the run stops.
2. **Brief.** `desk/brief.py` turns prices into figures: returns, distance from averages, RSI, volatility, volume, strength against the Nifty. Both models get the same text.
3. **Meeting.** sangama asks each model alone, then shows each the other's answer once, then averages the two revised answers. See its [PROTOCOL.md](https://github.com/pankqx/sangama/blob/main/PROTOCOL.md).
4. **Lock.** The brief, both first answers, both revised answers and the team call go into `journal.jsonl` as one record.
5. **Score.** After the close, the desk records the open and close and compares every forecaster with four simple rules.

## Two questions per stock

| Name | Question | Paper trade it stands for |
|---|---|---|
| `1d` | Will the close be above the same day's open? | Buy or sell at the open, exit the same day |
| `5d` | Will the close of the fifth session be above the first day's open? | Buy at the open, hold for five sessions |

Both start at the open because that is the first price anyone can trade after the forecast is locked. The overnight jump is not counted, since nobody could have earned it.

## Who is scored

| Forecaster | Why it is there |
|---|---|
| Claude alone, GPT alone | The first answers, before either saw the other |
| Average, no discussion | Shows what two opinions give without any debate |
| Team call | After the challenge. **If it does not beat the plain average, the debate adds nothing** |
| Always up, momentum, reversal, indicators | Simple rules. "Indicators" is a plain signal service: 50-day trend with an RSI limit |

## Choices and their reasons

| Choice | Reason |
|---|---|
| The models run through the Claude Code and Codex command line tools | Both work on your existing subscriptions, so no API key is needed. API routes exist as a backup |
| No raw prices leave the computer | Upstox allows private research and paper trading but not passing market data to third parties. Derived figures also give the models less to recognise from training |
| No web access or tools for the models | Both must see the same information. News would have to go into the shared brief (task 9) |
| The models are tested only on sessions after their training ended | They may remember older prices, which would make past results look better than they are. The simple rules are tested back to 2022 |
| A formula makes the team call | A third model call could be swayed by whichever answer sounds more confident |
| A missing model stays missing | Swapping in another model would put the wrong name on a forecast |
| Hash-chained journal | An edited or deleted forecast is detected. It does not prove the time to an outsider (task 8) |
| Python standard library only | Nothing to install or keep updated |

## Limits to remember

- The 15 stocks were picked in December 2026 from today's large companies. That makes the test since 2022 of the simple rules a little too kind.
- Paper trades use the official open and close. Since 3 August 2026 the close comes from an auction after 3:15 PM, and an intraday position must be closed before it. Real exits would differ a little.
- Yahoo is an unofficial source and can change without notice. Upstox is the better feed once you have a token.
- The stocks move together, so 15 forecasts in one day are worth far fewer than 15 separate tests.

## Files

| File | Job |
|---|---|
| `desk/config.py` | Stocks, times, holidays, limits. Every choice that can change a result |
| `desk/market.py` | Sessions, deadlines, completed candles |
| `desk/brief.py`, `desk/baselines.py` | What the models read, and the simple rules |
| `desk/run.py` | Lock a forecast, score a session |
| `desk/auto.py` | Runs everything by itself: timer, retries, notifications |
| `desk/journal.py` | The append-only record |
| `desk/results.py`, `desk/backtest.py` | Scores, paper account, test since 2022 |
| `desk/web.py`, `desk/dashboard.html` | The read-only dashboard |
