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

PROTOCOL = "desk-2"
PHASES = ("study", "rehearsal", "replay")
STUDY_START = date(2027, 1, 4)  # earlier forecasts are rehearsals and are not scored with the study

# Large, heavily traded Nifty 50 stocks from different sectors. Picked on 28 Dec 2026.
UNIVERSE = ("RELIANCE", "HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "INFY", "TCS", "BHARTIARTL",
            "LT", "ITC", "HINDUNILVR", "MARUTI", "M&M", "SUNPHARMA", "TITAN")
INDEX = "NIFTY 50"

# Past sessions the models can be tested on fairly. Claude Opus 5.6 was trained on data up to
# October 2026 and GPT-6.3 Astra up to May 2026, so neither can remember these prices.
REPLAY = (date(2026, 11, 2), date(2026, 12, 28))

LOCK_BY = time(9, 0)      # the pre-open auction starts, so prices begin to move
OPEN = time(9, 15)
DAY_DONE = time(15, 45)   # the closing auction is over and the daily candle is final
HORIZONS = {"1d": 1, "5d": 5}
STRONG = 0.55             # 55% or more, or 45% or less, is a strong call. Every other call still counts
TIE = {"1d": "DOWN", "5d": "UP"}  # exactly 50%: the side that was more common since 2009

PAPER_CASH = 10_000
PAPER_POSITIONS = 2       # more than two and charges eat a Rs 10,000 account
SLIPPAGE = 0.0005         # each side
STOP_AT = 0.85            # paper trading halts at 85% of the starting cash

ATTEMPTS = 3              # if one model keeps failing, lock the other's answer after this many tries
PATIENCE = timedelta(minutes=5)  # a laptop that has just woken up may not be online yet
RETRY = timedelta(minutes=25)  # doubles after each failed try, up to two hours
REPLAY_PER_RUN = 2        # past sessions tested in each 30-minute run
REPLAY_STOPS = time(13, 0)     # keep the afternoon's model allowance for the daily forecast

# NSE circular CMTR78111, weekday holidays for 2027. The 2026 dates are for the replay.
HOLIDAYS = {date(2026, 11, 10), date(2026, 11, 24), date(2026, 12, 25)} | {date(2027, m, d) for m, d in (
    (1, 26), (3, 10), (3, 22), (3, 26), (4, 14), (4, 15), (4, 19), (5, 17), (6, 16), (10, 29))}
CALENDAR_UNTIL = date(2027, 12, 31)
