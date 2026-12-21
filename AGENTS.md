# AGENTS.md

Rules and operational principles for autonomous agents and contributors working on the **US Cross-Asset Quant Terminal (美股跨资产量化终端)** project:

1. **Never fabricate market data.** If market data is absent, flag it as unavailable (`N/A`) with specific status and diagnostic warnings. Never generate synthetic numbers for production or disguise them as market observations.
2. **N/A is not zero.** `N/A` signifies missing or non-computable metrics; `0` represents a valid numeric measurement or lowest bound. They must never be conflated.
3. **ThetaData Free data must always be labeled EOD and 1-day delayed.** Never show "REALTIME", "LIVE", or "OPRA REALTIME". The UI and API must explicitly state `THETADATA FREE EOD` and `1-DAY DELAYED`.
4. **Never call paid ThetaData endpoints when running in Free mode.** Never attempt to query official Greeks, Realtime Snapshots, Intraday Quotes, or Open Interest endpoints in Free mode.
5. **All ThetaData-specific logic belongs in ThetaDataMarketDataProvider.** Keep provider-specific idiosyncrasies, rate limiting, and raw protobuf responses encapsulated in the provider layer.
6. **Analytics must remain provider-independent.** Analytical engines (`pricing`, `implied_vol`, `forward`, `delta`, `skew`, `scoring`) consume normalized models only (`OptionEODObservation`, `StockEODObservation`, etc.).
7. **IV and Delta are locally model-derived in Free mode.** Because ThetaData Free does not supply Greeks, all Implied Volatility and Delta figures are computed locally using Black-Scholes-Merton and put-call parity.
8. **Never label local IV as official ThetaData IV.** Disclose in all tooltips, headers, and metadata that volatility values are model-derived local estimates.
9. **Never silently change pricing methodology.** Any modification to Black-Scholes-Merton, boundary checks, or year-fraction logic requires formal documentation and verification against unit tests.
10. **Never silently change skew methodology.** Raw put skew is strictly defined as `25Δ Put IV - 25Δ Call IV` (both decimal and vol points).
11. **Never silently change percentile methodology.** Scoring must follow deterministic cross-sectional percentile ranking with consistent average rank tie-breaking.
12. **Market-data configuration belongs in config/environment variables.** Do not hardcode thresholds, DTE ranges, delta tolerances, or rate limits in business logic or UI code.
13. **Never commit API keys.** Never hardcode, commit, log, or expose `THETADATA_API_KEY` in frontend payloads, logs, or command-line outputs.
14. **Prefer NBBO midpoint for IV calculations when valid.** Compute `mid = (bid + ask) / 2` when quotes satisfy non-arbitrage and positivity conditions.
15. **Validate quote quality before IV inversion.** Filter out contracts with negative/zero ask, ask < bid, mid < `MIN_OPTION_MID`, or relative spread > `MAX_RELATIVE_SPREAD`.
16. **Preserve raw inputs required to audit calculations.** Store underlying price, risk-free rate, synthetic forward, carry $q$, bracket strikes, bid/ask, and raw skews in database models and detail API responses to maintain full auditability.
17. **Run analytics unit tests after pricing changes.** Pytest suite must run completely offline without relying on network or real ThetaData credentials.
18. **Run frontend build after UI changes.** Execute `npm run build` to ensure zero TypeScript errors or SSR/hydration mismatches.
19. **Preserve the quantitative dashboard visual style.** Maintain dark navy/black terminal aesthetics, cyan/blue borders, neon circular gauge dials, high information density, and clean contrast.
20. **Document material methodology changes in README.** Keep methodology, API documentation, and setup instructions up to date.
