import io
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from goldkyon import net


def http_error(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b""))


class Fetch(unittest.TestCase):
    def test_outage_is_retried_then_succeeds(self):
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b"ok"
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=[http_error(503), http_error(503), ok]) as u, \
             mock.patch.object(net.time, "sleep") as sl:
            self.assertEqual(net.fetch("http://x"), b"ok")
        self.assertEqual(u.call_count, 3)
        self.assertEqual([c.args[0] for c in sl.call_args_list], [5, 15])

    def test_blocked_fails_at_once(self):
        with mock.patch.object(net.urllib.request, "urlopen", side_effect=http_error(403)) as u, \
             mock.patch.object(net.time, "sleep"):
            with self.assertRaises(RuntimeError):
                net.fetch("http://x")
        self.assertEqual(u.call_count, 1)

    def test_cached_copy_used_when_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(net, "RAW_DIR", Path(tmp)), \
                 mock.patch.object(net, "fetch", side_effect=[b"fresh", RuntimeError("503")]):
                net.STALE.clear()
                self.assertEqual(net.fetch_cached("http://x", "h.json"), b"fresh")
                self.assertEqual(net.fetch_cached("http://x", "h.json"), b"fresh")
                self.assertEqual(len(net.STALE), 1)

    def test_no_copy_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(net, "RAW_DIR", Path(tmp)), \
                 mock.patch.object(net, "fetch", side_effect=RuntimeError("503")):
                with self.assertRaises(RuntimeError):
                    net.fetch_cached("http://x", "none.json")


if __name__ == "__main__":
    unittest.main()
