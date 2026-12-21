<div align="center">

# US Cross-Asset Quant Terminal

**Trace a 25Δ options skew reading back to the quotes that produced it.**

[简体中文](README.zh-CN.md) · [Windows releases](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases) · [Setup](docs/installation.md) · [Quantitative methods](docs/methodology.md) · [Architecture](docs/architecture.md) · [API](docs/api.md)

[![CI](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/workflows/ci.yml/badge.svg)](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-208778)](LICENSE)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3572A5)
![Next.js](https://img.shields.io/badge/Next.js-14-151923)

</div>

Explore option volatility across 60 US stocks and ETFs, then compare it with credit spreads, funding conditions, index valuations and futures positioning. Run the terminal locally in a browser or as a Windows desktop app. Both interfaces support English and 简体中文.

![Options skew radar with synthetic quotes and locally estimated IV and Delta](docs/assets/radar.png)

*All screenshots show the built-in synthetic demo. The demo runs in memory and needs no market account.*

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

Open [127.0.0.1:3000](http://127.0.0.1:3000), select **EN** and click **Load Demo Mock Universe**. No `.env` is needed. Automatic refresh is off by default. Other modules stay empty until you supply their data.

## Follow one reading

1. Switch to **2D Matrix** and select **Mag 7** to compare the skew and IV ranks.
2. Open **NVDA** and expand **View Bracketing Quotes** on each side of the 25Δ selection.
3. Subtract the call IV from the put IV. In this demo, 46.2% − 39.4% gives **6.8 volatility points**. The contract rows show how each estimate was interpolated.

![Synthetic NVDA 25-delta put and call estimates with the two bid and ask pairs on each side](docs/assets/audit.png)

A **baseline rank** uses a configured reference range during cold start. A **rolling rank** uses the symbol’s historical range. A **cross-sectional percentile** compares tickers on the same day. [See the formulas and tie handling](docs/methodology.md).

<details>
<summary>See the IV × skew matrix for the same demo</summary>

![Synthetic IV and skew ranks for the Mag 7 filter](docs/assets/matrix.png)

</details>

## Six research views

| View | Research question | Inputs |
|---|---|---|
| Options | Which names have expensive put wings relative to calls? | Validated EOD bid/ask pairs and Treasury yields |
| Credit | Do equity volatility and credit spreads move together? | DTCC credit trades, issuer curves and CDX benchmarks |
| Liquidity | Where is US funding stress showing up? | 28 indicators from FRED, the Federal Reserve, NY Fed and other sources |
| Valuation | Which companies contribute to index multiples? | SEC filings, ETF constituent proxies and market prices |
| Positioning | How does a trend model compare with reported positions? | Futures prices, CFTC reports and fund holdings |
| Quant Lab | What happened after comparable signals? | Stored observations, session-aware backtests, portfolio risk and coverage diagnostics |

## What the numbers mean

- **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local Black–Scholes–Merton estimates using put-call parity for carry. American-style exercise is approximated.
- Missing or rejected observations display **N/A**. A measured zero remains zero. Review warnings and source coverage before comparing symbols.
- Backtests enter at the next trading session’s closing mark. Returns exclude costs, slippage and borrowing. Current-constituent index reconstructions can have survivorship bias.

## Run, inspect or contribute

- [Windows desktop build](docs/installation.md#windows-desktop) · [Data settings](docs/installation.md#data-configuration) · [Local API](http://127.0.0.1:8000/docs)
- [Data flow and source map](docs/architecture.md) · [Offline tests](CONTRIBUTING.md) · [Privacy and reporting](SECURITY.md)
- [MIT license](LICENSE) covers the project code. Obtain data through your own accounts and follow each provider’s terms. No market history or account credentials are bundled.
