# Forecast backtest and decision (2026-12-10)

Walk-forward test, 732 trading days (2024-01-11 to 2026-12-08), retrained every 20 days on all
earlier data; inputs restricted to what was published by 12:00 UTC on the forecast day
(see the timing rule in `goldkyon/model.py`).

| Measure | Result |
|---|---|
| Share of up days | 55.9% |
| Direction model accuracy (ridge 2 / 20 / 200) | 51.8% / 52.2% / 54.4% |
| "Always up" accuracy | 55.9% |
| Std. error of an accuracy figure | 1.8 pts |
| Brier: model vs rolling base rate | 0.2522 vs 0.2479 (lower is better) |
| 80% range coverage, empirical-quantile band (world gold, USD) | **80.1%** |
| 80% range coverage as published (24K rupee rate, 732 days) | **81.8%** |
| 80% range coverage, normal band | 79.0% |

**Decision (owner, 2026-12-10):** publish the next-day range plus each driver's usual direction
("pushing gold up/down"), with no up/down percentage. Drivers use textbook relationships, not
model weights, because the weights showed no out-of-sample skill.

The live record is `data/forecast_log.csv` (scheduled runs only); the site's scorecard reads it.
Revisit a direction signal only if a new feature beats the base rate by > 4 pts out of sample.
