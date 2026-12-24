# Market data and calculation methods

[Home](../README.md) · [Source map](architecture.md) · [API and operations](api.md)

**THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local BSM estimates. Demo values use synthetic inputs.

## 1. Data Normalization & Quote Filtering
The real feed uses **THETADATA FREE EOD · 1-DAY DELAYED**. Default filters follow.
- **Option Midpoint**: $\text{Mid} = \frac{\text{Bid} + \text{Ask}}{2}$ (strictly enforced $\text{Bid} \le \text{Mid} \le \text{Ask}$. Stale `close` is never substituted when `Bid = 0`).
- **Quote Quality Filter**: $\text{Ask} > 0$, $\text{Bid} \ge 0$, $\text{Ask} \ge \text{Bid}$, $\text{Mid} \ge \$0.10$, and relative spread $\frac{\text{Ask} - \text{Bid}}{\text{Mid}} \le 0.50$.

### Duplicate observations and historical chains

Within a symbol, valuation date and expiry, group quotes by strike and option side after identity, DTE, finite price, midpoint and spread checks. A lower relative spread wins. Break ties by actual bid/ask midpoint, local IV when available, bid and ask. Identical raw markets use the recorded research mid, then the higher reported volume and source identifiers. Count volume once per contract. A missing side has unavailable volume and an observed zero is retained.

Parity uses one candidate per side before the local IV exists. If a duplicate cannot be inverted under the provisional carry, remove that candidate and estimate again. The IV pass tries eligible candidates in order and retains a solvable quote. The research path keeps the original normalized mid and its precision. Strategy entries and direct portfolio marks use the full bid/ask midpoint. ATM uses the lower strike at equal forward distance and averages call and put IVs when both exist. A single valid side remains eligible. Research wings retain delta-space interpolation.

Merge compatible same-expiry fragments before selecting each direct quote. Conflicting pricing inputs make the slice unusable. The smile uses those winners and prefers the OTM side at each strike. A read can resolve contracts from retained quotes, but cannot recover discarded candidates or replace the original scalar ATM IV, 25Δ IVs, skew, IV90 or slope. See [cache handling](api.md#cache-handling-for-existing-snapshots).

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

Risk-free rate $r$ is sourced from official U.S. Treasury 1M Par Yields (divided unconditionally by 100 from percentage CSV values, with cross-year early-January walkback). Extreme carry above `FORWARD_CARRY_FALLBACK` in absolute value retains the warning `carry_clamped_fallback`. The snapshot is marked `missing_carry` and IV and Delta are N/A.

## 4. Numerical IV Inversion & 25Δ Selection
Solves $\text{BSM}(S, K, T, r, q, \sigma) = \text{Option Mid}$ via `scipy.optimize.brentq` after strict no-arbitrage bound verification (never returning synthetic `iv_min` at intrinsic boundaries).

$$
\Delta_{\text{Call}} = e^{-qT} N(d_1), \quad \Delta_{\text{Put}} = e^{-qT} [N(d_1) - 1]
$$

Bracketing strikes around $-0.25$ (Put) and $+0.25$ (Call) are linearly interpolated in delta space when bracket width $\Delta_2 - \Delta_1 \le 0.25$ (`MAX_DELTA_BRACKET_WIDTH`). Otherwise the nearest strike within $|\Delta - \Delta_{\text{target}}| \le 0.08$ (`MAX_DELTA_DISTANCE`) is used.

The parity settings are shared by refresh and cache verification. The defaults for `FORWARD_MAX_PAIRS`, `FORWARD_MAX_MONEYNESS`, `FORWARD_CARRY_WARNING` and `FORWARD_CARRY_FALLBACK` are 5, 0.15, 0.35 and 0.50 respectively. The last two apply to absolute annual carry. Failed parity returns null forward, carry and dispersion with zero samples. A single pair has null dispersion. Two or more pairs use population standard deviation. A fresh front without evidence is marked `missing_carry`. A failed far candidate is skipped within `TERM_MAX_CANDIDATES` and its warning is scoped to that date. If none qualifies, IV90 and the slope remain unavailable.

### Strategy sandbox and explicit scenarios

The six templates require individual, verifiable quotes. Each leg uses the snapshot symbol and date, the actual expiration, and its own validated chain rate, carry and forward. The same filters as the portfolio's direct quote path apply, including the restricted legacy sources described below. Original bid and ask determine entry even when the stored mid was rounded. The price solver, price bounds and calendar-days/365 convention are unchanged. Research 25Δ interpolation still supplies skew and scoring.

- Resolve duplicate quotes at a strike and side by relative spread, then mid, local IV and quote values. Recompute unrounded local BSM Delta. Choose minimum absolute distance to the configured target, then smaller relative spread and lower strike. `MAX_DELTA_DISTANCE` applies independently of research interpolation width. The condor uses `TARGET_PUT_WING_DELTA` and `TARGET_CALL_WING_DELTA` (defaults −0.10 and +0.10). ATM selection minimizes distance to the front forward.
- A put spread buys the ATM put and sells the lower-strike put. A backspread sells one ATM put and buys two lower-strike puts. The reversal sells the lower put and buys the higher call. A short strangle sells both. A condor adds two long outer wings and requires four increasing strikes.
- A calendar sells a front put and buys a later put at the same strike. The recorded dates must agree with any stated DTEs and the configured front and far windows. Among eligible pairs choose the common strike nearest the front forward, then the closest far target maturity, combined spread, strike and expiry. Each expiry requires a positive spot and forward, finite rate and carry, at least one eligible same-strike call/put pair, and |q + ln(F/S)/T − r| ≤ `CARRY_RATE_TOLERANCE`. Zero carry qualifies with evidence. Check both sides before selecting the puts. Reconstruct parity from original quotes, including for legacy chains without a stored count. Check unrounded mids and, for older cent-rounded research inputs, their recorded cent rounding. A verified far chain can establish missing summary data. An ATM IV summary alone cannot price the leg. These additional pair checks apply to strict calendars. A valid individual historical contract or one-sided put spread can still use its independent pricing inputs.
- Explicit user scenarios supply their own IV, strike, side, DTE and signed contract count. They use the snapshot spot, rate and carry. An explicit zero entry is valid. An omitted price uses the local BSM theoretical value. Missing template data never invokes this mode.
- Entry per share is the sum of signed quantity times entry. Debit is positive. Multiply by the contract multiplier for USD. Full-precision Greeks are aggregated before display rounding. Scenario and payoff prices use each leg's remaining days, local IV and carry. At the first expiry, a surviving calendar leg retains time value. A midpoint is a reference price and does not guarantee execution.

#### Payoff range and numerical limits

At the first expiry use the original 81 prices across ±35% of spot (grid floor $0.01), plus spot, both boundaries, in-range strikes, roots and detected extrema. Keep unrounded price coordinates. For a single expiry, with multiplier M, signed quantity n, premium p per share and e equal to +1 for calls or −1 for puts, P(S) = M × Σ n × [max(e × (S − K), 0) − p]. Between consecutive endpoints a and b the root is a − P(a) × (b − a) / (P(b) − P(a)), equivalently anchored at the nearer endpoint. Include exact endpoint and kink zeros. Report a continuous zero interval once by its boundaries, including a fully offset strategy.

With different expirations, surviving legs retain BSM value at their remaining calendar days / 365, rate, carry and IV. Split at strikes and grid points, refine intervals for midpoint deviation over $0.01 or a turning Delta, up to ten levels, and bracket stationary points and sign changes with Brent's method (absolute price tolerance 1e−10). Treat |P| ≤ 1e−8 USD as numerical zero. This bounded approximation can miss extremely narrow or multiple stationary points between samples. The extrema apply only to this displayed range. Losses outside the range can be larger or unlimited. The holding-day curve, shock matrix and current Greeks retain their own horizons.

### Session volatility and VRP

Dashboard, ticker history, backtests, peer comparison and SPY in the three pillars share the same US equity calendar. For each ticker keep the final observation per date through D. Ignore closed days. Missing sessions or missing, nonfinite or nonpositive prices restart the price window. A failed option chain retains a valid price for later returns and cannot supply that day's IV signal. Warm-up rows stay outside the visible window and cannot create trades. The three pillars stop at the session before the evaluation date. The next-session entry convention below is unchanged.

HV20 uses 15–20 consecutive daily log returns and HV30 uses 22–30. Both use sample standard deviation times √252, rounded to six decimals. With positive ATM IV and positive HV20, VRP is 100 × (ATM IV − HV20) volatility points, rounded to two decimals. IV/RV is ATM IV divided by HV20, rounded to three. Equality gives zero VRP. A zero denominator leaves both derived metrics unavailable.

### Risk-neutral tail probabilities

Use at least five distinct verified strikes from the primary expiry. Work in x = K/S and m = ln(x), with T = DTE/365. A shape-preserving cubic Hermite interpolator (PCHIP) fits local IV σ(m) at observed nodes. Its local slope enters the digital price. In each wing, extend the boundary value by the boundary slope times w tanh((m − m_edge)/w), where `TAIL_LOG_WING_EXTENSION` defaults to w = 0.08. This tapers the slope continuously. Wing extrapolation remains a model assumption.

Differentiating the normalized BSM call gives the Breeden–Litzenberger cumulative probability
`F(x) = 1 + exp(rT) d(C/S)/dx = Φ(−d₂) + φ(d₂) √T dσ/dm`, with `d₂ = ((r − q − σ²/2)T − m)/(σ√T)`.
Evaluate F at 0.80 and 0.90 and 1 − F at 1.10 and 1.20. Report percentages to two decimals. A chart bin is the probability fraction F(x + 0.005) − F(x − 0.005). The left and right outside masses are F(first) and 1 − F(last), each counted once.

The audit includes the smile knots, bin edges, target boundaries and a normalized grid. A nonpositive fitted IV, anomalous probability mass or material decrease of F produces an unavailable result with a diagnostic. Only roundoff up to `TAIL_MASS_TOLERANCE` (default 1e−8 probability mass) is corrected. This sampled check cannot prove global convexity. Flat-IV regression tests allow 0.05 percentage points versus independent normal probabilities and 0.01 points of variation across proportional price scales.

### ETF correlation proxy

For N ≥ 3 positive finite member IVs, use the selected equal-weight basket and a common pairwise correlation. Selected constituents and weights may differ from actual ETF holdings. Using decimal IVs, compute
`ρ = (N² σ_ETF² − Σσᵢ²) / ((Σσᵢ)² − Σσᵢ²)`.
The equicorrelation matrix is positive semidefinite for −1/(N−1) ≤ ρ ≤ 1. Test the raw value first, allowing 1e−12 in decimal correlation units for floating-point boundary error. Keep negative and zero estimates. Preserve a finite infeasible value for diagnostics only. Independent dispersion remains the median member IV minus ETF IV, in volatility points.

The lookback includes today. For at least five valid estimates including today, the historical percentile is 100 × count strictly below today's unrounded estimate / (valid count − 1). Equal estimates share the same lower rank. Missing and infeasible estimates leave gaps. This statistic is separate from cross-sectional skew scoring.

## 5. Raw Skew, 52W Min-Max Rank & Cross-Sectional Percentile

In decimal units, raw put skew equals 25Δ put IV minus 25Δ call IV. Multiply the difference by 100 for volatility points.


$$
\text{Raw Put Skew (vol)} = (\text{Put}_{25\Delta}\text{ IV} - \text{Call}_{25\Delta}\text{ IV}) \times 100
$$

- **52-week mode** (`SKEW_SCORE_METHOD=52w_rank`, the default) uses the ticker's min–max rank on a 0–100 scale. For each valuation date D the historical window runs from D minus 365 calendar days through D. The default minimum is 60 observations (`MIN_HISTORY_FOR_ROLLING_52W`). Absolute skew above `SKEW_HISTORY_LIMIT_VOL` (default 60 vol points) is excluded from the historical bounds. Cold starts use the configured ticker range with `SKEW_BASELINE_PADDING_VOL` (default 0.5 vol points) beyond an out-of-range observation. If both the history and baseline are unavailable, the rank is N/A.
- **Cross-sectional mode** (`SKEW_SCORE_METHOD=cross_sectional_percentile`) uses the average rank of tied observations across all valid, non-demo raw skews on D. The percentile is 100 × (average rank − 1) / (count − 1). A single observation scores 50. Symbol and sector filters apply after ranking.
- Dashboard, history, CSV, classification, trajectories, comparison and backtests derive scores from the underlying snapshots. The saved `skew_score` and classification columns are write-time diagnostics. Switching methods or thresholds requires no database rewrite, market refresh or network access. Earlier dates cannot use later observations. A 1- or 5-session change requires a score on that exact earlier session.
- `skew_score_method` selects which of `cross_sectional_percentile` and `skew_rank_52w` supplies `skew_score`. The range source is `db_rolling_52w` or `config_baseline`. The legacy `historical_percentile_1y` field only reports an empirical min–max rank. Runtime saves atomically replace `config/thresholds.local.json` before publishing the change. An explicit environment or `.env` setting takes precedence on restart.

### Ticker IV Rank and historical replay

For each symbol and valuation date D, take the final observation per date in **[D − 365 calendar days, D]**. The incoming version replaces an earlier same-day value before counting. D counts once. Only valid, finite local ATM IV values within the inclusive decimal range `IV_HISTORY_MIN` to `IV_HISTORY_MAX` (defaults 0.01 to 5.0) qualify. Missing skew does not disqualify IV. Demo snapshots are scored separately in memory. The BSM inversion bounds and the prior-only breadth window have their own rules.

- At `MIN_HISTORY_FOR_ROLLING_52W` observations (default 60), use the observed minimum L and maximum H with `range_source=db_rolling_52w`. Compute 100 × (IV − L) / (H − L), clamp to [0, 100] and round to one decimal. Equal extrema score 50. Keep full precision for the calculation and report bounds to four decimals. A valid minimum can score zero.
- Below the minimum, use the symbol's finite positive ordered range in `config/iv_ranges.json` with `range_source=config_baseline`. Outside that range, replace only the breached bound with IV times 0.95 or 1.05, rounded to four decimals (default `IV_BASELINE_PADDING=0.05`). Missing or unusable baselines give null scores and bounds with `insufficient_history_for_iv_rank`. A missing or invalid IV on an otherwise valid snapshot gives `invalid_atm_iv`. A missing score cannot establish a joint regime.
- The shared projection reads scalar inputs in a batch and advances independent windows by date. It supplies both backtests, the dashboard, ticker views, portfolio, CSV, alerts and cross-asset analytics. Each 1- or 5-session comparison uses that exact session's own window. A transition at the beginning of a short backtest can use the prior session for classification without adding earlier trades. A gap prevents the comparison. Nonfinite ATM IV and skew inputs are unavailable in JSON and CSV. The data-health table's rolling readiness count remains a skew coverage measure.
- Stored IV Rank, bounds and classifications are diagnostics. Normal reads never rewrite them. A correction on C can change the rolling inputs from C through C + 365 calendar days, including a switch to or from a baseline. Later changes and trades that rely on those scores can change too. Earlier ranks cannot use the correction. This replays the current version of observations and settings by valuation date. The database does not archive when each revision was received. No extra schema migration, download or offline rescore is needed for either options fix.

> **American Option Approximation Caveat**: US equities and ETFs have American-style exercise. European BSM with put-call parity carry is an industry-standard local approximation. 25Δ OTM wings minimize early-exercise distortion.

### Known limitations · American early exercise

Run `python -m app.scripts.diagnose_american_bias --steps 512` from backend. The default comes from `AMERICAN_BIAS_CRR_STEPS`. This offline experiment uses synthetic spot 100, continuous annual r and q, flat σ and calendar days/365. Each strike is fixed by European BSM spot Delta −0.25 or +0.25 at the known inputs. The diagnostic isolates the model mismatch at those strikes. Actual quote filters, wing reselection, dividends paid on specific dates, borrow jumps and execution costs are outside the experiment.

The Cox–Ross–Rubinstein tree uses $u=\exp(\sigma\sqrt{\Delta t})$, $d=1/u$ and $p=(\exp((r-q)\Delta t)-d)/(u-d)$. Discount continuation at r. At each American node choose the greater of intrinsic and continuation. Let A and E denote the matched American and European trees and B the analytic BSM price.

All IV errors are **vol points**, calculated as 100 times local BSM IV minus 100 times input σ. P and C denote put and call. Direct uses A at true q and includes lattice error. Exercise uses B + (A − E) at true q to isolate the premium. Inferred uses that same adjusted price with parity-estimated carry. Δq is 10,000 times estimated minus input carry, in basis points. The unchanged parity estimator receives American prices at K/S = 0.90, 0.95, 1, 1.05, 1.10. The script also prints the put and call premia per share for each strike. Failed inversions remain N/A.

| r | q | σ | DTE | Put K | Call K | Direct P | Direct C | Exercise P | Exercise C | Δq bp | Inferred P | Inferred C |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0% | 0% | 20% | 30 | 96.36 | 104.11 | +0.0053 | -0.0080 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 0% | 0% | 20% | 90 | 93.98 | 107.46 | -0.0061 | +0.0005 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 0% | 0% | 50% | 30 | 91.72 | 111.29 | +0.0017 | +0.0191 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 0% | 0% | 50% | 90 | 87.23 | 121.93 | +0.0069 | -0.0232 | +0.0000 | +0.0000 | +0.0000 | +0.0000 | +0.0000 |
| 5% | 0% | 20% | 30 | 96.76 | 104.54 | +0.1180 | +0.0020 | +0.1091 | +0.0000 | +37.1980 | +0.0250 | +0.0838 |
| 5% | 0% | 20% | 90 | 95.15 | 108.79 | +0.2527 | +0.0059 | +0.2456 | +0.0000 | +43.1500 | +0.0760 | +0.1684 |
| 5% | 0% | 50% | 30 | 92.10 | 111.75 | +0.1171 | +0.0057 | +0.0952 | +0.0000 | +32.6003 | +0.0216 | +0.0735 |
| 5% | 0% | 50% | 90 | 88.31 | 123.44 | +0.2395 | +0.0160 | +0.2220 | +0.0000 | +39.4272 | +0.0676 | +0.1539 |
| 2% | 8% | 20% | 30 | 95.92 | 103.57 | +0.0013 | +0.1290 | +0.0000 | +0.1341 | -47.9931 | +0.1084 | +0.0251 |
| 2% | 8% | 20% | 90 | 92.75 | 105.71 | +0.0065 | +0.2991 | +0.0000 | +0.2925 | -57.0303 | +0.2244 | +0.0657 |
| 2% | 8% | 50% | 30 | 91.34 | 110.66 | -0.0034 | +0.0793 | +0.0000 | +0.1063 | -43.5754 | +0.0985 | +0.0076 |
| 2% | 8% | 50% | 90 | 86.28 | 119.68 | +0.0112 | +0.2197 | +0.0000 | +0.2189 | -55.3488 | +0.2180 | +0.0000 |

At r = 5%, q = 0%, σ = 20% and 30 days, the put exercise premium adds 0.1091 vol points with known q. Using the biased carry (+37.1980 bp) changes the put and call errors to +0.0250 and +0.0838 vol points. The apparent skew distortion can therefore reverse sign. With r = 2%, q = 8%, σ = 20% and 90 days, inferred carry is lower by 57.0303 bp. In the twelve printed scenarios, doubling to 1,024 steps changed the rounded exercise errors by at most 0.0031 vol points and Δq by at most 0.3933 bp. The results describe these synthetic scenarios only. Production pricing uses no correction factor.

### Market Fear Breadth and the three pillars

Historical risk has its own policy. For each configured symbol and metric, take finite valid non-demo equity sessions in [D−365 days, D), requiring 60 prior observations by default. Exclude extreme skew outside `SKEW_HISTORY_LIMIT_VOL` and nonpositive IV. The empirical percentile is 100 × (number lower + half the number equal) / n. A constant history at the current value scores 50. The separate rolling min–max statistic clamps to [0,100]. Sample Z uses the prior mean and sample standard deviation. Robust Z uses the median and 1.4826 × MAD. Zero dispersion gives unavailable Z.

Market and sector percentages divide the number meeting the threshold by the eligible count for that metric, independently for skew, IV, Z, robust Z and valid 30D/90D backwardation. The default minimum coverage is 50% of the current universe or sector. An inadequate sample yields null. Medians of observed raw skew and historical percentiles remain descriptive. Current membership is held fixed per request, so changing membership can change historical results. No cold-start baseline or selected ticker score enters these measures.

The options pillar requires both historical high-skew and high-IV breadth. Credit requires the observed Big Tech median and CDX IG. Liquidity requires a composite of at least two scored dimensions, with frequency-specific expiry for inputs. A fresh breach warns independently. Normal additionally requires sufficient coverage of all required metrics. SPY, VRP, CDX HY, net liquidity and MOVE provide context only. Coverage averages the component fractions within each pillar, then the three pillars. Credit uses observed issuer coverage and index availability. Liquidity uses scored dimensions divided by configured dimensions. Stale or absent observations contribute no coverage. Confidence describes input quality, not a calibrated probability.

The macro clock evaluates on the requested date (default Eastern today). Delayed options stop at the preceding equity session. Credit and liquidity use dates no later than the evaluation date. Macro series can contain subsequent revisions and mixed publication lags. A lag correlation is descriptive and cannot establish tradeable prediction.

<a id="five-pillar-command-center"></a>

### Five-domain market status

The overview at `/` reads `GET /api/overview/command-center`. The options workspace at `/options` retains its pricing, skew and rank definitions. Liquidity, options and credit reuse the assessment just described. Two additional pillars use calendar-day ages. Defaults can be overridden in the environment using [the settings file](../.env.example).

| Required input | Freshness and coverage defaults | Stress threshold |
|---|---|---|
| SPX, NDX and DJI | Latest weekly point per index, five years, point-in-time, excluding financials. At most 10 days old. Require current trailing P/E, its rank, FCF yield, 52 P/E observations and 70% constituent coverage using the lesser of the P/E and FCF counts. | Any P/E percentile ≥90. A low reading ≤10 is informational. |
| US equity CTA | Latest daily composite, at most 5 days old. Require its model regime and same-date positions for at least 75% of ES, NQ, RTY and YM. | Absolute exposure ≥70%. |
| CFTC equity leveraged funds | Futures-only dashboard, 730-day display window, at most 12 days old. The 3Y rank uses the underlying 156-week history. Require a complete latest four-contract weekly net USD exposure and a computable rank. | Percentile ≤15 or ≥85. |

Ages use `VALUATION_STALE_DAYS`, `POSITIONING_CTA_STALE_DAYS` and `POSITIONING_CFTC_STALE_DAYS`. The limits above use `PILLAR_VALUATION_MIN_WEEKS`, `PILLAR_VALUATION_MIN_COVERAGE`, `PILLAR_PE_HIGH/LOW`, `PILLAR_CTA_MIN_COVERAGE`, `PILLAR_CTA_ABS_HIGH` and `PILLAR_CFTC_LOW/HIGH`. Incomplete CFTC weeks retain missing symbols and null aggregate exposure and rank. No previous week fills a gap. CTA contract and individual CFTC alerts supplement the radar independently of the composite clock.

Pillar states are `normal`, `stressed`, `stale`, `insufficient_data` and `unavailable`. A fresh breach can warn under thin coverage. Only normal or stressed pillars count as valid. A stressed pillar can also contain an expired input. Within each new pillar take the arithmetic mean of component coverage fractions, then average all five pillars equally. Stale and absent inputs contribute zero coverage. Incomplete inputs force low confidence. Complete assessments reach high confidence at `PILLAR_HIGH_COVERAGE`, otherwise medium. Only five complete normal pillars yield `broad_risk_on`. Breaches produce `partial_stress`, `stress` or `systemic_stress` (all five). Without a breach, incomplete inputs yield `insufficient_data` or `unavailable`.

Rank eligible signals by severity, then descending deviation and stable ID. The equity–credit window applies to same-date observations. Leading stress uses the existing divergence classifier. Absolute divergence Z ≥2 and liquidity stress are critical. Merton residual magnitude ≥25 bp, high option scores, positive 30D minus 90D IV slope, absolute VRP ≥10 vol points, liquidity caution, high valuation and crowded positions generate warnings. Low option and valuation ranks and 5-day pivot proximity within 2.5% are informational. Rank distances use absolute distance from 50 divided by 50. Other distances use the magnitude relative to the relevant threshold, a 5 vol point term scale, the liquidity stress score divided by 100, or one minus relative pivot distance. These sorting values have no probability interpretation.

The market snapshot uses the latest delayed options session and the same equal-weight SPY basket proxy as the correlation and dispersion view. The 30D label denotes the target tenor under the configured expiry method. Portfolio risk in Extended Tools requires complete marks per metric in strict mode. The local macro calendar includes rule-based schedule dates that may move. Verify dates before relying on them.

### Daily repo source and replay

For each observation date, choose finite NY Fed SRF usage, including zero, then finite FRED RPONTSYD for that date. RRPONTSYD is a separate reverse repo series. Preserve the source date, source ID and fallback flag. Look back from each score date only within the existing frequency-specific stale limits. Both backtests and the three pillars bound macro inputs by the inclusive evaluation date before derivation and retain earlier warm-up rows. A later observation cannot change an earlier score. A correction to the same date can change it because SQLite replaces the observation keyed by series and date. Its `updated_at` records a local write. Historical publication timestamps and previous vintages are unavailable.

## 6. Backtest execution and return accounting

- **THETADATA FREE EOD · 1-DAY DELAYED** signals dated T enter at the next US equity session's EOD underlying mark. Exit occurs exactly h trading sessions after entry. The mark uses the recorded underlying midpoint or flagged closing-price fallback. Weekends and market holidays never consume a session. A rejected option chain can still provide a usable underlying mark. It cannot generate a signal or contribute an IV or skew change.
- An entry requires an available mark on the prescribed day. A completed trade requires every mark through exit. Missing prices never roll to a later observation. Transitions require the immediately preceding session. Cooldown counts sessions between entries per ticker and, for regime studies, per regime. The decision is independent of future marks. Regime drawdowns measure declines from the running peak within each window.
- Custom trade statistics use signed simple entry-to-exit returns for complete trades. Profit factor is N/A without a gross loss. The separate portfolio index starts at 100 at first entry. Each session it compounds the equal-weight average of open lots' daily returns, including overlapping lots of the same ticker. Short exposure reverses the daily return. Cash earns zero. Unfinished trades contribute through the last available session.
- The daily Sharpe estimate uses the sample standard deviation, zero cash rate and a square-root-of-252 multiplier. It requires at least five daily returns and nonzero volatility. A missing held mark stops the curve before the gap and leaves full-period Sharpe and drawdown unavailable. The API reports the gap date and skipped counts. All returns are hypothetical, before costs, slippage and borrowing. Optional macro filters use recorded observation dates and may include subsequent revisions.

### Portfolio valuation and missing observations

`GET /api/portfolio/risk?hedge_benchmark=SPY` uses the latest non-demo EOD date, including a day with no valid option chains. Stocks require a positive underlying mark. Options require an unexpired contract, a usable IV, an observed rate and a valid carry estimate. On or after expiry the model cannot infer settlement. It reports `expired` and leaves the mark unavailable. Each standard contract uses 100 shares. Quotes and local estimates share the same snapshot, interest rate, parity forward, expiry and carry.

The primary source is a nonempty matching `chains_v2` slice. A missing, empty, unreadable or other-expiry cache permits fallback for the snapshot's primary expiry only. The fallback retains the original same-side `source_contracts` in the put and call summaries. The known 10, 15, 25, 35 and 45 delta wing buckets store individual contracts at legacy display precision. They qualify only with matching option side, delta sign and usable two-sided prices. An original contract takes precedence over its rounded wing copy at the same strike and side.

A legacy `atm` point may contain the average of a call and put. Its individual quotes cannot be recovered from that average. The Call label, a narrow spread, a solvable IV or `full_chain_smile` describes the display and cannot establish a tradeable quote. ATM display points, reconstructed anchors and unknown buckets stay out of the pricing inputs, including the smile nodes used for the ticker's risk-neutral tail estimate. Independent calls and puts at the same strike remain eligible. Charts retain the original display data.

1. A filtered bid/ask pair for the exact symbol, date, expiry, strike and side supplies the midpoint. The model inverts this mid for Greeks, reusing a stored local IV only within the repricing tolerance. Reject crossed markets, invalid spreads, nonfinite values, intrinsic boundaries and prices outside discounted BSM bounds. Duplicate quotes favor tighter spreads.
2. For a missing contract, choose the OTM side at duplicate strikes, then the tighter spread. Interpolate IV linearly at log-forward moneyness `k = ln(K/F)` inside the observed strike range. Require three strikes by default. Test candidate and nearby call prices for discounted vertical bounds and convexity.
3. Between expiries, interpolate log forwards, derive target carry from that forward, and evaluate both smiles at the same k. With time weight α, interpolate total variance as `w = (1−α) σ₁²T₁ + α σ₂²T₂`. Return `sqrt(w/T)` only for nondecreasing total variance. Do not extrapolate. These local tests cannot guarantee a globally arbitrage-free surface.
4. Only `market_quote` supplies target bid and ask. Both interpolation methods are medium-confidence local estimates. If neither is supported, strict mode reports N/A with `no_verified_quote_or_surface` for an attempted valuation. Non-strict mode permits a low-confidence `local_bsm_atm_proxy` with a valid snapshot, observed rate, usable carry and positive local snapshot ATM IV. The hedge still requires an actual benchmark put and its own IV. Stock-only exposure retains ATM IV for VaR.

- Responses include per-position warnings, sample counts, valuation method, coverage counts and reasons for unavailable hedges. Any unknown component makes its dependent portfolio sum `null` (N/A). Empty exposure, an observed zero rate, offsetting positions and stock-only Gamma, Vega and Theta remain measurable zeros.
- Beta uses sample covariance with the selected SPY or QQQ benchmark divided by benchmark variance. Returns use consecutive US trading sessions and are matched by end date. Defaults are a 120-calendar-day lookback and 11 shared returns. Missing samples or zero variance prevent estimation.
- Signed delta-dollar exposure times the position IV times √(30/365) is aggregated by symbol. Multiple nonzero exposures use one common panel of standardized daily log returns for the sample correlation estimate. The 95% implied VaR is 1.6449 times portfolio standard deviation. Missing correlations leave it unavailable. No correlation estimate is needed for one nonzero exposure. This delta-normal approximation freezes IV and ignores convexity, jumps, early exercise, changing volatility, expiration within the horizon and stressed correlations.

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
- The causal resolver uses the median of direct 5Y prints on the public tape date or the most recent earlier direct day within `CDS_ANCHOR_MAX_AGE_DAYS` (14 calendar days). The database stores this value separately from the final mixed median. Only new trades qualify. A known later dissemination date prevents earlier inclusion. Daily files generally lack a complete publication vintage, so the file date is the daily availability assumption.
- Unsigned upfront payments are inverted for both signs. A sole feasible solution or the unique closest candidate to a valid anchor can be used. Otherwise the ambiguous trade stays unavailable with both candidates and the reason. A day can still contain other usable trades. No issuer prior or two-sided reconstruction is used. Secondary tenors may reference the same day's resolved 5Y print.
- Incremental sync revisits recent and missing dates. Backfilled anchors replay stored affected tapes within the age limit. A full fetch uses `--force`. Rate fallback on implied spreads and off-tenor observations are low confidence. Strict studies exclude low confidence and use distinct same-date CDS/put and CDS/ATM pairs. Display-only carry expires after the configured CDS stale limit. Lead-lag offsets follow the complete equity session grid and report actual pairs at each lag.
- **Zero-Fabrication & Staleness Transparency**: Issuers without active 5Y single-name CDS liquidity (`NBIS`, `IREN`, `APLD`) are shown strictly as `N/A`. Sparse issuers with no print within `CDS_STALE_THRESHOLD_DAYS` (default 7 days) display `STALE` badges and are excluded from fresh Big Tech median calculations even if no fresh print remains.

---

## US Major Index Valuation Trends (`/valuation`)

Supports up to 10 years of weekly **PE (TTM)**, **PS (TTM)**, **PB (MRQ)**, **PCF (TTM)**, **P/FCF (TTM)**, **FCF Yield (%)**, and **Aggregate TTM FCF / OCF / CapEx ($B)** for **Nasdaq 100 (`NDX`)**, **S&P 500 (`SPX`)**, and **Dow Jones 30 (`DJI`)**.

- **Authoritative Sources**: U.S. SEC EDGAR Official XBRL CompanyFacts (`10-K`/`10-Q`/`20-F`/`40-F`, supporting both `us-gaap` and `ifrs-full` taxonomies), State Street SPDR daily holdings (`SPY`, `DIA`), BlackRock iShares daily holdings (`XQQ`), and Yahoo Finance weekly market closes, stock split events, benchmark levels (`^NDX`/`^GSPC`/`^DJI`), and FX conversion pairs (`EURUSD`/`GBPUSD`/`CADUSD`/`CNYUSD`).
- **Accounting and weighting**:
  - Seamless period-level XBRL tag stitching with exact YTD-to-TTM identity ($\text{TTM}(Q_k, \text{FY}_y) = \text{YTD}(Q_k, \text{FY}_y) + \text{Annual}(\text{FY}_{y-1}) - \text{YTD}(Q_k, \text{FY}_{y-1})$) and 4-quarter fallback.
  - Group multiple share classes by SEC CIK. Align reported shares to the price date only for effective splits. Reverse subsequent split adjustments solely to restore the nominal basis of adjusted source closes. For each disclosure day use the newest reported share period and compare with the prior split-aligned median by period. A change beyond `VALUATION_SHARE_MAX_FACTOR` (12×) needs confirmation from another filing on a later date for a later period within `VALUATION_SHARE_CONFIRM_FACTOR` (2×) of the candidate. If share tags within a filing disagree, prefer a compatible tag within the confirmation factor of the prior median. Two interim weighted-average counts alone cannot confirm a scale break. The new scale applies only from confirmation. Repeated tags and comparatives cannot confirm it. No counts are rescaled by inference. No current ETF weight or inferred ADR ratio enters historical market capitalization. Foreign and multiple-class share bases remain unverified. FX uses a prior or same-period-end quote within 45 days. Missing FX excludes the affected value.
  - The default `point_in_time` view replays releases of annual, interim, amendment and comparative facts from [SEC CompanyFacts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). With a timestamp use the Eastern [exchange close](https://www.nyse.com/markets/hours-calendars) including scheduled early closes. Later, non-session or date-only filings first enter on the next session. Missing or invalid disclosure dates are excluded. The latest version within the newest known period wins. Duration combinations require matching currency, contiguous periods and publication of every input. FCF requires OCF and CapEx from the same period, including explicit zero CapEx. Midweek partial bars are excluded from the weekly grid.
  - `restated` projects the latest financial revisions back to period end with the same share availability rules. Use this mode for retrospective accounting only. Both modes hold current constituents fixed, creating survivorship bias. Current vendor prices, corporate actions, FX and classifications are not vintage archives.
  - `NDX` & `SPX` use aggregate market-cap weighting ($\sum \text{MktCap}_i / \sum \text{Fundamental}_i$). `DJI` follows official price-weighted methodology ($\sum P_i / \sum \text{PerShareFundamental}_i$).
  - Default `Ex-Financials` cash-flow mode excludes SEC-identified banks/broker-dealers/insurers from PCF and FCF (while keeping them in PE/PS/PB), with one-click toggle to `All Constituents` mode.
  - Historical reconstructions can exhibit survivorship bias. They use current constituents with clickable SEC EDGAR CIK audit links for every constituent.

---

## CTA Positioning & CFTC Leveraged Funds Monitor (`/positioning`)

Tracks both **model-derived Systematic CTA Trend-Following Positioning** and **official weekly U.S. CFTC Leveraged Funds & Managed Money Net Positioning** across Equities, Rates, Commodities, and FX/Crypto:

- **Official U.S. CFTC Commitments of Traders (100% Regulatory Source)**:
  - Directly queries U.S. CFTC Public Reporting Socrata APIs with zero API key: **Traders in Financial Futures (TFF)** (`gpe5-46if` Futures Only & `yw9f-hn96` Combined) across 19 financial futures (`ES`, `NQ`, `RTY`, `YM`, `VX`, `ZN`, `ZT`, `ZF`, `ZB`, `UB`, `SR3`, `DXY`, `6E`, `6J`, `6B`, `6A`, `6C`, `6S`, `BTC`) for **Leveraged Funds**, **Asset Managers**, and **Dealers**. The **Disaggregated COT** (`72hh-3qpy` / `kh3c-gbw2`) across 5 commodities (`GC`, `SI`, `CL`, `HG`, `NG`) for **Managed Money (CTAs / Commodity Hedge Funds)**.
  - Computes **Net Contracts**, **WoW / 4W Changes**, **Net % of Open Interest**, **Estimated Net Notional ($B)** matched against Tuesday futures closes, **3-Year Rolling Z-Score & Deterministic Average-Rank Percentile**, **Aggregate US Equity Leveraged Funds Net Exposure ($B)**, and institutional basis-trade disclosures.
  - Group ES, NQ, RTY and YM by identical report mode and date. Keep partial weeks and per-symbol detail. Each participant total needs all four finite notionals. Asset managers and dealers independently require positive contract multipliers and matched prices. VX is excluded. Offset positions can sum to zero. Compare only with a complete report exactly seven days earlier. Missing current exposure suppresses its rank, Z, crowding and direction. Aggregate statistics use at least ten complete reports in the latest 156 weeks.
  - For individual contracts, select the most recent 52 or 156 weeks by report date before filtering. The current observation determines a single unit for both windows. Use net %OI in percentage points, recovering missing values as 100 × net contracts / positive same-week open interest. If today's percentage cannot be recovered, use net contract counts throughout both windows when the latest count is finite. Otherwise return unavailable statistics. Never borrow earlier weeks to fill gaps. Percentiles require two values and use 100 × (average rank − 1) / (n − 1). Sample Z requires ten observations and nonzero sample standard deviation.
- **Systematic CTA Positioning Model + Institutional Cross-Checks**:
  - Transparently labeled **model-derived from current and historical Yahoo Finance futures prices** across 18 global futures + **US Equity Composite CTA (`50% ES + 25% NQ + 15% RTY + 10% YM`)**.
  - Multi-horizon EMA crossovers (**Fast 10/30** 25%, **Medium 20/60** 40%, **Slow 50/200** 35%) normalized by exact analytical random-walk crossover standard deviation and mapped via $\tanh$, scaled by hybrid fast/slow realized volatility targeting ($\sigma = \max(\text{EWMA}_{20}, \text{Std}_{60})\sqrt{252}$).
  - Solves exact **5-day convergence trigger pivot prices** and simulates **1-week 5-scenario CTA flows (`-2σ`, `-1σ`, `Flat`, `+1σ`, `+2σ`)**.
  - Cross-checked directly against **Simplify Managed Futures Strategy ETF (`CTA`)** official daily EOD futures holdings workbook (`simplify.us`) and 1-year empirical daily return correlations vs `DBMF`, `KMLM`, and `CTA`.

### Rate units and observation dates

After Treasury, select the latest SOFR publication on or before valuation. Divide percent reports by 100 unconditionally, pass explicit decimal input through, and reject nonfinite or out-of-range values. DTCC SDR Fixed rate-Leg 1 is a decimal. Out-of-band coupons retain the entity standard under the SNAC guard.

### Optional constant maturity at fixed delta

`CONSTANT_MATURITY_ENABLED=false` preserves Friday-prioritized single-expiry research. When enabled, the target defaults to `TARGET_DTE`. Within the inclusive `MIN_DTE` to `MAX_DTE` window, choose the latest expiry at or below the target and the earliest at or above it. A listed target alone has weight 1. For each real expiry independently filter and deduplicate NBBO, estimate parity F and q, invert local BSM IVs, compute Delta, then apply the existing ATM and ±25Δ selection rules. A missing bracket or failed endpoint returns N/A with `constant_maturity_unavailable`. There is no single-expiry fallback.

For ATM, 25Δ put and 25Δ call separately, use calendar years on ACT/365. Let $T_1 \le T_* \le T_2$ and $w_i = \sigma_i^2 T_i$. For distinct dates,

$$\alpha = \frac{T_* - T_1}{T_2 - T_1},\quad w_* = w_1 + (w_2-w_1)\alpha,\quad \sigma_* = \sqrt{w_*/T_*}.$$

The common year divisor cancels in the implementation. The two time weights are $1-\alpha$ and $\alpha$. An inversion $w_2 < w_1$ or nonpositive target variance invalidates that metric with `calendar_variance_inversion`. Subtract the resulting call IV from the put IV for raw skew and multiply by 100 for vol points. No target strike, forward, q or tradable quote is inferred. Analyses requiring those inputs use verified actual expiries or remain unavailable.

Each symbol's inclusive 365-day window is partitioned by `term_method`. A mixed window suppresses both historical ranks with `mixed_term_methods`, preserving the existing daily cross-sectional percentile. Constant maturity requires the configured minimum same-method history and cannot use the old single-expiry configured ranges.

A thrown five-year Treasury lookup error leaves the CDS rate and rate-dependent valuations unavailable. Direct spreads do not require that rate. This changes failure handling only.
