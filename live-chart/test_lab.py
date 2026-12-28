import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import lab


def at(text):
    return datetime.fromisoformat(text + "+05:30").timestamp()


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t, self.rows, self.broken = 0, {}, False
        lab.pending.clear()
        for p in (patch.object(lab, "now", lambda: self.t),
                  patch.object(lab, "JOURNAL", Path(tmp.name) / "j")):
            p.start()
            self.addCleanup(p.stop)

    def feed(self, symbol, frame):
        # Like a real feed, it only holds candles that have started.
        if self.broken:
            raise OSError("feed down")
        return {"source": "test", "candles": [r for r in self.rows[symbol] if r[0] <= self.t]}

    def intraday(self, day, slopes=(1, 0, -1), step=300):
        for s, k in zip("XYZ", slopes):
            self.rows[s] = [[int(at(day + "T09:15") + i * step), 100 + k * i, 0, 0, 100 + k * (i + 1), 5]
                            for i in range(22500 // step)]

    def daily(self, days):
        for s in "XYZ":
            self.rows[s] = [[int(at(d + "T00:00")), 100 + i, 0, 0, 101 + i, 5] for i, d in enumerate(days)]

    def start(self, when, frame="5m", picks=("A", "C")):
        self.t = at(when)
        trial = lab.prepare("XYZ", frame, self.feed)
        return trial, lambda: lab.lock(trial["id"], dict(zip(lab.MODELS, picks)), {})

    def result(self, error=OSError):
        return lab.board(self.feed, error)["trials"][0].get("result")

    def test_intraday(self):
        self.intraday("2026-12-28")
        trial, lock = self.start("2026-12-28T10:01")
        self.assertEqual(lab.ist(trial["times"][-1]).strftime("%H:%M"), "09:55")
        self.assertNotIn("X:", trial["prompt"])
        self.t += 120  # 10:03, so entry is the 10:05 candle and exit is the 10:30 candle
        self.assertEqual(lock()["picks"]["Momentum"], "A")
        self.t = at("2026-12-28T10:36")
        self.assertIsNone(self.result())
        self.t = at("2026-12-28T10:38")
        r = self.result()
        self.assertEqual((lab.ist(r["entry_time"]).strftime("%H:%M"), lab.ist(r["exit_time"]).strftime("%H:%M")),
                         ("10:05", "10:30"))
        self.assertEqual((r["entry"], r["exit"]), ([110, 100, 90], [116, 100, 84]))
        self.assertAlmostEqual(r["pnl"]["Astra"], 90 * 6 - lab.cost(9900, 10440, "5m"), places=2)
        self.assertLess(r["pnl"]["Opus"], 0)
        self.broken = True  # a scored trial never needs the feed again
        self.assertEqual(self.result(), r)

    def test_refuses_unfair_trials(self):
        self.intraday("2026-12-24")
        before = dict(self.rows)
        self.intraday("2026-12-28")
        self.rows = {s: before[s] + self.rows[s] for s in "XYZ"}
        for when, why in (("2026-12-28T09:40", "in a row"), ("2026-12-28T15:01", "next trading day"),
                          ("2026-12-29T11:00", "delayed")):
            with self.subTest(when), self.assertRaisesRegex(lab.LabError, why):
                self.start(when)
        _, lock = self.start("2026-12-28T10:01")
        self.t += 16 * 60
        with self.assertRaisesRegex(lab.LabError, "Too much time"):
            lock()

    def test_missing_candle_is_void_not_guessed(self):
        self.intraday("2026-12-28")
        _, lock = self.start("2026-12-28T10:01")
        lock()
        del self.rows["Y"][13]
        self.t = at("2026-12-28T10:45")
        self.assertIsNone(self.result())
        self.t = at("2026-12-28T12:00")
        self.assertIn("missing", self.result()["void"])

    def test_feed_failure_keeps_trial_open(self):
        self.intraday("2026-12-28")
        self.start("2026-12-28T10:01")[1]()
        self.t, self.broken = at("2026-12-28T11:00"), True
        self.assertIsNone(self.result())
        self.broken = False
        self.assertIn("pnl", self.result())

    def test_daily(self):
        self.daily(["2026-12-%02d" % d for d in (18, 21, 22, 23, 24, 28, 29, 30, 31)]
                   + ["2027-01-%02d" % d for d in (1, 4, 5, 6)])
        trial, lock = self.start("2026-12-28T20:00", "1d")
        self.assertEqual(lab.ist(trial["times"][-1]).day, 28)
        lock()
        self.t = at("2027-01-05T15:40")
        self.assertIsNone(self.result())
        self.t = at("2027-01-05T15:50")
        r = self.result()
        self.assertEqual((lab.ist(r["entry_time"]).day, lab.ist(r["exit_time"]).day), (29, 5))

    def test_daily_during_the_day(self):
        self.daily(["2026-12-%02d" % d for d in (17, 18, 21, 22, 23, 24, 28)])
        trial, lock = self.start("2026-12-28T11:00", "1d")
        self.assertEqual(lab.ist(trial["times"][-1]).day, 24)  # today's candle is still forming
        self.t = at("2026-12-28T16:00")
        with self.assertRaisesRegex(lab.LabError, "Too much time"):
            lock()
        trial, lock = self.start("2026-12-28T15:00", "1d")
        self.t = at("2026-12-29T01:00")  # a daily close came out in between
        with self.assertRaisesRegex(lab.LabError, "Too much time"):
            lock()

    def test_skip_pass_and_costs(self):
        self.intraday("2026-12-28")
        with self.assertRaises(lab.LabError):
            self.start("2026-12-28T10:01", picks=("SKIP", "SKIP"))[1]()
        self.start("2026-12-28T10:01", picks=("PASS", "SKIP"))[1]()
        self.t = at("2026-12-28T11:00")
        self.assertEqual((self.result()["pnl"]["Astra"], self.result()["pnl"]["Opus"]), (0, None))
        self.assertAlmostEqual(lab.cost(10000, 10000, "5m"), 10.63, delta=.1)
        self.assertAlmostEqual(lab.cost(10000, 10000, "1d"), 37.6, delta=.1)


if __name__ == "__main__":
    unittest.main()
