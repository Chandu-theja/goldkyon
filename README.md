# GoldKyon — data pipeline (Phase 1)

Free, public-service site explaining why gold moves in India and where it may head.
Live: https://goldkyon.vercel.app · Project document: [docs/PROJECT.md](docs/PROJECT.md) · [CHANGELOG.md](CHANGELOG.md)
This repo is Phase 1: collect free data, compute our own Indian gold rate, explain each
day's move, and check ourselves against the market.

## Run

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # once (pypdf)
.venv/bin/python -m goldkyon.build       # collect + CBIC tariff scan + compute + validate
.venv/bin/python -m goldkyon.forecast    # next-day range, drivers, backtest -> data/exports/latest.json
.venv/bin/python -m goldkyon.site        # static website -> site/
python3 -m http.server -d site 8000      # open http://localhost:8000
.venv/bin/python -m unittest discover -s tests -t .
```

Standard library only, except pypdf for reading CBIC notification PDFs.

Output:
- `data/goldkyon.sqlite`: every table (shape matches a later move to Neon Postgres)
- `data/exports/*.csv`: the **public** tables only

## How the rate is computed

```
24K per 10g (ex-GST) = world spot USD/oz ÷ 31.1035 × 10 × USD/INR + import duty
import duty          = CBIC tariff value (USD/10g, revised ~fortnightly) × USD/INR × duty %
                       (market value when no current tariff value is on file)
22K = 24K × 0.916, 18K = 24K × 0.750, with GST = × 1.03 (making charges excluded)
Every karat is exported per 10g and per 1g, ex-GST and with GST.
```

`daily_move` splits each day's change into world gold, rupee and duty, recomputing the full
price one input at a time, so the three parts always add up to the total.

## Sources and what we may publish

| Table | Source | Publish? |
|---|---|---|
| `gold_spot_usd` | [xaus.com](https://xaus.com/api) free keyless API, 5 y daily. Before 2026-11-24 it is xaus's archive, identical to COMEX front-month futures; after, xaus's own spot | **No**: model input only; `usd_oz` is dropped from the export |
| `india_rate`, `daily_move` | **Computed by GoldKyon** | Yes: our open data |
| `drivers_fred` | FRED: USD/INR, real & nominal yields, breakevens, dollar index (Fed/Treasury), Brent (EIA), VIX (CBOE) | Yes, except VIX (CBOE copyright: internal only) |
| `cftc_gold` | CFTC Commitments of Traders, COMEX gold | Yes (US government data) |
| `reference_ibja`, `validation_ibja` | IBJA public homepage | **Never**: internal accuracy check only, not licensed |

Rejected: MetalCharts (terms ban scrapers and redistribution), Yahoo Finance (no
redistribution; futures not spot), Stooq (bot wall), FRED LBMA series (discontinued).

## Config you must keep current

- `config/duty_history.csv`: every duty change with source; `verified` = partial means confirm
  against the CBIC notification.
- `config/tariff_value.csv`: CBIC gold tariff values. **Filled automatically**: each run scans
  CBIC's notification service for new "Fixation of Tariff Value … Gold" notices and reads the
  PDF; a value more than 10% from spot is refused. CBIC's database misses some notices, so if the
  latest value is over 20 days old it is kept, flagged "unconfirmed", and an issue is opened.
- `config/board_rate_reports.csv`: jewellers' board rates people report, used to estimate the
  premium over our rate (the Tirupati estimate on the site; `goldkyon/board.py`).
- `certs/`: CBIC's server omits its intermediate certificate; we ship it and verify normally.

A wrong duty row shifts every Indian price from that date, so check the Budget and CBIC
notices whenever duty news breaks.

## Forecast

Next-day ranges only: a 50% "main range" (the headline) and an 80% "wider range"; see
`notes/model-backtest.md` for why there is no up/down call.

## Schedule

GitHub Actions runs Mon–Fri at :47 past every hour 08:47–20:47 IST, plus 09:17 and 10:17 (the first
run before 10:30 logs the board-rate estimates), and at 17:37 IST (evening: logs the scored forecast).
Between runs the open page follows the live world price through `api/live.js` (CDN-cached 60 s). Vercel redeploys on every push. Details and the
Tirupati board-rate logic: [docs/PROJECT.md](docs/PROJECT.md).

## Known limits

See `notes/phase1-findings.md`.
