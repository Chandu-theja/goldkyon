"""Check computed history against RBI Sovereign Gold Bond prices (official, IBJA-derived).

    python -m goldkyon.validate_sgb

Each SGB issue/redemption price is the simple average of IBJA 999 closing prices over three
business days (config/sgb_reference.csv). We compare it with our 24K ex-GST per gram averaged
over the same days. Our history before 2026-11-24 is COMEX front-month futures and our close is
New York's, so a small positive bias (ours higher) is expected.
"""
import csv
import sqlite3
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    c = sqlite3.connect(ROOT / "data" / "goldkyon.sqlite")
    rows = list(c.execute('SELECT date, "24k_ex_gst_10g", duty_pct FROM india_rate'))
    rate = {d: v / 10 for d, v, _ in rows}
    duty = {d: p for d, _, p in rows}
    by_duty = {}
    print(f"{'reference':<32}{'duty':>7}{'SGB':>9}{'ours':>9}{'gap':>9}")
    with open(ROOT / "config" / "sgb_reference.csv") as f:
        for r in csv.DictReader(f):
            ds = [d for d in r["ibja_dates"].split(";") if d in rate]
            if len(ds) < 2:
                print(f"{r['label']:<32} skipped: dates outside our history")
                continue
            ours = statistics.fmean(rate[d] for d in ds)
            sgb = float(r["price_inr_per_g"])
            gap = 100 * (sgb - ours) / ours
            by_duty.setdefault(duty[ds[-1]], []).append(gap)
            print(f"{r['label']:<32}{duty[ds[-1]]:>6g}%{sgb:>9,.0f}{ours:>9,.0f}{gap:>+8.2f}%")
    for d in sorted(by_duty):
        print(f"duty {d:g}%: mean gap {statistics.fmean(by_duty[d]):+.2f}% over {len(by_duty[d])}")


if __name__ == "__main__":
    main()
