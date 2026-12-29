import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from desk import brief, config as c, journal, maths, market, results, run


def ist(*a):
    return datetime(*a, tzinfo=c.IST)


def history(end, n=260, drift=0.1):
    """n sessions of made-up candles ending at `end`."""
    days, d = [], end
    while len(days) < n:
        days.append(d)
        d = market.step(d, -1)
    return {day: (100 + i * drift, 101 + i * drift, 99 + i * drift, 100.5 + i * drift, 1000)
            for i, day in enumerate(reversed(days))}


def met(pack, p=.6, gpt=True):
    rows = {s["symbol"]: {"p_up_1d": p, "p_up_5d": p, "reason": "r", "wrong_if": "w"} for s in pack["stocks"]}
    joint = {s: {"p_up_1d": p, "p_up_5d": p} for s in rows}
    out = {"blind": {"claude": {"forecasts": rows}}, "revised": {}, "errors": {}}
    if gpt:
        out["blind"]["gpt"] = {"forecasts": rows}
        return out | {"blind_average": joint, "team": joint}
    return out | {"errors": {"blind.gpt": "signed out"}}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for p in (mock.patch.object(c, "JOURNAL", Path(tmp.name, "journal.jsonl")),
                  mock.patch.object(c, "UNIVERSE", ("AAA", "BBB"))):
            p.start()
            self.addCleanup(p.stop)
        self.candles = history(date(2027, 1, 1))
        feed = mock.patch.object(market, "daily", lambda s, at: {
            d: v for d, v in self.candles.items() if ist(d.year, d.month, d.day, 15, 45) <= at})
        feed.start()
        self.addCleanup(feed.stop)

    def lock(self, at=ist(2027, 1, 4, 8, 30), **kw):
        return run.forecast(lambda: at, lambda pack: met(pack, **kw))


class Clock(unittest.TestCase):
    def test_which_session(self):
        self.assertEqual(market.target(ist(2027, 1, 4, 8, 59)), (date(2027, 1, 4), date(2027, 1, 1)))
        self.assertEqual(market.target(ist(2027, 1, 4, 15, 45)), (date(2027, 1, 5), date(2027, 1, 4)))
        self.assertEqual(market.target(ist(2027, 1, 2, 12, 0)), (date(2027, 1, 4), date(2027, 1, 1)))
        # Republic Day is a Tuesday in 2027
        self.assertEqual(market.target(ist(2027, 1, 26, 10, 0)), (date(2027, 1, 27), date(2027, 1, 25)))

    def test_no_forecast_while_the_session_runs(self):
        for at in (ist(2027, 1, 4, 9, 0), ist(2027, 1, 4, 15, 44)):
            with self.assertRaises(market.MarketError):
                market.target(at)

    def test_forming_candle_is_dropped(self):
        rows = [[int(ist(2027, 1, d).timestamp()), 1, 1, 1, 1, 1] for d in (1, 4)]
        self.assertEqual(list(market.completed(rows, ist(2027, 1, 4, 15, 44))), [date(2027, 1, 1)])
        self.assertEqual(len(market.completed(rows, ist(2027, 1, 4, 15, 45))), 2)

    def test_waits_until_the_laptop_is_online(self):
        for minutes_offline, online in ((2, True), (9, False)):
            t = [ist(2027, 1, 4, 8, 30)]

            def daily(symbol, at):
                if at < ist(2027, 1, 4, 8, 30) + timedelta(minutes=minutes_offline):
                    raise market.MarketError("offline")

            def sleep(seconds):
                t[0] += timedelta(seconds=seconds)
            with mock.patch.object(market, "daily", daily):
                self.assertEqual(market.wait_for_prices(lambda: t[0], sleep), online)
            self.assertLessEqual(t[0], ist(2027, 1, 4, 8, 35))

    def test_unknown_year_stops(self):
        with self.assertRaises(market.MarketError):
            market.step(date(2027, 12, 31), 1)


class Forecast(Base):
    def test_lock_then_score(self):
        row = self.lock()
        self.assertEqual((row["session"], row["phase"], row["late"]), ("2027-01-04", "study", False))
        self.assertEqual(run.score(lambda: ist(2027, 1, 4, 15, 0)), ([], []))
        self.candles[date(2027, 1, 4)] = (100, 103, 99, 102, 1000)
        added, _ = run.score(lambda: ist(2027, 1, 4, 16, 0))
        self.assertEqual([r["horizon"] for r in added], ["1d"])
        self.assertEqual(run.score(lambda: ist(2027, 1, 4, 16, 0)), ([], []))
        rows = journal.read()
        team = next(x for x in results.table(rows, "study", "1d") if x["who"] == "team")
        self.assertEqual((team["calls"], team["hit_rate"], team["missing"]), (2, 1, 0))
        self.assertAlmostEqual(team["brier"], .16)
        self.assertGreater(results.paper(rows, "study", "team")["cash"], 10_000)

    def test_one_forecast_per_session(self):
        self.lock()
        with self.assertRaises(run.RunError):
            self.lock()

    def test_late_lock_is_kept_but_not_scored(self):
        times = iter([ist(2027, 1, 4, 8, 58), ist(2027, 1, 4, 9, 0)])
        row = run.forecast(lambda: next(times), met)
        self.assertTrue(row["late"])
        self.candles[date(2027, 1, 4)] = (100, 103, 99, 102, 1000)
        run.score(lambda: ist(2027, 1, 4, 16, 0))
        self.assertEqual(results.table(journal.read(), "study", "1d")[0]["sessions"], 0)

    def test_stale_prices_stop_the_run(self):
        del self.candles[date(2027, 1, 1)]
        with self.assertRaises(run.RunError):
            self.lock()
        self.assertEqual(journal.read(), [])

    def test_missing_model_is_counted(self):
        self.lock(gpt=False)
        self.candles[date(2027, 1, 4)] = (100, 103, 99, 102, 1000)
        run.score(lambda: ist(2027, 1, 4, 16, 0))
        lines = {x["who"]: x for x in results.table(journal.read(), "study", "1d")}
        self.assertEqual(lines["gpt"]["missing"], 2)
        self.assertEqual(lines["team"]["missing"], 2)
        self.assertEqual(lines["claude"]["missing"], 0)

    def test_no_answers_leaves_the_session_open(self):
        with self.assertRaises(run.RunError):
            run.forecast(lambda: ist(2027, 1, 4, 8, 0), lambda pack: {"blind": {}, "errors": {"blind.gpt": "signed out"}})
        self.lock()

    def test_brief_has_no_prices_and_ignores_the_future(self):
        _, before, sums = run.prepare(ist(2027, 1, 4, 8, 0))
        self.candles[date(2027, 1, 4)] = (500, 900, 400, 800, 1)
        _, after, sums_after = run.prepare(ist(2027, 1, 4, 8, 0))
        self.assertEqual((before, sums), (after, sums_after))
        self.assertNotIn("maths", json.dumps(before))
        self.assertNotIn(str(self.candles[date(2027, 1, 1)][3]), json.dumps(before))

    def test_every_forecaster_takes_a_side(self):
        for who, rows in self.lock(at=ist(2027, 1, 4, 8, 30), p=.5)["forecasts"].items():
            for f in rows.values():
                self.assertLessEqual({f["1d"][1], f["5d"][1]}, {"UP", "DOWN"}, who)
        self.assertEqual([run.call(p, "1d") for p in (.5001, .5, .4999)], ["UP", "DOWN", "DOWN"])
        self.assertEqual(run.call(.5, "5d"), "UP")
        self.assertEqual([results.strong(p) for p in (.55, .5499, .45, .4501)], [True, False, True, False])

    def test_final_is_one_third_each(self):
        f = self.lock()["forecasts"]
        self.assertAlmostEqual(f["final"]["AAA"]["1d"][0], (.6 + .6 + f["maths"]["AAA"]["1d"][0]) / 3, places=3)

    def test_maths_adds_up(self):
        rows = list(self.candles.values())
        x = maths.inputs(rows, brief.figures(rows), 0)
        weights = json.loads(maths.WEIGHTS.read_text())["horizons"]
        self.assertEqual({h: set(m["terms"]) for h, m in weights.items()}, {"1d": set(x), "5d": set(x)})
        self.assertEqual((x["weekday_0"], x["weekday_1"]), (1, 0))
        for p in maths.forecast(date(2027, 1, 4), rows, {"AAA": rows})["AAA"].values():
            self.assertTrue(.2 < p < .8)

    def test_tampering_is_found(self):
        self.lock()
        text = c.JOURNAL.read_text()
        c.JOURNAL.write_text(text.replace('"UP"', '"DOWN"', 1))
        with self.assertRaises(journal.JournalError):
            journal.read()


class Money(unittest.TestCase):
    def test_costs_hit_both_directions(self):
        for call in ("UP", "DOWN"):
            self.assertAlmostEqual(results.after_costs(call, 100, 100, 5000), -0.20, delta=.02)
        self.assertLess(results.after_costs("UP", 100, 100, 5000, True), -.6)
        self.assertGreater(results.after_costs("DOWN", 100, 98, 5000), 1.7)

    def test_account_stops_after_a_15_percent_loss(self):
        rows, day = [], date(2027, 1, 4)
        for i in range(8):
            s = (day + timedelta(days=i)).isoformat()
            rows += [{"type": "forecast", "protocol": c.PROTOCOL, "phase": "study", "late": False, "session": s,
                      "forecasts": {"team": {"AAA": {"1d": [.6, "UP"]}, "BBB": {"1d": [.6, "UP"]}}}},
                     {"type": "outcome", "session": s, "horizon": "1d", "open_close": {"AAA": [100, 95], "BBB": [100, 95]}}]
        account = results.paper(rows, "study", "team")
        self.assertEqual(account["halted"], "2027-01-07")
        self.assertEqual(account["line"][-1]["trades"], [])

    def test_rsi_and_change(self):
        self.assertEqual(brief.rsi(list(range(1, 300))), 100)
        self.assertEqual(brief.change([100, 110], 1), 10)


if __name__ == "__main__":
    unittest.main()
