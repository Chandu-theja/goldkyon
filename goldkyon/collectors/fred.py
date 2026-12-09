"""FRED series via the keyless fredgraph CSV endpoint. US government data: free to republish.

USD/INR (DEXINUS) is the Fed H.10 noon New York rate; it lags a few days, so today's
value is filled from xaus at build time and flagged as such.
"""
import csv
import io

from ..net import fetch, save_raw

SERIES = {
    "DEXINUS": "USD/INR, rupees per dollar (Fed H.10)",
    "DFII10": "US 10-year real yield (TIPS), %",
    "DGS10": "US 10-year nominal yield, %",
    "T10YIE": "US 10-year breakeven inflation, %",
    "DTWEXBGS": "Broad US dollar index",
    "VIXCLS": "VIX stock-market fear index",
    "DCOILBRENTEU": "Brent crude, USD/barrel",
}


def series(series_id: str, start: str = "2016-01-01") -> list[dict]:
    # FRED drops requests with unknown custom user agents; the stock urllib agent works.
    raw = fetch(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start}", ua=None)
    if raw.lstrip().startswith(b"<"):
        raise RuntimeError(f"FRED returned HTML for {series_id} (series discontinued?)")
    save_raw(f"fred_{series_id}.csv", raw)
    out = []
    for row in csv.reader(io.StringIO(raw.decode())):
        if len(row) != 2 or row[0] in ("DATE", "observation_date"):
            continue
        if row[1] in ("", "."):
            continue
        out.append({"date": row[0], "value": float(row[1])})
    return out
