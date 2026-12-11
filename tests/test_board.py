import tempfile
import unittest
from pathlib import Path

from goldkyon import board as B

RATES = {"2026-12-09": 12900.0, "2026-12-10": 12950.0, "2026-12-11": 13000.0}


def rep(date, rate, city="Tirupati", state="Andhra Pradesh", karat="22k"):
    return {"date": date, "state": state, "city": city, "karat": karat, "board_rate_1g_ex_gst": str(rate)}


class TestBoardEstimate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._log = B.LOG
        B.LOG = Path(self.tmp.name) / "log.csv"
        self._snap = B.SNAPSHOTS
        B.SNAPSHOTS = Path(self.tmp.name) / "none.csv"

    def tearDown(self):
        B.LOG = self._log
        B.SNAPSHOTS = self._snap
        self.tmp.cleanup()

    def test_same_day_report_never_feeds_the_estimate(self):
        reports = [rep("2026-12-10", 12050), rep("2026-12-11", 99999)]
        self.assertIn("Tirupati", B.append_estimates("2026-12-11", RATES, "t", reports))
        p = 12050 / (12900 * 0.916) - 1  # a 10 Dec board rate is set from the 9 Dec close
        row = [r for r in B.read_log() if r["city"] == "Tirupati"][0]
        self.assertAlmostEqual(float(row["est_22k_1g_ex_gst"]), 13000 * 0.916 * (1 + p), places=1)

    def test_report_is_never_paired_with_its_own_days_close(self):
        # gold fell 3% during 10 Dec; the board rate was set that morning from the 9 Dec close
        rates = {"2026-12-09": 13000.0, "2026-12-10": 12610.0}
        p, _ = B.premium([rep("2026-12-10", 13000 * 0.916 * 1.004)], rates, snapshots=[])
        self.assertAlmostEqual(p, 0.004, places=5)

    def test_report_with_a_time_uses_the_nearest_snapshot(self):
        snaps = [{"base_date": "2026-12-11", "run_at_utc": "2026-12-11T04:00:00+00:00", "r24": 12600.0},
                 {"base_date": "2026-12-11", "run_at_utc": "2026-12-11T12:20:00+00:00", "r24": 12800.0}]
        r = {**rep("2026-12-11", 12800 * 0.916 * 1.006), "seen_at_utc": "2026-12-11T12:05:00Z"}
        self.assertAlmostEqual(B.premium([r], RATES, snapshots=snaps)[0], 0.006, places=5)
        # no time given: the morning snapshot is the one the board was set from
        r2 = rep("2026-12-11", 12600 * 0.916 * 1.004)
        self.assertAlmostEqual(B.premium([r2], RATES, snapshots=snaps)[0], 0.004, places=5)
        # a time with no snapshot near it falls back to the previous close
        r3 = {**rep("2026-12-11", 12950 * 0.916 * 1.005), "seen_at_utc": "2026-12-11T08:00:00Z"}
        self.assertAlmostEqual(B.premium([r3], RATES, snapshots=snaps)[0], 0.005, places=5)

    def test_no_prior_report_logs_nothing(self):
        self.assertEqual(B.append_estimates("2026-12-10", RATES, "t", [rep("2026-12-10", 12050)]), [])

    def test_first_morning_run_wins(self):
        reports = [rep("2026-12-10", 12050)]
        self.assertEqual(len(B.append_estimates("2026-12-11", RATES, "a", reports)), 2)
        self.assertEqual(B.append_estimates("2026-12-11", {**RATES, "2026-12-11": 1.0}, "b", reports), [])

    def test_city_then_state_then_anywhere(self):
        chennai = rep("2026-12-10", 12010, city="Chennai", state="Tamil Nadu")
        self.assertIn("Chennai", B.premium([chennai], RATES)[1])
        self.assertIn("1 Tirupati", B.premium([chennai, rep("2026-12-10", 12050)], RATES)[1])

    def test_scorecard_compares_estimate_with_that_days_board_rate(self):
        reports = [rep("2026-12-10", 12050)]
        B.append_estimates("2026-12-11", RATES, "t", reports)
        est = float(B.read_log()[0]["est_22k_1g_ex_gst"])
        sc = B.scorecard("Tirupati", reports + [rep("2026-12-11", 12100), rep("2026-12-11", 1, city="Chennai")])
        self.assertEqual(sc["scored"], 1)
        self.assertEqual(sc["entries"][0]["diff"], round(round(est) - 12100))


    def test_each_place_uses_its_own_reports(self):
        reports = [rep("2026-12-10", 12050), rep("2026-12-10", 12025, city="Chennai", state="Tamil Nadu")]
        B.append_estimates("2026-12-11", RATES, "t", reports)
        est = {r["city"]: float(r["est_22k_1g_ex_gst"]) for r in B.read_log()}
        self.assertAlmostEqual(est["Chennai"], 13000 * 0.916 * 12025 / (12900 * 0.916), places=1)
        self.assertAlmostEqual(est["Tirupati"], 13000 * 0.916 * 12050 / (12900 * 0.916), places=1)


if __name__ == "__main__":
    unittest.main()
