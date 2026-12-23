"""Projections only. Calendar, scoring, exact alignment and returns stay in FastAPI."""

from typing import Literal

from pydantic import Field

from . import inputs as i
from .client import Response, check_source
from .errors import require
from .schemas import BASELINE, Method, Record, result


class Peer(Record):
    symbol: i.Symbol
    date: i.Day
    spot: float | None
    atm_iv_pct: float | None
    iv_rank: i.Score | None
    raw_skew_vol: float | None
    skew_score: i.Score | None
    term_slope_30_90: float | None
    vrp_vol: float | None


class Comparison(Record):
    skew_score_method: Method | None
    latest: list[Peer]
    missing_symbols: list[i.Symbol]
    dates_aligned: bool | None


def compare(q: i.Compare, r: Response):
    raw = r.body
    require(raw["symbols"] == q.symbols, "SOURCE_MISMATCH")
    require(isinstance(raw["latest"], list))
    peers = {}
    for item in raw["latest"]:
        check_source(item, False)
        row = Peer.model_validate(item)
        require(row.symbol in q.symbols and row.symbol not in peers, "SOURCE_MISMATCH")
        peers[row.symbol] = row
    dates = {s: peers[s].date if s in peers else None for s in q.symbols}
    missing = [s for s in q.symbols if s not in peers]
    aligned = len({p.date for p in peers.values()}) == 1 if len(peers) >= 2 else None
    data = Comparison(
        skew_score_method=raw["skew_score_method"] if peers else raw.get("skew_score_method"),
        latest=list(peers.values()),
        missing_symbols=missing,
        dates_aligned=aligned,
    )
    warnings = [BASELINE, "Rank range sources are not exposed by this endpoint."]
    if missing:
        warnings.append("Missing requested symbols.")
    if aligned is False:
        warnings.append("Different latest dates. Do not rank as a common session.")
    gaps = any(None in row.model_dump().values() for row in peers.values())
    if gaps:
        warnings.append("Some latest metrics are unavailable.")
    return result(
        q,
        r,
        data,
        time="Latest valid EOD per symbol within calendar-day window",
        dates=dates,
        units={
            "atm_iv_pct": "percent",
            "skew_vrp_term": "volatility points",
            "spot": "USD",
            "scores": "0-100",
        },
        coverage={"requested": len(q.symbols), "found": len(peers)},
        warnings=warnings,
        count=len(peers),
        status="no_data" if not peers else "partial" if missing or not aligned or gaps else "ok",
    )


class Pair(Record):
    option_symbol: i.Symbol
    cds_symbol: i.CreditSymbol
    latest_option_date: i.Day | None
    latest_cds_date: i.Day | None
    cds_5y_bps: float | None
    cds_change_5d_bps: float | None
    cds_change_30d_bps: float | None
    cds_stale: bool
    put_25d_iv_pct: float | None
    atm_iv_pct: float | None
    iv_rank: i.Score | None
    divergence_z: float | None
    corr_cds_put_iv: float | None
    corr_cds_atm_iv: float | None
    aligned_points: int
    atm_aligned_points: int
    divergence_signal: Literal["aligned", "unavailable", "credit_leading_stress", "options_leading_stress"]


class CrossData(Record):
    evaluated_on: i.Day | None
    option_cutoff: i.Day | None
    pairs: list[Pair]


def cross(q: i.Cross, r: Response):
    raw = r.body
    evaluation = raw.get("evaluated_on", q.as_of_date)
    cutoff = raw.get("option_cutoff")
    require(not q.as_of_date or q.as_of_date == evaluation, "SOURCE_MISMATCH")
    pairs = []
    require(isinstance(raw["pairs"], list))
    for rec in raw["pairs"]:
        if q.symbol and q.symbol not in (rec["option_symbol"], rec["cds_symbol"]):
            continue
        check_source(rec, False)
        p = Pair.model_validate(rec)
        if evaluation:
            require(not p.latest_option_date or p.latest_option_date < evaluation, "SOURCE_MISMATCH")
            require(not p.latest_cds_date or p.latest_cds_date <= evaluation, "SOURCE_MISMATCH")
        if cutoff:
            require(not p.latest_option_date or p.latest_option_date <= cutoff, "SOURCE_MISMATCH")
        if p.latest_option_date or p.latest_cds_date:
            pairs.append(p)
    data = CrossData(evaluated_on=evaluation, option_cutoff=cutoff, pairs=pairs[:10])
    warnings = ["Exact CDS/IV sample counts exclude display carry. Missing or stale credit is inconclusive."]
    if not pairs:
        warnings.append("No observed exact option or CDS mapping for this request.")
    gaps = any(
        p.cds_stale or p.divergence_signal == "unavailable" or None in p.model_dump().values()
        for p in data.pairs
    )
    if gaps:
        warnings.append("Some credit, IV or paired statistics are unavailable or stale.")
    dates = {
        f"{kind}.{p.option_symbol}": day
        for p in data.pairs
        for kind, day in (("options", p.latest_option_date), ("cds", p.latest_cds_date))
    }
    return result(
        q,
        r,
        data,
        time="Eastern evaluation. Options through prior US session, credit through evaluation.",
        dates=dates,
        source=" + DTCC 5Y CDS",
        units={
            "cds": "bps",
            "iv": "percent",
            "iv_rank": "0-100",
            "divergence_z": "standard deviations",
            "correlation": "coefficient",
        },
        coverage={"pairs": len(pairs), "stale": sum(p.cds_stale for p in pairs)},
        count=len(data.pairs),
        total=len(pairs),
        warnings=warnings,
        status="no_data" if not pairs else "partial" if gaps else "ok",
    )


PillarName = Literal["options", "credit", "liquidity"]
State = Literal["normal", "stressed", "stale", "unavailable", "insufficient_data"]


class Indicator(Record):
    metric: Literal[
        "liquidity_stress", "high_skew_pct", "high_iv_pct", "big_tech_cds_median_bps", "cdx_ig_bps"
    ]
    date: i.Day | None
    age_sessions: int | None
    max_sessions: int
    value: float | None
    threshold: float
    state: State
    coverage: float = Field(ge=0, le=1)


class Pillar(Record):
    state: State
    indicators: list[Indicator] = Field(min_length=1, max_length=2)
    coverage: float = Field(ge=0, le=1)
    date: i.Day | None


class Pillars(Record):
    options: Pillar
    credit: Pillar
    liquidity: Pillar


class Dates(Record):
    options: i.Day | None
    cds: i.Day | None
    liquidity: i.Day | None


class Snapshot(Record):
    liquidity_stress: float | None
    liquidity_regime: Literal["unavailable", "loose", "normal", "caution", "stress"]
    high_skew_pct: float | None
    high_iv_pct: float | None
    big_tech_cds_median_bps: float | None
    cdx_ig_bps: float | None


class Clock(Record):
    regime: Literal[
        "systemic_stress",
        "partial_stress",
        "liquidity_leading_warning",
        "divergent_transition",
        "risk_on_abundant",
        "unavailable",
        "insufficient_data",
        "partial",
    ]


class MacroData(Record):
    evaluated_on: i.Day
    as_of_dates: Dates
    snapshot: Snapshot
    pillars: Pillars
    overall_coverage: float = Field(ge=0, le=1)
    valid_pillar_count: int = Field(ge=0, le=3)
    missing_pillars: list[PillarName]
    stale_pillars: list[PillarName]
    confidence: Literal["low", "medium", "high"]
    regime_clock: Clock


def macro(q: i.Macro, r: Response):
    data = MacroData.model_validate(r.body)
    day = data.evaluated_on
    require(not q.as_of_date or day == q.as_of_date, "SOURCE_MISMATCH")
    dates = data.as_of_dates.model_dump()
    for name, observed in dates.items():
        require(not observed or observed < day or name != "options" and observed == day, "SOURCE_MISMATCH")
    for name, pillar in data.pillars:
        for mark in [pillar, *pillar.indicators]:
            require(
                not mark.date or mark.date < day or name != "options" and mark.date == day, "SOURCE_MISMATCH"
            )
            if data.regime_clock.regime == "risk_on_abundant":
                require(mark.state == "normal")
    incomplete = bool(
        data.missing_pillars or data.stale_pillars or data.confidence == "low" or data.valid_pillar_count < 3
    )
    require(not incomplete or data.regime_clock.regime != "risk_on_abundant")
    return result(
        q,
        r,
        data,
        time="Eastern evaluation. Options through preceding session, other inputs inclusive.",
        dates=dates,
        units={
            "coverage": "0-1",
            "breadth": "percent",
            "credit": "bps",
            "age": "sessions",
            "liquidity_stress": "score",
        },
        source=" + DTCC + macro cache",
        coverage=dict(overall=data.overall_coverage, valid=data.valid_pillar_count, total=3),
        warnings=[
            "Low confidence, stale or missing pillars cannot establish risk relief. Publication lags vary."
        ],
        status="no_data" if not any(dates.values()) else "partial" if incomplete else "ok",
    )


class Stats(Record):
    samples: int = Field(ge=0)
    avg_return_pct: float | None
    median_return_pct: float | None
    win_rate_pct: i.Score | None
    avg_iv_change_vol: float | None


class Trade(Record):
    symbol: i.Symbol
    signal_date: i.Day
    entry_date: i.Day
    exit_date: i.Day
    return_pct: float


class Custom(Stats):
    signal_days: int
    valid_observations: int
    term_observations: int
    skipped_missing_entry: int
    skipped_missing_path: int
    open_positions: int
    equity_status: Literal["complete", "missing_mark", "insolvent", "no_entries"]
    equity_gap_date: i.Day | None
    max_equity_drawdown_pct: float | None
    profit_factor: float | None
    sharpe_approx: float | None
    last_completed_trade: Trade | None


class HorizonStats(Stats):
    skipped_missing_prices: int
    avg_max_drawdown_pct: float | None
    avg_skew_change_vol: float | None
    iv_samples: int
    skew_samples: int


class Regime(Record):
    regime_key: Literal[
        "high_low",
        "high_balanced",
        "high_high",
        "neutral_low",
        "neutral_balanced",
        "neutral_high",
        "low_low",
        "low_balanced",
        "low_high",
    ]
    horizons: dict[str, HorizonStats]


class Thresholds(Record):
    skew_low_max: float
    skew_high_min: float
    iv_low_max: float
    iv_high_min: float


class BacktestData(Record):
    scope: i.Scope
    return_basis: Literal["underlying_price_return"] = "underlying_price_return"
    entry_lag_sessions: Literal[1]
    skew_score_method: Method
    date_start: i.Day | None = None
    date_end: i.Day | None = None
    trading_days: int | None = None
    symbols_evaluated: int | None = None
    custom: Custom | None = None
    thresholds: Thresholds | None = None
    regimes: list[Regime] | None = None


def backtest(q: i.Backtest, r: Response):
    raw = r.body
    require(
        raw["scope"] == q.symbol
        and raw["liquidity_filter"] == q.liquidity_filter
        and raw["cooldown_days"] == q.cooldown_days
        and type(raw["entry_lag_sessions"]) is int,
        "SOURCE_MISMATCH",
    )
    warnings = [
        BASELINE,
        "Underlying price returns after option signals. Excludes premium, costs, slippage and borrow fees.",
        "Credit review is separate. Historical CDS joint conditions are unavailable.",
    ]
    common = {
        k: raw.get(k) for k in ("scope", "entry_lag_sessions", "skew_score_method", "date_start", "date_end")
    }
    if q.study == "custom":
        require(raw["horizon"] == q.horizon and raw["direction"] == q.direction, "SOURCE_MISMATCH")
        recent = raw["recent_trades"]
        require(isinstance(recent, list))
        stats = Custom.model_validate({**raw, "last_completed_trade": recent[0] if recent else None})
        if stats.last_completed_trade:
            t = stats.last_completed_trade
            require(
                q.symbol in ("ALL", t.symbol)
                and t.signal_date < t.entry_date < t.exit_date
                and (not q.as_of_date or t.exit_date <= q.as_of_date),
                "SOURCE_MISMATCH",
            )
        if not stats.samples:
            require(
                not recent
                and all(
                    v is None
                    for v in (
                        stats.avg_return_pct,
                        stats.median_return_pct,
                        stats.win_rate_pct,
                        stats.profit_factor,
                    )
                )
            )
        data = BacktestData(**common, custom=stats)
        coverage = dict(
            valid=stats.valid_observations, term_eligible=stats.term_observations, completed=stats.samples
        )
        gaps = (
            stats.skipped_missing_entry
            or stats.skipped_missing_path
            or stats.equity_status != "complete"
            or stats.open_positions
        )
        empty = (
            not stats.valid_observations
            or not stats.samples
            and not (stats.signal_days or stats.skipped_missing_entry)
        )
        if not data.date_start or not data.date_end:
            warnings.append(
                "Full sample dates unavailable. The last completed trade does not define the sample window."
            )
        if not stats.samples:
            warnings.append("No completed trades. Inspect open positions, missing entries and price paths.")
    else:
        require(
            raw["horizons"] == q.horizons and raw["transitions_only"] is q.transitions_only, "SOURCE_MISMATCH"
        )
        expected = [f"{h}d" for h in q.horizons]
        regimes = [
            {"regime_key": row["regime_key"], "horizons": {key: row["horizons"][key] for key in expected}}
            for row in raw["regimes"]
        ]
        data = BacktestData(
            **common,
            thresholds=raw["thresholds"],
            regimes=regimes,
            trading_days=raw["trading_days"],
            symbols_evaluated=raw["symbols_evaluated"],
        )
        require(len({row.regime_key for row in data.regimes}) == len(data.regimes) == 9)
        cells = [v for row in data.regimes for v in row.horizons.values()]
        require(
            all(
                c.samples or all(v is None for v in (c.avg_return_pct, c.median_return_pct, c.win_rate_pct))
                for c in cells
            )
        )
        coverage = dict(
            symbols=data.symbols_evaluated,
            trading_days=data.trading_days,
            populated_cells=sum(bool(c.samples) for c in cells),
            cells=len(cells),
        )
        empty = not any(c.samples for c in cells)
        gaps = any(c.skipped_missing_prices or not c.samples for c in cells)
        if gaps:
            warnings.append("Some regime windows lack completed samples or prices.")
    require(not q.as_of_date or not data.date_end or data.date_end <= q.as_of_date, "SOURCE_MISMATCH")
    return result(
        q,
        r,
        data,
        time="Inclusive cutoff. Calendar-day lookback, next-session close entry, trading-session holds.",
        dates=dict(sample_start=data.date_start, sample_end=data.date_end),
        coverage=coverage,
        units={
            "returns_drawdown_win_rate": "percent",
            "changes_vrp_slope": "volatility points",
            "scores": "0-100",
            "sharpe": "annualized ratio",
        },
        warnings=warnings,
        status="no_data" if empty else "partial" if gaps else "ok",
    )
