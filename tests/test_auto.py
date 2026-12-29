import json
from datetime import date, timedelta
from unittest import mock

from desk import auto, config as c, journal, market, results, run
from tests.test_desk import Base, history, ist, met


class Auto(Base):
    def setUp(self):
        super().setUp()
        self.said, self.asked = [], []
        for name, value in (("ensure_chart", lambda: None), ("wait_for_prices", lambda: True)):
            p = mock.patch.object(market, name, value)
            p.start()
            self.addCleanup(p.stop)

    def tick(self, at, answer=met):
        def meet(pack):
            self.asked.append(pack["session"])
            return answer(pack)
        auto.tick(lambda: at, meet, lambda *a: self.said.append(a))

    def one_model(self, pack):
        return met(pack, gpt=False)

    def nobody(self, pack):
        return {"blind": {}, "errors": {"blind.gpt": "signed out", "blind.claude": "signed out"}}

    def test_a_whole_day_without_anyone(self):
        with mock.patch.object(c, "REPLAY", (date(2027, 1, 1), date(2026, 12, 31))):
            self.tick(ist(2027, 1, 1, 16, 0))
            self.tick(ist(2027, 1, 2, 16, 0))  # Saturday, already locked
            self.candles[date(2027, 1, 4)] = (100, 103, 99, 102, 1000)
            self.tick(ist(2027, 1, 4, 11, 0))  # market open
            self.tick(ist(2027, 1, 4, 16, 0))
        self.assertEqual(self.asked, ["2027-01-04", "2027-01-05"])
        self.assertEqual([t for t, _ in self.said],
                         ["Forecast for Mon 4 Jan", "Result for Mon 4 Jan", "Forecast for Tue 5 Jan"])
        self.assertIn("2 of 2", self.said[1][1])

    def test_one_failing_model_is_retried_then_locked_without_it(self):
        at = ist(2027, 1, 3, 10, 0)
        self.tick(at, self.one_model)
        self.tick(at + timedelta(minutes=10), self.one_model)  # too soon
        self.assertEqual(len(self.asked), 1)
        self.tick(at + timedelta(minutes=30), self.one_model)
        self.assertEqual(journal.of("forecast", journal.read()), [])
        self.tick(at + timedelta(minutes=90), self.one_model)
        self.assertEqual(len(journal.of("attempt", journal.read())), 2)
        row, = journal.of("forecast", journal.read())
        self.assertNotIn("team", row["forecasts"])
        self.assertNotIn("final", row["forecasts"])
        self.assertIn("maths", row["forecasts"])
        self.assertIn("only claude answered", self.said[-1][1])

    def test_no_waiting_when_the_deadline_is_close(self):
        self.tick(ist(2027, 1, 4, 8, 0), self.one_model)
        self.assertEqual(len(journal.of("forecast", journal.read())), 1)

    def test_retry_that_works_locks_both(self):
        at = ist(2027, 1, 3, 10, 0)
        self.tick(at, self.one_model)
        self.tick(at + timedelta(minutes=30))
        self.assertIn("team", journal.of("forecast", journal.read())[0]["forecasts"])

    def test_no_model_never_locks_and_warns_once(self):
        at = ist(2027, 1, 2, 10, 0)
        for hours in range(0, 12, 2):
            self.tick(at + timedelta(hours=hours), self.nobody)
        self.assertEqual(journal.of("forecast", journal.read()), [])
        self.assertEqual(len(self.said), 1)
        self.assertEqual(len(self.asked), 6)

    def test_replay_waits_for_the_live_forecast_and_the_afternoon(self):
        with mock.patch.object(c, "REPLAY", (date(2026, 12, 30), date(2026, 12, 31))):
            self.tick(ist(2027, 1, 3, 10, 0))
            self.assertEqual(self.asked, ["2027-01-04"])
            self.tick(ist(2027, 1, 3, 10, 30), self.one_model)  # fails, pauses two hours
            self.tick(ist(2027, 1, 3, 11, 0))
            self.assertEqual(self.asked, ["2027-01-04", "2026-12-30"])
            self.tick(ist(2027, 1, 4, 14, 0))  # afternoon, kept for the daily forecast
            self.assertEqual(len(self.asked), 2)
            self.tick(ist(2027, 1, 4, 11, 0))  # two in one run
        self.assertEqual(self.asked[2:], ["2026-12-30", "2026-12-31"])
        self.assertEqual(self.said[-1][0], "Past test complete")
        phases = {r["session"]: r["phase"] for r in journal.of("forecast", journal.read())}
        self.assertEqual(phases, {"2027-01-04": "study", "2026-12-30": "replay", "2026-12-31": "replay"})

    def test_replay_brief_stops_at_the_day_before(self):
        seen = []
        with mock.patch.object(c, "REPLAY", (date(2026, 12, 30), date(2026, 12, 30))):
            run.replay(lambda: ist(2027, 1, 3, 10, 0), lambda pack: seen.append(pack) or met(pack))
        self.assertEqual(seen[0]["data_until_close_of"], "2026-12-29")
        self.candles = {d: v for d, v in self.candles.items() if d <= date(2026, 12, 29)}
        self.assertEqual(run.prepare(ist(2026, 12, 30, 8, 30))[1], seen[0])

    def test_an_old_protocol_does_not_block_the_session(self):
        at = ist(2027, 1, 3, 10, 0)
        with mock.patch.object(c, "PROTOCOL", "desk-1"):
            self.tick(at)
        self.tick(at + timedelta(minutes=30))
        self.tick(at + timedelta(minutes=60))
        self.candles[date(2027, 1, 4)] = (100, 103, 99, 102, 1000)
        with mock.patch.object(c, "REPLAY", (date(2027, 1, 1), date(2026, 12, 31))):
            self.tick(ist(2027, 1, 4, 16, 0))
        rows = journal.read()
        self.assertEqual([r["protocol"] for r in journal.of("forecast", rows)][:2], ["desk-1", "desk-2"])
        self.assertEqual(results.table(rows, "study", "1d")[0]["sessions"], 1)
        self.assertEqual(sum(t == "Result for Mon 4 Jan" for t, _ in self.said), 1)

    def test_units_quote_the_path(self):
        text = auto.units("/usr/bin/python3", "/a b:/c%d")["hearthing-auto.service"]
        self.assertIn('Environment="PATH=/a b:/c%%d"', text)
