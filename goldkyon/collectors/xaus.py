"""World gold price (XAU/USD) from xaus.com: free, keyless, fair use (cache >= 60 s)."""
from ..net import fetch, fetch_json, save_raw
import json

BASE = "https://xaus.com/api/v1"


def history(days: int = 1825) -> tuple[list[dict], str | None]:
    """Daily closes, up to 5 years, oldest first, plus the date xaus's own spot recording starts.

    Before `first_party_from` the series is xaus's archive, which matches COMEX front-month
    futures (checked against GC=F: median difference $0.00 in every year 2022-2026). Fine as a
    model input; not republished.
    """
    raw = fetch(f"{BASE}/history?days={days}")
    save_raw("xaus_history.json", raw)
    d = json.loads(raw)
    rows = [{"date": p["d"], "usd_oz": float(p["c"])} for p in d["points"] if p.get("c")]
    rows.sort(key=lambda r: r["date"])
    return rows, d.get("first_party_from")


def spot() -> dict:
    """Live spot in USD/oz plus xaus's INR conversion (for today's FX when FRED lags)."""
    usd = fetch_json(f"{BASE}/spot?compact=1")
    inr = fetch_json(f"{BASE}/spot?currency=INR&unit=gram&compact=1")
    usd_oz = float(usd["spot_usd_oz"])
    inr_per_gram = float(inr["xau"]["price"])
    usd_per_gram = float(inr["per_gram_usd"])
    return {
        "usd_oz": usd_oz,
        "usd_inr": inr_per_gram / usd_per_gram,
        "price_as_of": usd.get("price_as_of") or usd.get("updated_at"),
        "fx_source": inr.get("fx_source"),
        "fx_stale": inr.get("fx_stale"),
    }


def intraday(hours: int = 48) -> list[tuple[int, float]]:
    """[(unix seconds, usd_oz)] as xaus.com records spot every 5 minutes while the market trades
    (kept 14 days upstream; the API serves up to 48 h)."""
    d = fetch_json(f"{BASE}/intraday?hours={hours}")
    return sorted((int(p["t"]), float(p["p"])) for p in d.get("points", []) if p.get("p"))
