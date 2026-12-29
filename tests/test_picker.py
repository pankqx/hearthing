import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from desk.market import step
from picker import book, rules


def series(days, growth, wobble=.01, start=100.0, value=1e7):
    out, p = {}, start
    for i, d in enumerate(days):
        o = p
        p *= 1 + growth + (wobble if i % 2 else -wobble)
        out[d] = (o, p, value, p)
    return out


DAYS = [date(2025, 1, 1) + timedelta(days=i) for i in range(260)]


class Rules(unittest.TestCase):
    def market(self):
        return {f"S{i:03d}": series(DAYS, i / 1e5, value=1e9 - i * 1e6) for i in range(300)}

    def test_strongest_steady_risers_rank_first_and_giants_are_skipped(self):
        m = self.market()
        order = [s for s, _ in rules.rank(m, DAYS, set(m))]
        self.assertEqual(order[0], "S299")
        self.assertNotIn("S049", order)
        self.assertIn("S050", order)

    def test_last_month_does_not_count(self):
        m = self.market()
        before = rules.signals(m["S100"], DAYS)[2] > 0
        days = DAYS[-21:]
        m["S100"].update({d: (1, 60, 1e9, 60) for d in days[-1:]})
        self.assertEqual(rules.signals(m["S100"], DAYS)[2] > 0, before)

    def test_nifty50_trade_to_trade_and_expensive_shares_are_left_out(self):
        m = self.market()
        m["TCS"] = m.pop("S299")
        m["S298"] = {d: (*b[:3], 2001) for d, b in m["S298"].items()}
        order = [s for s, _ in rules.rank(m, DAYS, set(m) - {"S297"})]
        self.assertEqual(order[0], "S296")
        self.assertFalse({"TCS", "S298", "S297"} & set(order))

    def test_incomplete_market_is_an_error(self):
        m = {k: v for k, v in list(self.market().items())[:80]}
        with self.assertRaises(ValueError):
            rules.rank(m, DAYS, set(m))

    def test_held_stock_stays_at_20_and_goes_at_21(self):
        ranked = [(f"S{i}", 0) for i in range(1, 30)]
        self.assertEqual(rules.choose(ranked, ["S20", "S21"]), ["S20", "S1", "S2", "S3", "S4"])

    def test_smooth_removes_a_missed_split_only(self):
        a, b, d = DAYS[:3]
        out = rules.smooth({a: (100, 100, 1, 100), b: (50, 55, 1, 55), d: (50, 50, 1, 50)})
        self.assertAlmostEqual(out[a][1], 50)
        self.assertEqual(out[b][:2], (50, 55))


class Book(unittest.TestCase):
    names = ["A", "B", "C", "D", "E"]

    def entry(self, day, names):
        return {"session": str(day), "rule": names}

    def test_buys_whole_shares_at_the_open_and_charges_on_sale(self):
        flat = {d: (300.0, 300.0, 1e7, 300.0) for d in DAYS[:30]}
        bars = {s: flat for s in self.names + ["F"]}
        first = book.replay([self.entry(DAYS[5], self.names)], "rule", bars, DAYS[:30])
        self.assertEqual(len(first["open"]), 5)
        self.assertGreater(first["cash"], 900)  # six shares of Rs 300 in each Rs 2,000 slot
        second = book.replay([self.entry(DAYS[5], self.names), self.entry(DAYS[15], self.names[:4] + ["F"])],
                             "rule", bars, DAYS[:30])
        self.assertEqual([s for s, _ in second["closed"]], ["E"])
        self.assertLess(second["value"], first["value"] - 15.34)

    def test_a_price_rise_reaches_the_account(self):
        bars = {s: {d: (100.0 if i <= 5 else 110.0, 100.0 if i < 5 else 110.0, 1e7, 100.0) for i, d in enumerate(DAYS[:30])}
                for s in self.names}
        r = book.replay([self.entry(DAYS[5], self.names)], "rule", bars, DAYS[:30])
        self.assertTrue(10_800 < r["value"] < 11_000)

    def test_a_suspended_stock_is_reported_not_sold(self):
        bars = {s: {d: (100.0, 100.0, 1e7, 100.0) for d in DAYS[:30]} for s in self.names + ["F"]}
        bars["E"] = {d: b for d, b in bars["E"].items() if d < DAYS[12]}
        r = book.replay([self.entry(DAYS[5], self.names), self.entry(DAYS[15], self.names[:4] + ["F"])],
                        "rule", bars, DAYS[:30])
        self.assertIn(("E", str(DAYS[15]), "could not be sold"), r["missed"])
        self.assertIn("E", [s for s, _ in r["open"]])

    def test_a_lock_cannot_be_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "j.jsonl"
            book.add(path, self.entry(DAYS[0], self.names))
            with self.assertRaises(ValueError):
                book.add(path, self.entry(DAYS[0], ["F"]))

    def test_review_is_due_on_the_tenth_session_not_the_ninth(self):
        locked = [{"session": "2026-12-30"}]
        self.assertFalse(book.due(locked, date(2027, 1, 12), step, 10))
        self.assertTrue(book.due(locked, date(2027, 1, 13), step, 10))


if __name__ == "__main__":
    unittest.main()
