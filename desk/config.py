"""Every choice that could change a result lives here. RULES.md says when it may change."""
import os
from datetime import date, time, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
CHART = os.environ.get("HEARTHING_CHART", "http://localhost:8750")
CHART_DIR = ROOT / "live-chart"
SANGAMA_DIR = Path(os.environ.get("SANGAMA_DIR", ROOT.parent / "sangama"))
JOURNAL = Path(os.environ.get("HEARTHING_JOURNAL", ROOT / "journal.jsonl"))
PORT = 8760

PROTOCOL = "desk-1"
STUDY_START = date(2027, 1, 4)  # earlier forecasts are rehearsals and are not scored with the study

# Large, heavily traded Nifty 50 stocks from different sectors. Picked on 28 Dec 2026.
UNIVERSE = ("RELIANCE", "HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "INFY", "TCS", "BHARTIARTL",
            "LT", "ITC", "HINDUNILVR", "MARUTI", "M&M", "SUNPHARMA", "TITAN")
INDEX = "NIFTY 50"

LOCK_BY = time(9, 0)      # the pre-open auction starts, so prices begin to move
OPEN = time(9, 15)
DAY_DONE = time(15, 45)   # the closing auction is over and the daily candle is final
HORIZONS = {"1d": 1, "5d": 5}
CALL_AT = 0.55

PAPER_CASH = 10_000
PAPER_POSITIONS = 2       # more than two and charges eat a Rs 10,000 account
SLIPPAGE = 0.0005         # each side
STOP_AT = 0.85            # paper trading halts at 85% of the starting cash

# NSE circular CMTR78111, weekday holidays for 2027.
HOLIDAYS = {date(2027, m, d) for m, d in (
    (1, 26), (3, 10), (3, 22), (3, 26), (4, 14), (4, 15), (4, 19), (5, 17), (6, 16), (10, 29))}
CALENDAR_UNTIL = date(2027, 12, 31)
