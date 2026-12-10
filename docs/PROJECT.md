# GoldKyon — project document

Live site: **https://goldkyon.vercel.app** · Repo: https://github.com/Chandu-theja/goldkyon ·
Plan doc (Claude Docs): https://claude.ai/artifact/RyaaLwLVykPoADj878bD9L ·
Change log: [`CHANGELOG.md`](../CHANGELOG.md)

Last updated: 2026-12-10.

## 1. Goal

A free public website that tells anyone in India:

1. what gold costs today (24K, 22K, 18K, per gram, with and without GST),
2. **why** it moved (world gold price, rupee, import duty), and
3. **where it is likely to be tomorrow** (a likely range) and which forces are pushing it.

## 2. Decisions taken (owner, 2026-12-09 / 10)

| Decision | Consequence |
|---|---|
| Name: GoldKyon ("why gold") | Live on `goldkyon.vercel.app`. goldkyon.in / .com were unregistered on 2026-12-09 (not bought). |
| Free public service, no business | Vercel Hobby (non-commercial) is allowed. No ads. |
| Pay nothing for data | No IBJA/MCX licence. We compute our own Indian rate from free sources and publish it as open data. |
| English only | Regional languages later, if wanted. |
| All of 18K, 22K, 24K, and per gram | Every rate is exported per 1 g and per 10 g, with and without GST. |
| No lawyer | Site stays information-only: no buy/sell calls, disclaimer on every page. |
| Site centred on Tirupati (2026-12-10) | Headline is the estimated Tirupati jeweller 22K rate; national market rate below. |
| Narrower headline range (2026-12-10) | Main range = 50% (≈₹230 for 22K); 80% shown as the wider range. |
| Forecast = range + drivers, no up/down % | Backtest showed no direction model beats guessing (see §6). |

## 3. What has been built

### Phase 1 — data foundation (done 2026-12-09)
- Collectors: world gold (xaus.com), USD/INR, US real & nominal yields, inflation expectations,
  dollar index, VIX, Brent (FRED), speculator positioning (CFTC), IBJA public rates (internal check only).
- Our Indian rate: `world price ÷ 31.1035 × 10 × USD/INR + 15% duty on CBIC's tariff value`, then
  22K = ×0.916, 18K = ×0.750, GST ×1.03.
- Daily move split into world gold / rupee / duty; the parts always add up.
- 5 years of daily history (free history stops at 5 years; before 2026-11-24 it is COMEX futures, used
  only as a model input, never republished).

### Phase 2 — automation, forecast, website (done 2026-12-10)
- **CBIC tariff values automated.** Daily scan of CBIC's official notification service, value read from
  the notice PDF, refused if > 10% from spot; stale values kept and flagged; problems open a GitHub issue.
  All 2026 values from June backfilled (13 notices).
- **Forecast:** next-trading-day 80% range for every karat, walk-forward tested; drivers shown with the
  direction each usually pushes gold.
- **Website:** static, no tracking, no external scripts. Home (rates, why it moved, next-day range,
  drivers, 12-month chart, jeweller board-rate estimate) and "How it works".
- **"vs previous day" compares with what was actually published** (`data/published_rates.csv`), not a
  recalculated close.
- **GitHub Actions runs** Mon–Fri at 09:00 IST (morning refresh) and 17:30 IST (evening run, the only
  one that logs the scored forecast): tests → build → forecast → site → commit
  → issue if anything needs attention.
- **Deployed to Vercel** (team `dharsangroups`, project `goldkyon`), static, `vercel.json` serves `site/`.
  Connected to the GitHub repo: every push to `main` (including each daily data commit) redeploys.

## 4. How the daily run works

1. `goldkyon.build` — collect world gold + live spot, scan CBIC for new tariff values, collect FRED and
   CFTC, compute the Indian rate for every day, split each day's move, check against IBJA (internal).
2. `goldkyon.forecast` — next-day range, driver cards, backtest numbers, scorecard; on scheduled runs
   append to `data/forecast_log.csv` and `data/published_rates.csv` (append-only, first run wins).
3. `goldkyon.site` — write `site/` from `data/exports/latest.json`.
4. Commit public outputs; the private SQLite database (holds IBJA reference rates) stays in the
   Actions cache, never in git.

Run locally: see the README. Local preview: `python3 -m http.server -d site 8765`.

## 5. Data sources and what we publish

| Source | Used for | Published? |
|---|---|---|
| xaus.com (free, keyless) | World gold price | Our derived rates only; raw history (COMEX archive) is not re-served |
| FRED (St. Louis Fed) | Rupee, US rates, dollar, oil, VIX | Yes, except VIX (CBOE copyright) |
| CFTC | Speculator positioning | Yes |
| CBIC notifications | Import duty tariff values | Yes (government data) |
| IBJA public page | Accuracy check | **Never** (not licensed) |
| Board rates reported by people | Jeweller premium per state | Yes, as an estimate |

Rejected: MetalCharts (terms), Yahoo Finance (no redistribution), Stooq (bot wall), FRED LBMA (discontinued).

## 6. Accuracy

| Check | Result |
|---|---|
| Our 24K vs IBJA (4 days, Dec 2026, internal) | median gap 0.3%, max 2.8% (timing: IBJA is ~17:00 IST, our data is later) |
| Next-day 80% range ("wider range"), 24K rupee rate as published (733 days, 2024–2026) | held **82.0%** |
| Next-day 50% range ("main range", the headline) | held **51.4%** |
| Same method on world gold in USD | held 80.1% |
| Up/down model | 51.8% right vs 55.9% for always "up" → not published |
| Our history vs RBI Sovereign Gold Bond prices (10 dates, 2022–2025, all three duty periods) | ours 0.2–1.4% higher, as expected from the futures history and later close |
| Tirupati 9 AM board-rate estimate vs reported board rate | logging from 2026-12-11; scored on the site as reports arrive |
| Jeweller board rate vs our rate | +1.9% (1 report: Chennai 22K, 2026-12-10) |

Live track record: `data/forecast_log.csv`, scored on the site from the first scheduled run
(2026-12-10, 17:30 IST) onward.

## 7. What is still required

### Needs the owner (a few minutes each)
1. **Buy the domain** if wanted (goldkyon.in, about ₹500–900/year) and add it in Vercel.
2. **More jeweller board-rate reports** (any state, any karat) → add rows to
   `config/board_rate_reports.csv`. One report is a thin basis for the estimate.
3. **Keep Tirupati board rates coming.** One report so far (22K Rs 12,050, 2026-12-10); a few more
   on different days make the estimate steadier.
4. **Confirm two duty rows** marked `partial` in `config/duty_history.csv` (Jul 2024 split, May 2026
   hike) against the CBIC notification text.

### Engineering (no owner action needed)
5. Snapshot live spot at ~11:30 UTC to line up with IBJA's afternoon rate (removes the timing gap).
6. "Report your local rate" form on the site (needs a small backend: Vercel Function + database).
7. State pages (one per state) once there are board-rate reports for them.
8. Geopolitical Risk index and GDELT news tone as extra drivers; a "today's headlines" panel.
9. Price alerts (WhatsApp/email), silver, regional languages.

## 8. Where things are

| Path | What |
|---|---|
| `goldkyon/build.py` | Daily pipeline |
| `goldkyon/pricing.py` | Price formula, duty/tariff lookup, move split |
| `goldkyon/collectors/` | xaus, FRED, CFTC, CBIC, IBJA reference |
| `goldkyon/tariffs.py` | CBIC tariff updater (`--backfill ID…`) |
| `goldkyon/model.py` | Features, backtests |
| `goldkyon/forecast.py` | Next-day range, drivers, logs, scorecard |
| `goldkyon/site.py` | Static site generator |
| `config/` | Duty history, tariff values, CBIC scan state, board-rate reports |
| `data/exports/` | Public CSV/JSON |
| `data/forecast_log.csv`, `data/published_rates.csv`, `data/board_estimate_log.csv` | Append-only public records |
| `goldkyon/board.py` | Tirupati board-rate estimate and its track record |
| `notes/` | Phase 1 findings, model backtest |
| `.github/workflows/daily-build.yml` | Daily schedule |
| `vercel.json` | Static hosting config |
