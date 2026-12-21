# Quantitative methods

[Home](../README.md) · [Source map](architecture.md) · [API and operations](api.md)

**THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local BSM estimates. Demo values use synthetic inputs.

## 1. Data Normalization & Quote Filtering
The real feed uses **THETADATA FREE EOD · 1-DAY DELAYED**. Default filters follow.
- **Option Midpoint**: $\text{Mid} = \frac{\text{Bid} + \text{Ask}}{2}$ (strictly enforced $\text{Bid} \le \text{Mid} \le \text{Ask}$. Stale `close` is never substituted when `Bid = 0`).
- **Quote Quality Filter**: $\text{Ask} > 0$, $\text{Bid} \ge 0$, $\text{Ask} \ge \text{Bid}$, $\text{Mid} \ge \$0.10$, and relative spread $\frac{\text{Ask} - \text{Bid}}{\text{Mid}} \le 0.50$.

## 2. Expiration Selection
For valuation date $t_0$, computes $\text{DTE} = T_{\text{exp}} - t_0$:

$$
\text{Expiration} = \arg\min_{21 \le \text{DTE} \le 45} |\text{DTE} - 30|
$$

For daily-expiration ETFs (such as `SPY` and `QQQ`), standard Friday weekly/monthly expirations are prioritized when fetching chains so Monday valuation dates do not stall on unlisted mid-week daily expirations. Optional 90D term structure selects $60 \le \text{DTE} \le 120$ closest to 90D.

## 3. Forward & Carry Estimation
For up to $N = 5$ near-ATM paired Call/Put strikes ($|K_i / S - 1| \le 15\%$):

$$
F_i = K_i + e^{rT}(C_i - P_i)
$$


$$
\text{Implied Forward } F = \text{median}(F_1, \dots, F_N), \quad q = r - \frac{\ln(F / S)}{T}
$$

Risk-free rate $r$ is sourced from official U.S. Treasury 1M Par Yields (divided unconditionally by 100 from percentage CSV values, with cross-year early-January walkback). Extreme carry anomalies ($|q| > 50\%$) are flagged (`carry_clamped_fallback`) and safely clamped to $q = 0$ to prevent surface distortion.

## 4. Numerical IV Inversion & 25Δ Selection
Solves $\text{BSM}(S, K, T, r, q, \sigma) = \text{Option Mid}$ via `scipy.optimize.brentq` after strict no-arbitrage bound verification (never returning synthetic `iv_min` at intrinsic boundaries).

$$
\Delta_{\text{Call}} = e^{-qT} N(d_1), \quad \Delta_{\text{Put}} = e^{-qT} [N(d_1) - 1]
$$

Bracketing strikes around $-0.25$ (Put) and $+0.25$ (Call) are linearly interpolated in delta space when bracket width $\Delta_2 - \Delta_1 \le 0.25$ (`MAX_DELTA_BRACKET_WIDTH`). Otherwise the nearest strike within $|\Delta - \Delta_{\text{target}}| \le 0.08$ (`MAX_DELTA_DISTANCE`) is used.

## 5. Raw Skew, Empirical 52W Rank & Cross-Sectional Percentile

In decimal units, raw put skew equals 25Δ put IV minus 25Δ call IV. Multiply the difference by 100 for volatility points.


$$
\text{Raw Put Skew (vol)} = (\text{Put}_{25\Delta}\text{ IV} - \text{Call}_{25\Delta}\text{ IV}) \times 100
$$

- **52-week mode** (`SKEW_SCORE_METHOD=52w_rank`, the default) uses the ticker's min–max rank on a 0–100 scale. For each valuation date D the historical window runs from D minus 365 calendar days through D. The default minimum is 60 observations (`MIN_HISTORY_FOR_ROLLING_52W`). Absolute skew above `SKEW_HISTORY_LIMIT_VOL` (default 60 vol points) is excluded from the historical bounds. Cold starts use the configured ticker range with `SKEW_BASELINE_PADDING_VOL` (default 0.5 vol points) beyond an out-of-range observation. If both the history and baseline are unavailable, the rank is N/A.
- **Cross-sectional mode** (`SKEW_SCORE_METHOD=cross_sectional_percentile`) uses the average rank of tied observations across all valid, non-demo raw skews on D. The percentile is 100 × (average rank − 1) / (count − 1). A single observation scores 50. Symbol and sector filters apply after ranking.
- Dashboard, history, CSV, classification, breadth, trajectories, comparison and backtests derive scores from the underlying snapshots. The saved `skew_score` and classification columns are write-time diagnostics. Switching methods or thresholds requires no database rewrite, market refresh or network access. Earlier dates cannot use later observations. A 1- or 5-session change requires a score on that exact earlier session.
- `skew_score_method` selects which of `cross_sectional_percentile` and `skew_rank_52w` supplies `skew_score`. The range source is `db_rolling_52w` or `config_baseline`. The legacy `historical_percentile_1y` field only reports an empirical min–max rank. Runtime saves atomically replace `config/thresholds.local.json` before publishing the change. An explicit environment or `.env` setting takes precedence on restart.

> **American Option Approximation Caveat**: US equities and ETFs have American-style exercise. European BSM with put-call parity carry is an industry-standard local approximation. 25Δ OTM wings minimize early-exercise distortion.

## 6. Backtest execution and return accounting

- **THETADATA FREE EOD · 1-DAY DELAYED** signals dated T enter at the next US equity session's EOD underlying mark. Exit occurs exactly h trading sessions after entry. The mark uses the recorded underlying midpoint or flagged closing-price fallback. Weekends and market holidays never consume a session. A rejected option chain can still provide a usable underlying mark. It cannot generate a signal or contribute an IV or skew change.
- An entry requires an available mark on the prescribed day. A completed trade requires every mark through exit. Missing prices never roll to a later observation. Transitions require the immediately preceding session. Cooldown counts sessions between entries per ticker and, for regime studies, per regime. The decision is independent of future marks. Regime drawdowns measure declines from the running peak within each window.
- Custom trade statistics use signed simple entry-to-exit returns for complete trades. Profit factor is N/A without a gross loss. The separate portfolio index starts at 100 at first entry. Each session it compounds the equal-weight average of open lots' daily returns, including overlapping lots of the same ticker. Short exposure reverses the daily return. Cash earns zero. Unfinished trades contribute through the last available session.
- The daily Sharpe estimate uses the sample standard deviation, zero cash rate and a square-root-of-252 multiplier. It requires at least five daily returns and nonzero volatility. A missing held mark stops the curve before the gap and leaves full-period Sharpe and drawdown unavailable. The API reports the gap date and skipped counts. All returns are hypothetical, before costs, slippage and borrowing. Optional macro filters use recorded observation dates and may include subsequent revisions.

### Portfolio valuation and missing observations

`GET /api/portfolio/risk?hedge_benchmark=SPY` uses the latest non-demo EOD date, including a day with no valid option chains. Stocks require a positive underlying mark. Options require an unexpired contract, a usable IV, an observed rate and a valid carry estimate. On or after expiry the terminal cannot infer settlement. It reports `expired` and leaves the mark unavailable. Local BSM estimates use the underlying's near-30D ATM IV as a proxy and a 100-share multiplier. This proxy is disclosed as `local_bsm_atm_proxy`. The 25Δ Greek and hedge estimates use the nearest actual source contract and its own local IV.

- Responses include per-position warnings, sample counts, valuation method, coverage counts and reasons for unavailable hedges. Any unknown component makes its dependent portfolio sum `null` (N/A). Empty exposure, an observed zero rate, offsetting positions and stock-only Gamma, Vega and Theta remain measurable zeros.
- Beta uses sample covariance with the selected SPY or QQQ benchmark divided by benchmark variance. Returns use consecutive US trading sessions and are matched by end date. Defaults are a 120-calendar-day lookback and 11 shared returns. Missing samples or zero variance prevent estimation.
- Signed delta-dollar exposure times ATM IV times √(30/365) is aggregated by symbol. Multiple nonzero exposures use one common panel of standardized daily log returns for the sample correlation estimate. The 95% implied VaR is 1.6449 times portfolio standard deviation. Missing correlations leave it unavailable. No correlation estimate is needed for one nonzero exposure.

### EOD coverage and recovery

`GET /api/dashboard` supplies `coverage`. `GET /api/analytics/data-health` includes per-ticker coverage, rejection reasons, missing dates and contract repricing diagnostics. Historical views stop at the selected date. Latest coverage uses the configured universe. Historical term and full smile percentages use valid non-demo records on US equity sessions. A zero denominator gives N/A. Day changes require the exact preceding session. A holiday is skipped, a missing observation is never bridged. CDS daily changes use the US bond calendar.

A 90D observation requires a positive ATM IV pair, a valid expiry with matching DTE, and a slope consistent with 100 × (IV30 − IV90) within rounding. A full smile requires distinct quoted strikes including ATM and both wings. Partial smiles and old reconstructed anchors do not count. The backtest API exposes valid and term-eligible sample counts. Repricing deviations over `QUOTE_REPRICE_TOLERANCE_USD` (default $0.01) identify the original symbol, date and contract count without changing source quotes. A separate consistency check compares the stored annual rate to q + ln(F/S) × 365/DTE. Discrepancies above `CARRY_RATE_TOLERANCE` (default 0.000001 in decimal units) prevent reuse of the carry for portfolio pricing and historical enrichment. Scalar BSM pricing and Delta now call SciPy's equivalent standard normal CDF `special.ndtr` directly to reduce batch work. The formulas, price bounds and calendar-days/365 convention are unchanged. Regression tests compare both calls with `stats.norm.cdf`.

Run these commands from `backend`. Back up the SQLite database before a large repair.

```powershell
python -m app.scripts.repair_options
python -m app.scripts.repair_options --audit
python -m app.scripts.repair_options --apply --resume
```

The first command only plans work. The second independently checks stored coverage and SQLite integrity offline. The third writes incremental observations from **THETADATA FREE EOD** · **1-DAY DELAYED** using the configured concurrency and request limits. The date range defaults to the first stored session through the earlier of the last snapshot and previous US trading day. Windows run newest first. Use `--symbols KO,IBM`, `--start YYYY-MM-DD`, `--end YYYY-MM-DD` or `--surfaces-only` to narrow it. Without `--surfaces-only`, missing sessions and earlier fetch failures are eligible. Existing valid 30D anchors are preserved. The legacy `backfill_skew` command follows `ENABLE_TERM_STRUCTURE` unless overridden by `--term-structure` or `--no-term-structure`.

The default data directory contains the progress file `option_repair.json` and per-window journal `option_repair.jsonl`. A writer lock prevents overlapping repair runs. To pause, create an empty `option_repair.stop` there. Allow in-flight windows to finish, then rename the marker before resuming. Use the same date range and window width to reuse completed windows. Failed windows remain eligible with `--resume`. Omit `--resume` to recheck unresolved gaps after new data arrives. Completion writes `option_repair_audit.json` from a fresh database scan. A completed window can contain rejected or unavailable quotes.

---

## Big Tech & Neocloud 5Y CDS Monitor (`/cds`)

Tracks daily 5-year senior unsecured USD CDS spreads across 21 configured entities (Big Tech hyperscalers, AI silicon/infrastructure leaders, Neocloud/data center operators, and `CDX.NA.IG` / `CDX.NA.HY` benchmarks).

- **Authoritative Sources**: DTCC SEC SBSDR (`SEC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip`), DTCC CFTC (`CFTC_CUMULATIVE_CREDITS_YYYY_MM_DD.zip`), and U.S. Treasury 5Y Par Yield Curve.
- **CDS spread estimation**: Flat-hazard-rate inversion with quarterly IMM coupon schedule (adjusted for weekends and US SIFMA bank holidays), ACT/360 accrued, T+1 step-in, T+3 cash settlement, 40% recovery.
- **Incremental Sync & Anchors**: Default refresh checks only missing dates and the trailing 5 days while loading historical DB direct-spread anchors to preserve sub-basis-point UFRO sign disambiguation (`--force` available for full recomputation).
- **Zero-Fabrication & Staleness Transparency**: Issuers without active 5Y single-name CDS liquidity (`NBIS`, `IREN`, `APLD`) are shown strictly as `N/A`. Sparse issuers with no print within `CDS_STALE_THRESHOLD_DAYS` (default 7 days) display `STALE` badges and are excluded from fresh Big Tech median calculations when active issuers exist.

---

## US Major Index Valuation Trends (`/valuation`)

Supports up to 10 years of weekly **PE (TTM)**, **PS (TTM)**, **PB (MRQ)**, **PCF (TTM)**, **P/FCF (TTM)**, **FCF Yield (%)**, and **Aggregate TTM FCF / OCF / CapEx ($B)** for **Nasdaq 100 (`NDX`)**, **S&P 500 (`SPX`)**, and **Dow Jones 30 (`DJI`)**.

- **Authoritative Sources**: U.S. SEC EDGAR Official XBRL CompanyFacts (`10-K`/`10-Q`/`20-F`/`40-F`, supporting both `us-gaap` and `ifrs-full` taxonomies), State Street SPDR daily holdings (`SPY`, `DIA`), BlackRock iShares daily holdings (`XQQ`), and Yahoo Finance weekly market closes, stock split events, benchmark levels (`^NDX`/`^GSPC`/`^DJI`), and FX conversion pairs (`EURUSD`/`GBPUSD`/`CADUSD`/`CNYUSD`).
- **Accounting and weighting**:
  - Seamless period-level XBRL tag stitching with exact YTD-to-TTM identity ($\text{TTM}(Q_k, \text{FY}_y) = \text{YTD}(Q_k, \text{FY}_y) + \text{Annual}(\text{FY}_{y-1}) - \text{YTD}(Q_k, \text{FY}_{y-1})$) and 4-quarter fallback.
  - Dual-class share issuers (`GOOGL+GOOG`, `FOXA+FOX`, `NWSA+NWS`) grouped by unique SEC CIK. Split-adjusted median filtering removes SEC XBRL `scale="3"`/`scale="6"` share-count filing typos. Official ETF weights calibrate ADR ratios (`PDD`, `AZN`) and multi-class share counts (`V`, `BRK-B`).
  - `NDX` & `SPX` use aggregate market-cap weighting ($\sum \text{MktCap}_i / \sum \text{Fundamental}_i$). `DJI` follows official price-weighted methodology ($\sum P_i / \sum \text{PerShareFundamental}_i$).
  - Default `Ex-Financials` cash-flow mode excludes SEC-identified banks/broker-dealers/insurers from PCF and FCF (while keeping them in PE/PS/PB), with one-click toggle to `All Constituents` mode.
  - Historical reconstructions can exhibit survivorship bias. They use current constituents with clickable SEC EDGAR CIK audit links for every constituent.

---

## CTA Positioning & CFTC Leveraged Funds Monitor (`/positioning`)

Tracks both **model-derived Systematic CTA Trend-Following Positioning** and **official weekly U.S. CFTC Leveraged Funds & Managed Money Net Positioning** across Equities, Rates, Commodities, and FX/Crypto:

- **Official U.S. CFTC Commitments of Traders (100% Regulatory Source)**:
  - Directly queries U.S. CFTC Public Reporting Socrata APIs with zero API key: **Traders in Financial Futures (TFF)** (`gpe5-46if` Futures Only & `yw9f-hn96` Combined) across 19 financial futures (`ES`, `NQ`, `RTY`, `YM`, `VX`, `ZN`, `ZT`, `ZF`, `ZB`, `UB`, `SR3`, `DXY`, `6E`, `6J`, `6B`, `6A`, `6C`, `6S`, `BTC`) for **Leveraged Funds**, **Asset Managers**, and **Dealers**. The **Disaggregated COT** (`72hh-3qpy` / `kh3c-gbw2`) across 5 commodities (`GC`, `SI`, `CL`, `HG`, `NG`) for **Managed Money (CTAs / Commodity Hedge Funds)**.
  - Computes **Net Contracts**, **WoW / 4W Changes**, **Net % of Open Interest**, **Estimated Net Notional ($B)** matched against Tuesday futures closes, **3-Year Rolling Z-Score & Deterministic Average-Rank Percentile**, **Aggregate US Equity Leveraged Funds Net Exposure ($B)**, and institutional basis-trade disclosures.
- **Systematic CTA Positioning Model + Institutional Cross-Checks**:
  - Transparently labeled **model-derived from current and historical Yahoo Finance futures prices** across 18 global futures + **US Equity Composite CTA (`50% ES + 25% NQ + 15% RTY + 10% YM`)**.
  - Multi-horizon EMA crossovers (**Fast 10/30** 25%, **Medium 20/60** 40%, **Slow 50/200** 35%) normalized by exact analytical random-walk crossover standard deviation and mapped via $\tanh$, scaled by hybrid fast/slow realized volatility targeting ($\sigma = \max(\text{EWMA}_{20}, \text{Std}_{60})\sqrt{252}$).
  - Solves exact **5-day convergence trigger pivot prices** and simulates **1-week 5-scenario CTA flows (`-2σ`, `-1σ`, `Flat`, `+1σ`, `+2σ`)**.
  - Cross-checked directly against **Simplify Managed Futures Strategy ETF (`CTA`)** official daily EOD futures holdings workbook (`simplify.us`) and 1-year empirical daily return correlations vs `DBMF`, `KMLM`, and `CTA`.
