"""Jeweller board-rate estimate for the home city, and its track record.

The board rate a jewellers' association announces is (roughly) our market rate plus a local margin.
We learn the margin from board rates people report (config/board_rate_reports.csv) and apply it to
today's market rate.

Track record: the 09:00 IST scheduled run writes its estimate to data/board_estimate_log.csv
(append-only, first morning run per date wins) using only reports dated BEFORE that day, so a
same-day report can never leak into the estimate it is scored against. Each later report for that
date and city scores it.
"""
import csv
import statistics
from pathlib import Path

from .pricing import PURITY

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "config" / "board_rate_reports.csv"
LOG = ROOT / "data" / "board_estimate_log.csv"
LOG_FIELDS = ["date", "run_at_utc", "city", "premium_pct", "basis",
              "est_22k_1g_ex_gst", "est_24k_1g_ex_gst", "est_18k_1g_ex_gst"]
CITY, CITY_STATE = "Tirupati", "Andhra Pradesh"
GOOD_WITHIN_INR = 40  # "close" for the scorecard: association rounding alone is ~Rs 10-30


def load_reports():
    if not REPORTS.exists():
        return []
    with open(REPORTS) as f:
        return list(csv.DictReader(f))


def premium(reports, rate24_by_date, before=None):
    """Median board-rate premium over our market rate for CITY (else its state, else anywhere).

    rate24_by_date: date -> our 24K ex-GST rate per gram. before: only use reports dated earlier.
    Returns (premium, basis text) or None."""
    dates = sorted(rate24_by_date)
    usable = [r for r in reports if before is None or r["date"] < before]
    for scope, pick in ((CITY, lambda r: r["city"] == CITY), (CITY_STATE, lambda r: r["state"] == CITY_STATE),
                        (None, lambda r: True)):
        prem = []
        for r in filter(pick, usable):
            prior = [x for x in dates if x <= r["date"]]
            if prior:
                ours = rate24_by_date[prior[-1]] * PURITY[r["karat"]]
                prem.append((float(r["board_rate_1g_ex_gst"]) / ours - 1, r))
        if prem:
            prem.sort(key=lambda t: t[0])
            p = prem[len(prem) // 2][0]
            n = len(prem)
            if scope == CITY:
                basis = f"from {n} {CITY} jeweller report{'s' if n > 1 else ''}"
            else:
                places = sorted({r["city"] for _, r in prem})
                basis = (f"no {CITY} report yet: using the premium seen in {', '.join(places)} "
                         f"({n} report{'s' if n > 1 else ''})")
            return p, basis
    return None


def append_estimate(base_date, rate24_by_date, run_at, reports=None):
    """Log this morning's estimate for base_date. Returns True if a row was written."""
    rows = read_log()
    if any(r["date"] == base_date and r["city"] == CITY for r in rows):
        return False
    pb = premium(reports if reports is not None else load_reports(), rate24_by_date, before=base_date)
    if pb is None or base_date not in rate24_by_date:
        return False
    p, basis = pb
    r24 = rate24_by_date[base_date]
    row = {"date": base_date, "run_at_utc": run_at, "city": CITY, "premium_pct": round(p * 100, 3),
           "basis": basis, **{f"est_{k}_1g_ex_gst": round(r24 * PURITY[k] * (1 + p), 2) for k in PURITY}}
    new = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    return True


def read_log():
    if not LOG.exists():
        return []
    with open(LOG) as f:
        return list(csv.DictReader(f))


def scorecard(reports=None):
    """Our logged 9 AM estimate vs every board rate reported for the same day in CITY."""
    est = {r["date"]: r for r in read_log() if r["city"] == CITY}
    entries = []
    for r in (reports if reports is not None else load_reports()):
        e = est.get(r["date"])
        if r["city"] != CITY or not e:
            continue
        ours = float(e[f"est_{r['karat']}_1g_ex_gst"])
        actual = float(r["board_rate_1g_ex_gst"])
        entries.append({"date": r["date"], "karat": r["karat"], "estimate": round(ours),
                        "board": round(actual), "diff": round(ours - actual)})
    entries.sort(key=lambda x: x["date"])
    if not entries:
        return {"scored": 0, "entries": []}
    diffs = [abs(x["diff"]) for x in entries]
    return {"scored": len(entries), "within": sum(d <= GOOD_WITHIN_INR for d in diffs),
            "within_inr": GOOD_WITHIN_INR, "median_abs_diff": round(statistics.median(diffs)),
            "entries": entries[-14:]}
