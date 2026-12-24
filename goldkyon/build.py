"""Phase 1 pipeline: collect -> compute Indian rates -> validate -> store + export.

Run:  python3 -m goldkyon.build
Writes data/goldkyon.sqlite (all tables) and data/exports/*.csv (public tables only).
"""
import csv
import datetime as dt
import sqlite3
import statistics
import sys
from pathlib import Path

from .collectors import cftc, ecb, fred, ibja_reference, xaus
from . import net
from . import tariffs as tariff_updater
from .pricing import TARIFF_MAX_AGE_DAYS, decompose, india_rate, load_duties, load_tariffs, tariff_on

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "goldkyon.sqlite"
EXPORTS = ROOT / "data" / "exports"
FX_MAX_FILL_DAYS = 5
VALIDATION_GATE_PCT = 3.0  # median |computed - IBJA| must be within this
PRIVATE_SERIES = {"VIXCLS"}  # CBOE copyright on FRED: internal model use only


def log(msg):
    print(msg, file=sys.stderr)


def fx_lookup(fx_rows):
    by_date = {r["date"]: r["value"] for r in fx_rows}
    dates = sorted(by_date)

    def get(date):
        """Latest FRED USD/INR on or before date, if no older than FX_MAX_FILL_DAYS."""
        lo, hi = 0, len(dates)
        while lo < hi:
            mid = (lo + hi) // 2
            if dates[mid] <= date:
                lo = mid + 1
            else:
                hi = mid
        if lo == 0:
            return None, None
        d = dates[lo - 1]
        age = (dt.date.fromisoformat(date) - dt.date.fromisoformat(d)).days
        return (by_date[d], d) if age <= FX_MAX_FILL_DAYS else (None, None)

    return get


def write_table(con, name, rows, *, replace=True):
    if not rows:
        return
    cols = list(rows[0].keys())
    q = [f'"{c}"' for c in cols]
    if replace:
        con.execute(f"DROP TABLE IF EXISTS {name}")
    con.execute(f"CREATE TABLE IF NOT EXISTS {name} ({', '.join(q)})")
    con.executemany(
        f"INSERT INTO {name} ({', '.join(q)}) VALUES ({', '.join('?' * len(cols))})",
        [tuple(r[c] for c in cols) for r in rows],
    )


def export_csv(name, rows):
    EXPORTS.mkdir(parents=True, exist_ok=True)
    with open(EXPORTS / f"{name}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    problems = []  # anything a human must look at; the workflow opens a GitHub issue for these
    duties = load_duties()

    log("collect: world gold (xaus: COMEX front-month archive before first_party_from, spot after)")
    gold, first_party_from = xaus.history(1825)
    try:
        live = xaus.spot()
    except Exception as e:  # spot down: today's rupee rate comes from ECB/FRED instead
        log(f"  xaus spot unavailable: {e}")
        live = {"fx_stale": True}
    log("collect: CBIC gold tariff values (official notifications)")
    try:
        _, tariff_problems = tariff_updater.update(gold, log=log)
        problems += [f"CBIC tariff: {p}" for p in tariff_problems]
    except Exception as e:  # CBIC down or blocked: keep last known values. Not a problem by itself:
        # the tariff-age check below raises one if no new value is found for too long.
        log(f"  CBIC tariff scan failed (last known values kept): {e}")
    tariffs = load_tariffs()
    log("collect: FRED drivers")
    drivers = {sid: fred.series(sid) for sid in fred.SERIES}
    if fred.STALE:
        log(f"  FRED refused; using last saved copy for: {', '.join(fred.STALE)}")
        newest = max(r["date"] for r in drivers["DEXINUS"])
        if (dt.date.today() - dt.date.fromisoformat(newest)).days > 21:
            problems.append(f"FRED unreachable and saved USD/INR is old (last {newest}): {fred.STALE[0]}")
    log("collect: CFTC gold positioning")
    cot = cftc.gold_positions()
    log("collect: IBJA reference (internal validation only)")
    try:
        ibja_hist, ibja_today = ibja_reference.recent_rates()
    except Exception as e:  # validation source must never break the pipeline
        log(f"  IBJA reference unavailable: {e}")
        ibja_hist, ibja_today = [], None

    # --- compute Indian rates per gold trading day
    fx_get = fx_lookup(drivers["DEXINUS"])
    # FRED's USD/INR runs about a week behind; fill the days after its last reading with the
    # ECB reference rate, so recent days get their own rupee rate instead of being skipped.
    fred_last = max((r["date"] for r in drivers["DEXINUS"]), default=None)
    try:
        ecb_rows = ecb.usd_inr(ecb.since_for(fred_last))
    except Exception as e:  # never break the build over the fill source
        log(f"  ECB USD/INR unavailable: {e}")
        ecb_rows = []
    ecb_get = fx_lookup(ecb_rows)
    rates, skipped = [], 0
    for g in gold:
        fx, fx_date = fx_get(g["date"])
        fx_source, fx_observed = "FRED DEXINUS", fx_date
        if fred_last and g["date"] > fred_last:
            efx, edate = ecb_get(g["date"])
            if efx is not None and (fx_date is None or edate > fx_date):
                fx, fx_date, fx_source, fx_observed = efx, edate, "ECB reference", edate
        if fx_date and fx_date != g["date"]:
            fx_source = f"{fx_source} (carried from {fx_date})"
        # Only the latest row may use the live rate, and only when FRED has no same-day value.
        # (Deciding by the data, not the machine clock, keeps local and GitHub runs identical.)
        if g is gold[-1] and fx_date != g["date"]:
            if live["fx_stale"]:
                log("  WARNING: xaus FX is stale (static fallback); today's rupee rate not trusted")
            else:
                fx, fx_source, fx_observed = live["usd_inr"], f"xaus live ({live['fx_source']})", g["date"]
        if fx is None:
            skipped += 1
            continue
        r = india_rate(g["date"], g["usd_oz"], fx, duties, tariffs)
        r["gold_basis"] = "spot" if first_party_from and g["date"] >= first_party_from else "COMEX front-month (archive)"
        r["fx_source"] = fx_source
        r["fx_observed_on"] = fx_observed
        rates.append(r)
    log(f"compute: {len(rates)} daily rates ({skipped} days skipped: no FX within {FX_MAX_FILL_DAYS} days)")

    moves = []
    for a, b in zip(rates, rates[1:]):
        m = decompose(a, b)
        # The rupee part is only a one-day effect when both days have their own FX reading
        # from the same source; otherwise it covers every day since the last real reading.
        same_day_fx = a["fx_observed_on"] == a["date"] and b["fx_observed_on"] == b["date"]
        same_source = a["fx_source"].split(" (")[0] == b["fx_source"].split(" (")[0]
        m["rupee_effect_since"] = a["date"] if (same_day_fx and same_source) else a["fx_observed_on"]
        m["rupee_effect_is_one_day"] = same_day_fx and same_source
        moves.append(m)

    # --- validate against IBJA (internal), using every reference day collected so far
    if DB.exists():
        with sqlite3.connect(DB) as c0:
            try:
                prior = [dict(zip(("date", "g999", "g916", "g750"), r))
                         for r in c0.execute('SELECT date, g999, g916, g750 FROM reference_ibja')]
            except sqlite3.OperationalError:
                prior = []
        ibja_hist = sorted(({r["date"]: r for r in prior} | {r["date"]: r for r in ibja_hist}).values(),
                           key=lambda r: r["date"])
    by_date = {r["date"]: r for r in rates}
    checks = []
    for ref in ibja_hist:
        c = by_date.get(ref["date"])
        if not c:
            continue
        for k, col in (("24k", "g999"), ("22k", "g916"), ("18k", "g750")):
            comp = c[f"{k}_ex_gst_10g"]
            checks.append({
                "date": ref["date"], "karat": k, "computed": comp, "ibja": ref[col],
                "gap_pct": round(100 * (ref[col] - comp) / comp, 3),
            })
    gaps24 = [abs(x["gap_pct"]) for x in checks if x["karat"] == "24k"]
    gate = None
    if gaps24:
        med = statistics.median(gaps24)
        gate = {"days": len(gaps24), "median_abs_gap_pct": round(med, 3),
                "max_abs_gap_pct": round(max(gaps24), 3), "passed": med <= VALIDATION_GATE_PCT}

    # --- store
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    write_table(con, "gold_spot_usd", gold)
    driver_rows = [{"series": s, "date": r["date"], "value": r["value"]} for s, rs in drivers.items() for r in rs]
    write_table(con, "drivers_fred", driver_rows)
    write_table(con, "cftc_gold", cot)
    write_table(con, "india_rate", rates)
    write_table(con, "daily_move", moves)
    # internal only, never exported; accumulates across runs (homepage shows ~4 days)
    try:
        old = [dict(zip(("date", "g999", "g916", "g750"), r))
               for r in con.execute('SELECT date, g999, g916, g750 FROM reference_ibja')]
    except sqlite3.OperationalError:
        old = []
    merged = {r["date"]: r for r in old} | {r["date"]: r for r in ibja_hist}
    write_table(con, "reference_ibja", sorted(merged.values(), key=lambda r: r["date"]))
    write_table(con, "validation_ibja", checks)
    write_table(con, "run_log", [{"run_at": dt.datetime.now().isoformat(timespec="seconds"),
                                  "rates": len(rates), "first": rates[0]["date"], "last": rates[-1]["date"],
                                  "gate": str(gate)}], replace=False)
    con.commit()
    con.close()

    # public exports: our computed data and US-government data only.
    # Not exported: raw gold USD series (archive part is COMEX/Yahoo-sourced), VIX (CBOE copyright).
    export_csv("india_rate", [{k: v for k, v in r.items() if k != "usd_oz"} for r in rates])
    export_csv("daily_move", moves)
    export_csv("drivers_fred", [r for r in driver_rows if r["series"] not in PRIVATE_SERIES])
    export_csv("cftc_gold", cot)

    latest, move = rates[-1], moves[-1]
    print(f"Latest ({latest['date']}): 24K Rs {latest['24k_ex_gst_10g']:,.0f}/10g ex-GST, "
          f"Rs {latest['24k_with_gst_10g']:,.0f} with GST | 22K Rs {latest['22k_ex_gst_10g']:,.0f} | "
          f"18K Rs {latest['18k_ex_gst_10g']:,.0f}  (spot ${latest['usd_oz']}, USD/INR {latest['usd_inr']}, "
          f"duty {latest['duty_pct']}% on {latest['duty_basis']})")
    print("Per gram (Rs):  " + " | ".join(
        f"{k.upper()} {latest[f'{k}_ex_gst_1g']:,.0f} ex-GST / {latest[f'{k}_with_gst_1g']:,.0f} with GST"
        for k in ("24k", "22k", "18k")))
    print(f"Move vs previous day: {move}")
    if ibja_today:
        print(f"IBJA today PM (internal check): 999 Rs {ibja_today['g999_pm']:,} | 916 Rs {ibja_today['g916_pm']:,}")
    print(f"Validation gate vs IBJA (last ~30 days): {gate}")
    _, age = tariff_on(latest["date"], tariffs)
    if age is not None and age > TARIFF_MAX_AGE_DAYS:
        problems.append(f"Gold tariff value is {age} days old (no new CBIC notification found). "
                        "Duty uses the last value, marked unconfirmed. Check CBIC and add it to "
                        "config/tariff_value.csv if the scan missed it.")
    if gate and not gate["passed"]:
        problems.append(f"Computed rate drifted from IBJA: {gate}")
    # Sources served from a saved copy: fine for a while, a problem only once the data is old.
    if net.STALE:
        log(f"  served from saved copies (source down): {'; '.join(net.STALE)}")
    gold_age = (dt.date.today() - dt.date.fromisoformat(gold[-1]["date"])).days
    if gold_age > 4:
        problems.append(f"World gold history is {gold_age} days old (xaus.com down?): "
                        f"{'; '.join(net.STALE) or 'no new closes'}")
    (ROOT / "data" / "problems.txt").write_text("\n".join(problems) + ("\n" if problems else ""))
    for p_ in problems:
        log(f"PROBLEM: {p_}")
    # A drift from IBJA is reported as a problem (GitHub issue), not as a failed build.
    return 0


if __name__ == "__main__":
    sys.exit(main())
