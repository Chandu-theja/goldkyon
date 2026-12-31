# GoldKyon — project document

Live site: **https://goldkyon.vercel.app** · Repo: https://github.com/Chandu-theja/goldkyon ·
Plan doc (Claude Docs): https://claude.ai/artifact/RyaaLwLVykPoADj878bD9L ·
Change log: [`CHANGELOG.md`](../CHANGELOG.md)

Last updated: 2026-12-10.

## 1. Goal

A free public website, centred on **Tirupati**, that tells anyone:

1. what gold costs today: the Tirupati jeweller board rate (estimated) and the national market rate,
   for 22K, 24K and 18K, per gram, with and without GST;
2. **why** it moved (world gold price, rupee, import duty);
3. **where it is likely to be tomorrow** (a likely range) and which forces are pushing it.

## 2. Decisions taken by the owner

| Date | Decision | Consequence |
|---|---|---|
| 12-09 | Name: GoldKyon | Live on `goldkyon.vercel.app`. goldkyon.in / .com were free on 12-09 (not bought). |
| 12-09 | Free public service, no business | Vercel Hobby (non-commercial) is fine. No ads. |
| 12-09 | Pay nothing for data | No IBJA/MCX licence. We compute our own rate from free sources and publish it as open data. |
| 12-09 | English only | Regional languages later, if wanted. |
| 12-09 | 18K, 22K, 24K, per gram | Every rate is exported per 1 g and per 10 g, with and without GST. |
| 12-09 | No lawyer | Information only: no buy/sell calls; disclaimer on every page. |
| 12-10 | Forecast = range + drivers, no up/down % | No direction model beat guessing (see §7). |
| 12-10 | Deploy on Vercel, auto-deploy from GitHub | Vercel GitHub app installed; every push redeploys. |
| 12-10 | Add a 09:00 IST morning run | Fresh rates in the morning, before jewellers announce. |
| 12-10 | Narrower headline range | Main range = 50% (≈₹230 wide for 22K); the 80% range is shown as the "wider range". |
| 12-10 | Site designed for Tirupati | Headline is the estimated Tirupati 22K board rate; 22K listed first. |
| 12-10 | Log the 9 AM estimate vs the board rate | Public track record of the Tirupati estimate (§6). |
| 12-10 | Track GRT & Khazana (Chennai) as well | Second board-rate box with today's estimate, tomorrow's range and its own 9 AM track record. |
| 12-15 | Site checks itself daily against GRT/Khazana's own published rates | Owner should never have to find a wrong value: estimates are scored automatically, the margin recalibrates from the last 10 days, misses over ₹40 open a GitHub issue. |
| 12-15 | Board rate = 09:30 IST market rate × (1 + margin), fixed for the day; page computes today itself | Against the 09:30 price the Chennai margin is steady (~1.8%); against the previous close it scattered 0.8–2.6%. GitHub fired no Monday run until after midnight, so nothing for today may depend on it. |
| 12-12 | Live price box, top right | Owner wanted live up/down movement visible, not just the hourly page. |
| 12-11 | Page follows the live price | GitHub fired 2 of 14 scheduled runs on 12-11 and the page sat 6 h on an old dip (₹283 below GRT). A cached Vercel function now feeds the live world price to the page. |
| 12-11 | Pair each board-rate report with the market rate when the board was set | Shops set the board in the morning from the previous close. Pairing with the same day's close turned a 0.3% margin into 4% on a day gold fell 4%. |
| 12-10 | Quality over false precision | ±₹10 next-day calls are impossible (22K moves ~₹128/day; ≤₹10 on 4% of days). Precision goes into today's board rate (tracked publicly); site refreshes hourly. |
| 12-10 | Don't use Goodreturns data | Their terms forbid copying or republishing; their Tirupati page shows the India figures. |

## 3. What has been built

### Phase 1 — data foundation (12-09)
- Collectors: world gold (xaus.com), USD/INR, US real and nominal yields, inflation expectations,
  dollar index, VIX, Brent (FRED), speculator positioning (CFTC), IBJA public rates (internal check only).
- Our Indian market rate: `world price ÷ 31.1035 × 10 × USD/INR + 15% duty on CBIC's tariff value`,
  then 22K = ×0.916, 18K = ×0.750, GST ×1.03.
- Each day's move split into world gold / rupee / duty; the parts always add up.
- 5 years of daily history (before 2026-11-24 it is COMEX futures: model input only, never republished).

### Phase 2 — automation, forecast, website (12-10)
- **CBIC tariff values automated**: daily scan of CBIC's official notification service, value read
  from the notice PDF, refused if > 10% from spot; stale values kept and flagged. All 2026 values
  from June backfilled (13 notices, including 99/2026 which the first scan missed).
- **Forecast** for the next trading day, every karat: a 50% "main range" and an 80% "wider range",
  sized from recent gold and rupee volatility through the duty structure; driver cards showing which
  way each factor usually pushes gold.
- **Website**: static, no tracking, no external scripts. "Today" and "How it works" pages.
- **"vs previous day"** compares with the rate actually published (`data/published_rates.csv`).
- **History checked** against 10 RBI Sovereign Gold Bond prices across all three duty periods.

### Phase 3 — Tirupati and live operation (12-10)
- **Vercel**: team `dharsangroups`, project `goldkyon`, static `site/` via `vercel.json`, connected
  to the GitHub repo (auto-deploy on every push).
- **Hourly refresh 08:47–20:47 IST** plus the 17:37 evening run (see §4). Between runs the open page
  follows the live world price itself (`api/live.js`, see §4a).
- **Tirupati headline**: estimated jeweller board rate = market rate + the margin learned from
  reported Tirupati board rates (first report: 22K ₹12,050, 12-10 → +1.6%). Falls back to the state's,
  then any reported margin, and says so on the page.
- **"Report it" link** on the site opens a pre-filled GitHub issue for a board rate.
- **GRT & Khazana (Chennai)**: second board-rate box, from their own board rates (22K ₹12,010 and
  ₹12,025 on 12-10 → +1.4%).
- **Tomorrow's board rate**: each box shows tomorrow's 22K most likely range (main forecast range +
  that place's margin), also listed under the forecast.
- **Board-rate track record**: the 9 AM estimate for each place is logged and scored against
  reported board rates.

## 4. Daily schedule

| Time (IST, Mon–Fri) | Run | Does |
|---|---|---|
| :47 every hour 08:47–20:47, plus 09:17 and 10:17 | Refresh | Fresh rates, range, drivers, and a snapshot row in `data/published_rates.csv`. The first run of the day before 10:30 **logs the Tirupati and GRT & Khazana board-rate estimates** (four chances: 08:47, 09:17, 09:47, 10:17). Never writes the forecast log. |
| 17:37 | Evening | Same, after IBJA's afternoon rate; **logs the scored forecast** (the timing the range was tested at). |
| Any push | Vercel | Redeploys the site within about a minute. |

GitHub starts scheduled runs late and drops many of them, worst on :00 and :30. On 12-11 only 2 of
14 hourly runs fired, so the crons use off minutes (:17, :47, :07). No runs at weekends (markets closed).

### 4a. Live price on the page
`api/live.js` (Vercel function) returns the current world gold price and rupee rate from xaus.com,
cached by the CDN for 60 s, so all visitors share one upstream call a minute (xaus fair use). The
page re-fetches every minute while open. Every rupee figure on the page is today's 24K rate × a
fixed multiplier, minus a fixed base for "vs previous day" figures; the build writes both into
`data-m`/`data-b` attributes. The page recomputes all of them: market rates, board-rate estimates,
tomorrow's ranges and the why-it-moved total. It updates only when the live price is for the page's
own day (IST) and within 8% of the built rate; otherwise the built figures stay.

The **live price box** (top right, 12-12) uses the same response: 22K/24K/18K market rate, change
against the previous close (the last xaus daily close before the last trading day, so at weekends
it shows Friday's move), world $/oz and USD/INR, and a 24-hour chart from xaus.com's 5-minute
recordings. It refreshes every 30 s. Market open = a 5-minute recording within the last 20 minutes.
Each run: tests → `goldkyon.build` → `goldkyon.forecast` → `goldkyon.site` → commit → GitHub issue
"Daily build needs attention" if anything failed or needs a human. The private SQLite database
(holds IBJA reference rates) stays in the Actions cache, never in git.

## 5. How the Tirupati board rate is estimated

Jewellers' associations set the day's board rate mid-morning from the same public inputs we use:
world gold price (trades overnight), the rupee rate (live from early morning), and import duty
(tariff value published in advance). Banks and bullion dealers sell to jewellers at roughly that
landed price; the association adds its local margin; shops such as Khazana and GRT display the result.

GoldKyon computes the landed (market) rate at 09:00 IST and adds the margin learned from reported
Tirupati board rates, so the estimate exists before the shops update.

**Pairing a report with our rate** (`board.market_when_set`, since 12-15). The margin is the board
rate ÷ our rate at **09:30 IST that day**, the moment associations set the board. Every run records
that rate in `data/morning_rates.csv` from xaus.com's 5-minute recordings, which go back 48 h, so a
late run still gets it. Reports without a 09:30 rate, or noted as "revised" (an afternoon revision),
are kept for scoring but not used for the margin.

Evidence (GRT/Chennai board, 8–15 Dec; morning price from 60-minute candles before 12-14): margin
1.6–2.1% on spot-equivalent prices. Leave-one-out estimate within ₹5–50 every day except 11 Dec,
when GRT revised to ₹11,780 in the afternoon after a 2% rally (₹155 above the morning-based
estimate). On 12-15 the page gives 22K ₹11,725, 24K ₹12,800, 18K ₹9,600, which is GRT's board
exactly (that day's report is part of the margin, so this is a fit, not a test).

A place with no paired report (Tirupati so far) uses the nearest place's margin plus its usual gap
on days both were reported (Tirupati ₹12,050 vs Chennai ₹12,025 on 12-10, so +0.3%).

**On the page** (`site.py` JS), everything for today comes from `/api/live`, not from the build:
- **Board boxes:** 09:30 IST rate × purity × (1 + margin), rounded to ₹5, and held for the day.
  Before 09:30 they show the previous board day's rate and what today's would be at the current
  price. On Sunday they show Saturday's.
- **Market cards, tomorrow's ranges and why-it-moved:** from the live price. When the build is from
  an earlier day, changes are measured from the previous close.

## 5a. Self-check (every run)
1. **Read:** the shop boards on grtjewels.com and khazanajewellery.com, saved to `data/board_observed.csv`.
2. **Pair:** each reading with our 09:30 IST rate for that day, from `data/morning_rates.csv`.
3. **Margin:** the median over the last 10 board days, without revised or late readings.
4. **Score:** the 09:30 estimate for each day, made with earlier days' data only, against the rate
   announced that day. This is shown on the page as the accuracy record.
5. **Alert:** a GitHub issue (emailed to the repo owner) on a miss over ₹40, an unreadable shop page,
   a missing 09:30 price, a margin outside 0.5–3.5%, or GRT and Khazana disagreeing by more than ₹15.

### Reliable trigger
GitHub's scheduler is unreliable (12-11: 2 of 14 runs; 12-14: nothing until after midnight IST).
`api/timer.mjs` is a private Vercel schedule (`vercel.json` `schedules`: `pipeline-hourly` at
:50 UTC 04-15 Mon–Sat, `pipeline-evening` 12:05 UTC Mon–Fri; Hobby adds up to 15 min jitter).
It calls GitHub's `workflow_dispatch` with input `slot`.
- **Needs** a Vercel environment variable `GH_DISPATCH_TOKEN`: a fine-grained GitHub token for
  this repo only, with Actions read and write. **Owner to create.** Without it the timer does nothing.

## 6. Track records (all public, append-only)

| File | What | Who writes it |
|---|---|---|
| `data/board_margin_log.csv` | Margins each build put on the page; the accuracy record is scored from it | Every GitHub run |
| `data/forecast_log.csv` | Next-day main and wider ranges | Evening scheduled run, first per day |
| `data/published_rates.csv` | The rate and inputs each scheduled run published | Every scheduled run |
| `data/board_estimate_log.csv` | 9 AM board-rate estimate per place (Tirupati; GRT & Khazana Chennai), 22K/24K/18K | Morning scheduled run, first per day; uses only reports from earlier days |
| `config/board_rate_reports.csv` | Reported board rates (date, state, city, karat, rate) | Owner / reports |

The site shows: ranges held (main and wider), and "our 9 AM estimate was within ₹40 of the Tirupati
board rate on X of Y days" with a day-by-day table.

## 7. Accuracy

| Check | Result |
|---|---|
| Our 24K vs IBJA (4 days, Dec 2026, internal) | median gap 0.3%, max 2.8% (timing) |
| Next-day main range (50%), 24K rupee rate as published, 733 days | held **51.4%** |
| Next-day wider range (80%), same test | held **82.0%** |
| Same 80% method on world gold in USD | held 80.1% |
| Up/down model | 51.8% right vs 55.9% for always "up" → not published |
| Our history vs 10 RBI Sovereign Gold Bond prices (2022–2025, all duty periods) | ours 0.2–1.4% higher, as expected (futures history, later close) |
| Board rate vs our market rate, 12-10 | Tirupati +1.6% (₹12,050); GRT & Khazana +1.25% (₹12,010) and +1.4% (₹12,025) |
| GRT/Khazana websites vs our estimate with their margin, 12-10 | 24K ₹13,119 vs ₹13,128; 18K ₹9,839 vs ₹9,846 (same 22K-derived margin) |
| Goodreturns, 12-10 (checked once, not used) | 22K ₹12,009 = a Chennai-style board rate; same figure on its India and Tirupati pages |
| 9 AM board-rate estimates (Tirupati, GRT & Khazana) vs board rate | logging from 2026-12-11; scored on the site as reports arrive |

## 8. What is still required

### Needs the owner
1. **Tirupati and GRT/Khazana 22K board rates on as many weekdays as possible**, ideally the same shop each time (tell
   Claude, or use "Report it" on the site). Two weeks gives a real accuracy figure.
2. **Buy the domain** if wanted (goldkyon.in, about ₹500–900/year) and add it in Vercel.
3. **Confirm two duty rows** marked `partial` in `config/duty_history.csv` (Jul 2024 cut, May 2026
   hike) against the CBIC notification text.

### Engineering (no owner action needed)
4. "Report your local rate" form on the site itself (no GitHub account needed; needs a small
   backend: Vercel Function + database).
5. Snapshot live spot at ~11:30 UTC to line up with IBJA's afternoon rate (removes the timing gap).
6. Pages for other cities/states once there are board-rate reports for them.
7. Geopolitical Risk index and GDELT news tone as extra drivers; a "today's headlines" panel.
8. Price alerts (WhatsApp/email), silver, Telugu.

## 9. Where things are

| Path | What |
|---|---|
| `goldkyon/build.py` | Daily pipeline |
| `goldkyon/pricing.py` | Price formula, duty/tariff lookup, move split |
| `site/motion.js`, `site/vendor/` | Motion layer from `MOTION_JS` in site.py, built from the official repos in `~/src/references`: GSAP 3.15.1 (ScrollTrigger, SplitText, DrawSVG) and Vanta FOG + three r134 self-hosted in `site/vendor/` (copied from GSAP/dist and vanta/dist, vanta/vendor); Lenis 1.3.32 official CSS self-hosted, JS from jsDelivr. Wrapped in gsap.matchMedia (reduced motion, desktop ≥721 px). Never touches the figures. To upgrade: copy the new dist files over and test |
| `goldkyon/collectors/` | xaus, FRED (falls back to the last good copy, kept in the Actions cache, when FRED answers 403 to GitHub runners), ECB (USD/INR after FRED's last day), CFTC, CBIC, IBJA reference |
| `api/live.js` | Vercel function: live world price for the page, CDN-cached 60 s |
| `goldkyon/tariffs.py` | CBIC tariff updater (`--backfill ID…`) |
| `goldkyon/model.py` | Features, backtests (50% and 80% ranges) |
| `goldkyon/forecast.py` | Next-day ranges, drivers, logs, scorecards |
| `goldkyon/board.py` | Board-rate estimates per place (`PLACES`) and their track records |
| `goldkyon/site.py` | Static site generator |
| `goldkyon/validate_sgb.py` | History check against RBI Sovereign Gold Bond prices |
| `config/` | Duty history, tariff values, CBIC scan state, board-rate reports, SGB reference prices |
| `data/exports/` | Public CSV/JSON |
| `data/*_log.csv`, `data/published_rates.csv` | Append-only public records (§6) |
| `notes/` | Phase 1 findings, model backtest |
| `.github/workflows/daily-build.yml` | Hourly + evening schedule |
| `vercel.json` | Static hosting config |

Run locally: see the README. Local preview: `python3 -m http.server -d site 8765`.

### Tomorrow's board range (time-scaled, since 2026-12-23)
The board range ("Tomorrow, 22K most likely") is for the 09:30 IST price on the next board day, so it
is sized to the gold trading hours left until then: `zq50 × sigma × √(hours/23)`, frac clamped to
[0.25, 2]. Gold trading hours = COMEX/Globex (closed Fri 22:00–Sun 23:00 UTC, daily 22–23 UTC break;
exchange holidays are not modelled, which only makes the range wider). Python `board.range_frac` /
`board_range` and page JS `rangeFrac` must stay identical (tests/test_board_range.py checks).
Every run logs to `data/board_range_log.csv`; `range_scorecard` scores the last range before each
morning against the published 22K (one check a day); `range_checks` alerts below 25% after 14 days.
Since 12-31 the range is centred on the current price and `WEEKEND_FRAC` (0.25 day) is added when a
Sunday lies in between: an assumption to revisit once there are 10+ weekends. Untested at launch (8 days of 09:30
prices): watch the scorecard; if it runs well under 50%, raise MIN_FRAC or drop the scaling.

### Published board rates (since 2026-12-24)
`api/board.js` (CDN 5 min) returns Lalithaa AP/TN (22K, 24K, `set_ist`), GRT (22/24/18K) and Khazana
(22K). Page `pubFor()` shows the published rate for a box once its board day's rate is out: Tirupati
<- Lalithaa AP; Chennai <- GRT (only if it equals Lalithaa TN's dated rate, or has changed from the last posted one), else
Lalithaa TN. Our estimate is shown before publication, labelled "estimated". The pipeline reads the
same sources (`shopboards.read_all`) into `data/board_observed.csv` (sources lalithaa-ap -> Tirupati,
lalithaa-tn -> Chennai). Terms review 24 Dec 2026: no logos/markup, name shops in plain text, do not
link Khazana; Kalyan and Jos Alukkas excluded; Tanishq/Bhima block bots (do not bypass).
Board karats follow GRT: `board.board_karats` (22K in Rs 5 steps, 24K = 22K/0.916, 18K = 22K x 0.75/0.916).
