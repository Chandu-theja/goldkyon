import datetime as dt
import tempfile
import unittest
from pathlib import Path

from goldkyon import board as B

RATES = {"2026-12-09": 12900.0, "2026-12-10": 12950.0, "2026-12-11": 13000.0}
MORN = {"2026-12-10": 12940.0, "2026-12-11": 12990.0}


def rep(date, rate, city="Tirupati", state="Andhra Pradesh", karat="22k", note=""):
    return {"date": date, "state": state, "city": city, "karat": karat, "board_rate_1g_ex_gst": str(rate), "note": note}


class TestBoard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._paths = B.LOG, B.MORNING
        B.LOG = Path(self.tmp.name) / "log.csv"
        B.MORNING = Path(self.tmp.name) / "morning.csv"

    def tearDown(self):
        B.LOG, B.MORNING = self._paths
        self.tmp.cleanup()

    def test_margin_is_measured_against_the_0930_price(self):
        p, basis = B.premium([rep("2026-12-10", 12940 * 0.916 * 1.018)], mornings=MORN)
        self.assertAlmostEqual(p, 0.018, places=6)
        self.assertIn("1 Tirupati", basis)

    def test_no_morning_price_or_revised_report_is_not_used(self):
        self.assertIsNone(B.premium([rep("2026-12-09", 12000)], mornings=MORN))
        self.assertIsNone(B.premium([rep("2026-12-10", 12000, note="Revised in the afternoon")], mornings=MORN))

    def test_other_city_margin_plus_usual_gap(self):
        reports = [rep("2026-12-10", 12940 * 0.916 * 1.018, city="Chennai", state="Tamil Nadu"),
                   rep("2026-12-09", 12050), rep("2026-12-09", 12025, city="Chennai", state="Tamil Nadu")]
        p, basis = B.premium(reports, mornings=MORN)
        self.assertAlmostEqual(p, 1.018 * 12050 / 12025 - 1, places=6)
        self.assertIn("Chennai", basis)

    def test_same_day_report_never_feeds_the_estimate(self):
        reports = [rep("2026-12-10", 12940 * 0.916 * 1.018), rep("2026-12-11", 99999)]
        self.assertIn("Tirupati", B.append_estimates("2026-12-11", RATES, "t", reports, mornings=MORN))
        row = [r for r in B.read_log() if r["city"] == "Tirupati"][0]
        self.assertAlmostEqual(float(row["est_22k_1g_ex_gst"]), 12990 * 0.916 * 1.018, places=1)

    def test_first_morning_run_wins(self):
        reports = [rep("2026-12-10", 12940 * 0.916 * 1.018)]
        self.assertEqual(len(B.append_estimates("2026-12-11", RATES, "a", reports, mornings=MORN)), 2)
        self.assertEqual(B.append_estimates("2026-12-11", RATES, "b", reports, mornings=MORN), [])

    def test_scorecard_compares_estimate_with_that_days_board_rate(self):
        reports = [rep("2026-12-10", 12940 * 0.916 * 1.018)]
        B.append_estimates("2026-12-11", RATES, "t", reports, mornings=MORN)
        est = float(B.read_log()[0]["est_22k_1g_ex_gst"])
        sc = B.scorecard("Tirupati", reports + [rep("2026-12-11", 12100), rep("2026-12-11", 1, city="Chennai")])
        self.assertEqual(sc["scored"], 1)
        self.assertEqual(sc["entries"][0]["diff"], round(round(est) - 12100))

    def test_price_at_set_time(self):
        t = int(dt.datetime(2026, 12, 15, 4, 0, tzinfo=dt.timezone.utc).timestamp())
        pts = [(t - 600, 1.0), (t + 20, 2.0), (t + 900, 3.0)]
        self.assertEqual(B.price_at_set("2026-12-15", pts)[1], 2.0)
        # Saturday: market shut since Friday night, so the last price before the close
        fri = int(dt.datetime(2026, 12, 11, 21, 55, tzinfo=dt.timezone.utc).timestamp())
        self.assertEqual(B.price_at_set("2026-12-12", [(fri - 300, 4.0), (fri, 5.0)])[1], 5.0)
        self.assertIsNone(B.price_at_set("2026-12-15", [(t + 3600, 1.0)]))

    def test_record_mornings_skips_sunday_and_future(self):
        t = int(dt.datetime(2026, 12, 14, 4, 0, tzinfo=dt.timezone.utc).timestamp())
        pts = [(t - 200000, 1.0), (t, 3700.0)]
        now = dt.datetime(2026, 12, 14, 3, 0, tzinfo=dt.timezone.utc)  # Monday 08:30 IST
        self.assertEqual(B.record_mornings(pts, 92.0, lambda u, f: u, now=now), ["2026-12-12"])
        now = dt.datetime(2026, 12, 14, 5, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(B.record_mornings(pts, 92.0, lambda u, f: u, now=now), ["2026-12-14"])


if __name__ == "__main__":
    unittest.main()
