"""Tiny HTTP helper: stdlib only, with a polite user agent, retries and a raw-response cache."""
import json
import time
import urllib.request
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
UA = "GoldKyon-data-pipeline/0.1 (+public-service gold price explainer)"


TRANSIENT_WAITS = (5, 15, 45, 90)  # seconds between tries for outages (5xx, 429, timeouts)

# sources served from the last saved copy this run because the live fetch failed
STALE: list[str] = []


def _transient(e: Exception) -> bool:
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500 or e.code == 429
    return True  # timeouts, connection resets, DNS hiccups


def fetch(url: str, *, timeout: int = 30, retries: int = len(TRANSIENT_WAITS) + 1, ua: str | None = UA) -> bytes:
    """GET with retries. Outages (5xx, 429, network errors) are retried with growing waits,
    honouring Retry-After; other 4xx (e.g. 403 blocked) fail at once, since retrying won't help."""
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua} if ua else {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
            if not _transient(e) or attempt == retries - 1:
                break
            wait = TRANSIENT_WAITS[min(attempt, len(TRANSIENT_WAITS) - 1)]
            ra = getattr(getattr(e, "headers", None), "get", lambda *_: None)("Retry-After")
            if ra and str(ra).isdigit():
                wait = min(int(ra), 120)
            time.sleep(wait)
    raise RuntimeError(f"fetch failed: {url}: {last}")


def fetch_cached(url: str, name: str, **kw) -> bytes:
    """fetch(), saving the response as data/raw/<name>; if the source is down, return the last
    saved copy (kept between runs in the Actions cache) and note it in STALE. Raises only when
    there is no saved copy."""
    try:
        raw = fetch(url, **kw)
    except Exception as e:
        saved = RAW_DIR / name
        if not saved.exists():
            raise
        STALE.append(f"{name}: {e}")
        return saved.read_bytes()
    save_raw(name, raw)
    return raw


def fetch_json(url: str, **kw):
    return json.loads(fetch(url, **kw))


def save_raw(name: str, data: bytes) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    p = RAW_DIR / name
    p.write_bytes(data)
    return p
