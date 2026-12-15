import datetime as dt
import tempfile
import unittest
from pathlib import Path

from goldkyon import board as B

UTC = dt.timezone.utc


class TestSelfCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._p = B.LOG, B.MORNING, B.OBSERVED, B.REPORTS
        d = Path(self.tmp.name)
        B.LOG, B.MORNING, B.OBSERVED, B.REPORTS = d / "l.csv", d / "m.csv", d / "o.csv", d / "r.csv"

    def tearDown(self):
        B.LOG, B.MORNING, B.OBSERVED, B.REPORTS = self._p
        self.tmp.cleanup()

    def test_board_day(self):
        self.assertEqual(B.board_day(dt.datetime(2026, 12, 15, 5, 0, tzinfo=UTC)), "2026-12-15")   # 10:30 IST Tue
        self.assertEqual(B.board_day(dt.datetime(2026, 12, 15, 2, 0, tzinfo=UTC)), "2026-12-14")   # 07:30 IST Tue
        self.assertEqual(B.board_day(dt.datetime(2026, 12, 14, 2, 0, tzinfo=UTC)), "2026-12-12")   # Mon early -> Sat
        self.assertEqual(B.board_day(dt.datetime(2026, 12, 13, 8, 0, tzinfo=UTC)), "2026-12-12")   # Sunday -> Sat
        self.assertIsNone(B.board_day(dt.datetime(2026, 12, 15, 4, 15, tzinfo=UTC)))              # 09:45 IST

    def test_observe_morning_then_revision(self):
        m = {"2026-12-15": 12577.6}
        r = {"grtjewels.com": {"22k": 11725.0}}
        rows = B.observe(r, dt.datetime(2026, 12, 15, 5, 0, tzinfo=UTC), 12580, m)
        self.assertEqual(rows[0]["kind"], "morning")
        self.assertEqual(B.observe(r, dt.datetime(2026, 12, 15, 6, 0, tzinfo=UTC), 12580, m), [])
        rows = B.observe({"grtjewels.com": {"22k": 11800.0}}, dt.datetime(2026, 12, 15, 9, 0, tzinfo=UTC), 12700, m)
        self.assertEqual(rows[0]["kind"], "revised")
        rep = [x for x in B.load_reports() if x["date"] == "2026-12-15"]
        self.assertEqual(len(rep), 2)
        self.assertIsNone(B.market_when_set(rep[1], m)[0])  # revisions never feed the margin

    def test_late_read_after_a_big_move_is_not_trusted(self):
        m = {"2026-12-14": 12600.0}
        rows = B.observe({"grtjewels.com": {"22k": 11800.0}}, dt.datetime(2026, 12, 14, 19, 0, tzinfo=UTC), 12750, m)
        self.assertEqual(rows[0]["kind"], "late")
        rows = B.observe({"khazanajewellery.com": {"22k": 11800.0}}, dt.datetime(2026, 12, 14, 19, 0, tzinfo=UTC), 12610, m)
        self.assertEqual(rows[0]["kind"], "morning")

    def test_scorecard_uses_only_earlier_days(self):
        m = {"2026-12-14": 12600.0, "2026-12-15": 12577.6}
        B.MORNING.write_text("date,price_at_utc,usd_oz,usd_inr,r24_ex_gst_1g\n"
                             + "".join(f"{d},x,1,1,{v}\n" for d, v in m.items()))
        B.REPORTS.write_text("date,state,city,karat,board_rate_1g_ex_gst,reported_by,note\n"
                             "2026-12-14,Tamil Nadu,Chennai,22k,11750,x,\n2026-12-15,Tamil Nadu,Chennai,22k,99999,x,\n")
        sc = B.scorecard("Chennai")
        self.assertEqual(sc["scored"], 1)  # 14 Dec has no earlier report, so it can't be scored
        e = sc["entries"][0]
        self.assertEqual(e["estimate"], round(12577.6 * 0.916 * (11750 / (12600 * 0.916)) / 5) * 5)

    def test_checks_flag_a_big_miss_and_a_blind_day(self):
        B.MORNING.write_text("date,price_at_utc,usd_oz,usd_inr,r24_ex_gst_1g\n2026-12-14,x,1,1,12600\n2026-12-15,x,1,1,12577.6\n")
        B.REPORTS.write_text("date,state,city,karat,board_rate_1g_ex_gst,reported_by,note\n"
                             "2026-12-14,Tamil Nadu,Chennai,22k,11750,x,\n2026-12-15,Tamil Nadu,Chennai,22k,11900,x,\n")
        p = B.checks(dt.datetime(2026, 12, 15, 6, 0, tzinfo=UTC), {})
        self.assertTrue(any("Could not read" in x for x in p))
        self.assertTrue(any("off by" in x for x in p))


if __name__ == "__main__":
    unittest.main()
