"""Tiny HTTP helper: stdlib only, with a polite user agent, retries and a raw-response cache."""
import json
import time
import urllib.request
from pathlib import Path

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
UA = "GoldKyon-data-pipeline/0.1 (+public-service gold price explainer)"


def fetch(url: str, *, timeout: int = 30, retries: int = 3, ua: str | None = UA) -> bytes:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua} if ua else {})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # network errors, 429, 5xx
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"fetch failed after {retries} tries: {url}: {last}")


def fetch_json(url: str, **kw):
    return json.loads(fetch(url, **kw))


def save_raw(name: str, data: bytes) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    p = RAW_DIR / name
    p.write_bytes(data)
    return p
