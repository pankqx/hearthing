# Five stocks outside the Nifty 50

A second experiment beside the desk. It has its own journal and never touches the desk's forecasts or scores. Paper money only, under the same real-money rule as [RULES.md](../RULES.md).

```
python3 -m picker rank                               today's order, about a minute
python3 -m picker lock A B C D E --why "..."         lock both lists before 9:00 AM
python3 -m picker score                              both paper accounts and the Nifty 500
```

`PICKER_JOURNAL` sets where the journal is kept. It is append-only and is never committed.

## Rules, picker-1, 29 December 2026

1. **Pool:** NSE company shares ranked 51 to 500 by traded value over 60 sessions, Rs 50 to Rs 2,000, in the normal EQ series, not in the Nifty 50.
2. **Score:** return over 12 months and over 6 months, both leaving out the latest month, each divided by the stock's volatility. This follows the idea of NSE's own momentum indices.
3. **Review** every 10 sessions. A stock stays while it ranks in the top 20, so charges are paid only on real changes.
4. Rs 10,000 in five equal slots, whole shares, bought at the next open. Zerodha delivery charges and 0.15% slippage each side.
5. **Two lists run side by side.** `rule` takes the top five with no judgement. `checked` is chosen by Claude from the top 25 after reading public news and filings. The gap between them measures whether the AI adds anything.
6. A change to any of these needs a new protocol name in `rules.py` and a line here.

## Past test

Rs 10,000, after charges and slippage, before tax, averaged over ten starting days. 2017 to 2024 uses NSE's full daily files, so companies that later delisted are included. 2025 and 2026 use Yahoo, which has only the companies still listed, so that row is somewhat flattering. The rule was fixed before the last row was run.

| Period | Rule, a year | Worst fall from any start | Random five with similar turnover, median | Without its single best stock |
|---|---|---|---|---|
| 2017 to 2020 | +37% | -52% | +1% | +22% |
| 2021 to 2024 | +23% | -46% | +25% | +20% |
| 2025 to 2026 | +25% | -33% | -5% | **-8%** |

- It beat random picks in two periods of three. In 2021 to 2024 it did no better than chance.
- Returns came in bursts. The average account rose 36% to 155% in 2017, 2020, 2023, 2024 and 2026, and made between -5% and +2% in 2018, 2019, 2021, 2022 and 2025.
- About 55% to 60% of two-week periods were up. Five stocks is few, so one stock can decide a year.
- Replacing all five every two weeks costs about 1.3% each time on Rs 2,000 slots, because of the fixed Rs 15.34 charge per sale.
- Minervini's trend template and a simplified tight-base (VCP) rule, the basis of the popular GitHub screeners, lost money in 2025 and 2026.
- Selling after a sharp five-day fall made results slightly worse in all three periods, so it is not a rule.
