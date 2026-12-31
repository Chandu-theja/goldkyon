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
OBSERVED = ROOT / "data" / "board_observed.csv"  # shop boards read automatically by each run
OBS_FIELDS = ["date", "read_at_utc", "source", "city", "state", "karat", "board_rate_1g_ex_gst", "kind"]
SOURCE_CITY = {"grtjewels.com": ("Chennai", "Tamil Nadu"), "khazanajewellery.com": ("Chennai", "Tamil Nadu"),
               "lalithaa-ap": ("Tirupati", "Andhra Pradesh"), "lalithaa-tn": ("Chennai", "Tamil Nadu")}
# Sources whose page carries no date: a reading equal to their previous board day's figure may be a
# page that hasn't switched yet, so it is only taken as today's from this IST hour on.
UNDATED = {"grtjewels.com", "khazanajewellery.com"}
UNDATED_TRUST_FROM_IST_HOUR = 13
MIN_OWN_DAYS = 5  # board days of a city's own reports before its own margin is used
MARGIN_WINDOW_DAYS = 10  # the margin follows the last 10 reported board days (dealer premiums drift)
ALERT_INR = 40  # an estimate further than this from the announced board rate opens a GitHub issue
MARGIN_SANE = (0.005, 0.035)
SET_UTC = (4, 0)  # 09:30 IST: the price the day's board rate is set from
LOG_FIELDS = ["date", "run_at_utc", "city", "premium_pct", "basis",
              "est_22k_1g_ex_gst", "est_24k_1g_ex_gst", "est_18k_1g_ex_gst"]
LOG_BEFORE_UTC_HOUR = 5  # 10:30 IST
GOOD_WITHIN_INR = 30  # "close" for the scorecard (associations quote in steps of Rs 5)

# (key = city in reports and in the log, state, label shown on the site)
PLACES = [
    ("Tirupati", "Andhra Pradesh", "Tirupati jewellers"),
    ("Chennai", "Tamil Nadu", "GRT & Khazana (Chennai)"),
]
CITY, CITY_STATE = PLACES[0][0], PLACES[0][1]  # the site's home city


def load_reports():
    """Board rates people reported (config) plus those read automatically from the shops' sites."""
    out = []
    if REPORTS.exists():
        with open(REPORTS) as f:
            out += list(csv.DictReader(f))
    for o in confirmed_observed():
        note = {"morning": "read automatically", "revised": "revised during the day (read automatically)",
                "late": "read late on a day gold moved; may be revised (read automatically)"}[o["kind"]]
        out.append({"date": o["date"], "state": o["state"], "city": o["city"], "karat": o["karat"],
                    "board_rate_1g_ex_gst": o["board_rate_1g_ex_gst"], "reported_by": o["source"],
                    "note": note, "seen_at_utc": o["read_at_utc"], "auto": "1"})
    return out


def read_observed():
    if not OBSERVED.exists():
        return []
    with open(OBSERVED) as f:
        return list(csv.DictReader(f))


def confirmed_observed():
    """Shop readings that are certainly the rate of the day they are filed under. GRT's and
    Khazana's pages carry no date, so a page still showing the previous board day's 22K counts only
    if a dated source (Lalithaa) had a rate that day; otherwise the shops may simply not have posted
    (a holiday: 26 Dec 2026). The raw log keeps every reading."""
    rows = read_observed()
    dated = {o["date"] for o in rows if o["source"] not in UNDATED}
    k22 = {}
    for o in rows:
        if o["karat"] == "22k" and o["kind"] != "unconfirmed":
            k22.setdefault(o["source"], {}).setdefault(o["date"], []).append(float(o["board_rate_1g_ex_gst"]))
    out = []
    for o in rows:
        if o["kind"] == "unconfirmed":
            continue
        if o["source"] in UNDATED and o["date"] not in dated:
            days = k22.get(o["source"], {})
            before = [d for d in days if d < o["date"]]
            if before and set(days.get(o["date"], [])) == {days[max(before)][-1]}:
                continue
        out.append(o)
    return out


def board_day(now):
    """The board day a shop's page shows at `now` (UTC): from 10:15 IST it is today's rate; before
    that, the previous board day's. Sunday shows Saturday's. None between 09:30 and 10:15 IST,
    while shops are switching over."""
    t = now + dt.timedelta(hours=5, minutes=30)
    d = t.date()
    if d.weekday() == 6:
        return (d - dt.timedelta(days=1)).isoformat()
    mins = t.hour * 60 + t.minute
    if 570 <= mins < 615:
        return None
    if mins < 570:
        d -= dt.timedelta(days=1)
        if d.weekday() == 6:
            d -= dt.timedelta(days=1)
    return d.isoformat()


def observe(readings, now, r24_now, mornings=None):
    """Record what the shops' pages show now. First reading of a board day = its rate ("morning");
    a different later reading = "revised". A first reading after 14:00 IST on a day gold has moved
    more than 0.7% since 09:30 is "late": it may already be a revision. Returns rows written."""
    day = board_day(now)
    if not day or not readings:
        return []
    mornings = load_mornings() if mornings is None else mornings
    have = read_observed()
    t = now + dt.timedelta(hours=5, minutes=30)
    late_read = t.date().isoformat() != day or t.hour >= 14
    moved = (abs(r24_now / mornings[day] - 1) > 0.007) if day in mornings else True
    rows = []
    # Lalithaa's reader returns a rate only when it is dated today
    dated_today = any(s not in UNDATED for s in readings) or any(
        o["date"] == day and o["source"] not in UNDATED for o in have)
    for source, rates in readings.items():
        city, state = SOURCE_CITY[source]
        if source in UNDATED and t.date().isoformat() == day:
            before = [o for o in have if o["source"] == source and o["karat"] == "22k" and o["date"] < day]
            if before and rates.get("22k") == float(before[-1]["board_rate_1g_ex_gst"]) and not dated_today and \
                    not any(o["date"] == day and o["source"] == source and o["kind"] != "unconfirmed" for o in have):
                # Yesterday's figure and nothing dated today: the page hasn't switched yet or, later
                # in the day, the shops have not posted (a holiday). Noted once after 13:00 so the
                # missed-day check knows the shops were read, but never used as today's rate.
                if t.hour >= UNDATED_TRUST_FROM_IST_HOUR and not any(
                        o["date"] == day and o["source"] == source for o in have):
                    rows.append({"date": day, "read_at_utc": now.isoformat(timespec="seconds"), "source": source,
                                 "city": city, "state": state, "karat": "22k",
                                 "board_rate_1g_ex_gst": rates["22k"], "kind": "unconfirmed"})
                continue
        for karat, rate in rates.items():
            prior = [o for o in have if o["date"] == day and o["source"] == source and o["karat"] == karat
                     and o["kind"] != "unconfirmed"]
            if prior and float(prior[-1]["board_rate_1g_ex_gst"]) == rate:
                continue
            kind = "revised" if prior else ("late" if late_read and moved else "morning")
            rows.append({"date": day, "read_at_utc": now.isoformat(timespec="seconds"), "source": source,
                         "city": city, "state": state, "karat": karat, "board_rate_1g_ex_gst": rate, "kind": kind})
    if rows:
        new = not OBSERVED.exists()
        with open(OBSERVED, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=OBS_FIELDS)
            if new:
                w.writeheader()
            w.writerows(rows)
    return rows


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


MARGIN_LOG = ROOT / "data" / "board_margin_log.csv"
MARGIN_FIELDS = ["run_at_utc", "board_day", "city", "margin", "margin_next"]


def ist_date(now):
    return (now + dt.timedelta(hours=5, minutes=30)).date().isoformat()


def log_margins(now, today, following):
    """Record the margins a build puts on the page: `margin` applies to board days up to today,
    `margin_next` to later ones. This is the evidence the accuracy record is scored from."""
    new = not MARGIN_LOG.exists()
    with open(MARGIN_LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MARGIN_FIELDS)
        if new:
            w.writeheader()
        for city in today:
            w.writerow({"run_at_utc": now.isoformat(timespec="seconds"), "board_day": ist_date(now), "city": city,
                        "margin": today[city]["premium"], "margin_next": following.get(city, today[city])["premium"]})


def load_margin_log():
    if not MARGIN_LOG.exists():
        return []
    with open(MARGIN_LOG, newline="") as f:
        return sorted(csv.DictReader(f), key=lambda r: r["run_at_utc"])


def margin_in_force(log, city, day):
    """The margin the page was using for `city` at 09:30 IST on `day`: from the last build before it."""
    cut = dt.datetime.fromisoformat(day).replace(hour=SET_UTC[0], minute=SET_UTC[1], tzinfo=dt.timezone.utc)
    rows = [r for r in log if r["city"] == city and _ts(r["run_at_utc"]) < cut]
    if not rows:
        return None
    return float(rows[-1]["margin" if day <= rows[-1]["board_day"] else "margin_next"])


def load_mornings():
    """date -> our 24K before-GST rate per gram at 09:30 IST that day."""
    if not MORNING.exists():
        return {}
    with open(MORNING) as f:
        return {r["date"]: float(r["r24_ex_gst_1g"]) for r in csv.DictReader(f)}


def load_morning_fx():
    """date -> the rupee rate used for that morning's rate."""
    if not MORNING.exists():
        return {}
    with open(MORNING) as f:
        return {r["date"]: float(r["usd_inr"]) for r in csv.DictReader(f)}


def price_at_set(day, points):
    """World price (usd_oz) the board for `day` is set from: the last 5-minute recording at or
    before 09:30 IST (04:00 UTC). On a Saturday, or a Monday before the market reopens, that is the
    last price before the close. None if the recordings don't reach back that far."""
    t = int(dt.datetime(*map(int, day.split("-")), *SET_UTC, tzinfo=dt.timezone.utc).timestamp())
    before = [p for p in points if p[0] <= t + 300]
    if not before:
        return None
    # a recording gap: the last price is more than 15 min old although the market was open
    if before[-1][0] < t - 900 and gold_trading(dt.datetime.fromtimestamp(t, dt.timezone.utc)):
        return None
    return before[-1]


def record_mornings(points, usd_inr, landed, now=None, fx_by_date=None):
    """Append our 09:30 IST rate for each board day (Mon-Sat) the 5-minute recordings cover and
    that has passed. landed(usd_oz, usd_inr, day) -> 24K before-GST per gram with that day's duty. Returns dates written."""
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
        # Today: this run's rupee rate, the same live figure the page uses (best on 16-24 Dec).
        # A back-filled earlier day must not get today's rate: it gets the official rate of the
        # day before it, known by 09:30 that morning (scored the same as the live rate, 16-24 Dec).
        today = (now + dt.timedelta(hours=5, minutes=30)).date()
        fx = usd_inr if day == today else (fx_by_date or {}).get(day.isoformat(), usd_inr)
        new = not MORNING.exists()
        with open(MORNING, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=MORNING_FIELDS)
            if new:
                w.writeheader()
            w.writerow({"date": day.isoformat(),
                        "price_at_utc": dt.datetime.fromtimestamp(p[0], dt.timezone.utc).isoformat(timespec="seconds"),
                        "usd_oz": p[1], "usd_inr": fx, "r24_ex_gst_1g": round(landed(p[1], fx, day.isoformat()), 2)})
        written.append(day.isoformat())
    return written


def market_when_set(report, mornings):
    """Our 24K before-GST rate per gram when the reported board rate was set: 09:30 IST that day.

    Checked 8-15 Dec 2026: against the 09:30 IST price the Chennai board's margin is steady (about
    1.8% on spot); against the previous close it scattered from 0.8% to 2.6%. A report marked as an
    afternoon revision (note contains "revised") has no morning pairing and is not used.
    Returns (r24, how) or (None, None)."""
    if "revised" in (report.get("note") or "").lower():  # afternoon revisions and late reads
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
    days = sorted({r["date"] for _, r in own})[-MARGIN_WINDOW_DAYS:]
    own = [(m, r) for m, r in own if r["date"] in days]
    # a city's own margin needs a few days of its own (one day's reading can be off by 0.2%);
    # until then: the margin seen elsewhere plus the city's usual gap to it
    def own_margin():
        n = len(own)
        return statistics.median(m for m, _ in own), f"from {n} {city} board-rate report{'s' if n > 1 else ''}"
    if len(days) >= MIN_OWN_DAYS:
        return own_margin()
    for pick in (lambda r: r["state"] == state and r["city"] != city, lambda r: r["city"] != city):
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
    return own_margin() if own else None


def premiums(reports, rate24_by_date=None, mornings=None, before=None):
    """{city: {premium, basis}} for every place, from reports before `before` (the day the page is
    for), so today's estimate stays fixed once today's real rate is read."""
    out = {}
    for city, state, label in PLACES:
        pb = premium(reports, before=before, city=city, state=state, mornings=mornings)
        if pb:
            out[city] = {"premium": round(pb[0], 5), "basis": pb[1], "label": label, "state": state}
    return out


def published_by_day(days=10):
    """{city: {date: 22K}} from the shops' own published rates (latest reading per day; Lalithaa
    for Tirupati, GRT for Chennai, else Khazana / Lalithaa TN)."""
    pref = {"lalithaa-ap": 0, "grtjewels.com": 1, "khazanajewellery.com": 2, "lalithaa-tn": 3}
    out = {}
    for o in sorted(confirmed_observed(), key=lambda o: (-pref.get(o["source"], 9), o["read_at_utc"])):
        if o["karat"] == "22k":
            out.setdefault(o["city"], {})[o["date"]] = float(o["board_rate_1g_ex_gst"])
    return {c: dict(sorted(v.items())[-days:]) for c, v in out.items()}


def board_karats(r24, prem, prefix="", suffix=""):
    """Board rates the way GRT sets them (checked on every reading 10-24 Dec 2026): 22K first, in
    steps of Rs 5; then 24K = 22K / 0.916 and 18K = 22K x 0.75 / 0.916, to the rupee."""
    k22 = round(r24 * PURITY["22k"] * (1 + prem) / 5) * 5
    return {f"{prefix}22k{suffix}": k22, f"{prefix}24k{suffix}": round(k22 / 0.916),
            f"{prefix}18k{suffix}": round(k22 * 0.75 / 0.916)}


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
               "basis": basis, **board_karats(r24, p, prefix="est_", suffix="_1g_ex_gst")}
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


def scorecard(city=CITY, reports=None, mornings=None):
    """Our 09:30 IST estimate vs the board rate announced that day (22K), for every day both exist.

    The estimate = that day's 09:30 IST market rate x the margin the page really held that morning
    (MARGIN_LOG: written by every build; rows before 1 Jan 2027 were recovered from the site's git
    history). Days with no build on record beforehand are not scored. Only without any log (tests, a
    fresh clone) is the margin recomputed from earlier days' reports."""
    log = load_margin_log() if reports is None else []
    reports = reports if reports is not None else load_reports()
    mornings = load_mornings() if mornings is None else mornings
    entries = []
    by_day = {}
    for r in reports:
        if r["city"] == city and r["karat"] == "22k" and "revised" not in (r.get("note") or "").lower():
            by_day.setdefault(r["date"], []).append(r)
    for day, rs in sorted(by_day.items()):
        if day not in mornings:
            continue
        if log:
            m = margin_in_force(log, city, day)
        else:
            pb = premium(reports, before=day, city=city, mornings=mornings,
                         state=next((s for c, s, _ in PLACES if c == city), CITY_STATE))
            m = pb and pb[0]
        if m is None:
            continue
        est = board_karats(mornings[day], m)["22k"]
        actual = statistics.median(float(r["board_rate_1g_ex_gst"]) for r in rs)
        entries.append({"date": day, "karat": "22k", "estimate": est, "board": round(actual),
                        "diff": round(est - actual), "source": ", ".join(sorted({r.get("reported_by", "") for r in rs}))})
    if not entries:
        return {"scored": 0, "entries": []}
    diffs = [abs(x["diff"]) for x in entries]
    return {"scored": len(entries), "within": sum(d <= GOOD_WITHIN_INR for d in diffs),
            "within_inr": GOOD_WITHIN_INR, "median_abs_diff": round(statistics.median(diffs)),
            "entries": entries[-14:]}


def checks(now, readings, mornings=None, reports=None):
    """Problems a human must see (they become a GitHub issue): the site checks itself every run."""
    mornings = load_mornings() if mornings is None else mornings
    given, reports = reports, reports if reports is not None else load_reports()
    out = []
    if not readings:
        out.append("Could not read the board rate from grtjewels.com or khazanajewellery.com "
                   "(site down, or its page changed): the daily accuracy check is blind until fixed.")
    t = now + dt.timedelta(hours=5, minutes=30)
    today = t.date().isoformat()
    if t.weekday() != 6 and t.hour * 60 + t.minute >= 630 and today not in mornings:
        out.append(f"No 09:30 IST price recorded for {today}: board-rate estimates fall back to an older day.")
    for city, state, label in PLACES:
        pb = premium(reports, city=city, state=state, mornings=mornings)
        if pb and not (MARGIN_SANE[0] <= pb[0] <= MARGIN_SANE[1]):
            out.append(f"{label}: margin {pb[0] * 100:.2f}% is outside the usual "
                       f"{MARGIN_SANE[0] * 100:.1f}-{MARGIN_SANE[1] * 100:.1f}%: check the reports.")
        sc = scorecard(city, given, mornings)
        for e in sc["entries"]:
            if e["date"] == board_day(now) and abs(e["diff"]) > ALERT_INR:
                out.append(f"{label} {e['date']}: our 09:30 estimate {e['estimate']} vs announced {e['board']} "
                           f"(off by Rs {abs(e['diff'])}).")
    # a missed day (GitHub skipped every run) must not pass silently
    prev = board_day(now - dt.timedelta(days=1))
    if prev and t.hour * 60 + t.minute >= 615 and not any(o["date"] == prev for o in read_observed()):
        out.append(f"No shop board reading for {prev}: no run read GRT/Khazana that day, so it can't be scored.")
    rs = {o["source"]: float(o["board_rate_1g_ex_gst"]) for o in read_observed()
          if o["date"] == board_day(now) and o["karat"] == "22k" and o["kind"] == "morning"}
    if {"grtjewels.com", "khazanajewellery.com"} <= set(rs) and abs(rs["grtjewels.com"] - rs["khazanajewellery.com"]) > 15:
        out.append(f"GRT and Khazana show different 22K rates today: {rs}.")
    return out


def scorecards(reports=None):
    return {city: scorecard(city, reports) for city, _, _ in PLACES}


# --- Tomorrow's board range, sized to the time left until it is set -------------------------------
# The next board rate is set from the world price at 09:30 IST on the next board day. The daily
# range (fitted on close-to-close moves) assumes 24 h of movement; late in the day far less time
# is left, so the range is scaled by sqrt(gold trading hours left / 23), with a floor so it never
# claims more certainty than a quarter-day of trading. The page does the same in JavaScript
# (rangeFrac in site.py); every scheduled run logs the range it would show, and the 09:30 IST
# price scores it.
RANGE_LOG = ROOT / "data" / "board_range_log.csv"
RANGE_FIELDS = ["run_at_utc", "target_date", "trading_hours", "frac", "r24_now_1g", "lo24_1g", "hi24_1g"]
TRADING_HOURS_PER_DAY = 23.0
MIN_FRAC, MAX_FRAC = 0.25, 2.0
# Added when a weekend lies before the next setting: news over two shut days moves the reopening
# price. An assumption, not a fit (we have no Friday-close-to-Monday-09:30 history yet): on 26-28 Dec
# 2026 the range without it was +/-Rs 48 on 22K and the price moved Rs 130.
WEEKEND_FRAC = 0.25
RANGE_ALERT_MIN_DAYS, RANGE_ALERT_SHARE = 14, 0.25


def gold_trading(t):
    """Is the world gold market (COMEX/Globex hours) open at UTC datetime t? Closed Friday close
    to Sunday open and for the daily hour's break (22:00-23:00 UTC in winter, 21:00-22:00 UTC while
    the US is on summer time, about mid-March to early November), and on Christmas Day and New
    Year's Day. Early closes and other holidays are not modelled (that only widens the range)."""
    wd, h = t.weekday(), t.hour
    summer = (3, 10) <= (t.month, t.day) and (t.month, t.day) < (11, 3)
    brk = 21 if summer else 22
    if (t.month, t.day) in ((12, 25), (1, 1)):
        return False
    if wd == 5 or (wd == 4 and h >= brk) or (wd == 6 and h < brk + 1):
        return False
    return h != brk


def next_board_target(now):
    """(date, 04:00 UTC datetime) of the next board setting the 'tomorrow' range is for: the board
    day after today's (Sunday counts as Saturday's), as on the page."""
    t = now + dt.timedelta(hours=5, minutes=30)
    d = t.date() - dt.timedelta(days=1) if t.weekday() == 6 else t.date()
    d += dt.timedelta(days=1)
    if d.weekday() == 6:
        d += dt.timedelta(days=1)
    return d, dt.datetime(d.year, d.month, d.day, *SET_UTC, tzinfo=dt.timezone.utc)


def range_frac(now):
    """(trading hours until the next board setting, share of a trading day used to size the range)."""
    _, target = next_board_target(now)
    step, t, hours, weekend = dt.timedelta(minutes=15), now, 0.0, False
    while t < target:
        if gold_trading(t):
            hours += 0.25
        weekend = weekend or t.weekday() == 6
        t += step
    frac = hours / TRADING_HOURS_PER_DAY + (WEEKEND_FRAC if weekend else 0)
    return hours, min(MAX_FRAC, max(MIN_FRAC, frac))


def board_range(r24_now, sig, zq50, shift, frac):
    """Main (about 1-in-2) range for the 24K market rate at the next board setting."""
    import math
    s = sig * math.sqrt(frac)
    return r24_now * shift * math.exp(zq50[0] * s), r24_now * shift * math.exp(zq50[1] * s)


def log_range(now, r24_now, sig, zq50, shift):
    hours, frac = range_frac(now)
    lo, hi = board_range(r24_now, sig, zq50, shift, frac)
    target, _ = next_board_target(now)
    new = not RANGE_LOG.exists()
    with open(RANGE_LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RANGE_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"run_at_utc": now.isoformat(timespec="seconds"), "target_date": target.isoformat(),
                    "trading_hours": hours, "frac": round(frac, 3), "r24_now_1g": round(r24_now, 2),
                    "lo24_1g": round(lo, 2), "hi24_1g": round(hi, 2)})
    return lo, hi


def range_scorecard(last_days=14, published=None, city="Chennai"):
    """How often tomorrow's 22K range held the rate the shops then published (should be ~half).

    One check per board day: the last range logged before 09:30 IST while gold still had trading time
    left, turned into a 22K board range with the margin the page used then."""
    published = published_by_day(days=60).get(city, {}) if published is None else published
    none = {"inside": 0, "days": 0}
    if not RANGE_LOG.exists():
        return none
    with open(RANGE_LOG, newline="") as f:
        last = {r["target_date"]: r for r in csv.DictReader(f)
                if r["target_date"] in published and float(r["trading_hours"]) > 0}
    log, inside, days = load_margin_log(), 0, 0
    for day, r in sorted(last.items())[-last_days:]:
        m = margin_in_force(log, city, day)
        if m is None:
            continue
        lo, hi = (round(float(r[k]) * PURITY["22k"] * (1 + m) / 5) * 5 for k in ("lo24_1g", "hi24_1g"))
        days += 1
        inside += lo <= published[day] <= hi
    return {"inside": inside, "days": days, "share": round(inside / days, 3) if days else None}


def range_checks(score):
    if score["days"] >= RANGE_ALERT_MIN_DAYS and score["share"] < RANGE_ALERT_SHARE:
        return [f"Tomorrow's 22K range held the published rate on only {score['inside']} of {score['days']} days "
                f"(should be about half): the range is too narrow."]
    return []
