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
MORNING = ROOT / "data" / "morning_rates.csv"  # our rate at 09:30 IST, when associations set the board
MORNING_FIELDS = ["date", "price_at_utc", "usd_oz", "usd_inr", "r24_ex_gst_1g"]
SET_UTC = (4, 0)  # 09:30 IST: the price the day's board rate is set from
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


def load_mornings():
    """date -> our 24K before-GST rate per gram at 09:30 IST that day."""
    if not MORNING.exists():
        return {}
    with open(MORNING) as f:
        return {r["date"]: float(r["r24_ex_gst_1g"]) for r in csv.DictReader(f)}


def price_at_set(day, points):
    """World price (usd_oz) the board for `day` is set from: the last 5-minute recording at or
    before 09:30 IST (04:00 UTC). On a Saturday, or a Monday before the market reopens, that is the
    last price before the close. None if the recordings don't reach back that far."""
    t = int(dt.datetime(*map(int, day.split("-")), *SET_UTC, tzinfo=dt.timezone.utc).timestamp())
    before = [p for p in points if p[0] <= t + 300]
    return before[-1] if before else None


def record_mornings(points, usd_inr, landed, now=None):
    """Append our 09:30 IST rate for each board day (Mon-Sat) the 5-minute recordings cover and
    that has passed. landed(usd_oz, usd_inr) -> 24K before-GST per gram. Returns dates written."""
    now = now or dt.datetime.now(dt.timezone.utc)
    have = load_mornings()
    written = []
    for back in range(3, -1, -1):
        day = (now + dt.timedelta(hours=5, minutes=30) - dt.timedelta(days=back)).date()
        if day.weekday() == 6 or day.isoformat() in have:
            continue
        set_at = dt.datetime(day.year, day.month, day.day, *SET_UTC, tzinfo=dt.timezone.utc)
        if set_at > now:
            continue
        p = price_at_set(day.isoformat(), points)
        if not p:
            continue
        new = not MORNING.exists()
        with open(MORNING, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=MORNING_FIELDS)
            if new:
                w.writeheader()
            w.writerow({"date": day.isoformat(),
                        "price_at_utc": dt.datetime.fromtimestamp(p[0], dt.timezone.utc).isoformat(timespec="seconds"),
                        "usd_oz": p[1], "usd_inr": usd_inr, "r24_ex_gst_1g": round(landed(p[1], usd_inr), 2)})
        written.append(day.isoformat())
    return written


def market_when_set(report, mornings):
    """Our 24K before-GST rate per gram when the reported board rate was set: 09:30 IST that day.

    Checked 8-15 Dec 2026: against the 09:30 IST price the Chennai board's margin is steady (about
    1.8% on spot); against the previous close it scattered from 0.8% to 2.6%. A report marked as an
    afternoon revision (note contains "revised") has no morning pairing and is not used.
    Returns (r24, how) or (None, None)."""
    if "revised" in (report.get("note") or "").lower():
        return None, None
    r24 = mornings.get(report["date"])
    return (r24, "09:30 IST price") if r24 else (None, None)


def premium(reports, rate24_by_date=None, before=None, city=CITY, state=CITY_STATE, mornings=None):
    """Board-rate margin over our 09:30 IST market rate for a city: the median over its reports.

    No usable report for the city: the margin seen elsewhere (state first), plus the city's usual
    gap to that place on days both were reported (e.g. Tirupati Rs 12,050 vs Chennai Rs 12,025).
    rate24_by_date is unused (kept for callers). before: only use reports dated earlier.
    Returns (premium, basis text) or None."""
    mornings = load_mornings() if mornings is None else mornings
    usable = [r for r in reports if before is None or r["date"] < before]

    def margins(pick):
        out = []
        for r in filter(pick, usable):
            r24, _ = market_when_set(r, mornings)
            if r24:
                out.append((float(r["board_rate_1g_ex_gst"]) / (r24 * PURITY[r["karat"]]) - 1, r))
        return out

    own = margins(lambda r: r["city"] == city)
    if own:
        n = len(own)
        return statistics.median(m for m, _ in own), f"from {n} {city} board-rate report{'s' if n > 1 else ''}"
    for pick in (lambda r: r["state"] == state, lambda r: True):
        other = margins(pick)
        if not other:
            continue
        p = statistics.median(m for m, _ in other)
        places = sorted({r["city"] for _, r in other})
        # the city's usual gap to those places, from days both were reported (same karat)
        gaps = []
        for mine in (r for r in usable if r["city"] == city):
            same = [float(o["board_rate_1g_ex_gst"]) for o in usable
                    if o["city"] in places and o["date"] == mine["date"] and o["karat"] == mine["karat"]]
            if same:
                gaps.append(float(mine["board_rate_1g_ex_gst"]) / statistics.median(same) - 1)
        basis = f"margin from {len(other)} {', '.join(places)} report{'s' if len(other) > 1 else ''}"
        if gaps:
            g = statistics.median(gaps)
            p = (1 + p) * (1 + g) - 1
            basis += f", plus {city}'s usual {g * 100:+.1f}% vs {', '.join(places)}"
        return p, basis
    return None


def premiums(reports, rate24_by_date=None, mornings=None):
    """{city: {premium, basis}} for every place, from all reports to date."""
    out = {}
    for city, state, label in PLACES:
        pb = premium(reports, city=city, state=state, mornings=mornings)
        if pb:
            out[city] = {"premium": round(pb[0], 5), "basis": pb[1], "label": label, "state": state}
    return out


def append_estimates(base_date, rate24_by_date, run_at, reports=None, mornings=None):
    """Log this morning's estimate for base_date for every place. Returns the cities written."""
    reports = reports if reports is not None else load_reports()
    mornings = load_mornings() if mornings is None else mornings
    done = {(r["date"], r["city"]) for r in read_log()}
    if base_date not in rate24_by_date:
        return []
    written = []
    for city, state, _ in PLACES:
        if (base_date, city) in done:
            continue
        pb = premium(reports, before=base_date, city=city, state=state, mornings=mornings)
        if pb is None:
            continue
        p, basis = pb
        r24 = mornings.get(base_date) or rate24_by_date[base_date]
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
