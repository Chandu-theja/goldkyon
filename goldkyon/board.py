"""Jeweller board-rate estimates (Tirupati; GRT & Khazana in Chennai) and their track record.

The board rate a jewellers' association announces is (roughly) our market rate plus a local margin.
We learn each place's margin from board rates people report (config/board_rate_reports.csv) and
apply it to today's market rate, and to tomorrow's forecast range.

Track record: the first hourly scheduled run of the day (09:00 IST, and never after 10:30 IST) writes its estimate for every place to
data/board_estimate_log.csv (append-only, first morning run per date and place wins) using only
reports dated BEFORE that day, so a same-day report can never leak into the estimate it is scored
against. Each later report for that date and place scores it.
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
LOG_BEFORE_UTC_HOUR = 5  # 10:30 IST
GOOD_WITHIN_INR = 40  # "close" for the scorecard: association rounding alone is ~Rs 10-30

# (key = city in reports and in the log, state, label shown on the site)
PLACES = [
    ("Tirupati", "Andhra Pradesh", "Tirupati jewellers"),
    ("Chennai", "Tamil Nadu", "GRT & Khazana (Chennai)"),
]
CITY, CITY_STATE = PLACES[0][0], PLACES[0][1]  # the site's home city


def load_reports():
    if not REPORTS.exists():
        return []
    with open(REPORTS) as f:
        return list(csv.DictReader(f))


def premium(reports, rate24_by_date, before=None, city=CITY, state=CITY_STATE):
    """Median board-rate premium over our market rate for a city (else its state, else anywhere).

    rate24_by_date: date -> our 24K ex-GST rate per gram. before: only use reports dated earlier.
    Returns (premium, basis text) or None."""
    dates = sorted(rate24_by_date)
    usable = [r for r in reports if before is None or r["date"] < before]
    for scope, pick in ((city, lambda r: r["city"] == city), (state, lambda r: r["state"] == state),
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
            if scope == city:
                basis = f"from {n} {city} board-rate report{'s' if n > 1 else ''}"
            else:
                places = sorted({r["city"] for _, r in prem})
                basis = (f"no {city} report yet: using the margin seen in {', '.join(places)} "
                         f"({n} report{'s' if n > 1 else ''})")
            return p, basis
    return None


def append_estimates(base_date, rate24_by_date, run_at, reports=None):
    """Log this morning's estimate for base_date for every place. Returns the cities written."""
    reports = reports if reports is not None else load_reports()
    done = {(r["date"], r["city"]) for r in read_log()}
    if base_date not in rate24_by_date:
        return []
    written = []
    for city, state, _ in PLACES:
        if (base_date, city) in done:
            continue
        pb = premium(reports, rate24_by_date, before=base_date, city=city, state=state)
        if pb is None:
            continue
        p, basis = pb
        r24 = rate24_by_date[base_date]
        row = {"date": base_date, "run_at_utc": run_at, "city": city, "premium_pct": round(p * 100, 3),
               "basis": basis, **{f"est_{k}_1g_ex_gst": round(r24 * PURITY[k] * (1 + p), 2) for k in PURITY}}
        new = not LOG.exists()
        with open(LOG, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
        written.append(city)
    return written


def read_log():
    if not LOG.exists():
        return []
    with open(LOG) as f:
        return list(csv.DictReader(f))


def scorecard(city=CITY, reports=None):
    """Our logged 9 AM estimate vs every board rate reported for the same day and city."""
    est = {r["date"]: r for r in read_log() if r["city"] == city}
    entries = []
    for r in (reports if reports is not None else load_reports()):
        e = est.get(r["date"])
        if r["city"] != city or not e:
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


def scorecards(reports=None):
    return {city: scorecard(city, reports) for city, _, _ in PLACES}
