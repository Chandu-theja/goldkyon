import tempfile
import unittest
from pathlib import Path

from goldkyon import forecast as F
from goldkyon.pricing import Duty, india_rate

DUTIES = [Duty("2026-05-13", 15.0)]
TARIFFS = [("2026-12-01", 1169.0)]


class TestPublishedComparison(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._orig = F.PUBLISHED
        F.PUBLISHED = Path(self.tmp.name) / "published_rates.csv"

    def tearDown(self):
        F.PUBLISHED = self._orig
        self.tmp.cleanup()

    def test_falls_back_to_recomputed_before_any_snapshot(self):
        latest = india_rate("2026-12-10", 3780, 92.7, DUTIES, TARIFFS)
        fb = {"date": "2026-12-10", "change_24k_10g": 1.0, "rupee_effect_since": "2026-12-09"}
        m, prev = F.compare_with_published(latest, fb, 123.0)
        self.assertEqual((m["basis"], prev), ("recomputed", 123.0))

    def test_compares_with_what_was_published_and_parts_add_up(self):
        shown = india_rate("2026-12-09", 3760, 92.6, DUTIES, TARIFFS)
        self.assertTrue(F.append_published(shown, "2026-12-09T12:00:00+00:00"))
        self.assertFalse(F.append_published(shown, "2026-12-09T13:00:00+00:00"))  # identical repeat
        latest = india_rate("2026-12-10", 3790, 92.9, DUTIES, TARIFFS)
        m, prev = F.compare_with_published(latest, {}, None)
        self.assertEqual((m["basis"], m["compared_to"]), ("published", "2026-12-09"))
        self.assertAlmostEqual(prev, shown["24k_ex_gst_10g"], places=1)
        self.assertAlmostEqual(m["change_24k_10g"], latest["24k_ex_gst_10g"] - shown["24k_ex_gst_10g"], delta=0.05)
        self.assertAlmostEqual(m["from_world_gold"] + m["from_rupee"] + m["from_duty"],
                               m["change_24k_10g"], delta=0.05)

    def test_morning_and_evening_runs_compare_with_last_seen_previous_day(self):
        F.append_published(india_rate("2026-12-09", 3700, 92.5, DUTIES, TARIFFS), "2026-12-09T03:30:00+00:00")
        evening = india_rate("2026-12-09", 3760, 92.6, DUTIES, TARIFFS)
        F.append_published(evening, "2026-12-09T12:00:00+00:00")
        morning = india_rate("2026-12-10", 3790, 92.9, DUTIES, TARIFFS)
        self.assertTrue(F.append_published(morning, "2026-12-10T03:30:00+00:00"))
        m, prev = F.compare_with_published(morning, {}, None)
        self.assertAlmostEqual(prev, evening["24k_ex_gst_10g"], places=1)
        later = india_rate("2026-12-10", 3800, 92.9, DUTIES, TARIFFS)
        m, prev = F.compare_with_published(later, {}, None)  # evening run, same day
        self.assertAlmostEqual(prev, evening["24k_ex_gst_10g"], places=1)

    def test_same_day_snapshot_is_not_its_own_previous(self):
        shown = india_rate("2026-12-10", 3760, 92.6, DUTIES, TARIFFS)
        F.append_published(shown, "2026-12-10T12:00:00+00:00")
        latest = india_rate("2026-12-10", 3790, 92.9, DUTIES, TARIFFS)
        fb = {"date": "2026-12-10", "rupee_effect_since": "2026-12-09"}
        m, _ = F.compare_with_published(latest, fb, 1.0)
        self.assertEqual(m["basis"], "recomputed")


if __name__ == "__main__":
    unittest.main()
