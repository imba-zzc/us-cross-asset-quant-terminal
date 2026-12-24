# Running US Cross-Asset Market Monitor

[Home](../README.md) · [API and maintenance](api.md) · [Privacy](../SECURITY.md)

The dashboard aggregates US market data across liquidity, options, credit, valuations and positioning. **Overview** shows dated snapshots, daily movers, the 14-day calendar and data coverage. Choose **Cross-Asset → Calendar & Data Ops → Data health & daily brief** to check missing history. **Extended Tools** on the same page contains backtests and portfolio risk. Open an Options symbol and expand **Strategy Sandbox** to inspect a scenario.

For the [local read-only MCP adapter](mcp.md), run only FastAPI or use a compatible desktop instance. MCP has its own Python environment. The web frontend is optional.

## Development setup

Use Python 3.13, Node.js 22 and npm. Start in the repository root. The first install downloads dependencies. No data account is needed to try the options demo.

| Step | Windows PowerShell | macOS or Linux |
|---|---|---|
| Create environment | `python -m venv .venv` | `python3.13 -m venv .venv` |
| Install backend | `.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock` | `.venv/bin/python -m pip install -r backend/requirements.lock` |
| Start backend | `.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000` | `.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000` |

In a second terminal at the repository root, run `cd frontend`, `npm ci` and `npm run dev`. Open [Overview](http://127.0.0.1:3000) and select **Try in-memory options demo**, or open [Options](http://127.0.0.1:3000/options?demo=1) directly. Use **Ctrl+C** in each terminal to stop. The local API has no user authentication. Keep both ports on loopback.

## Data configuration

Skip this section for the demo. Copy `.env.example` to `.env` in the root without replacing an existing file. Fill in the settings only for the services you intend to use. Restart the backend to apply changes.

| Goal | Configuration |
|---|---|
| Source real option quotes | Select `DATA_PROVIDER=thetadata`. Supply `THETADATA_API_KEY` or the email and password pair locally. Turn off Mock and use **Refresh EOD**. |
| Explore synthetic option quotes | Select Mock in the options header. Setting `DATA_PROVIDER=mock` makes demo mode persistent and disables on-open synchronization. |
| Load index constituents and filings | Set `VALUATION_SEC_USER_AGENT` to a valid contact for your own requests before fetching SEC data. Never commit your contact information. |
| Change scoring | Use **Data & settings**, or set `SKEW_SCORE_METHOD` to `52w_rank` or `cross_sectional_percentile`. |
| Save personal settings | Local overrides live in `config/*.local.json`. Explicit environment and dotenv values take precedence over saved overrides, followed by checked-in defaults. |

**THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local BSM estimates. External feeds have independent coverage. The demo does not populate CDS, liquidity, valuation, positioning or a historical backtest. Leave missing observations as N/A.

<a id="optional-updates-when-the-terminal-opens"></a>

## Optional updates when the dashboard opens

When enabled, opening the desktop window or loading any web page shows the SQLite cache while the dashboard checks for updates. Each data source runs independently in the background. The active dashboard reloads after a job finishes. Historical replay stays on the selected date. Switching between pages reuses the same jobs. Manual refresh buttons remain available for retries.

- **Options** use **THETADATA FREE EOD · 1-DAY DELAYED**. The check uses the previous US equity session in Eastern time, then confirms the latest published EOD date with the provider if observations are missing. It only requests missing symbols or retries retrieval failures for that date. Existing valid quotes and quality rejections are preserved. A failed date check keeps the cached snapshot. IV and Delta remain local BSM estimates.
- **CDS** checks the previous US bond business day. Incremental sync uses `AUTO_SYNC_CDS_LOOKBACK_DAYS` (14 by default), expanding for longer gaps up to the configured default history window. The first sync uses `CDS_DEFAULT_LOOKBACK_DAYS`.
- **Liquidity, positioning and valuation** use their configured cache intervals. Defaults are 6 hours for liquidity, 10 minutes for CTA and 12 hours for index prices. The providers retain their own cache rules for CFTC, SEC filings and holdings.
- **Earnings** checks the Nasdaq calendar for the next 45 days. The default freshness window for stored public entries is 24 hours (`AUTO_SYNC_EARNINGS_TTL_HOURS`). Manual calendar entries are preserved.

Set `AUTO_SYNC_ON_OPEN=true` in `.env` and restart to enable this check. `DATA_PROVIDER=mock` also disables it. Missing ThetaData credentials skip only the options job. Repeated openings on the same backend share running jobs and observe a cooldown after each job finishes (`AUTO_SYNC_RETRY_MINUTES`, default 10). The optional daily scheduler (`AUTO_SYNC_ENABLED`) and its notifications remain separate. An opening check sends no notifications.


## Apple Silicon macOS desktop

See the [bilingual installation, backup and build guide](macos.md) for the local DMG and manual GitHub workflow. Quit the app before replacing it. macOS keeps the database and local overrides under `~/Library/Application Support/USQuantTerminal/`. Default builds use ad-hoc signatures without notarization.

Mac 用户请按[中文安装与升级说明](macos.md)核验镜像并拖入「应用程序」。退出后备份用户目录，再替换应用，个人配置与历史独立保存。

## Windows desktop

[Download the v0.2.0 Windows x64 ZIP](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/download/v0.2.0/USQuantTerminal-v0.2.0-windows-x64.zip) and [SHA256.txt](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/download/v0.2.0/SHA256.txt) to the same folder. In that folder, run the following PowerShell commands before extracting the archive.

```powershell
$archive = "USQuantTerminal-v0.2.0-windows-x64.zip"
$expected = ((Get-Content -LiteralPath SHA256.txt -Raw) -split '\s+')[0]
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) { throw "Checksum mismatch" }
```

Extract the entire archive into a new directory and open `USQuantTerminal.exe` inside the `USQuantTerminal` folder. Keep previous versions and local data separate. A matching checksum confirms the file matches the release. This build is unsigned and uses Edge WebView2 for the desktop window.

### Build from source

From a clean checkout with Python 3.13, Node.js and WebView2 available, run the following in PowerShell.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-desktop.lock
npm ci --prefix frontend
.\.venv\Scripts\python.exe build_desktop.py --no-shortcuts
~~~

Launch **dist/USQuantTerminal/USQuantTerminal.exe**. The entire folder is required. This is an unsigned local build. When launched inside a source checkout it can share local state with that checkout. Distribute a fresh build before first launch, never a folder you have used. The manual **Windows desktop** workflow builds a portable ZIP and checksum on a clean runner, then extracts the archive and checks startup in a separate directory. Only an explicit publish run on the main branch can create a release.

## Troubleshooting

- If the dashboard cannot connect, check [API health](http://127.0.0.1:8000/api/health) and verify ports 3000 and 8000 are free.
- If an empty screen reports missing credentials, select the demo or configure a provider and refresh.
- If historical statistics show N/A, check **Cross-Asset → Data health & daily brief** for missing sessions. See [coverage and repair](methodology.md#eod-coverage-and-recovery) before backfilling.
