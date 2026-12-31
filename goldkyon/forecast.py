"""Tomorrow's likely range for the Indian gold rate, today's drivers, and the live scorecard.

    python -m goldkyon.forecast     (after goldkyon.build)

Decision (2026-12-10): the site publishes a likely RANGE, not an up/down call. In a 732-day
walk-forward test the 80% range held 80.1% of outcomes, while no direction model beat simply
saying "up" (see notes/model-backtest.md). Drivers are shown with the direction each one
usually pushes gold (textbook relationships), not as a prediction.

Every forecast made by the scheduled GitHub run is appended to data/forecast_log.csv
(committed, append-only, one row per base date, first evening run wins; the morning run, manual and
local runs never write it). The scorecard is computed only from that log: a forecast is scored
against the rate the next logged run published for its target date.
"""
import csv
import datetime as dt
import json
import math
import os
import sqlite3
import statistics
from pathlib import Path

from . import board
from . import model as M
from .collectors import shopboards, xaus
from .pricing import GST_PCT, PURITY, decompose, india_rate, landed_24k, load_duties, load_tariffs

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "goldkyon.sqlite"
LOG = ROOT / "data" / "forecast_log.csv"
PUBLISHED = ROOT / "data" / "published_rates.csv"
PUB_FIELDS = ["base_date", "run_at_utc", "usd_oz", "usd_inr", "duty_pct", "tariff_usd_10g",
              "world_value_inr_10g", "24k_ex_gst_10g"]
OUT = ROOT / "data" / "exports" / "latest.json"
MODEL_VERSION = "range-ewma-v3"  # v2 adds the 50% "most likely" range
LOG_FIELDS = ["run_at_utc", "model_version", "base_date", "target_date", "base_24k_ex_gst_10g",
              "low_24k_ex_gst_10g", "high_24k_ex_gst_10g", "sigma_pct",
              "likely_low_24k_ex_gst_10g", "likely_high_24k_ex_gst_10g"]

# Display drivers: (series or key, label, units, usual effect on gold of a RISE, explanation)
DRIVERS = [
    ("DFII10", "US real interest rates", "pts", -1,
     "Higher real rates make interest-paying assets more attractive than gold, which pays nothing."),
    ("DTWEXBGS", "US dollar", "%", -1,
     "Gold is priced in dollars; a stronger dollar makes it dearer for everyone else."),
    ("T10YIE", "US inflation expectations", "pts", +1,
     "People buy gold to protect savings when they expect prices to rise."),
    ("VIXCLS", "Stock-market fear (VIX)", "%", +1,
     "When markets panic, money moves to gold as a safe place."),
    ("DCOILBRENTEU", "Oil price (Brent)", "%", +1,
     "Dearer oil lifts inflation fears and India's import bill."),
    ("DEXINUS", "Rupee per dollar", "%", +1,
     "A weaker rupee (more rupees per dollar) makes imported gold dearer in India."),
]
PCT_SERIES = {"DTWEXBGS", "VIXCLS", "DCOILBRENTEU", "DEXINUS"}


def _load():
    c = sqlite3.connect(DB)
    gold = list(c.execute("SELECT date, usd_oz FROM gold_spot_usd ORDER BY date"))
    drivers = {}
    for s, d, v in c.execute("SELECT series, date, value FROM drivers_fred"):
        drivers.setdefault(s, []).append((d, v))
    cot = list(c.execute("SELECT date, spec_net_pct_oi FROM cftc_gold ORDER BY date"))
    cols = [r[1] for r in c.execute("PRAGMA table_info(india_rate)")]
    rates = [dict(zip(cols, r)) for r in c.execute("SELECT * FROM india_rate ORDER BY date")]
    cols = [r[1] for r in c.execute("PRAGMA table_info(daily_move)")]
    moves = [dict(zip(cols, r)) for r in c.execute("SELECT * FROM daily_move ORDER BY date")]
    c.close()
    return gold, drivers, cot, rates, moves


def _ewma_sigma(values):
    var = None
    for a, b in zip(values, values[1:]):
        r = math.log(b / a)
        var = r * r if var is None else M.LAMBDA * var + (1 - M.LAMBDA) * r * r
    return math.sqrt(var)


def karat_table(r24_ex_10g):
    out = {}
    for k, p in PURITY.items():
        ex_g = r24_ex_10g * p / 10
        out[k] = {"ex_gst_1g": round(ex_g, 2), "with_gst_1g": round(ex_g * (1 + GST_PCT / 100), 2),
                  "ex_gst_10g": round(ex_g * 10, 2), "with_gst_10g": round(ex_g * 10 * (1 + GST_PCT / 100), 2)}
    return out


def driver_cards(drivers, base_date):
    """This week's change in each driver, using only values published by the forecast time."""
    cards = []
    for sid, label, unit, effect, why in DRIVERS:
        s = M.Series(drivers[sid])
        d1, v1 = s.at(base_date)
        d0, v0 = s.at(M._shift(d1, -7)) if d1 else (None, None)
        if v1 is None or v0 is None:
            continue
        chg = (v1 / v0 - 1) * 100 if sid in PCT_SERIES else v1 - v0
        threshold = 0.5 if sid in PCT_SERIES else 0.03
        if abs(chg) < threshold:
            push = 0
        else:
            push = effect * (1 if chg > 0 else -1)
        cards.append({"key": sid, "label": label, "as_of": d1, "level": round(v1, 3),
                      "change_7d": round(chg, 2), "unit": unit, "push": push, "why": why})
    return cards


def append_log(entry):
    rows = []
    if LOG.exists():
        with open(LOG) as f:
            rows = list(csv.DictReader(f))
    if any(r["base_date"] == entry["base_date"] for r in rows):
        return False  # first run for a base date wins; the log is never rewritten
    if LOG.exists():
        with open(LOG) as f:
            header = next(csv.reader(f))
        if header != LOG_FIELDS:  # new columns: rewrite the header only, past values unchanged
            with open(LOG, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=LOG_FIELDS, restval="")
                w.writeheader()
                w.writerows(rows)
    new = not LOG.exists()
    with open(LOG, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LOG_FIELDS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(entry)
    return True


def scorecard(finals=None):
    """Past forecasts vs what happened. finals: {date: final 24K rate per 10 g}; days without one
    (market holidays, today) are not scored."""
    finals = finals or {}
    if not LOG.exists():
        return {"scored": 0, "inside": 0, "entries": []}
    with open(LOG) as f:
        rows = list(csv.DictReader(f))
    entries = []
    for r in rows:
        actual = finals.get(r["target_date"])
        if not actual:
            continue
        lo, hi = float(r["low_24k_ex_gst_10g"]), float(r["high_24k_ex_gst_10g"])
        e = {"target_date": r["target_date"], "low": lo, "high": hi, "actual": actual,
             "inside": lo <= actual <= hi}
        if r.get("likely_low_24k_ex_gst_10g"):
            llo, lhi = float(r["likely_low_24k_ex_gst_10g"]), float(r["likely_high_24k_ex_gst_10g"])
            e.update(likely_low=llo, likely_high=lhi, inside_likely=llo <= actual <= lhi)
        entries.append(e)
    inside = sum(e["inside"] for e in entries)
    likely = [e for e in entries if "inside_likely" in e]
    return {"scored": len(entries), "inside": inside, "entries": entries[-30:],
            "scored_likely": len(likely), "inside_likely": sum(e["inside_likely"] for e in likely)}


def published_rows():
    if not PUBLISHED.exists():
        return []
    with open(PUBLISHED) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in PUB_FIELDS[2:]:
            r[k] = float(r[k]) if r[k] not in ("", "None") else None
        r["date"] = r["base_date"]
    return rows


def append_published(latest, run_at):
    """The rate a scheduled run put on the site, with the inputs behind it. Append-only: one row
    per scheduled run (morning and evening), so 'vs previous day' can compare with the last rate
    visitors saw for the previous day. An identical repeat of the last row is skipped."""
    rows = published_rows()
    if rows and rows[-1]["base_date"] == latest["date"] and all(
            rows[-1][k] == latest[k] for k in PUB_FIELDS[2:]):
        return False
    new = not PUBLISHED.exists()
    with open(PUBLISHED, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PUB_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"base_date": latest["date"], "run_at_utc": run_at,
                    **{k: latest[k] for k in PUB_FIELDS[2:]}})
    return True


def compare_with_published(latest, fallback_move, fallback_prev_24k, fallback_prev_date=None):
    """'vs previous day' = today's rate vs the last rate we actually PUBLISHED for an earlier
    day, split into world gold / rupee / duty using that run's own inputs. Falls back to the
    recomputed previous close only before any published snapshot exists."""
    prior = [r for r in published_rows() if r["base_date"] < latest["date"]]
    if not prior:
        m = dict(fallback_move, basis="recomputed",
                 compared_to=fallback_prev_date or fallback_move["rupee_effect_since"])
        return m, fallback_prev_24k
    prev = prior[-1]
    m = decompose(prev, latest)
    m.update(basis="published", compared_to=prev["base_date"],
             rupee_effect_since=prev["base_date"], rupee_effect_is_one_day=True)
    return m, prev["24k_ex_gst_10g"]


def main():
    gold, drivers, cot, rates, moves = _load()
    latest, move = rates[-1], moves[-1]
    base_date = latest["date"]
    target_date = M.next_business_day(base_date)

    # Backtest (also refreshes the published accuracy numbers)
    rows = M.build_dataset(gold, drivers, cot)
    bt = M.backtest(rows)
    stats = M.score(bt)
    inr_bt = M.backtest_inr(rates)
    stats["inr_band80_days"], stats["inr_band80_coverage"] = inr_bt["days"], inr_bt["coverage"]
    stats["inr_band50_coverage"] = M.backtest_inr(rates, band=M.BAND50)["coverage"]
    # How much the 22K rate really moves day to day (last ~year): shown so visitors see why no one
    # can call tomorrow to the rupee.
    m22 = sorted(abs(b["24k_ex_gst_10g"] - a["24k_ex_gst_10g"]) * 0.0916 for a, b in zip(rates[-261:], rates[-260:]))
    stats["move22_days"] = len(m22)
    stats["move22_median_1g"] = round(statistics.median(m22))
    stats["move22_within10_share"] = round(sum(x <= 10 for x in m22) / len(m22), 3)
    fitted = M.Model().fit([r for r in rows if r["target_up"] is not None and r["ewma_var"]])

    # Range: gold and rupee volatility, combined through the duty structure in force
    sig_gold = _ewma_sigma([p for _, p in gold][-260:])
    fx = sorted(drivers["DEXINUS"])
    sig_fx = _ewma_sigma([v for _, v in fx][-260:])
    L_today = latest["24k_ex_gst_10g"]
    # If CBIC has already notified a new tariff value or duty for the target day, centre on it.
    duties, tariffs = load_duties(), load_tariffs()
    L = india_rate(target_date, latest["usd_oz"], latest["usd_inr"], duties, tariffs)["24k_ex_gst_10g"]
    w = latest["world_value_inr_10g"] / L_today if latest["tariff_usd_10g"] else 1.0
    sig = math.sqrt((w * sig_gold) ** 2 + sig_fx ** 2)
    lo, hi = L * math.exp(fitted.zq[0] * sig), L * math.exp(fitted.zq[1] * sig)
    llo, lhi = L * math.exp(fitted.zq50[0] * sig), L * math.exp(fitted.zq50[1] * sig)

    entry = {"run_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
             "model_version": MODEL_VERSION, "base_date": base_date, "target_date": target_date,
             "base_24k_ex_gst_10g": round(L_today, 2), "low_24k_ex_gst_10g": round(lo, 2),
             "high_24k_ex_gst_10g": round(hi, 2), "sigma_pct": round(sig * 100, 3),
             "likely_low_24k_ex_gst_10g": round(llo, 2), "likely_high_24k_ex_gst_10g": round(lhi, 2)}
    # Only scheduled GitHub runs write the public track record (manual and local runs never do,
    # so an early manual run can't claim the day's entry).
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule" or os.environ.get("TIMER_RUN") == "1"
    # The scored forecast comes only from the evening run (17:30 IST), the timing the range was
    # tested at; the 09:00 IST morning run refreshes rates and the range but never logs.
    evening = os.environ.get("RUN_SLOT", "evening") == "evening"
    logged = append_log(entry) if (scheduled and evening) else False
    move, prev_24k = compare_with_published(latest, move, rates[-2]["24k_ex_gst_10g"], rates[-2]["date"])
    # Every GitHub run (scheduled or started by hand) records the rate it put on the site, with
    # its time: that is what visitors saw, and board-rate reports are paired with these snapshots.
    if scheduled or os.environ.get("GITHUB_ACTIONS") == "true":
        append_published(latest, entry["run_at_utc"])
    rate24 = {r["date"]: r["24k_ex_gst_10g"] / 10 for r in rates}
    # Our rate at 09:30 IST each board day (when associations set the board), from xaus.com's
    # 5-minute recordings: works even when GitHub starts this run hours late (recordings go back 48 h).
    if scheduled or os.environ.get("GITHUB_ACTIONS") == "true":
        try:
            # each day with the duty and CBIC tariff value in force that day (they can change overnight)
            landed = lambda usd, fx, on: india_rate(on, usd, fx, duties, tariffs)["24k_ex_gst_10g"] / 10
            pts = xaus.intraday(48)
            board.record_mornings(pts, latest["usd_inr"], landed, fx_by_date={b["date"]: a["usd_inr"] for a, b in zip(rates, rates[1:])})
            # log the time-scaled range for the next board setting, as the page shows it now
            if pts:
                board.log_range(dt.datetime.now(dt.timezone.utc), landed(pts[-1][1], latest["usd_inr"], base_date),
                                sig, list(fitted.zq50), L / L_today)
        except Exception as e:  # never break the build over this
            print(f"morning rates / board range not recorded: {e}")
        # Self-check: read the board rate GRT and Khazana publish, record it, score our 09:30
        # estimate against it and raise anything off as a GitHub issue (data/problems.txt).
        now = dt.datetime.now(dt.timezone.utc)
        try:
            readings = shopboards.read_all(latest["24k_ex_gst_10g"] / 10)
            board.observe(readings, now, latest["24k_ex_gst_10g"] / 10)
            problems = board.checks(now, readings) + board.range_checks(board.range_scorecard())
        except Exception as e:  # the check must never take the site down; report it instead
            problems = [f"self-check crashed: {type(e).__name__}: {e}"]
        if problems:
            with open(ROOT / "data" / "problems.txt", "a") as f:
                f.write("".join(f"Board-rate check: {p}\n" for p in problems))
            print("\n".join(problems))
    # The board-rate estimate is logged only by the 09:00 IST run, before associations announce.
    # Board-rate estimates are logged by the first hourly run of the day, and only before
    # 10:30 IST (05:00 UTC), i.e. before associations announce: a late run never logs.
    now_utc = dt.datetime.now(dt.timezone.utc)
    board_logged = (board.append_estimates(base_date, rate24, entry["run_at_utc"])
                    if scheduled and not evening and board.SET_UTC[0] <= now_utc.hour < board.LOG_BEFORE_UTC_HOUR
                    and now_utc.weekday() != 6 else [])

    margin_now = dt.datetime.fromisoformat(entry["run_at_utc"])
    margin_day = board.ist_date(margin_now)
    prem_today = board.premiums(board.load_reports(), before=margin_day)
    prem_next = board.premiums(board.load_reports())
    if os.environ.get("GITHUB_ACTIONS") == "true":
        board.log_margins(margin_now, prem_today, prem_next)

    history = [{"date": r["date"], "k24_with_gst_1g": round(r["24k_with_gst_10g"] / 10, 2)}
               for r in rates if r["date"] >= M._shift(base_date, -366)]
    out = {
        "generated_at_utc": entry["run_at_utc"],
        "base_date": base_date,
        "rates": karat_table(L_today),
        "inputs": {"usd_inr": latest["usd_inr"], "fx_source": latest["fx_source"],
                   "duty_pct": latest["duty_pct"], "duty_basis": latest["duty_basis"],
                   "tariff_usd_10g": latest["tariff_usd_10g"]},
        "move": move,
        "previous_rates": karat_table(prev_24k),
        "forecast": {"target_date": target_date, "low": karat_table(lo), "high": karat_table(hi),
                     "likely_low": karat_table(llo), "likely_high": karat_table(lhi),
                     "sigma_pct": entry["sigma_pct"], "logged": logged},
        "drivers": driver_cards(drivers, base_date),
        "backtest": stats,
        "scorecard": scorecard({r["date"]: r["24k_ex_gst_10g"] for r in rates[:-1]}),
        "board_scorecards": board.scorecards(),
        "board_range_score": board.range_scorecard(),
        # margins: `board_premiums` for board days up to board_margin_day (today, IST; excludes today's
        # reading so today's estimate stays put), `board_premiums_next` for later days
        "board_premiums": prem_today, "board_premiums_next": prem_next, "board_margin_day": margin_day,
        # latest reading of each shop's published 22K per board day (for 'vs yesterday' once published)
        "board_published": board.published_by_day(),
        "board_mornings": dict(sorted(board.load_mornings().items())[-7:]),
        "board_morning_fx": dict(sorted(board.load_morning_fx().items())[-7:]),
        # what the page needs to recompute today's rates and tomorrow's ranges from the live price
        "live_params": {"duty_pct": latest["duty_pct"], "tariff_usd_10g": latest["tariff_usd_10g"],
                        "usd_inr": latest["usd_inr"], "usd_oz": latest["usd_oz"],
                        "sigma": sig, "zq80": list(fitted.zq), "zq50": list(fitted.zq50),
                        "target_shift": L / L_today, "base_date": base_date},
        "history": history,
        # changes in the duty RATE only (fortnightly tariff-value revisions are routine)
        "duty_changes": [{"date": b["date"], "from_pct": a["duty_pct"], "to_pct": b["duty_pct"]}
                         for a, b in zip(rates, rates[1:])
                         if a["duty_pct"] != b["duty_pct"] and b["date"] >= M._shift(base_date, -366)],
    }
    OUT.write_text(json.dumps(out, indent=1))
    k = out["forecast"]
    print(f"Forecast for {target_date}: 24K Rs {k['low']['24k']['with_gst_1g']:,.0f}-"
          f"{k['high']['24k']['with_gst_1g']:,.0f}/g with GST (80% range; sigma {entry['sigma_pct']}%); "
          f"logged: {logged}; board estimate logged: {board_logged}")
    print(f"Backtest: {stats}")


if __name__ == "__main__":
    main()
