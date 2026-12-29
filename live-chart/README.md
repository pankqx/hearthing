# Live chart and paper lab

A live candle chart for NSE stocks, and a paper lab that scores model forecasts on the same prices. It runs on your own computer. Research only: it cannot place orders.

## Start it

    python3 server.py

Then open http://localhost:8750. It needs Python 3.9 or newer and nothing else. Type any NSE symbol (RELIANCE, TCS) or pick NIFTY 50 or BANK NIFTY.

## Where the prices come from

- **Yahoo Finance** by default, no account needed. The page refreshes every 15 seconds. Prices were 1 to 4 seconds old when measured in market hours on 29 December 2026. This is an unofficial route that Yahoo can limit or change at any time.
- **Upstox** if you have an account. It is the backup if Yahoo stops working. This app reads Upstox candles, which only show completed minutes, so prices run up to about a minute behind (measured 29 December 2026).
  1. Open https://account.upstox.com/developer/apps, go to the Analytics tab and press Generate Token. It is free, read-only and lasts one year.
  2. Make a file called `.env` next to `server.py` holding one line: `UPSTOX_TOKEN=your token`
  3. Refresh the page.

Keep the token private. Do not paste it in a chat or commit `.env`.

If prices are old or a feed fails, the page says so. It never fills in made-up prices.

## Paper lab

Open http://localhost:8750/lab.

1. Enter three stocks, pick a candle size and press Prepare. The lab takes the last six completed closes from the feed.
2. Copy the prompt into a fresh ChatGPT chat and a fresh Claude chat. It hides the stock names and rescales the prices.
3. Paste each full answer back. The lab reads the `PICK:` line. Press Lock.
4. The lab scores the trial by itself once the six candles are complete. If the app was closed, it catches up when you next open the page.

Rules, so the results mean something:

- Entry is the open of the first candle that starts after you lock. Exit is the close of the sixth candle.
- You must lock within 15 minutes (5 minute candles), 45 minutes (15 minute candles) or 12 hours (daily), and before the next market open or close for daily.
- Each pick is a separate pretend ₹10,000, in whole shares. Zerodha charges are deducted (rates from zerodha.com/charges, 28 December 2026).
- Slippage is not counted, so real trades would do slightly worse.
- Momentum is a simple rule that buys the biggest riser. Cash is always ₹0. A model is only useful if it beats both over many trials.
- A trial with missing candles is marked void, with the reason.

Results are kept in `lab-journal.jsonl` next to `server.py`. Back it up; it is your research data.
`python3 -m unittest` runs the tests.

## For the prediction work

`Download candles (CSV)` saves what is on screen. Scripts can read the same data from
`http://localhost:8750/api/candles?symbol=RELIANCE&frame=5m`
(frames: 1m, 5m, 15m, 1h, 1d; each candle is time, open, high, low, close, volume).
The last candle is still forming during market hours, so leave it out when testing predictions.
