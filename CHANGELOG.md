# Changelog

All notable changes to GoldKyon. Newest first. Data commits (`data: build …`) are
not listed. Project overview and open work: [`docs/PROJECT.md`](docs/PROJECT.md).

## 2026-12-31

### Changed: honest accuracy record, no old rate shown as today's, one range for tomorrow
Reviewed by three agents (visitor test, accuracy audit, sources) plus a backtest of the ranges.
- **Holidays**: an undated shop page still showing the previous rate is never "published today" (page) nor
  recorded as today's (pipeline). GRT counts only if it equals Lalithaa's rate dated today or has changed.
  From 13:00 with nothing new, the box says "last posted <day>". 26 Dec's GRT/Khazana readings no longer count.
- **Feeds are independent**: published rates show even when the live gold price is down.
- **Accuracy record** scored with the margin the page really held at 09:30 (`data/board_margin_log.csv`, one row
  per build; earlier rows recovered from git). Tirupati is 4 of 6 days within Rs 30 (typical gap Rs 25), not
  5 of 6 (Rs 12); Chennai 10 of 11 (Rs 20).
- **Fresher margin**: days after a build use a margin that includes that build's own reading (it lagged a day).
- **Tomorrow's range**: centred (it leaned about Rs 20 up although we predict no direction; over 2024-26 this
  scores slightly worse, since mid-Jan 2026 slightly better), and a quarter-day wider over weekends (an
  assumption). Scored once a day against the published 22K: 1 of 5 days so far, with the old method.
- **Full-day forecast record** compares with the final rate, not the next run's provisional one, and no longer
  skips days: main range 6 of 10 (was shown as 8 of 9).
- **"Change" has one baseline** (previous close with that day's rupee rate), and the rupee's part is live.
- **Fewer competing figures**: forecast cards are now shop rates matching the box; market-rate cards are in a
  closed section; on phones the shop rate comes before the live box, now titled "not the shop rate".
- **Tomorrow's section** explained in short bullet points; test details moved to a closed "How we tested this".
- **12-month graph shows each day's price** (24K and 22K) under the cursor, finger or arrow keys.
- **New: jewellery cost calculator** (shop rate, purity, weight, making in % or Rs/g, GST 3% of gold + making per
  the GST Council's gems and jewellery FAQ, Q7).
- **Customs tariff changes**: a value already notified for the next day now reaches that morning's estimate, and each
  recorded morning uses the value in force that day.
- Fixed labels: "+0.00 pushing down", hardcoded 1.8% margin, Lalithaa's time credited to GRT, "live" rupee rate
  (it updates once a day).

## 2026-12-24

### Changed: the page shows the rate the jewellers actually published
Reviewed by five agents (build reliability, accuracy, sources and terms, live-page QA, code review).
- **Published rate replaces the estimate as soon as it is out** (about 09:40 IST). New `api/board.js`
  reads Lalithaa Jewellery's per-state rate (with the time it was set: Andhra Pradesh for Tirupati,
  Tamil Nadu for Chennai), GRT and Khazana, cached 5 min at the CDN. The box says "published",
  names the jeweller and the time, lists the other shops' figures, and shows how far our 09:30
  estimate was. GRT's page has no date, so it is trusted only once it agrees with Lalithaa's dated
  rate, or after 13:00 IST. Terms checked 24 Dec: shops named in plain text, no logos or links
  where their terms object; Kalyan and Jos Alukkas excluded (their terms forbid it).
- **24K and 18K the way GRT sets them**: 22K in Rs 5 steps, then 24K = 22K/0.916 and 18K =
  22K x 0.75/0.916 to the rupee (held on every GRT reading 10-24 Dec). Before, each karat was rounded
  separately, so 24K/18K could never match.
- **Today's board uses the recorded 09:30 rate** (`board_mornings`, same rupee rate it was
  calibrated with), not the rupee rate at the moment the page is viewed (moved 22K by up to Rs 40).
- The margin for the page is built from reports before today, so today's estimate no longer shifts
  once today's real rate is read.
- **Tirupati**: Lalithaa's Andhra Pradesh rate is read every run (it equalled Chennai's on 24 Dec).
  A city needs 5 days of its own readings before its own margin is used; until then Chennai's margin
  plus the measured gap. (Before, one 10 Dec report put Tirupati 0.3% above Chennai.)
- Self-check fixes: a shop page that hasn't switched yet (same figure as yesterday, no date) is not
  recorded as today's until it changes or 13:00 IST; implausible readings (more than 8% from our rate)
  are ignored; back-filled 09:30 rates use the previous day's official rupee rate instead of the
  current run's; the 09:30 estimate is logged only between 09:30 and 10:30 IST; a 09:30 price more
  than 15 min stale while the market was open is not used; Christmas/New Year market closures and
  US summer-time break hours in the range sizing; range alert needs 10+ days.
- Pipeline: checkout `main` and rebase on a rejected push (a queued run no longer loses its rows);
  commit message uses the IST date; the Vercel timer now errors when GH_DISPATCH_TOKEN is missing.
- Page: count-up can no longer overwrite a live value; `/api/live` upstream calls time out at 8 s.
- Tested on 16-24 Dec (accuracy agent): 09:30 IST confirmed as the set time; exact matching before
  publication is not reachable from market data (GRT's margin moves 1.4-1.9% day to day); realistic
  estimate error is Rs 5-15. Hence the published rate wherever it exists.

### Fixed: a source being briefly down no longer fails the build or emails the owner
- Failures so far were all one source at a time: FRED 403 (19-21 Dec) and xaus.com history 503
  (24 Dec 10:14 UTC). Every failure sent two emails (GitHub's failure notice and an issue comment).
- `net.fetch` now retries outages (5xx, 429, network errors) with waits of 5/15/45/90 s and honours
  Retry-After; other 4xx (blocked) fail at once. FRED, shop pages and IBJA use fewer tries.
- `net.fetch_cached`: xaus history and CFTC fall back to their last good copy, like FRED already did.
  The whole `data/raw/` folder is kept in the Actions cache (`goldkyon-raw-*`). xaus spot being down
  falls back to ECB/FRED for the rupee rate. A CBIC scan failure is logged, not raised (the tariff-age
  check still alerts). An IBJA drift is raised as a problem, not as a failed build.
- A problem is raised only when data is actually old: world gold history more than 4 days behind.
- Alerts: one comment per new problem (each carries a hash; an identical repeat is skipped), and
  the issue closes itself on the next clean run.

## 2026-12-23

### Changed: tomorrow's board range narrows with the time left
- Tomorrow's board rate is set from the 09:30 IST gold price, but the range was sized for 24 hours
  of movement at any time of day (about ±₹100 on 22K). It is now sized to the **gold trading hours
  left until 09:30 IST on the next board day**: half-width × √(hours ÷ 23), kept between ¼ and 2
  trading days. Example: at 23:00 IST about 9.5 trading hours remain, so the range is about ±₹65
  instead of ±₹100; on a Saturday afternoon only Sunday night's 5 hours count (floored at ¼ day).
  The 50% quantiles (`zq50`) and volatility are unchanged; only the time horizon is.
- Same calculation in Python (`board.range_frac`, `board.board_range`) and on the page (`rangeFrac`);
  a test checks they agree at 120 times across a week.
- **Self-checked**: every GitHub run logs the range it would show (`data/board_range_log.csv`), and the
  09:30 IST price scores it (`board.range_scorecard`, last 14 board days). The result is shown under
  the board ranges, and a GitHub issue opens if, after 20+ checks, it holds less than 30% of the time
  (it should be about 50%). Only 8 days of 09:30 prices existed when this shipped, so this is
  untested until that record builds up.
- The market-rate "next trading day" range lower down is unchanged (close-to-close, tested on 742 days).

## 2026-12-22

### Changed: motion rebuilt from the official GSAP, Lenis and Vanta repos
- Source: the clones in `~/src/references` (GSAP 3.15.1, Lenis 1.3.32, Vanta 0.5.24).
- **Self-hosted** in `site/vendor/`: gsap, ScrollTrigger, SplitText, DrawSVGPlugin (byte-identical to
  npm 3.15.1), vanta.fog and the three.js r134 build Vanta ships, and Lenis's official `lenis.css`.
  Only Lenis's JS still comes from jsDelivr (the repo holds source, not a build).
- **SplitText**: the headline and section headings rise in word by word from a mask.
- **DrawSVG** draws the 12-month chart (replaces the hand-made dash trick).
- **gsap.matchMedia()** wraps everything: animations revert cleanly when the window crosses 720 px or
  reduced motion is switched on, and Vanta is destroyed when leaving desktop.
- **Lenis per its authors' guide**: official CSS, `anchors: true`, GSAP ticker as the only driver,
  reduced motion left to Lenis's own `respectReducedMotion`.

### Changed: more motion
- Stronger, taller Vanta fog (deeper golds, faster, less blur; backdrop 640 px) that drifts slower
  than the page and fades as you scroll (parallax).
- **Count-up** on every big rupee figure (board rates, live box, market cards) as it comes into view.
  It stops and leaves the live value alone if the live script updates the number mid-animation.
- The 12-month chart line draws itself in; a light sweep crosses the gold board boxes every few
  seconds; board boxes settle in with a slight scale; cards lift on hover.

### Added: motion layer (GSAP, Lenis, Vanta)
- **GSAP 3.15.1 + ScrollTrigger**: the header and top block fade in on load; board boxes, cards, rate
  cards, ranges and drivers slide in as they scroll into view.
- **Lenis 1.3.32** smooth scrolling, driven by GSAP's ticker so ScrollTrigger stays in sync.
- **Vanta FOG 0.5.24** (with three.js r134) as a soft gold backdrop behind the top of the page, on
  screens wider than 720 px only and not with data saver on. Phones get a static CSS gold glow instead
  (saves about 600 KB and battery). three.js and Vanta load only after the page is up.
- All of it lives in `site/motion.js` (`MOTION_JS` in `site.py`) and is decoration only: it never
  touches the numbers, it is skipped for visitors who prefer reduced motion, and if the CDN
  (jsDelivr, pinned versions) fails, the page shows exactly as before.

### Fixed: builds failing since 19 Dec
- FRED started answering **403 Forbidden** to GitHub's runners (not to other machines), on and off.
  The build stopped at the FRED step, so 7 of 8 runs from 19-21 Dec failed and the page's daily data
  did not update. Runs no longer depend on FRED answering: the last good FRED downloads are kept in
  a separate Actions cache (`goldkyon-fred-*`), and when FRED refuses, the build uses that copy and logs
  it. If the saved USD/INR copy is more than 21 days old, the run raises a problem (GitHub issue).
  Recent USD/INR already comes from the ECB, so prices are unaffected by a stale FRED copy.

## 2026-12-15

### Added (afternoon): the site checks itself
- Every run reads the 22K/24K/18K board rate that **GRT and Khazana publish on their own home pages**
  (both allow crawling in robots.txt) into `data/board_observed.csv`. The first reading of a board
  day is its rate. A changed later reading is marked "revised". A first reading after 14:00 IST, on
  a day gold moved more than 0.7%, is marked "late". Revised and late readings never feed the margin.
- **The margin recalibrates itself** from the last 10 board days (`MARGIN_WINDOW_DAYS`), so
  changes in dealer premiums are followed without anyone editing a file.
- **Automatic accuracy record**: for every day with a 09:30 IST price and an announced rate, the
  site shows its 09:30 estimate (made with earlier days' data only) against the announced rate
  (`board.scorecard`).
- **Alerts**: `board.checks` opens or updates the "Daily build needs attention" GitHub issue when:
  - today's estimate is more than ₹40 off the announced rate;
  - neither shop page could be read;
  - today's 09:30 price is missing;
  - the margin leaves 0.5–3.5%;
  - GRT and Khazana disagree by more than ₹15.
- Missed days are flagged: if no run read the shops on the previous board day, the next run opens
  an issue. Saturday runs added (shops post a Saturday rate). Self-check errors become issues
  instead of breaking the build. The page notes that shops post the day's rate by about 10 AM.
- **Reliable trigger** (`api/timer.mjs`): a private Vercel schedule (hourly 10:20-21:20 IST Mon-Sat,
  plus evening 17:35 IST) starts the GitHub workflow, because GitHub's own scheduler skips or
  delays runs. It needs a `GH_DISPATCH_TOKEN` in Vercel; until that is added it does nothing and
  GitHub's crons remain the only trigger. Runs it starts count as scheduled (`TIMER_RUN`).
- `api/live.js` moved to ES module syntax (the repo now has a package.json for `@vercel/schedules`).
- Fixed: `data/morning_rates.csv` was not in the workflow's commit list, so morning prices
  recorded by GitHub runs would have been lost.


### Fixed: board rates now match the shops
- **Wrong pairing, wrong margin.** Board rates are set at about 09:30 IST from that morning's world
  price and then held for the day. We had been comparing reports with the previous close or an
  evening snapshot, which gave a margin of 0.77%. Against the 09:30 IST price the Chennai margin is
  steady at about 1.8%. Board rates checked 8-15 Dec: leave-one-out error ₹5-50 on every day
  except 11 Dec, when the board was revised in the afternoon after a 2% rally.
  `board.market_when_set` now pairs only with our 09:30 IST rate (`data/morning_rates.csv`,
  recorded from xaus.com's 5-minute prices by every run, even one that starts hours late).
  The previous-close and nearest-snapshot pairings are gone; reports noted as "revised" are skipped.
  A place with no paired report uses another place's margin plus its usual gap to it (Tirupati
  +0.3% vs Chennai).
- **Board boxes fixed for the day, like the shop boards**: 09:30 IST rate + margin, rounded to ₹5,
  with the change vs the previous board day. Before 09:30 IST they show the previous day's rate and
  what today's would be at the current price; on Sunday, Saturday's.
- **The page no longer depends on GitHub's schedule.** No scheduled run fired on Monday until
  00:36 IST Tuesday, so the page said "Mon 14 Dec" and stopped following the live price. Today's
  date, board rates, market rates, changes since the previous close, tomorrow's ranges and the
  why-it-moved figures are all computed in the page from `api/live.js` (which now also returns 48 h
  of 5-minute prices and recent daily closes).
- Live box relabelled "Live market price", before the shop margin, so it isn't read as a board rate.

### Added
- GRT 22K ₹11,725 on 15 Dec (grtjewels.com, 10:20 IST). The 11 Dec ₹11,780 report is marked as an
  afternoon revision.

## 2026-12-12

### Added
- **Live price box** at the top right of the home page (above the hero on phones): 22K, 24K and
  18K market rate per gram, up/down against the previous close in rupees and %, world gold in $/oz,
  USD/INR, and a 24-hour chart of the 22K rate (xaus.com's 5-minute recordings). Refreshes every
  30 s; prices flash green or red when they move; a pulsing dot means the market is trading, grey
  means closed (with the time of the last price). Follows the GST toggle.
- `api/live.js` now also returns the previous close, the last trade time and the last 24 h of
  5-minute prices (still one CDN-cached response a minute for all visitors).

## 2026-12-11

### Fixed
- **Page went stale during a big move.** GitHub fired only 2 of 14 scheduled runs today, so the
  page sat on the 11:35 IST price (a dip) for six hours. The GRT box showed 22K Rs 11,497 while GRT's
  board said Rs 11,780. The page now follows the live world price on its own: `api/live.js`
  (Vercel function, CDN-cached 60 s) and the page script recompute every figure each minute.
  Crons moved to off minutes (:17, :47, :07), with four morning chances to log the board estimate.
- **"vs previous day" skipped a day.** FRED's USD/INR runs about a week late, so 10 Dec had no rupee
  rate and was dropped; today compared with 9 Dec (−Rs 527 on 22K, really a two-day fall).
  Days after FRED's last value now use the ECB reference rate (`collectors/ecb.py`).
- **Board-rate margins paired with the wrong market rate.** A report was compared with the same
  day's close; boards are set in the morning from the previous close. Now paired with our snapshot
  nearest the time the board was seen, else that morning's snapshot, else the previous close
  (`board.market_when_set`). New optional `seen_at_utc` column in `config/board_rate_reports.csv`.
  Every GitHub run (not only scheduled ones) now writes its snapshot to `data/published_rates.csv`.

### Added
- GRT & Khazana (Chennai) report: 22K Rs 11,780 on 11 Dec, confirmed on grtjewels.com at 17:35 IST
  (24K Rs 12,860, 18K Rs 9,645).

## 2026-12-10

### Changed (night)
- Site refreshes **every hour, 09:00-21:00 IST** on weekdays (plus the 17:30 IST evening run that
  logs the scored forecast). Board-rate estimates are logged by the first run of the day and never
  after 10:30 IST, so they always come before shops announce.
- Forecast section now states how much the 22K rate really moves (median about Rs 128 a day; Rs 10
  or less on only 4% of days), so visitors see why a next-day call to the rupee isn't possible.
  Decided with the owner: precision goes into today's board rate, not tomorrow's.

### Added (evening)
- GRT & Khazana (Chennai) board rate as a second tracked place: report 22K Rs 12,025 (both
  websites, 10 Dec evening) added and the earlier Rs 12,010 report marked as GRT/Khazana.
  The site shows today's estimate (22K about Rs 12,025, margin +1.4%) and tomorrow's 22K most
  likely range for both Tirupati and GRT & Khazana; the 09:00 IST run logs an estimate for each
  place and each gets its own track record (`board.PLACES`).

### Changed
- Prices now show **before GST** by default, the way jewellers' boards show them (the GST toggle
  is still there). Market-rate section explains that shop boards add a 1–2% association margin.
  Reason: visitors compared our with-GST 22K (Rs 12,218) with GRT/Khazana's board rate
  (Rs 12,025, before GST) and saw a mismatch that was only GST plus margin.

### Added
- `docs/PROJECT.md` rewritten for the current state: Tirupati focus, twice-daily schedule,
  how the board-rate estimate works, track-record files, decisions log. README gains a
  Schedule section.
- Track record for the Tirupati board-rate estimate: the 09:00 IST run logs its estimate to
  `data/board_estimate_log.csv` (only reports from earlier days feed it), and each reported
  Tirupati board rate for that day scores it; shown under the Tirupati box (`goldkyon/board.py`).
- First Tirupati board-rate report: 22K Rs 12,050/g before GST (owner). The Tirupati estimate now
  uses Tirupati's own premium instead of Chennai's.
- Site centred on Tirupati: "Gold rate in Tirupati today" with an estimated Tirupati jeweller
  board rate (22K first). Until a Tirupati report exists it uses the premium seen elsewhere, and
  says so; visitors can report a board rate through a pre-filled GitHub issue.
- Narrower headline forecast: a "most likely" range (held 51% of 733 past days; 22K about
  Rs 230 wide) with the 80% range shown underneath as the wider range. Both are logged and
  scored; forecast log gains two columns (model `range-ewma-v2`).
- Morning run at 09:00 IST (03:30 UTC) on weekdays, besides the 17:30 IST evening run. Both
  refresh the site; only the evening run writes the scored forecast log. The page shows when it
  was updated.
- Historical check against 10 RBI Sovereign Gold Bond prices across all three duty periods
  (`goldkyon.validate_sgb`, `config/sgb_reference.csv`): our history is 0.2–1.4% above, as expected.
- Deployed to Vercel: https://goldkyon.vercel.app (team `dharsangroups`, project `goldkyon`,
  static `site/` via `vercel.json`). Connected to the GitHub repo: each push to `main`,
  including the daily data commit, redeploys the site (Vercel GitHub app installed
  2026-12-10).
- `data/published_rates.csv`: the rate and inputs each scheduled run published (append-only, one
  row per scheduled run; 'vs previous day' uses the last one for the previous day).
- `docs/PROJECT.md` and this changelog.

### Changed
- "vs previous day" and "Why it moved since …" now compare with the rate actually published for
  the previous day, using that run's own inputs. Before the first snapshot, the site labels the
  comparison "(recalculated)".
- Workflow commits the published-rate snapshots.

### Fixed
- Missed CBIC tariff notice 99/2026 ($1,169 per 10 g from 2026-12-01) backfilled.
- Forecast range now tested exactly as published (24K rupee rate): 81.8% coverage over 732 days.
- Forecast centre uses a tariff value already notified for the target day.
- Only scheduled runs write the forecast log (manual runs can't claim a day's entry).
- CBIC scan reports when the service is unreachable; also checks CBIC's "latest updates" list.
- Board-rate estimate says which karat it came from and when the premium is assumed.

## 2026-12-10 — Phase 2: automation, forecast, website

### Added
- Automatic CBIC gold tariff values: official notification service, PDF parsing (pypdf),
  sanity check against spot, 2026 backfill. Bundled Sectigo intermediate certificate for CBIC.
- Next-day 80% range forecast and driver cards; walk-forward backtest (`notes/model-backtest.md`).
- Static website (`goldkyon.site`): per-gram 24K/22K/18K with/without GST, why it moved, next-day
  range, drivers, 12-month chart, jeweller board-rate estimate, "How it works".
- Per-gram prices for every karat in the exports.
- Jeweller board-rate reports (`config/board_rate_reports.csv`), first report: Chennai 22K.
- GitHub issue opened automatically when the daily run needs attention.

### Changed
- Duty is charged on CBIC's tariff value; a stale value is kept and flagged instead of switching to
  market value (which would invent a duty move).
- The latest row's rupee rate is chosen by the data, not the machine clock.

### Decided
- No up/down percentage on the site: no direction model beat guessing (51.8% vs 55.9%).

## 2026-12-09 — Phase 1: data foundation

### Added
- Free-data pipeline: xaus.com world gold, FRED drivers, CFTC positions, IBJA reference
  (internal only).
- Indian 24K/22K/18K rate per 10 g, with and without GST; daily move split into world gold,
  rupee and duty.
- Dated import-duty history (2019–2026) and CBIC tariff values.
- Daily GitHub Actions run, weekdays 17:30 IST; private database kept in the Actions cache.
- Public repo https://github.com/Chandu-theja/goldkyon.
