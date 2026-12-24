<div align="center">

# US Cross-Asset Market Monitor v0.2.0

**A local dashboard for US cross-asset market data, with dates, sources and coverage for each market.**

[简体中文](README.zh-CN.md) · [Gallery](docs/gallery.md) · [Release notes](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/tag/v0.2.0) · [Setup](docs/installation.md) · [Calculation methods](docs/methodology.md) · [Architecture](docs/architecture.md) · [API](docs/api.md)

[![CI](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/workflows/ci.yml/badge.svg)](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-208778)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3572A5)
![Next.js](https://img.shields.io/badge/Next.js-14-151923)

</div>

Check US dollar liquidity, options volatility, 5Y CDS spreads, index valuations and CTA/CFTC positioning in one place. The dashboard runs locally in a browser or as a Windows or Apple Silicon macOS app. It supports English and 简体中文, with light and dark themes.

**[Apple Silicon macOS desktop](docs/macos.md)** · Build an arm64 DMG locally or through the manual GitHub workflow. The test build uses ad-hoc signing without Apple notarization.

![Options skew radar with synthetic quotes and locally estimated IV and Delta](docs/assets/radar.png)

**[Download Windows x64 ZIP](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/download/v0.2.0/USQuantTerminal-v0.2.0-windows-x64.zip)** · [SHA-256](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/download/v0.2.0/SHA256.txt) · [Desktop guide](docs/installation.md#windows-desktop)

Extract the entire folder, run `USQuantTerminal.exe`, choose **EN** and select **Load Demo Mock Universe**. The unsigned desktop app uses Edge WebView2. The options demo runs in memory without credentials.

**[Local read-only MCP for Codex and other stdio clients](docs/mcp.md)** · Ten research tools, including an auditable NVDA demo. Install the adapter separately. The current source supports desktop discovery. The linked v0.2.0 ZIP predates it.

## Overview and cross-asset comparisons

The **Cross-Asset Data Overview** at `/` reads [local snapshots](docs/api.md#data-overview). Start with the five market summaries, then inspect daily movers and extremes against their reference values. Each of the 14 snapshot readings has its own observation date. The right column shows the next 14 days of macro events and earnings, plus the latest date, coverage and freshness for each market. Check [how data quality affects market status](docs/methodology.md#five-domain-market-status).

**Cross-Asset** at `/analytics` opens the three-pillar overview. Compare options and CDS, sector breadth, peer volatility, correlation and dispersion. **Calendar & Data Ops** provides the calendar and data health report. **Extended Tools** opens historical statistics and backtests (`?tab=backtest`) or positions and portfolio risk (`?tab=portfolio`). The **Strategy Sandbox** stays collapsed in each symbol’s Options detail drawer.

The options workspace lives at `/options`. Try `/options?view=matrix`, `/options?inspect=NVDA` or `/options?demo=1`. Old symbol bookmarks still open the audit drawer. Demo prices stay out of the market overview. Use `/analytics?tab=health` for the sync guide or Ctrl+K / ⌘K to jump to any module. Previously released binaries retain their original home page.

| View | What to check | Inputs |
|---|---|---|
| Options `/options` | Which names have expensive put wings relative to calls? | Validated EOD bid/ask pairs and Treasury yields |
| Credit `/cds` | Do equity volatility and credit spreads move together? | DTCC credit trades, issuer curves and CDX benchmarks |
| Liquidity `/liquidity` | Where is US funding stress showing up? | 28 indicators from FRED, the Federal Reserve, NY Fed and other sources |
| Valuation `/valuation` | Which companies contribute to index multiples? | SEC filings, ETF constituent proxies and market prices |
| Positioning `/positioning` | How does a trend model compare with reported positions? | Futures prices, CFTC reports and fund holdings |
| Cross-Asset `/analytics` | How do liquidity, options and credit compare across dates? | Dated observations, sector and peer comparisons, calendar and coverage diagnostics |

## Dashboard gallery

The options views use the built-in demo. The other panels show isolated, synthetic test inputs. No market observations, personal accounts or portfolio positions appear in these screenshots. Select an image to enlarge it.

| Liquidity stress | Credit spreads and benchmark |
|:---:|:---:|
| [![Liquidity stress](docs/assets/liquidity.png)](docs/assets/liquidity.png) | [![Credit spreads and benchmark](docs/assets/credit.png)](docs/assets/credit.png) |

| Index valuations | Futures positioning |
|:---:|:---:|
| [![Index valuations](docs/assets/valuation.png)](docs/assets/valuation.png) | [![Futures positioning](docs/assets/positioning.png)](docs/assets/positioning.png) |

| IV rank | Cross-asset synthesis |
|:---:|:---:|
| [![IV rank](docs/assets/iv-rank.png)](docs/assets/iv-rank.png) | [![Cross-asset synthesis](docs/assets/synthesis.png)](docs/assets/synthesis.png) |

[See all 12 screenshots, including strategy payoffs, equity vs. credit and quote details →](docs/gallery.md)

## Try the options demo

Install Python 3.13 and Node.js 22. From a fresh checkout, run these commands in PowerShell. [macOS and Linux instructions](docs/installation.md#development-setup) are also available.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

In a second terminal at the project root, start the dashboard.

```sh
cd frontend
npm ci
npm run dev
```

Open [Overview](http://127.0.0.1:3000/), select **EN** and click **Try in-memory options demo**, or open [the demo directly](http://127.0.0.1:3000/options?demo=1). No `.env` is needed. Automatic refresh is off by default. Other modules stay empty until you supply their data.

## Follow one reading

1. Switch to **2D Matrix** and select **Mag 7** to compare the skew and IV ranks.
2. Open **NVDA** and expand **View Bracketing Quotes** on each side of the 25Δ selection.
3. Subtract the call IV from the put IV. In this demo, 46.2% − 39.4% gives **6.8 volatility points**. The contract rows show how each estimate was interpolated.

![Synthetic NVDA 25-delta put and call estimates with the two bid and ask pairs on each side](docs/assets/audit.png)

The strategy sandbox prices each template from verified individual bid/ask midpoints. A calendar requires a common strike in two expiries. Explicit user scenarios identify their assumptions. HV and VRP restart after missing price sessions. Tail probabilities use the normalized smile and exact return thresholds. The ETF proxy keeps feasible negative correlations and flags infeasible inputs. [Calculation details](docs/methodology.md#strategy-sandbox-and-explicit-scenarios) · [Response fields and errors](docs/api.md#strategy-and-volatility-responses)

A **baseline rank** uses a configured reference range during cold start. A **rolling rank** uses the symbol’s historical range. A **cross-sectional percentile** compares tickers on the same day. [See the formulas and tie handling](docs/methodology.md).

<details>
<summary>See the IV × skew matrix for the same demo</summary>

![Synthetic IV and skew ranks for the Mag 7 filter](docs/assets/matrix.png)

</details>

## What the numbers mean

- **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local Black–Scholes–Merton estimates using put-call parity for carry. American-style exercise is approximated.
- Missing or rejected observations display **N/A**. A measured zero remains zero. Review warnings and source coverage before comparing symbols.
- Legacy ATM chart points may average a call and a put. Portfolio pricing uses the observed chain or independently identifiable single contracts from the same snapshot. If a quote is missing, strict mode permits supported interpolation and otherwise reports N/A. Only non-strict mode can use the low-confidence local BSM ATM proxy.
- IV Rank uses each ticker's valid local ATM IV observations from D minus 365 calendar days through D, including D once. The default minimum is 60. A configured range can cover shorter histories. Backfills and corrections update affected historical ranks and signals on read. IV Rank replay requires no migration, download or rescore. SQLite keeps the latest observation for each date, so a replay cannot reconstruct when earlier versions actually arrived.
- Backtests enter at the next trading session’s closing mark. Returns exclude costs, slippage and borrowing. Current-constituent index reconstructions can have survivorship bias.

### Reading coverage and payoff charts

- SRF uses NY Fed data first on each observation date and FRED RPONTSYD as a same-day fallback. Backtests bound macro observations before calculating stress. Later revisions to an earlier date remain possible.
- CFTC equity totals require ES, NQ, RTY and YM in one report mode and date. Gaps show coverage and suppress weekly changes. Individual ranks and Z-scores use a single unit across each 52/156-week window, preferring net %OI and otherwise using net contracts when necessary.
- Duplicate options favor the tighter eligible spread. Each calendar expiry needs its own verified put-call parity. The first-expiry curve includes all in-range strikes and breakevens. Calendar roots are numerical estimates. High and low P&L apply only within the displayed range.
- Macro and positioning projections update on read. Verified chains can be reused for strategies and marks. [Existing snapshot handling](docs/api.md#cache-handling-for-existing-snapshots) explains when old research scalars need explicit recalculation or a new EOD download.

## Run, inspect or contribute

- [Windows desktop build](docs/installation.md#windows-desktop) · [Data settings](docs/installation.md#data-configuration) · [Local API](http://127.0.0.1:8000/docs)
- [Data flow and source map](docs/architecture.md) · [Offline tests](CONTRIBUTING.md) · [Privacy and reporting](SECURITY.md)
- [MIT license](LICENSE) covers the project code. Obtain data through your own accounts and follow each provider’s terms. No market history or account credentials are bundled.

## Research changes and upgrading to v0.2.0

Before using a v0.1.0 database, review the [upgrade and replay steps](docs/api.md#upgrading-a-local-database). Old aggregate valuations and spreads remain isolated. Rebuild them from filings and trade tapes. Existing raw option snapshots can supply empirical breadth. Complete contract coverage may require a Free EOD repair.

Share counts outside the accepted range need independent confirmation in a later period before the new scale takes effect. The valuation page defaults to filings known by the close and offers a separate restated view. Both have current-constituent survivorship bias. CDS direction uses expiring prior or same-day anchors. The macro clock needs three fresh, normal pillars for risk-on. Market Fear Breadth compares each ticker with its own prior history, independently of ticker ranking. Portfolio marks prefer EOD midpoints, then smile and total variance interpolation. Strict mode disables the low-confidence ATM proxy. Read [methods and limitations](docs/methodology.md).

## Market data configuration

The [ThetaData EOD schema](https://thetadata.net/docs/operations_python/interest_rate_history_eod.html) reports SOFR in percent. Keep `THETADATA_SOFR_UNIT=percent` (0.03 becomes 0.0003). Use `decimal` only for an explicitly decimal feed. After Treasury, use the latest report through valuation, subject to inclusive decimal bounds `RISK_FREE_RATE_MIN=-0.01` and `RISK_FREE_RATE_MAX=0.25`. Rejected reports are unavailable. Only `RATE_FALLBACK_ENABLED=true` permits a labeled static fallback, excluded from research. DTCC fixed coupons are decimal with the existing SNAC guard.

Missing or extreme parity leaves forward, carry, dispersion, IV and Delta unavailable. One pair has no dispersion. See [optional cleanup](docs/api.md#upgrading-a-local-database).

### Optional constant maturity

Set `CONSTANT_MATURITY_ENABLED=true` to interpolate ATM and each local BSM 25Δ IV in total variance. Default is off. `CONSTANT_MATURITY_TARGET_DTE` inherits `TARGET_DTE` (30). Both sides share `MIN_DTE` and `MAX_DTE` (21–45). Missing legs stay unavailable. Mixed history suppresses IV and skew ranks. See [method](docs/methodology.md#optional-constant-maturity-at-fixed-delta) and [upgrade](docs/api.md#constant-maturity-upgrade).

For 60 symbols at 25 requests/minute, budget one underlying, one expiry list and two chains per symbol plus one 90D chain if enabled. A cold refresh takes about 240 requests (9.6 minutes) without 90D or 300 (12 minutes) with it, up to 60 extra requests (2.4 minutes) versus one front chain. Exact targets and overlapping expiries reuse a chain. Calendar, rate requests, retries, caching and network latency can change totals.

An exception during a five-year Treasury lookup leaves rate-dependent CDS fields unavailable. See [failure diagnostics](docs/api.md#failure-diagnostics).

## Reproducible installation

Install with `python -m pip install -r backend/requirements.lock` on Python 3.13 and `npm ci` in frontend. To upgrade, edit direct constraints then regenerate all four Python locks with `python scripts/lock_dependencies.py` using uv. Review dependency changes, run Ruff and ESLint and follow the [verification checklist](CONTRIBUTING.md#upgrade-dependencies).

Run `python -m app.scripts.diagnose_american_bias --steps 512` from backend for the [synthetic early exercise study](docs/methodology.md#known-limitations--american-early-exercise). Production pricing is unchanged.
