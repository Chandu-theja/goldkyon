import unittest

from goldkyon.pricing import (TROY_OZ_G, Duty, decompose, duty_on, india_rate, load_duties,
                              load_tariffs, tariff_on)

DUTIES = [Duty("2022-06-30", 15.0), Duty("2024-07-24", 6.0), Duty("2026-05-13", 15.0)]
TARIFFS = [("2026-10-31", 1295.0), ("2026-11-24", 1149.0)]


class TestDutyTables(unittest.TestCase):
    def test_lookup_uses_latest_change_on_or_before_date(self):
        self.assertEqual(duty_on("2024-07-23", DUTIES), 15.0)
        self.assertEqual(duty_on("2024-07-24", DUTIES), 6.0)
        self.assertEqual(duty_on("2026-12-09", DUTIES), 15.0)

    def test_unknown_early_date_raises(self):
        with self.assertRaises(ValueError):
            duty_on("2020-01-01", DUTIES)

    def test_tariff_value_in_force_and_revised(self):
        self.assertEqual(tariff_on("2026-10-30", TARIFFS), (None, None))
        self.assertEqual(tariff_on("2026-10-31", TARIFFS), (1295.0, 0))
        self.assertEqual(tariff_on("2026-11-24", TARIFFS), (1149.0, 0))

    def test_stale_tariff_value_is_kept_but_flagged(self):
        r = india_rate("2026-12-15", 3700.0, 92.0, DUTIES, TARIFFS)   # 21 days old
        self.assertAlmostEqual(r["duty_inr_10g"], 1149 * 92 * 0.15, places=1)
        self.assertIn("unconfirmed", r["duty_basis"])

    def test_config_files_cover_5_year_history(self):
        duties = load_duties()
        self.assertLessEqual(duties[0].effective_from, "2021-12-01")
        self.assertTrue(load_tariffs())


class TestIndiaRate(unittest.TestCase):
    def test_formula_by_hand_on_market_value(self):
        r = india_rate("2025-01-15", 2700.0, 86.0, DUTIES, TARIFFS)
        value = 2700 / TROY_OZ_G * 10 * 86
        self.assertAlmostEqual(r["24k_ex_gst_10g"], value * 1.06, places=1)
        self.assertAlmostEqual(r["24k_with_gst_10g"], value * 1.06 * 1.03, places=1)
        self.assertAlmostEqual(r["22k_ex_gst_10g"], value * 1.06 * 0.916, places=1)
        self.assertAlmostEqual(r["18k_ex_gst_10g"], value * 1.06 * 0.75, places=1)
        self.assertEqual(r["duty_basis"], "market value (approx.)")

    def test_per_gram_is_one_tenth_of_per_10g_for_every_karat(self):
        r = india_rate("2025-01-15", 2700.0, 86.0, DUTIES, TARIFFS)
        for k in ("24k", "22k", "18k"):
            for tax in ("ex_gst", "with_gst"):
                self.assertAlmostEqual(r[f"{k}_{tax}_1g"], r[f"{k}_{tax}_10g"] / 10, delta=0.01)

    def test_duty_on_tariff_value_not_market_value(self):
        r = india_rate("2026-12-09", 3700.0, 92.0, DUTIES, TARIFFS)
        self.assertAlmostEqual(r["duty_inr_10g"], 1149 * 92 * 0.15, places=1)
        self.assertEqual(r["duty_basis"], "CBIC tariff value")


class TestDecompose(unittest.TestCase):
    def _pair(self, g0, f0, g1, f1, d0="2026-06-01", d1="2026-06-02"):
        return india_rate(d0, g0, f0, DUTIES, TARIFFS), india_rate(d1, g1, f1, DUTIES, TARIFFS)

    def test_parts_sum_to_total(self):
        m = decompose(*self._pair(3300, 88, 3350, 87.5))
        self.assertAlmostEqual(m["from_world_gold"] + m["from_rupee"] + m["from_duty"],
                               m["change_24k_10g"], delta=0.02)

    def test_no_duty_effect_when_duty_unchanged(self):
        m = decompose(*self._pair(3300, 88, 3350, 87.5))
        self.assertAlmostEqual(m["from_duty"], 0, delta=0.02)

    def test_no_duty_effect_while_tariff_value_unchanged(self):
        m = decompose(*self._pair(3700, 92, 3720, 92.5, "2026-12-08", "2026-12-09"))
        self.assertAlmostEqual(m["from_duty"], 0, delta=0.02)

    def test_tariff_revision_counts_as_duty(self):
        m = decompose(*self._pair(3700, 92, 3700, 92, "2026-11-23", "2026-11-24"))
        self.assertLess(m["from_duty"], 0)  # 1295 -> 1149
        self.assertAlmostEqual(m["from_world_gold"], 0, delta=0.02)

    def test_duty_change_day_is_attributed_to_duty(self):
        m = decompose(*self._pair(3300, 88, 3300, 88, "2026-05-12", "2026-05-13"))
        self.assertAlmostEqual(m["from_world_gold"], 0, delta=0.02)
        self.assertAlmostEqual(m["from_rupee"], 0, delta=0.02)
        self.assertGreater(m["from_duty"], 0)


if __name__ == "__main__":
    unittest.main()
