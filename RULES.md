# Rules

Proposed on 28 December 2026, now protocol `desk-2`. They freeze when the study starts on **Monday 4 January 2027**. Until then every run is a rehearsal and is scored separately.

## Forecasts

1. One forecast per session, locked before 9:00 AM IST. The code refuses a second one.
2. Both models get the same brief. First answers are saved before either sees the other's.
3. Every forecaster takes a side on every stock: above 50% is UP, below is DOWN. Exactly 50% takes the side that was more common since 2009, DOWN for the same day and UP for five sessions. 55% or more, or 45% or less, is a **strong** call.
4. The final call is one third Claude, one third GPT and one third the maths model. Without both AI models there is no final call.
5. If one model fails, the automatic run tries both again, up to three times, and keeps a record of each try. After that, or close to 9:00 AM, it locks the answer it has. A late forecast is kept and not scored. A missing answer is counted as missing. Nothing is deleted or rewritten.
6. No model may place an order, see the journal, or change these rules.

## Scores

7. **Brier score** is the main measure: the average squared gap between the probability and what happened. Lower is better. Always saying 50% scores 0.250.
8. Hit rate, number of calls and return after costs are always shown together, for all calls and for strong calls. A price that ends flat counts as wrong.
9. Costs are Zerodha's charges plus 0.05% slippage on each side.
10. Every result is compared with the four simple rules over the same sessions. Every model and rule is reported, including the ones that lose.

## Test on past sessions

The models are also run on the sessions from 2 November to 28 December 2026. Claude Opus 5.6 was trained on data up to October 2026 and GPT-6.3 Astra up to 18 May 2026, so neither can remember those prices. Each brief holds only what was known the evening before. Earlier months would not be a fair test.

- The date range was fixed on 28 December, before any result was seen. All sessions are reported.
- It gives an early answer: 38 sessions, with luck alone worth about 4 points of hit rate either way.
- It never counts towards the 60 live sessions. Once we have seen these results and changed anything because of them, they stop being a fair test.

## Changing something

11. After 4 January, a new prompt, model, stock list, limit or brief means a new protocol number in `desk/config.py` or `council.py`, a line in the log below, and a fresh count of sessions. Results from two protocols are never added together.
12. A bug fix that cannot change a forecast or a score needs no new number.

## Paper account

13. Rs 10,000. The two strongest one-day final calls each session, even when neither is a strong call, half the account each, whole shares, no borrowing.
14. It stops for good if it falls to Rs 8,500.

## Real money

No real money until **all** of these are true:

- at least 60 study sessions are scored (1 April 2027 if none is missed)
- the final call's average trade makes money after costs, and the low end of its 90% range is above zero
- the final call's Brier score is below 0.250 and better than every simple rule and each model alone
- the paper account is ahead of holding the Nifty

Then: the first Rs 10,000 only, orders placed by hand by Pankaj, no options, no borrowed money, and the same stop at Rs 8,500. Selling or publishing signals is a separate, regulated activity. Get advice on SEBI registration before sharing them with anyone.

## Why the bar is this high

Measured on 29 December 2026 with `python3 -m desk baseline` (15 stocks, 20 October 2022 to 29 December 2026):

| Rule | Right, same day | Average trade after costs | Right, five sessions | Average trade after costs |
|---|---|---|---|---|
| Always up | 47.8% | -0.23% | 51.4% | -0.47% |
| Momentum | 49.0% | -0.22% | 49.5% | -0.55% |
| Reversal | 50.5% | -0.19% | 50.4% | -0.45% |
| Indicators | 50.5% | -0.19% | 50.0% | -0.54% |

The maths model was tested year by year from 2014 to October 2026, each year using only the years before it (`research/train_maths.py`):

| Kind of model | Right, same day | Two strongest calls a day, before costs | Right, five sessions |
|---|---|---|---|
| Logistic regression (used) | 53.1% | +0.12% | 51.5% |
| Boosted trees | 52.8% | +0.14% | 51.4% |
| Always the more common side | 53.0% | +0.02% | 51.3% |

- **It finds something real, but smaller than the cost.** Its strongest calls earn about 0.12% a trade before costs, and a trade costs about 0.21%.
- On the 38 past sessions, which it had never seen, it was right 48.1% of the time on the same day. Its two-stock paper account went from Rs 10,000 to Rs 9,792.
- These stocks close below their open slightly more often than above it, so on most days the maths model says DOWN for nearly every stock.
- **Costs are the main opponent.** A Rs 5,000 same-day trade costs about 0.21% with slippage, and these stocks move about 0.94% from open to close. If wins and losses are the same size, a same-day call must be right about **61%** of the time to break even.
- Holding overnight costs more: about 0.63% on Rs 5,000, because of delivery tax and a fixed Rs 15.34 charge on each sale.
- **One month proves little.** Over 19 sessions, luck alone moves a hit rate by about 6 points either way. Over 60 sessions it is still about 3 points.
- While testing this software, random numbers in place of the models scored 55.4% as the "team" over 19 sessions.

## Change log

| Date | Protocol | Change |
|---|---|---|
| 28 Dec 2026 | desk-1, council-1 | First version |
| 28 Dec 2026 | desk-1, council-1 | Before the freeze: retries when a model fails, and the test on past sessions |
| 29 Dec 2026 | desk-2, council-2 | Pankaj asked for UP or DOWN on every stock after two days of only PASS. No more PASS, new prompt, maths model and final call added. The test on past sessions starts again. Older forecasts stay in the journal and are not mixed in |
