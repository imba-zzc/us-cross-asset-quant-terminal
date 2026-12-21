# From quotes to a research signal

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
```

The demo runs the option analytics on synthetic inputs. Production refreshes preserve quote inputs and rejection reasons. The read path can recompute historical rankings without retrieving a new chain.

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
