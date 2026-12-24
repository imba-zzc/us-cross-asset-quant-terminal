# Changelog

## Unreleased

- Rename the dashboard to US Cross-Asset Market Monitor. Overview combines five market summaries, daily movers, snapshots, calendar and data coverage. Cross-Asset groups backtests and portfolio risk under Extended Tools. The strategy sandbox stays collapsed in Options details. Existing routes, data directories and export filenames remain compatible.

- Quantify 25Δ local IV and parity carry biases from early exercise with an offline, configurable CRR diagnostic.

- Split the liquidity calculations, readings and ticker drawer into smaller components. Full offline snapshots preserve existing output.

- Lock backend, desktop and MCP test dependencies and run Ruff, Next lint and component regressions in CI.

- Classify provider and worker exceptions, suppress vendor text and query strings, and keep failed counts, stale checks and rate-dependent CDS calculations unavailable.

- Add opt-in constant-maturity total variance, audited per-expiry inputs, bilingual details and isolated rank histories. Back up SQLite before the additive schema upgrade.

- Keep failed parity and single-pair dispersion null. Provide an opt-in, idempotent repair for legacy parity failures.

- Normalize dated SOFR using an explicit unit and bounds to preserve low rates. Read SDR fixed coupons as decimals.

- Resolve NY Fed and FRED repo observations per date. Bound macro inputs before both backtests and the three-pillar calculation.
- Keep incomplete CFTC weeks, expose missing futures per participant and require complete adjacent reports for weekly changes.
- Use a single CFTC statistical unit per report across date-bounded windows and report valid sample counts.
- Select eligible duplicates consistently across parity, research, smile, valuation and strategy paths. Count volume once.
- Keep parity evidence per expiry. Reject unsupported calendars and try the next eligible far expiry on refresh.
- Preserve payoff kinks, all in-range roots, zero intervals and displayed-range extrema. Use proportional price coordinates.

- Select each sandbox leg from validated individual contract quotes. Keep fractional cents and aggregate Greeks at full precision. Research skew and IV Rank are unchanged.
- Require matching expiries and a common strike for calendars. Return structured pricing failures, label user assumptions, and clear stale results on selection changes.
- Share session-aware HV and VRP across five views. Keep valid underlying marks when the option chain fails and break the comparison chart at gaps.
- Compute scale-independent risk-neutral tails from the local smile slope and report invalid probability mass or non-convexity.
- Show feasible negative and zero ETF correlation proxies. Keep infeasible values for diagnosis and exclude them from historical percentiles.

See [methods](docs/methodology.md#strategy-sandbox-and-explicit-scenarios) and [API changes](docs/api.md#strategy-and-volatility-responses). For the optional constant-maturity columns see the [upgrade guide](docs/api.md#constant-maturity-upgrade). See [cache handling](docs/api.md#cache-handling-for-existing-snapshots) for historical quotes and scalar recalculation.

## v0.2.0

**Upgrading from v0.1.0** — Back up SQLite before opening an existing database. Old aggregate index valuations and CDS spreads stay isolated. See the [upgrade and replay guide](docs/api.md#upgrading-a-local-database) for restoring these series. The option pricing and IV Rank fixes work with existing snapshots without a manual rescore.

### Option quotes and historical IV Rank

- Keep composite ATM chart points out of direct quotes, IV inversion and surface interpolation. Show eligible legacy contract sources in portfolio risk. Strict mode reports unavailable valuations when trusted quotes and interpolation support are insufficient.
- Compute IV Rank from each ticker's valid observations over the inclusive 365-day lookback through the valuation date. Dashboard, exports, alerts, cross-asset views and both backtests reflect corrections and backfills regardless of import order. Historical comparisons use the exact prior session.

### Research methods and data integrity

- Correct a persistent share-unit rejection after early filing anomalies. The `filings-v2.1` calculation can replay the same `filings-v2` archive. Existing previews require a fresh valuation replay.
- Replay filings by disclosure time. Isolate restated accounting and disclose constant-constituent bias.
- Use expiring past-only CDS anchors, retain unresolved candidates and report exact paired samples.
- Require complete, fresh evidence for risk-on in the macro clock, reports and AI inputs.
- Use prior empirical distributions for market and sector breadth independently of ticker scores.
- Price options from contract mids, smiles or total variance, with strict mode and explicit proxy risk.
- Add versioned SQLite inputs, aggregate isolation, backup, dry-run migration and offline replay. See [upgrade steps](docs/api.md#upgrading-a-local-database).

## v0.1.0

Initial public source distribution of the dashboard.

- Versioned Windows portable build, executable metadata and matching web and API versions.
- Bilingual gallery of the research workspaces with labeled, isolated demo and test inputs.
- Six local workspaces for options, credit, liquidity, valuation, positioning and research.
- In-memory synthetic option demo with explicit source labels, local BSM estimates and traceable strike selection.
- English and Chinese walkthroughs, an architecture map, API examples and quantitative methodology.
- Separate user settings, a public configuration allowlist for desktop packaging and pre-commit checks for private files.
- Opt-in synchronization on opening the app. Use `AUTO_SYNC_ON_OPEN=true` in your private configuration to enable it.
- Offline test suite, Next.js build checks and a manually triggered Windows packaging workflow.
