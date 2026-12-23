import csv
import datetime as dt
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from goldkyon import board, site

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
        self.assertEqual(f, 0.25)
        # Sunday counts as Saturday: the target is still Monday
        d, _ = board.next_board_target(dt.datetime(2026, 12, 27, 6, tzinfo=U))
        self.assertEqual(d.isoformat(), "2026-12-28")


class RangeScore(unittest.TestCase):
    def test_score_and_alert(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "r.csv"
            with mock.patch.object(board, "RANGE_LOG", log):
                rows = [{"run_at_utc": "x", "target_date": f"2026-12-{d:02d}", "trading_hours": 10, "frac": 0.4,
                         "r24_now_1g": 12500, "lo24_1g": 12450, "hi24_1g": 12550} for d in range(1, 25)]
                with open(log, "w", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=board.RANGE_FIELDS)
                    w.writeheader()
                    w.writerows(rows)
                mornings = {f"2026-12-{d:02d}": (12500 if d % 5 == 0 else 12700) for d in range(1, 25)}
                sc = board.range_scorecard(mornings)
                self.assertEqual(sc["days"], 14)
                self.assertLess(sc["share"], 0.3)
                self.assertEqual(len(board.range_checks(sc)), 0)  # 14 runs < 20: too few to alert
                sc = board.range_scorecard(mornings, last_days=30)
                self.assertEqual(len(board.range_checks(sc)), 1)


class PageMatchesPipeline(unittest.TestCase):
    def test_js_range_frac_equals_python(self):
        m = re.search(r"const goldOpen=.*?return Math\.min\(2,Math\.max\(0\.25,hrs/23\)\)\}", site.JS, re.S)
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
