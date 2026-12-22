import unittest
from unittest import mock

from goldkyon.collectors import fred


class FredFallback(unittest.TestCase):
    def test_uses_saved_copy_when_fred_refuses(self):
        saved = b"observation_date,DEXINUS\n2026-12-11,90.1\n2026-12-12,.\n"
        fake_path = mock.MagicMock()
        fake_path.exists.return_value = True
        fake_path.read_bytes.return_value = saved
        fake_dir = mock.MagicMock()
        fake_dir.__truediv__.return_value = fake_path
        fred.STALE.clear()
        with mock.patch.object(fred, "RAW_DIR", fake_dir), \
             mock.patch.object(fred, "fetch", side_effect=RuntimeError("HTTP Error 403: Forbidden")):
            rows = fred.series("DEXINUS")
        self.assertEqual(rows, [{"date": "2026-12-11", "value": 90.1}])
        self.assertEqual(len(fred.STALE), 1)

    def test_raises_without_saved_copy(self):
        fake_path = mock.MagicMock()
        fake_path.exists.return_value = False
        fake_dir = mock.MagicMock()
        fake_dir.__truediv__.return_value = fake_path
        with mock.patch.object(fred, "RAW_DIR", fake_dir), \
             mock.patch.object(fred, "fetch", side_effect=RuntimeError("403")):
            with self.assertRaises(RuntimeError):
                fred.series("DEXINUS")


if __name__ == "__main__":
    unittest.main()
