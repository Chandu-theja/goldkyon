"""IBJA published rates: INTERNAL VALIDATION ONLY.

IBJA rates are not licensed to us. We read the public homepage only to check that our
computed rate tracks the Indian market. These values are stored in the `reference_ibja`
table, never exported, never shown on the site, never served by the public API.
"""
import html
import re

from ..net import fetch, save_raw

URL = "https://ibjarates.com"


def _text(raw: bytes) -> str:
    t = raw.decode("utf-8", errors="ignore")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", t, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)


def recent_rates() -> list[dict]:
    """Last ~30 days of PM-or-latest 999 / 916 / 750 rates per 10g (excl. GST)."""
    raw = fetch(URL, retries=2)
    save_raw("ibja_home.html", raw)
    t = _text(raw)
    rows = []
    # Table rows look like: 08/12/2026 129053 128536 118213 96790 75496 157600 48847
    for m in re.finditer(r"(\d{2})/(\d{2})/(\d{4}) (\d{5,6}) (\d{5,6}) (\d{5,6}) (\d{4,6}) (\d{4,6})", t):
        dd, mm, yyyy, g999, g995, g916, g750, g585 = m.groups()
        rows.append({"date": f"{yyyy}-{mm}-{dd}", "g999": int(g999), "g916": int(g916), "g750": int(g750)})
    # Today's AM/PM block: "Gold 999 128075 128701"
    today = re.search(r"Gold 999 (\d{5,6}) (\d{5,6}) Gold 995 \d+ \d+ Gold 916 (\d{5,6}) (\d{5,6}) Gold 750 (\d{4,6}) (\d{4,6})", t)
    dedup = {r["date"]: r for r in rows}
    return sorted(dedup.values(), key=lambda r: r["date"]), (
        {"g999_pm": int(today.group(2)), "g916_pm": int(today.group(4)), "g750_pm": int(today.group(6))} if today else None
    )
