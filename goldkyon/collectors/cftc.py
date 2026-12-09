"""CFTC Commitments of Traders, COMEX gold (code 088691), weekly. US government data, free."""
import json
import urllib.parse

from ..net import fetch, save_raw

URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"


def gold_positions(since: str = "2016-01-01") -> list[dict]:
    q = urllib.parse.urlencode({
        "cftc_contract_market_code": "088691",
        "$where": f"report_date_as_yyyy_mm_dd >= '{since}T00:00:00'",
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": 5000,
    })
    raw = fetch(f"{URL}?{q}")
    save_raw("cftc_gold.json", raw)
    out = []
    for r in json.loads(raw):
        oi = float(r["open_interest_all"])
        long_, short = float(r["noncomm_positions_long_all"]), float(r["noncomm_positions_short_all"])
        out.append({
            "date": r["report_date_as_yyyy_mm_dd"][:10],
            "open_interest": oi,
            "spec_net": long_ - short,
            "spec_net_pct_oi": round(100 * (long_ - short) / oi, 2) if oi else None,
        })
    return out
