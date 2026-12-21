# API and data operations

[Home](../README.md) · [Setup](installation.md) · [Methods](methodology.md)

Start the backend and open [interactive API documentation](http://127.0.0.1:8000/docs). The server publishes machine-readable [OpenAPI](http://127.0.0.1:8000/openapi.json) from the actual routes. Keep this single-user application on loopback. The API includes local writes and actions that contact external services.

## Inspect a synthetic option chain

From a local shell with the backend running, try these read-only requests.

```sh
curl "http://127.0.0.1:8000/api/dashboard?force_mock=true"
curl "http://127.0.0.1:8000/api/ticker/NVDA?force_mock=true"
curl "http://127.0.0.1:8000/api/ticker/NVDA/term-structure?force_mock=true"
```

Look for `DEMO DATA`, `put_contract_details.source_contracts` and `call_contract_details.source_contracts`. The demo never writes synthetic chains into the market history. The default dashboard reads cached observations. No stored observations means an empty list and an explanation.

For actual options, the provider metadata identifies **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are estimated locally. Use the valuation date recorded with each observation. A missing value appears as JSON `null`, an empty CSV field or N/A in the UI. A numeric zero remains a measurement.

## Common requests

| Goal | Method and path |
|---|---|
| Check provider status and public settings | `GET /api/health` · `GET /api/config` |
| Load a saved trading date | `GET /api/dates` · `GET /api/dashboard?valuation_date=YYYY-MM-DD` |
| Review data quality or export | `GET /api/analytics/data-health` · `GET /api/dashboard/export` |
| Estimate an option structure | `POST /api/ticker/{symbol}/strategy/evaluate` |
| Compare equity and credit | `GET /api/analytics/cross-asset` · `GET /api/cds/entity/{symbol}/history` |
| Inspect macro series | `GET /api/liquidity/indicator/{indicator_id}/history` |
| Audit index constituents | `GET /api/valuation/index/{index_id}/constituents` |
| Compare systematic positioning and filings | `GET /api/positioning/cta/{symbol}/history` · `GET /api/positioning/cftc/{symbol}/history` |
| Examine historical outcomes | `GET /api/analytics/backtest` · `GET /api/analytics/backtest/custom` |
| Inspect local positions | `GET /api/portfolio/risk?hedge_benchmark=SPY` |
| Export a research brief | `GET /api/reports/tearsheet?format=markdown` |

For backtests, `as_of_date` is inclusive. Use `horizons=5,10,20` for the regime study and `horizon=10&direction=long` for the custom study. Inspect sample counts, missing-entry counts, missing paths, the entry lag and the score method alongside returns. [Session and return accounting](methodology.md#6-backtest-execution-and-return-accounting) explains how gaps affect each statistic.

## Refresh and maintenance

Manual updates contact the configured providers. Options use `POST /api/refresh` and `GET /api/refresh/status`. Credit, liquidity, valuation and positioning each have their own dashboard, refresh, status and export routes under `/api/{module}`. Check the [on-open settings](installation.md#optional-updates-when-the-terminal-opens) before enabling scheduled work.

Run commands in the activated Python environment from `backend/`. Make a backup before repairs, rescoring or maintenance.

| Command | Effect |
|---|---|
| `python -m app.scripts.repair_options` | Plan missing sessions and surface repairs |
| `python -m app.scripts.repair_options --audit` | Audit local coverage and database integrity |
| `python -m app.scripts.maintain_db --dry-run` | Preview cleanup without applying it |
| `python -m app.scripts.backfill_skew --rescore-only` | Recalculate stored ranks locally |
| `python -m app.scripts.test_thetadata NVDA` | Check one symbol against the configured Free EOD account. The diagnostic stops on missing rates or carry instead of inventing inputs |
| `python -m app.scripts.backfill_cds --days 365` | Update DTCC trade history |
| `python -m app.scripts.backfill_liquidity --help` | List macro data options |
| `python -m app.scripts.backfill_valuation --years 5` | Update index fundamentals and prices |
| `python -m app.scripts.backfill_positioning --years 5` | Update CFTC, futures and fund data |

Read the [recovery guide](methodology.md#eod-coverage-and-recovery) before using `--apply`. The database, download caches and repair journals stay under the local data directory.
