import csv
import datetime as dt
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from goldkyon import board, model, site

U = dt.timezone.utc


class RangeFrac(unittest.TestCase):
    def test_market_hours(self):
        self.assertTrue(board.gold_trading(dt.datetime(2026, 12, 23, 10, tzinfo=U)))   # Wed
        self.assertFalse(board.gold_trading(dt.datetime(2026, 12, 23, 22, 30, tzinfo=U)))  # daily break
        self.assertFalse(board.gold_trading(dt.datetime(2026, 12, 26, 12, tzinfo=U)))  # Saturday
        self.assertFalse(board.gold_trading(dt.datetime(2026, 12, 27, 22, tzinfo=U)))  # Sunday before open
        self.assertTrue(board.gold_trading(dt.datetime(2026, 12, 27, 23, tzinfo=U)))   # Sunday open

    def test_evening_is_narrower_than_morning(self):
        # Wed 23 Dec 23:00 IST (17:30 UTC): to Thu 09:30 IST is 10.5 h, minus the 1 h break
        h, f = board.range_frac(dt.datetime(2026, 12, 23, 17, 30, tzinfo=U))
        self.assertEqual(h, 9.5)
        self.assertAlmostEqual(f, 9.5 / 23)
        # Wed 10:00 IST: the next setting is Thu 09:30, ~23.5 h away, a full day
        _, f2 = board.range_frac(dt.datetime(2026, 12, 23, 4, 30, tzinfo=U))
        self.assertGreater(f2, 0.95)
        lo, hi = board.board_range(12500, 0.012, [-0.6, 0.6], 1.0, f)
        lo2, hi2 = board.board_range(12500, 0.012, [-0.6, 0.6], 1.0, f2)
        self.assertLess(hi - lo, (hi2 - lo2) * 0.7)

    def test_weekend_floor(self):
        # Saturday afternoon: next setting Monday 09:30 IST; only Sunday 23:00-Mon 04:00 UTC trades
        h, f = board.range_frac(dt.datetime(2026, 12, 26, 10, tzinfo=U))
        self.assertEqual(h, 5.0)
        self.assertAlmostEqual(f, 5 / 23 + 0.25)  # plus the weekend's quarter-day
        # Friday evening to Saturday 09:30 IST: no weekend in between yet
        self.assertEqual(board.range_frac(dt.datetime(2026, 12, 18, 18, tzinfo=U)), (4.0, 0.25))
        # Sunday counts as Saturday: the target is still Monday
        d, _ = board.next_board_target(dt.datetime(2026, 12, 27, 6, tzinfo=U))
        self.assertEqual(d.isoformat(), "2026-12-28")


class RangeScore(unittest.TestCase):
    def test_one_check_a_day_against_the_published_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, mlog = Path(tmp) / "r.csv", Path(tmp) / "m.csv"
            with mock.patch.object(board, "RANGE_LOG", log), mock.patch.object(board, "MARGIN_LOG", mlog):
                row = {"frac": 0.4, "r24_now_1g": 12500}
                rows = []
                for d in range(2, 25):
                    day = f"2026-12-{d:02d}"
                    rows += [dict(row, run_at_utc="a", target_date=day, trading_hours=20, lo24_1g=1, hi24_1g=99999),
                             dict(row, run_at_utc="b", target_date=day, trading_hours=9, lo24_1g=12450, hi24_1g=12550),
                             dict(row, run_at_utc="c", target_date=day, trading_hours=0, lo24_1g=1, hi24_1g=99999)]
                with open(log, "w", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=board.RANGE_FIELDS)
                    w.writeheader()
                    w.writerows(rows)
                board.log_margins(dt.datetime(2026, 12, 1, tzinfo=U), {"Chennai": {"premium": 0.0}}, {"Chennai": {"premium": 0.017}})
                pub = {f"2026-12-{d:02d}": (11640 if d % 5 == 0 else 11900) for d in range(1, 25)}
                sc = board.range_scorecard(published=pub)
                self.assertEqual((sc["days"], sc["inside"]), (14, 2))  # the 9-hour range only, with margin_next
                self.assertEqual(len(board.range_checks(sc)), 1)
                self.assertEqual(board.range_checks({"days": 5, "inside": 0, "share": 0.0}), [])


class MarginInForce(unittest.TestCase):
    def test_uses_the_last_build_before_0930(self):
        log = [{"run_at_utc": "2026-12-30T19:00:00+00:00", "board_day": "2026-12-31", "city": "X", "margin": "0.01", "margin_next": "0.02"},
               {"run_at_utc": "2026-12-31T10:00:00+00:00", "board_day": "2026-12-31", "city": "X", "margin": "0.03", "margin_next": "0.04"}]
        self.assertEqual(board.margin_in_force(log, "X", "2026-12-31"), 0.01)
        self.assertEqual(board.margin_in_force(log, "X", "2027-01-01"), 0.04)
        self.assertIsNone(board.margin_in_force(log, "X", "2026-12-30"))


class Centred(unittest.TestCase):
    def test_no_lean(self):
        lo, hi = model._centred([-1, 2, 3, -4, 5], model.BAND50)
        self.assertEqual((lo, hi), (-3, 3))


class PageMatchesPipeline(unittest.TestCase):
    def test_js_range_frac_equals_python(self):
        m = re.search(r"const goldOpen=.*?return Math\.min\(2,Math\.max\(0\.25,hrs/23\+wk\)\)\}", site.JS, re.S)
        helpers = re.search(r"const ist=.*?\n.*?const nextBoardDay=[^\n]*", site.JS, re.S)
        self.assertTrue(m and helpers)
        times = [dt.datetime(2026, 12, 21, 0, tzinfo=U) + dt.timedelta(minutes=97 * i) for i in range(120)]
        js = ("const g={};" + helpers.group(0) + "\n" + m.group(0) +
              f"\nconsole.log(JSON.stringify({json.dumps([int(t.timestamp() * 1000) for t in times])}.map(rangeFrac)))")
        out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
        for t, f in zip(times, out):
            self.assertAlmostEqual(f, board.range_frac(t)[1], places=6, msg=t.isoformat())


if __name__ == "__main__":
    unittest.main()
