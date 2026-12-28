# Rules

Proposed on 28 December 2026, protocol `desk-1`. They freeze when the study starts on **Monday 4 January 2027**. Until then every run is a rehearsal and is scored separately.

## Forecasts

1. One forecast per session, locked before 9:00 AM IST. The code refuses a second one.
2. Both models get the same brief. First answers are saved before either sees the other's.
3. 55% or more is UP, 45% or less is DOWN, anything between is PASS. The team makes a call only when both models lean the same way.
4. If one model fails, the automatic run tries both again, up to three times, and keeps a record of each try. After that, or close to 9:00 AM, it locks the answer it has. A late forecast is kept and not scored. A missing answer is counted as missing. Nothing is deleted or rewritten.
5. No model may place an order, see the journal, or change these rules.

## Scores

6. **Brier score** is the main measure: the average squared gap between the probability and what happened. Lower is better. Always saying 50% scores 0.250.
7. Hit rate, number of calls and return after costs are always shown together. A price that ends flat counts as wrong.
8. Costs are Zerodha's charges plus 0.05% slippage on each side.
9. Every result is compared with the four simple rules over the same sessions. Every model and rule is reported, including the ones that lose.

## Test on past sessions

The models are also run on the sessions from 2 November to 28 December 2026. Claude Opus 5.6 was trained on data up to October 2026 and GPT-6.3 Astra up to 18 May 2026, so neither can remember those prices. Each brief holds only what was known the evening before. Earlier months would not be a fair test.

- The date range was fixed on 28 December, before any result was seen. All sessions are reported.
- It gives an early answer: 38 sessions, with luck alone worth about 4 points of hit rate either way.
- It never counts towards the 60 live sessions. Once we have seen these results and changed anything because of them, they stop being a fair test.

## Changing something

10. After 4 January, a new prompt, model, stock list, limit or brief means a new protocol number in `desk/config.py` or `council.py`, a line in the log below, and a fresh count of sessions. Results from two protocols are never added together.
11. A bug fix that cannot change a forecast or a score needs no new number.

## Paper account

12. Rs 10,000. The two strongest one-day calls each session, half the account each, whole shares, no borrowing.
13. It stops for good if it falls to Rs 8,500.

## Real money

No real money until **all** of these are true:

- at least 60 study sessions are scored (1 April 2027 if none is missed)
- the team's average trade makes money after costs, and the low end of its 90% range is above zero
- the team's Brier score is below 0.250 and better than every simple rule and each model alone
- the paper account is ahead of holding the Nifty

Then: the first Rs 10,000 only, orders placed by hand by Pankaj, no options, no borrowed money, and the same stop at Rs 8,500. Selling or publishing signals is a separate, regulated activity. Get advice on SEBI registration before sharing them with anyone.

## Why the bar is this high

Measured on 28 December 2026 with `python3 -m desk baseline` (15 stocks, 19 October 2022 to 28 December 2026):

| Rule | Right, same day | Average trade after costs | Right, five sessions | Average trade after costs |
|---|---|---|---|---|
| Always up | 47.8% | -0.23% | 51.5% | -0.46% |
| Momentum | 49.0% | -0.22% | 49.5% | -0.55% |
| Reversal | 50.6% | -0.19% | 50.4% | -0.45% |
| Indicators | 50.2% | -0.20% | 49.9% | -0.57% |

- **Costs are the main opponent.** A Rs 5,000 same-day trade costs about 0.21% with slippage, and these stocks move about 0.94% from open to close. If wins and losses are the same size, a same-day call must be right about **61%** of the time to break even.
- Holding overnight costs more: about 0.63% on Rs 5,000, because of delivery tax and a fixed Rs 15.34 charge on each sale.
- **One month proves little.** Over 19 sessions, luck alone moves a hit rate by about 6 points either way. Over 60 sessions it is still about 3 points.
- While testing this software, random numbers in place of the models scored 55.4% as the "team" over 19 sessions.

## Change log

| Date | Protocol | Change |
|---|---|---|
| 28 Dec 2026 | desk-1, council-1 | First version |
| 28 Dec 2026 | desk-1, council-1 | Before the freeze: retries when a model fails, and the test on past sessions |
