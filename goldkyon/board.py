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
import datetime as dt
import statistics
from pathlib import Path

from .pricing import PURITY

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "config" / "board_rate_reports.csv"
LOG = ROOT / "data" / "board_estimate_log.csv"
SNAPSHOTS = ROOT / "data" / "published_rates.csv"  # every rate the site showed, with its time
SNAPSHOT_WITHIN_MIN = 90  # a report with a time is paired with a snapshot at most this far away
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


def _ts(s):
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def load_snapshots():
    """[{base_date, run_at_utc, r24}] from data/published_rates.csv (r24 = 24K ex-GST per gram)."""
    if not SNAPSHOTS.exists():
        return []
    with open(SNAPSHOTS) as f:
        return [{"base_date": r["base_date"], "run_at_utc": r["run_at_utc"],
                 "r24": float(r["24k_ex_gst_10g"]) / 10} for r in csv.DictReader(f)]


def market_when_set(report, rate24_by_date, snapshots):
    """Our 24K ex-GST per gram at the moment a reported board rate was set.

    Shops set the day's board rate in the morning, from the overnight world price, and revise it
    only on big moves. So, in order:
      1. the report has a time (seen_at_utc): our rate at the nearest snapshot that day, if one
         is within SNAPSHOT_WITHIN_MIN minutes;
      2. our first snapshot that morning (before 10:30 IST);
      3. the previous trading day's closing rate (what the morning board is based on).
    Never the same day's close: on a day gold moves 3%, that alone would turn a 0.3% margin into 4%.
    Returns (r24, how) or (None, None)."""
    d = report["date"]
    same = [s for s in snapshots if s["base_date"] == d]
    seen = (report.get("seen_at_utc") or "").strip()
    if seen and same:
        t = _ts(seen)
        best = min(same, key=lambda s: abs(_ts(s["run_at_utc"]) - t))
        if abs(_ts(best["run_at_utc"]) - t) <= dt.timedelta(minutes=SNAPSHOT_WITHIN_MIN):
            return best["r24"], "snapshot at the time seen"
    if not seen:
        morning = [s for s in same if _ts(s["run_at_utc"]).hour < LOG_BEFORE_UTC_HOUR]
        if morning:
            return morning[0]["r24"], "this morning's snapshot"
    prior = [x for x in sorted(rate24_by_date) if x < d]
    if prior:
        return rate24_by_date[prior[-1]], "previous day's close"
    return None, None


def premium(reports, rate24_by_date, before=None, city=CITY, state=CITY_STATE, snapshots=None):
    """Median board-rate premium over our market rate for a city (else its state, else anywhere).

    rate24_by_date: date -> our 24K ex-GST rate per gram. before: only use reports dated earlier.
    Each report is compared with our rate when the board rate was set (see market_when_set).
    Returns (premium, basis text) or None."""
    snapshots = load_snapshots() if snapshots is None else snapshots
    usable = [r for r in reports if before is None or r["date"] < before]
    for scope, pick in ((city, lambda r: r["city"] == city), (state, lambda r: r["state"] == state),
                        (None, lambda r: True)):
        prem = []
        for r in filter(pick, usable):
            r24, _ = market_when_set(r, rate24_by_date, snapshots)
            if r24:
                prem.append((float(r["board_rate_1g_ex_gst"]) / (r24 * PURITY[r["karat"]]) - 1, r))
        if prem:
            prem.sort(key=lambda t: t[0])
            p = statistics.median(t[0] for t in prem)
            n = len(prem)
            if scope == city:
                basis = f"from {n} {city} board-rate report{'s' if n > 1 else ''}"
            else:
                places = sorted({r["city"] for _, r in prem})
                basis = (f"no {city} report yet: using the margin seen in {', '.join(places)} "
                         f"({n} report{'s' if n > 1 else ''})")
            return p, basis
    return None


def premiums(reports, rate24_by_date, snapshots=None):
    """{city: {premium, basis}} for every place, from all reports to date."""
    out = {}
    for city, state, label in PLACES:
        pb = premium(reports, rate24_by_date, city=city, state=state, snapshots=snapshots)
        if pb:
            out[city] = {"premium": round(pb[0], 5), "basis": pb[1], "label": label, "state": state}
    return out


def append_estimates(base_date, rate24_by_date, run_at, reports=None, snapshots=None):
    """Log this morning's estimate for base_date for every place. Returns the cities written."""
    reports = reports if reports is not None else load_reports()
    snapshots = load_snapshots() if snapshots is None else snapshots
    done = {(r["date"], r["city"]) for r in read_log()}
    if base_date not in rate24_by_date:
        return []
    written = []
    for city, state, _ in PLACES:
        if (base_date, city) in done:
            continue
        pb = premium(reports, rate24_by_date, before=base_date, city=city, state=state,
                     snapshots=snapshots)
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
