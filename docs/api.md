# API and data operations

[Home](../README.md) · [Setup](installation.md) · [Methods](methodology.md)

Start the backend and open [interactive API documentation](http://127.0.0.1:8000/docs). The server publishes machine-readable [OpenAPI](http://127.0.0.1:8000/openapi.json) from the actual routes. Keep this single-user application on loopback. The API includes local writes and actions that contact external services.

## Read-only MCP integration

See [setup and tool schemas](mcp.md). Health adds `application` and, on the embedded server, `desktop_instance`. An `X-UQT-Research: 1` header omits calendar enrichment for dashboard and ticker reads and skips repair state for dashboard and data health. This flag only reduces auxiliary reads. It grants no permissions. Strategy responses add the selected snapshot’s `provider`. Cross-asset responses add `evaluated_on` and `option_cutoff`, distinct from the latest available `as_of_date`. Health reports `cds.latest_valid_entities` on the latest valid date. CTA cards expose finite sample counts for the same 252/756 observations used by their existing percentile calculations.

## Inspect a synthetic option chain

From a local shell with the backend running, try these read-only requests.

```sh
curl "http://127.0.0.1:8000/api/dashboard?force_mock=true"
curl "http://127.0.0.1:8000/api/ticker/NVDA?force_mock=true"
curl "http://127.0.0.1:8000/api/ticker/NVDA/term-structure?force_mock=true"
```

Look for `DEMO DATA`, `put_contract_details.source_contracts` and `call_contract_details.source_contracts`. The demo never writes synthetic chains into the market history. The default dashboard reads cached observations. No stored observations means an empty list and an explanation.

For actual options, the provider metadata identifies **THETADATA FREE EOD · 1-DAY DELAYED**. IV and Delta are estimated locally. Use the valuation date recorded with each observation. A missing value appears as JSON `null`, an empty CSV field or N/A in the UI. A numeric zero remains a measurement.

<a id="command-center"></a>

## Data overview

`GET /api/overview/command-center` is a local, read-only aggregate for `/`. The options UI at `/options` continues to use `GET /api/dashboard` and `GET /api/dashboard/export`. The three-pillar response at `GET /api/analytics/tri-pillar` and the MCP allowlist are unchanged.

```sh
curl "http://127.0.0.1:8000/api/overview/command-center?pillar=credit&severity=warning&lookback_days=180&limit=18"
```

| Optional parameter | Values and scope |
|---|---|
| `pillar` | `liquidity`, `options`, `credit`, `valuation`, `positioning`. Omit for all. Equity–credit pairs appear under credit. |
| `severity` | `critical`, `warning` or `info`. Filters apply before truncation and only affect signals. |
| `limit` | 1–100, default 18. |
| `lookback_days` | 1–730 calendar days for equity–credit divergence only, default 180. The UI offers 90, 180 and 365 days. |

The response includes `evaluated_on` (Eastern date), `pillars`, `valid_pillar_count`, `missing_pillars`, `stale_pillars`, `stressed_pillars`, `overall_coverage` (0–1), `confidence` and `regime_clock` with a regime code, bilingual labels and summaries. Each pillar has a state, date, coverage, metrics and dated indicators. Check each indicator's `age_sessions/max_sessions` or `age_days/max_days` when dates differ. `data_freshness` lists each module's latest date, coverage, state and expiry flag. A module may have newer partial observations than the latest assessable composite. For example, an individual CTA contract can update before the US equity composite. The [clock and ranking rules](methodology.md#five-domain-market-status) describe partial observations.

Each `signals[]` row includes `id`, `pillar`, `symbol`, `signal_type`, `severity`, `title_zh`, `title_en`, `metric_label`, `metric_value`, `reference_note`, `as_of_date`, `source_label`, `deviation` and `href`. Links include `/options?inspect=NVDA`, `/analytics?tab=cross-asset&symbol=NVDA`, `/liquidity?indicator=move_index`, `/valuation` and `/positioning`. Options are **THETADATA FREE EOD · 1-DAY DELAYED** with locally estimated BSM IV and Delta.

`market_pulse` and `market_pulse_dates` pair each reading with its observation date. Suffixes indicate percentage points, volatility points, basis points, USD billions or USD trillions. For compatibility, the API still returns `portfolio_summary`. The dashboard presents portfolio analysis only under **Cross-Asset → Extended Tools**. The field includes priced and total position counts, strict USD totals, warning codes and a warning count including CDS alerts. `upcoming_catalysts` spans today through day 14, including stored earnings for the universe and watchlists. Scheduled local macro dates can appear before any market sync. An empty database returns regime `unavailable`, zero valid pillars, an empty signal list, null market metrics and zero positions.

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

## Strategy and volatility responses

`POST /api/ticker/{symbol}/strategy/evaluate` accepts `valuation_date`, `days_elapsed`, `force_mock` and `template_id` (default `put_spread`). The other templates are `put_backspread`, `risk_reversal`, `short_strangle`, `iron_condor` and `calendar_spread`. Omit `legs` for strict mode. A demo request can use the following body.

```json
{"valuation_date":"2025-04-01","force_mock":true,"template_id":"short_strangle","days_elapsed":7}
```

Success keeps the original USD totals, per-share prices, signed quantities, Greeks, payoff and matrix fields. `mode` is `strict` or `user_scenario`. `data_label` identifies demo or delayed EOD data. Each verified leg carries `expiration`, `dte`, `rate`, `carry`, `forward`, `target_delta` (null for ATM), `actual_delta`, `greeks.delta`, `bid`, `ask`, `price_source=quote_midpoint`, `model_price`, `iv_source=local_bsm`, `mark_method=market_quote`, `quote_quality` and `warnings`. Preserve fractional cents and full IV precision. A recovered calendar leg warns `term_from_verified_chain`.

Supplying a nonempty `legs` list requests an explicit scenario. For example, this demo models a free entry.

```json
{"valuation_date":"2025-04-01","force_mock":true,"legs":[{"option_type":"put","strike":165,"quantity":1,"dte":29,"iv":0.46,"entry_price":0}]}
```

Use `put` or `call`, positive finite strike, decimal IV within configured solver bounds, positive integral DTE and a nonzero signed integer quantity. A finite nonnegative entry has `price_source=user_scenario`. Omitted or null entry gives `theoretical_bsm`. Bid and ask remain null and `iv_source` is `user_scenario`.

A missing snapshot returns 404. Unpriceable templates return 422 with structured `detail` and no premium or payoff. Codes include `missing_term_structure`, `invalid_expiration`, `no_common_strike`, `no_valid_quote`, `delta_too_far`, `invalid_strike_order`, `inconsistent_chain`, `missing_pricing_inputs`, `snapshot_mismatch`, `unknown_template` and `invalid_scenario`. Inspect leg, dates, window, field or distance where applicable. A partial example follows.

```json
{"detail":{"code":"missing_term_structure","leg":"far","option_type":"put","template_id":"calendar_spread","front_expiration":"2025-04-30","valuation_date":"2025-04-01","window":[60,120]}}
```

- `GET /api/analytics/compare` returns `latest[].vrp_vol` and `series[].{symbol}__vrp_vol`. Compare the observation date to ticker `vrp_vol_points` or three-pillar `spy_vrp_vol`. Gaps restart the window. A null VRP fails either bound of an active backtest VRP filter.
- `GET /api/ticker/{symbol}` reports `tail_probs` from verified inputs. Tail fields are percentages. Chart `density` is a probability fraction per 1% return bin. When `valid=false`, probabilities are null, the chart is empty and `diagnostic` identifies `invalid_input`, `insufficient_strikes`, `invalid_smile`, `invalid_probability_mass` or `non_convex_smile`.
- `GET /api/analytics/dispersion` adds `implied_correlation_raw` (decimal), `correlation_status` (valid, infeasible, insufficient_data or invalid_input), `correlation_reason`, `correlation_lower_bound` and `corr_valid_count` per basket. `constituent_count` counts eligible members. A valid `implied_correlation` has four decimals and `implied_correlation_pct` one. Invalid estimates and their current `corr_percentile` are null. Series use basket prefixes with `__corr_pct`, `__corr_raw`, `__corr_status`, `__constituent_count` and `__disp_vol`.

See [calculation details](methodology.md#strategy-sandbox-and-explicit-scenarios). From `frontend`, run `npm ci` and `npm run test:review` for the offline React component checks.

### Pricing evidence and payoff coordinates

- Calendar legs include `forward_sample_count`. A rejected leg returns HTTP 422. Read `detail.code` (including `missing_term_structure`, `missing_pricing_inputs` and `no_valid_quote`), `leg` and optional `reason`. Examples include `missing_call_put_pair_for_forward`, `forward_estimation_failed`, `carry_calculation_error`, `carry_clamped_fallback` and `inconsistent_forward`. A failed far observation may appear as `term:<expiration>:<reason>` in snapshot warnings. A new front without usable parity has status `missing_carry`.
- `payoff_curve[].spot` is a numerical USD coordinate. Point count and spacing vary. Match spot by price instead of array position. `breakevens` keeps all in-range roots and zero-interval boundaries rounded to cents. `breakevens_exact` retains the corresponding unrounded prices, including numerical approximations for mixed expirations. `zero_intervals` lists [low, high] pairs. `max_profit_grid_usd` and `max_loss_grid_usd` are the highest and lowest signed expiry P&L in the displayed range. Neither bounds risk beyond the chart.

### Liquidity and positioning diagnostics

- `GET /api/liquidity/indicator/srf_usage/history` exposes `source_series`, `source_date` and `fallback` under each point's `meta` and the card's `latest_meta`. The FRED fallback is RPONTSYD. Source selection is per observation date.
- `GET /api/positioning/dashboard` returns `cftc_equity_aggregate[]` with `report_mode`, `report_date`, `lev_missing`, `asset_mgr_missing` and `dealer_missing`. An empty array means 4/4. A missing NQ for leveraged funds gives `lev_missing=["NQ"]` and `lev_funds_net_notional_b=null`. The diagnosis includes `equity_lev_missing`. Incomplete equity summaries have nullable `cftc_crowded_count` and dependent statistics.
- CFTC cards on the dashboard and single-contract history include `stat_unit` (`pct_oi`, `contracts` or null), `samples_1y` and `samples_3y`. `GET /api/positioning/export?scope=cftc` includes these columns and a report-date section with each group's total and missing symbols. Absent numeric values are blank in CSV.

### Cache handling for existing snapshots

No table migration is required. The compressed `chains_v2` payload accepts optional per-expiry `forward_sample_count`, `forward_warnings` and `dte`. Old chains are rechecked in memory when pricing calendars. Compatible fragments are combined before direct quotes or smiles are selected. Existing raw macro and positioning rows feed the new projections on read. The strategy payoff is calculated per request. None of these reads update SQLite.

A complete set of retained quotes can support contract marks, smile nodes and parity checks. Stored research scalars and historical volume retain the write-time selection. Explicitly reprocess affected symbol-dates from original normalized observations to replace these values. If quotes were discarded or only aggregates remain, obtain the original EOD chain again. A rank-only replay cannot recreate quote inputs. The surface repair plan also detects unsupported old far chains and can replace them on explicit apply. It preserves valid 30D anchors. Back up first and review [maintenance commands](#refresh-and-maintenance).

## Refresh and maintenance

Manual updates contact the configured providers. Options use `POST /api/refresh` and `GET /api/refresh/status`. Credit, liquidity, valuation and positioning each have their own dashboard, refresh, status and export routes under `/api/{module}`. Check the [on-open settings](installation.md#optional-updates-when-the-dashboard-opens) before enabling scheduled work.

Run commands in the activated Python environment from `backend/`. Make a backup before repairs, rescoring or maintenance.

| Command | Effect |
|---|---|
| `python -m app.scripts.repair_options` | Plan missing sessions and surface repairs |
| `python -m app.scripts.repair_options --audit` | Audit local coverage and database integrity |
| `python -m app.scripts.maintain_db --dry-run` | Preview cleanup without applying it |
| `python -m app.scripts.backfill_skew --rescore-only` | Optionally refresh diagnostic ranks, bounds, labels and scoring warnings. Ordinary reads already calculate scores from raw observations. |
| `python -m app.scripts.test_thetadata NVDA` | Check one symbol against the configured Free EOD account. The diagnostic stops on missing rates or carry instead of inventing inputs |
| `python -m app.scripts.backfill_cds --days 365` | Update DTCC trade history |
| `python -m app.scripts.backfill_liquidity --help` | List macro data options |
| `python -m app.scripts.backfill_valuation --years 5` | Update index fundamentals and prices |
| `python -m app.scripts.backfill_positioning --years 5` | Update CFTC, futures and fund data |

Read the [recovery guide](methodology.md#eod-coverage-and-recovery) before using `--apply`. The database, download caches and repair journals stay under the local data directory.

## Research response fields

| Request | Interpretation |
|---|---|
| `GET /api/valuation/dashboard?mode=point_in_time` | Default. The alternative `mode=restated` uses the separate retrospective basis. Both include `metadata.mode`, `method_version` and `survivorship_bias`. CSV export accepts the same mode. The latest constituent audit is point-in-time only and includes `filing_audit`. |
| `GET /api/cds/entity/ORCL/history` | Each day includes `mode=causal`, `direct_anchor_bps`, `anchor_date`, `anchor_age_days`, `anchor_bps`, `directions`, confidence, status and warnings. An expired anchor has a date but no usable value. |
| `GET /api/analytics/cross-asset?symbol=ORCL&as_of_date=2025-05-02` | Optional evaluation date in Eastern time. Options stop at the prior session. `aligned_points` counts exact CDS/put pairs. `atm_aligned_points` counts separate CDS/ATM pairs. `cds_filled` labels display carry. |
| `GET /api/analytics/breadth?as_of_date=2025-05-02` | Inclusive observation cutoff. Each daily row and sector has coverage counts and exclusion reasons. `metrics` splits denominators for skew, IV, term, Z and robust Z. Percentages can be null. Legacy sector median field names refer to historical percentiles in this endpoint. |
| `GET /api/analytics/tri-pillar?as_of_date=2025-05-02` | Evaluation date in Eastern time. Delayed options stop at the prior session. Inspect `pillars`, indicator ages, `overall_coverage` (fraction), `valid_pillar_count`, `missing_pillars`, `stale_pillars`, `confidence` and `regime_clock`. Lag rows include `samples`. |
| `GET /api/portfolio/risk?strict=true` | Disables the ATM proxy. Each position includes `mark_method`, `iv_used` (local BSM, decimal), date, confidence, warnings and available rate, carry, forward and expiry inputs. Only `market_quote` has a target bid/ask. `quote_quality` distinguishes a filtered chain, original legacy quotes and single-contract legacy wings. For cross-expiry interpolation, `source_qualities` follows `source_expirations` in order. Null dependent totals indicate incomplete coverage. |
| `GET /api/dashboard?valuation_date=2025-04-01` | `iv_rank`, `iv_52w_low`, `iv_52w_high`, `range_source`, `iv_classification` and `regime_key` reflect the selected day. IV Rank uses the [inclusive rolling window](methodology.md#ticker-iv-rank-and-historical-replay). CSV bounds use percentages and JSON bounds use decimals. |
| `GET /api/analytics/data-health` | `storage.methods`, `legacy_excluded`, `legacy_quality` and `option_rows_without_chain` describe migration and refetch needs. |

## Upgrading a local database

Close other writers. From `backend` with the intended app root and SQLite URL configured, run the following before first launch for a verified timestamped backup. Both commands also accept an explicit `--db PATH`.

```powershell
python -m app.scripts.upgrade_integrity --dry-run
python -m app.scripts.upgrade_integrity --apply
```

After backing up the database and stopping writers, optionally run `python -m app.scripts.repair_dispersion --dry-run` from backend. Substitute `--apply` to clear only zero dispersion on `missing_carry` rows. Use `--db PATH` to select a local file. Repeated runs are safe. No startup repair runs. Later IV or wing failures may have valid zero dispersion and are preserved.

The default plan opens an existing file read-only. Apply uses the SQLite backup API before upgrading an old schema and verifies integrity. It keeps the original unversioned tables. The application also supports additive startup migration without the CLI backup. No routine reads use legacy aggregate spreads or valuation multiples. Restore a backup to a separate path with writers stopped and point the application at that path to inspect it.

For old aggregate-only databases, repopulate from source. Match the desired historical window. Include extra early CDS days for the anchor horizon. Valid raw DTCC archives may be reused. SEC caches that discarded old revisions cannot be used. The following source refreshes may contact their respective providers.

```powershell
python -m app.scripts.backfill_valuation --years 10 --no-force-prices
python -m app.scripts.backfill_cds --days 379 --force
python -m app.scripts.repair_options --surfaces-only
python -m app.scripts.repair_options --surfaces-only --apply --resume
```

For archived v2 inputs use offline replay after schema upgrade. The share filter in `filings-v2.1` requires rerunning valuation on any earlier `filings-v2` preview database. The underlying disclosure archive format is unchanged. The CLI uses the configured SQLite path. Dry run reports available inputs. Apply processes the most recent archived valuation bundle and each stored issuer tape with its recorded rate. Resume skips completed batches matching the input and settings signature. Omit resume to force the replay. A failed unit can be run again. Old option repair journals lacking the surface version are ignored. Portfolio and breadth are projections and need no stored score rewrite.

```powershell
python -m app.scripts.rebuild_integrity --dry-run
python -m app.scripts.rebuild_integrity --apply --resume
```

Keep an independent backup before replay or a source refresh. Legacy aggregate-only inputs cannot be recovered by this offline command. Missing source disclosures, absent trade files, rejected quotes and unobserved IV wings remain unavailable.

### Constant maturity upgrade

The additive SQLite upgrade supplies `term_method` (legacy default `single_expiry`) and nullable `term_inputs_json`. The integrity upgrade plan lists `missing_term_columns`. Use `--apply` before startup for a verified backup. Startup adds columns without repricing snapshots. A refresh still replaces the same symbol/date. Preserve a separate database if comparing both runs side by side.

Dashboard and ticker details expose `term_method` and `term_inputs`. Each entry includes expiration, DTE, weight, r, F, q, sample count and dispersion, ATM and wing IVs, raw skew, status, warnings and both bracket summaries with original quotes. The aggregate wing summaries reference the same inputs and use `selection_method=total_variance`. With `constant_maturity_total_variance`, top-level DTE describes the target. Actual pricing inputs reside on each leg. History identifies the method. A mixed-method window returns null historical ranks and `mixed_term_methods`.

### Failure diagnostics

See the [exception audit](exception-audit.md) for the reviewed handlers. Earnings job failures report null scanned and saved counts. Invalid positioning anchors return HTTP 422 for history and null stale flags for unreadable dates. Corrupt watchlist groups carry null symbols and a diagnostic. A failed Treasury lookup during CDS processing leaves rate-dependent estimates unavailable. Independent direct spreads remain usable.
