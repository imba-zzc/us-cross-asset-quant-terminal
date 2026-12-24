# US Cross-Asset Market Monitor architecture

[Home](../README.md) · [Methods](methodology.md) · [API](api.md)

```mermaid
flowchart LR
    A[Free EOD quotes] --> B[Provider adapters]
    C[Public filings and macro series] --> B
    B --> D[Normalized observations]
    D --> E[Quality checks and analytics]
    E --> F[(Local SQLite)]
    F --> G[FastAPI services]
    M[Synthetic demo inputs] --> N[In-memory option snapshot]
    N --> G
    G --> H[Next.js dashboard]
    G --> I[Windows WebView2]
    G --> J[macOS Cocoa / WKWebView]
```

The demo runs the option analytics on synthetic inputs. Production refreshes preserve quote inputs and rejection reasons. The read path can recompute historical rankings without retrieving a new chain.

## Overview and navigation

The root layout mounts [TerminalNav](../frontend/src/components/TerminalNav.tsx) once for all seven routes. The command palette, language and theme controls, daily brief and data settings are shared. The [data overview](../frontend/src/app/page.tsx) at `/` summarizes five markets, daily movers and extremes, 14 dated readings, a 14-day calendar and coverage. The detail routes are `/options`, `/cds`, `/liquidity`, `/valuation` and `/positioning`.

[Cross-Asset](../frontend/src/app/analytics/page.tsx) and the command palette share [tab definitions](../frontend/src/lib/analyticsTabs.ts). The `tab` query selects one view. The default is `tri-pillar`. The other comparisons are `cross-asset`, `breadth`, `compare` and `dispersion`. Data operations use `calendar` and `health`. **Extended Tools** keeps `backtest` and `portfolio` directly addressable while the menu is closed. The strategy sandbox remains a collapsed control in the [Options detail drawer](../frontend/src/components/DetailDrawer.tsx).

[GET /api/overview/command-center](api.md#data-overview) calls the [overview service](../backend/app/services/overview_service.py). It reuses the three-pillar assessment, reads point-in-time valuations and futures-only positioning, and passes normalized inputs to the [five-pillar clock](../backend/app/analytics/command_center.py) and [signal ranking](../backend/app/analytics/overview_signals.py). The API retains strict portfolio marks in `portfolio_summary` for compatibility. The overview does not display positions or risk estimates. Calendar and watchlist reads suppress writes. The aggregate performs no refresh, provider calls or demo generation. The existing open-sync policy runs separately at application startup.

The browser consumes old `/?inspect=NVDA` and `/?symbol=NVDA` bookmarks via client-side replacement. Query actions run inside Suspense boundaries. With `NEXT_OUTPUT_EXPORT=true`, Next emits `out/index.html` and `out/options/index.html` plus the other module directories. [PAGES](../desktop/exports.py) supplies the desktop navigation allowlist and smoke probes. Query strings need no per-symbol HTML files.

## Local research clients

A [separately installed MCP process](mcp.md) speaks stdio to one client. It validates inputs and reads only a fixed set of routes from an existing loopback FastAPI instance. Only the strict template calculator uses POST. The adapter does not import the application, open SQLite, call providers or start jobs. The desktop advertises its loopback port through a private, short-lived instance record after readiness.

## Trace a skew reading

1. [Provider adapters](../backend/app/providers/) normalize the option chain, stock mark and interest rate. The [ThetaData adapter](../backend/app/providers/thetadata.py) handles limits, caching and retries for **THETADATA FREE EOD · 1-DAY DELAYED**.
2. [Selection](../backend/app/analytics/option_selection.py) validates bid and ask prices, spreads and time to expiry. [Forward estimation](../backend/app/analytics/forward.py) uses near-ATM put/call pairs to estimate carry.
3. [IV inversion](../backend/app/analytics/implied_vol.py) and [Delta](../backend/app/analytics/delta.py) produce local BSM estimates. Each wing retains the chosen contracts and interpolation method.
4. [Skew](../backend/app/analytics/skew.py) subtracts 25Δ call IV from 25Δ put IV. [Score projection](../backend/app/db/score_projection.py) separates the historical range rank from the same-day cross-sectional percentile.
5. The [audit drawer](../frontend/src/components/DetailDrawer.tsx) shows the original bid, ask, strike, IV and Delta for each bracket. [Backtest tests](../backend/tests/test_backtest_sessions.py) document session alignment and missing marks.

## Where to change things

| Area | Start here |
|---|---|
| Market feed integration | [Providers](../backend/app/providers/) and [normalized models](../backend/app/models/) |
| Formulas and validation | [Analytics](../backend/app/analytics/) and [offline tests](../backend/tests/) |
| Storage and data recovery | [Repositories](../backend/app/db/) and [maintenance scripts](../backend/app/scripts/) |
| Application orchestration | [Services](../backend/app/services/) and [routes](../backend/app/api/) |
| Browser and desktop views | [Pages](../frontend/src/app/), [components](../frontend/src/components/) and [desktop entry point](../desktop_app.py) |

For development the Next.js server proxies requests to FastAPI. The desktop build exports static frontend assets and serves them alongside the local API. A static export alone does not run the analytics backend.

## Versioned research data

The [filings ledger](../backend/app/analytics/filings.py) processes normalized releases in event order. The provider downloads daily bars, retains completed weekly benchmark closes and uses a separate `pit2` cache. [Valuation storage](../backend/app/db/valuation_repository.py) saves the current normalized input bundle as compressed JSON chunks and writes the two basis namespaces plus constituent audits in one transaction. Only the most recent successful bundle is archived. A new sync may change the roster or supplier revisions. Retain database backups for older vintages.

The [credit provider](../backend/app/providers/dtcc_cds.py) serializes matched daily tapes and resolves signs without future anchors. The repository stores direct medians, daily spreads and decision audits separately. A backfilled tape replays affected later stored trades. The offline replayer uses stored dates and rates, with checkpoints by issuer and valuation batch.

The [breadth calculation](../backend/app/analytics/breadth.py) projects raw snapshot rows at read time, separately from ticker score projection. [Pillar assessment](../backend/app/analytics/pillars.py) supplies one decision and coverage model for the API, reports and AI prompt. Macro observations use the available database vintage.

The [volatility surface](../backend/app/analytics/volatility_surface.py) consumes normalized slices. Refresh and repair reuse chains fetched for selection, including term candidates. Each non-demo symbol/date has one optional zlib-compressed JSON blob `chains_v2` in SQLite. The parent supplies date, symbol, spot and feed. Each slice stores expiry, risk-free rate, forward, carry, quality and solved contracts with strike, side, bid, ask, mid, local IV and Delta. Invalid unsolved contracts are excluded. The full blob stays out of frontend payloads. Portfolio valuation exposes the chosen inputs. Previously archived compatible slices survive partial updates.

Unversioned `cds_spread_records`, `index_valuation_series` and `index_constituent_snapshots` are retained. Active tables use the suffix `_v2`. The application only creates new tables and adds nullable columns during startup. [Migration and replay](api.md#upgrading-a-local-database) explain the explicit backup step and recovery boundary.

## macOS desktop lifecycle

[The macOS client](macos.md) and Windows use the same FastAPI app, static routes and calculation services. The launcher reserves a loopback socket before starting Uvicorn. It checks the version, random instance ID and home page before advertising the port. The backend owns one lifespan. Closing the window removes its own discovery record, stops Uvicorn, stops scheduling, disposes the SQLAlchemy pool and releases the user lock.

`desktop/macos.py` installs the Cocoa navigation and save-panel policy on the main thread. WebKit uses an ephemeral store. A main-frame handler accepts two preference enums from this instance and restores them before React mounts. [Origins include the port](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Same-origin_policy), so the user override file holds these preferences across launches. Watchlists remain in SQLite. The Windows adapter retains the existing mutex, title bar, Edge profile and packaged entry point.

Mac uses the bundled public defaults and writable per-user files. API updates save changed settings and sector overrides without copying untouched defaults. A customized ticker list replaces the default universe. No schema or analytical formula changes are needed for Mac.
