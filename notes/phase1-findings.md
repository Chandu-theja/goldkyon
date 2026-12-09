# Phase 1 findings (2026-12-10)

## Result
- 1,259 trading days, 2021-12-09 to 2026-12-09, no gaps > 4 days, no weekend rows.
- Latest (2026-12-09): computed 24K ₹1,28,927 /10g ex-GST (₹1,32,794 with GST), duty 15% on the
  CBIC tariff value of $1,149/10g.
- Validation vs IBJA: median |gap| 0.31%, max 2.81% — **4 days only, all Dec 2026, one duty regime**.
  `reference_ibja` accumulates on each run (the homepage shows ~4 days), so run daily.
- The 6% (Jul 2024–May 2026) and 10.75% (2021–22) periods have NOT been checked against any Indian
  price. Duty jumps landing on the configured dates is by construction, not validation.

## Limits to know
1. **5 years, not 10**, and the history before 2026-11-24 is COMEX front-month futures (xaus
   archive = Yahoo GC=F to the cent), spot after. Basis ~0.5%; small roll jumps. OK for a model
   input; never republished. Add `gold_basis` awareness in the backtest.
2. **Timing mismatch.** Daily close = New York close; IBJA PM ≈ 17:00 IST, hours earlier. Likely
   cause of the 2.8% gap on 2026-12-04. Fix: snapshot xaus live spot at ~11:30 UTC daily.
3. **USD/INR lag.** FRED runs ~3 business days behind; carried days are flagged, and `daily_move`
   marks `rupee_effect_is_one_day = false` with `rupee_effect_since`, so the site never claims a
   multi-day rupee move happened "today".
4. **Tariff values** before 2026-10-31 are not on file; duty uses market value there (close, not
   exact). Notifications 89/91/96 of 2026 come from secondary sites; confirm on CBIC. Add every new one.
5. **Duty rows marked `partial`** (2024 split, 2026 hike): read the CBIC notifications.
6. **State offsets not measured.** No free, licensable state data. Deferred to visitor reports.

## Historical check against RBI Sovereign Gold Bond prices (done 2026-12-10)
`python -m goldkyon.validate_sgb`, 10 official SGB prices (issue 2022–24, redemption 2025):

| Duty period | References | Mean gap (SGB vs ours) | Range |
|---|---|---|---|
| 10.75% (2022) | 1 | −0.25% | — |
| 15% (2023–24) | 4 | −0.61% | −0.23% to −0.86% |
| 6% (2025) | 5 | −1.09% | −0.31% to −1.40% |

Our history sits 0.2–1.4% above the official IBJA-based price in every duty period: expected,
because pre-2026-11 history is COMEX futures (above spot) and our close is later than IBJA's.
No duty-period error. Prices come from RBI/MoF press releases as found by search; the IBJA date
windows for some tranches follow the published three-business-day rule rather than a stated list.

## Next
- Daily schedule at ~17:30 IST (GitHub Actions on a public repo = free) — needs a GitHub repo + push.
- Geopolitical Risk index and GDELT news tone as extra drivers.
