import unittest

from goldkyon.model import Series, next_business_day
from goldkyon.site import inr, signed_inr


class TestFormatting(unittest.TestCase):
    def test_indian_digit_grouping(self):
        self.assertEqual(inr(128927), "₹1,28,927")
        self.assertEqual(inr(12010), "₹12,010")
        self.assertEqual(inr(999), "₹999")
        self.assertEqual(inr(12345678), "₹1,23,45,678")

    def test_signed(self):
        self.assertEqual(signed_inr(28.4), "+₹28")
        self.assertEqual(signed_inr(-41), "−₹41")


class TestModelHelpers(unittest.TestCase):
    def test_next_business_day_skips_weekend(self):
        self.assertEqual(next_business_day("2026-12-11"), "2026-12-14")  # Fri -> Mon
        self.assertEqual(next_business_day("2026-12-09"), "2026-12-10")

    def test_series_never_looks_ahead(self):
        s = Series([("2026-12-01", 1.0), ("2026-12-05", 2.0)])
        self.assertEqual(s.at("2026-12-04"), ("2026-12-01", 1.0))
        self.assertEqual(s.at("2026-11-30"), (None, None))


if __name__ == "__main__":
    unittest.main()
