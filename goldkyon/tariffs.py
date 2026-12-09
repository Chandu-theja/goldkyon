"""Keep config/tariff_value.csv current from CBIC.

    python -m goldkyon.tariffs                 # scan for new notifications (daily job does this)
    python -m goldkyon.tariffs --backfill ID…  # read specific CBIC record ids
"""
import csv
import sys
from pathlib import Path

from .collectors import cbic_tariff, xaus
from .pricing import TROY_OZ_G

TARIFF_CSV = Path(__file__).resolve().parent.parent / "config" / "tariff_value.csv"
FIELDS = ["effective_from", "usd_per_10g", "source", "verified"]


def spot_lookup(gold_rows):
    by_date = {r["date"]: r["usd_oz"] for r in gold_rows}
    dates = sorted(by_date)

    def on(date):  # latest close on or before date
        prior = [d for d in dates if d <= date]
        return by_date[prior[-1]] / TROY_OZ_G * 10 if prior else None

    return on


def merge(new_rows):
    """Add rows; an automatic CBIC row replaces a hand-entered one for the same date."""
    with open(TARIFF_CSV) as f:
        rows = {r["effective_from"]: r for r in csv.DictReader(f)}
    changed = []
    for r in new_rows:
        old = rows.get(r["effective_from"])
        if old and float(old["usd_per_10g"]) == r["usd_per_10g"] and old["verified"] == "auto":
            continue
        if old and float(old["usd_per_10g"]) != r["usd_per_10g"]:
            changed.append(f"{r['effective_from']}: {old['usd_per_10g']} -> {r['usd_per_10g']}")
        rows[r["effective_from"]] = r
    with open(TARIFF_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for k in sorted(rows):
            w.writerow({c: rows[k][c] for c in FIELDS})
    return changed


def update(gold_rows=None, *, log=print, backfill_ids=None):
    gold_rows = gold_rows or xaus.history(1825)[0]
    on = spot_lookup(gold_rows)
    if backfill_ids:
        rows, problems = cbic_tariff.backfill(backfill_ids, on, log=log)
    else:
        rows, problems = cbic_tariff.scan_new(on, log=log)
    changed = merge(rows) if rows else []
    for c in changed:
        log(f"  tariff value corrected from CBIC: {c}")
    return rows, problems


if __name__ == "__main__":
    ids = [int(a) for a in sys.argv[2:]] if sys.argv[1:2] == ["--backfill"] else None
    rows, problems = update(backfill_ids=ids)
    print(f"{len(rows)} tariff rows read; problems: {problems or 'none'}")
    sys.exit(1 if problems else 0)
