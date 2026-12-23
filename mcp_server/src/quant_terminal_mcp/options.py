"""Options coverage, one-section screening, and 25-delta evidence."""

from typing import Literal, get_args

from pydantic import Field

from . import inputs as i
from .client import MOCK, REASONS, Response, check_source
from .errors import require
from .schemas import BASELINE, Method, Range, Record, result

UNITS = {
    "iv_hv_raw_put_skew": "decimal",
    "vrp_term_slope_raw_put_skew_vol_points": "volatility points",
    "iv_rank_skew_score": "0-100",
    "price_strike": "USD",
    "dte": "calendar days",
}
STATUSES = {
    "valid",
    "missing",
    "processing_error",
    "missing_underlying",
    "missing_rate",
    "no_option_data",
    "no_valid_expiration",
    "invalid_quote",
    "missing_carry",
    "constant_maturity_unavailable",
    "iv_solver_failed",
    "missing_25d_put",
    "missing_25d_call",
    "delta_too_far",
}
QUALITY = (
    STATUSES
    | REASONS
    | {
        "underlying_close_fallback",
        "invalid_underlying_price",
        "missing_risk_free_rate",
        "all_quotes_filtered_due_to_spread_or_mid",
        "no_contracts_solved_for_iv",
        "term_90d_unavailable",
        "insufficient_history_for_iv_rank",
        "insufficient_history_for_skew_rank",
        "invalid_atm_iv",
        "far_atm_forward_pair",
        "wide_implied_carry",
        "mixed_term_methods",
        "calendar_variance_inversion",
        "non_session",
        "invalid_inputs",
        "unaudited_smile",
        "inconsistent_term",
        "inconsistent_skew",
        "missing_source_quotes",
        "invalid_source_quotes",
        "quote_mismatch",
        "incomplete_smile",
    }
)
SECTORS = get_args(i.Sector)


class OptionsHealth(Record):
    expected_date: i.Day
    latest_date: i.Day | None
    lag_sessions: int | None
    universe_size: int
    total_rows: int
    valid_rows: int
    latest_received: int
    latest_valid: int
    latest_valid_pct: float | None
    latest_missing_count: int
    latest_failures: dict[str, int]
    latest_anomalies: int
    anomalies: dict[str, int]
    anomalous_rows: int
    missing_session_count: int
    rolling_52w_ready_count: int
    baseline_fallback_count: int
    min_history_threshold: int
    term_90d_coverage_pct: float | None
    smile_coverage_pct: float | None


class TickerHealth(Record):
    symbol: i.Symbol
    latest_date: i.Day | None
    latest_status: str
    total_rows: int
    valid_rows: int
    anomalies: int
    rolling_samples: int
    rolling_52w_ready: bool
    range_source: Range | None
    valid_rate_30d_pct: float | None
    term_90d_coverage_pct: float | None
    smile_coverage_pct: float | None


class CreditHealth(Record):
    entities_configured: int
    latest_valid_entities: int | None = None
    latest_date: i.Day | None
    total_rows: int
    trading_days: int
    multi_tenor_curve_rows: int


class LiquidityHealth(Record):
    as_of_date: i.Day | None
    total_indicators: int
    available_indicators: int
    missing_count: int
    stale_count: int
    core_available: int
    core_total: int


class Methods(Record):
    cds: Literal["cds-v2"]
    valuation: Literal["filings-v2.1"]
    breadth: Literal["historical_midrank_v2"]


class Storage(Record):
    methods: Methods
    option_rows_without_chain: int


class HealthData(Record):
    provider: Literal["ThetaData", "MockProvider (DEMO DATA)"]
    options: OptionsHealth
    cds: CreditHealth
    liquidity: LiquidityHealth
    storage: Storage
    tickers: list[TickerHealth]
    missing_symbols: list[i.Symbol]


def health(q: i.Health, r: Response):
    raw = r.body
    o = raw["options"]
    require(isinstance(o["latest_missing"], list) and isinstance(o["missing_sessions"], list))
    opts = OptionsHealth.model_validate(
        {
            **o,
            "latest_missing_count": len(o["latest_missing"]),
            "missing_session_count": len(o["missing_sessions"]),
            "latest_failures": {k: v for k, v in o["latest_failures"].items() if k in STATUSES},
            "anomalies": {k: v for k, v in o["anomalies"].items() if k in QUALITY},
        }
    )
    symbols = q.symbols or []
    require(isinstance(raw["tickers"], list))
    by_symbol = {t["symbol"]: t for t in raw["tickers"] if t["symbol"] in symbols}
    details = []
    for sym in symbols:
        if sym in by_symbol:
            t = by_symbol[sym]
            details.append(
                TickerHealth.model_validate(
                    {
                        **t,
                        "latest_status": t["latest_status"]
                        if t["latest_status"] in STATUSES
                        else "unclassified",
                    }
                )
            )
    data = HealthData(
        provider=r.provider,
        options=opts,
        storage=raw["storage"],
        cds=raw["cds"],
        liquidity=raw["liquidity"],
        tickers=details,
        missing_symbols=[s for s in symbols if s not in by_symbol],
    )
    dates = dict(options=opts.latest_date, cds=data.cds.latest_date, liquidity=data.liquidity.as_of_date)
    warnings = [
        "Persistent cache excludes Demo. Rolling readiness measures skew. Valuation and CFTC freshness are not covered."
    ]
    if r.provider == MOCK:
        warnings.append("Global Mock is enabled. Cache coverage does not describe the synthetic universe.")
    deficient = (
        not all(dates.values())
        or opts.latest_valid < opts.universe_size
        or opts.lag_sessions
        or opts.latest_anomalies
        or data.cds.latest_valid_entities != data.cds.entities_configured
        or data.liquidity.missing_count
        or data.liquidity.stale_count
        or data.missing_symbols
    )
    if deficient:
        warnings.append("Cache is incomplete or stale. Inspect module dates and coverage before use.")
    return result(
        q,
        r,
        data,
        time="Cache dates vs expected previous US equity session",
        dates=dates,
        source=" + DTCC + macro cache",
        units={"pct": "0-100", "lag": "equity sessions"},
        coverage=dict(
            universe=opts.universe_size,
            valid=opts.latest_valid,
            requested=len(symbols),
            found=len(details),
            history_valid=opts.valid_rows,
            cds_valid=data.cds.latest_valid_entities,
            cds_total=data.cds.entities_configured,
        ),
        warnings=warnings,
        count=len(details),
        status="no_data" if not any(dates.values()) else "partial" if deficient else "ok",
    )


class Row(Record):
    term_method: Literal["single_expiry", "constant_maturity_total_variance"] = "single_expiry"
    symbol: i.Symbol
    valuation_date: i.Day
    sector: i.Sector | None = None
    atm_iv: float | None
    iv_rank: i.Score | None
    skew_score: i.Score | None
    raw_put_skew: float | None
    raw_put_skew_vol_points: float | None
    vrp_vol_points: float | None
    term_slope_30_90: float | None
    skew_score_method: Method | None
    range_source: Range | None
    skew_range_source: Range | None


class ScreenData(Record):
    valuation_date: i.Day | None
    skew_score_method: Method
    is_stale: bool
    items: list[Row]
    missing_symbols: list[i.Symbol]


def _row(raw, model=Row):
    sector = raw.get("sector")
    return model.model_validate({**raw, "sector": sector if sector in SECTORS else None})


def screen(q: i.Screen, r: Response):
    raw = r.body
    day = raw["valuation_date"]
    require(not q.valuation_date or day == q.valuation_date, "SOURCE_MISMATCH")
    require(isinstance(raw["items"], list) and "status_message" in raw and isinstance(raw["provider"], dict))
    fields = {"term_slope": "term_slope_30_90", "vrp": "vrp_vol_points"}
    bounds = [(fields.get(k, k), getattr(q, "min_" + k), getattr(q, "max_" + k)) for k in i.FILTERS]
    bounds = [(k, a, b) for k, a, b in bounds if a is not None or b is not None]
    valid, matches = set(), []
    invalid = excluded = candidates = 0
    for rec in raw["items"]:
        check_source(rec, q.data_mode == "demo", mandatory=True)
        require(rec["valuation_date"] == day, "SOURCE_MISMATCH")
        if q.symbols and rec["symbol"] not in q.symbols:
            continue
        if q.sector and rec.get("sector") != q.sector:
            continue
        candidates += 1
        if rec["status"] != "valid":
            invalid += 1
            continue
        row = _row(rec)
        require(row.symbol not in valid and row.skew_score_method == raw["skew_score_method"])
        valid.add(row.symbol)
        if any(getattr(row, k) is None for k, _, _ in bounds):
            excluded += 1
            continue
        if all(
            (lo is None or getattr(row, k) >= lo) and (hi is None or getattr(row, k) <= hi)
            for k, lo, hi in bounds
        ):
            matches.append(row)

    def sort_key(row):
        value = getattr(row, q.sort_by)
        return (value is None, -value if value is not None and q.order == "desc" else value, row.symbol)

    matches.sort(key=sort_key)
    missing = [s for s in q.symbols or [] if s not in valid]
    data = ScreenData(
        valuation_date=day,
        skew_score_method=raw["skew_score_method"],
        is_stale=raw["is_stale"],
        items=matches[: q.limit],
        missing_symbols=missing,
    )
    warnings = [
        BASELINE,
        "Check credit separately with get_cross_asset_divergence. Missing CDS is inconclusive.",
    ]
    if missing or invalid or excluded:
        warnings.append("Uncovered symbols, invalid rows or missing active metrics were excluded.")
    if data.is_stale:
        warnings.append("Stale options snapshot.")
    empty = not raw["items"] or (not valid and (candidates or q.symbols and not q.sector))
    if empty:
        warnings.append("No valid snapshot in the selected universe.")
    gaps = [
        key
        for key in (
            "atm_iv",
            "iv_rank",
            "skew_score",
            "raw_put_skew_vol_points",
            "vrp_vol_points",
            "term_slope_30_90",
        )
        if any(getattr(row, key) is None for row in data.items)
    ]
    if gaps:
        warnings.append("Some returned rows lack: " + ", ".join(gaps))
    partial = bool(matches and (missing or invalid or excluded or data.is_stale or gaps))
    return result(
        q,
        r,
        data,
        time="Exact EOD snapshot or latest stored session",
        dates={"options": day},
        units=UNITS,
        warnings=warnings,
        count=len(data.items),
        total=len(matches),
        coverage=dict(
            universe=len(raw["items"]),
            candidates=candidates,
            invalid=invalid,
            valid=len(valid),
            excluded_missing=excluded,
            matched=len(matches),
        ),
        status="no_data" if empty else "partial" if partial else "ok",
    )


class Quote(Record):
    strike: float
    option_type: Literal["put", "call"]
    bid: float
    ask: float
    mid: float
    iv: float
    delta: float


class Wing(Record):
    selection_method: Literal["interpolated", "nearest", "none", "total_variance"]
    target_delta: float
    effective_delta: float | None
    source_contracts: list[Quote] = Field(max_length=2)


class TermInput(Record):
    expiration: i.Day
    dte: int
    weight: float = Field(ge=0, le=1)
    implied_forward: float | None
    implied_carry: float | None
    risk_free_rate: float | None
    atm_iv: float | None
    put_25d_iv: float | None
    call_25d_iv: float | None
    put_contract_details: Wing | None
    call_contract_details: Wing | None


class Evidence(Record):
    term_inputs: list[TermInput] = Field(default_factory=list, max_length=2)
    risk_free_rate: float | None
    rate_source: Literal["SOFR", "US_TREASURY_3M", "US_TREASURY_1M", "US_TREASURY_1M (MOCK)", "FALLBACK_RATE", "MISSING_RATE"] | None
    implied_forward: float | None
    implied_carry: float | None
    forward_sample_count: int | None
    forward_dispersion: float | None = None
    put_contract_details: Wing | None
    call_contract_details: Wing | None


class Tail(Record):
    valid: bool
    diagnostic: (
        Literal[
            "invalid_input",
            "insufficient_strikes",
            "invalid_smile",
            "invalid_probability_mass",
            "non_convex_smile",
            "unavailable",
        ]
        | None
    )
    prob_down_10pct: i.Score | None = None
    prob_down_20pct: i.Score | None = None
    prob_up_10pct: i.Score | None = None
    prob_up_20pct: i.Score | None = None
    expected_tail_skew: float | None = None


class TickerData(Row):
    status: str
    underlying_price: float | None
    expiration: i.Day | None
    dte: int | None
    put_25d_iv: float | None
    call_25d_iv: float | None
    hv20: float | None
    hv30: float | None
    iv_90d: float | None
    term_dte: int | None
    term_expiration: i.Day | None
    iv_52w_low: float | None
    iv_52w_high: float | None
    cross_sectional_percentile: i.Score | None
    skew_rank_52w: i.Score | None
    atm_method: Literal["forward_nearest_pair", "forward_nearest_call", "forward_nearest_put"] | None
    iv_method: Literal["local_bsm"]
    delta_method: Literal["local_bsm"]
    carry_method: Literal["put_call_parity"]
    quality_flags: list[str]
    tail_probs: Tail
    evidence: Evidence | None


def ticker(q: i.Ticker, r: Response):
    raw = r.body
    units = {**UNITS, "tail_probs": "percent", "rates_carry_delta": "decimal"}
    time = "Exact EOD snapshot or latest universe session"
    if raw is None:
        return result(
            q,
            r,
            None,
            time=time,
            dates={"options": None},
            units=units,
            coverage={"found": 0},
            warnings=["No matching EOD ticker snapshot."],
            count=0,
            status="no_data",
        )
    require(
        raw["symbol"] == q.symbol and (not q.valuation_date or raw["valuation_date"] == q.valuation_date),
        "SOURCE_MISMATCH",
    )
    warnings = [
        BASELINE,
        "raw_put_skew = put_25d_iv minus call_25d_iv. Multiply by 100 for volatility points.",
    ]
    tail = raw.get("tail_probs")
    if tail is None or tail["valid"] is False:
        tail = Tail(valid=False, diagnostic=(tail or {}).get("diagnostic") or "unavailable")
    else:
        tail = Tail.model_validate(tail)
    evidence = Evidence.model_validate(raw) if q.include_evidence else None
    incomplete = False
    if evidence:
        require(
            not evidence.rate_source or (evidence.rate_source.endswith("(MOCK)") == (q.data_mode == "demo")),
            "SOURCE_MISMATCH",
        )
        constant = raw.get("term_method") == "constant_maturity_total_variance"
        sources = evidence.term_inputs if constant else [evidence]
        incomplete = not sources
        for source in sources:
            incomplete |= any(
                x is None for x in (source.risk_free_rate, source.implied_forward, source.implied_carry)
            )
            for side in ("put", "call"):
                wing = getattr(source, side + "_contract_details")
                if not wing or wing.selection_method == "none" or wing.effective_delta is None:
                    incomplete = True
                    continue
                need = 2 if wing.selection_method == "interpolated" else 1
                incomplete |= len(wing.source_contracts) != need
                for quote in wing.source_contracts:
                    require(
                        quote.option_type == side and 0 <= quote.bid <= quote.mid <= quote.ask and quote.ask > 0
                    )
        if incomplete:
            warnings.append("Incomplete wing quotes or pricing inputs. Do not infer missing legs.")
    require(isinstance(raw["warnings"], list))
    flags = [w for w in raw["warnings"] if w in QUALITY]
    data = _row(
        {
            **raw,
            "status": raw["status"] if raw["status"] in STATUSES else "unclassified",
            "quality_flags": flags,
            "tail_probs": tail,
            "evidence": evidence,
        },
        TickerData,
    )
    missing = [
        k
        for k in (
            "atm_iv",
            "iv_rank",
            "put_25d_iv",
            "call_25d_iv",
            "raw_put_skew",
            "skew_score",
            "hv20",
            "hv30",
            "vrp_vol_points",
            "term_slope_30_90",
        )
        if getattr(data, k) is None
    ]
    if missing:
        warnings.append("Unavailable metrics: " + ", ".join(missing))
    if not tail.valid:
        warnings.append("Tail probabilities unavailable.")
    return result(
        q,
        r,
        data,
        time=time,
        dates={"options": data.valuation_date},
        units=units,
        warnings=warnings,
        coverage=dict(valid=data.status == "valid", forward_samples=raw.get("forward_sample_count")),
        status="partial" if incomplete or missing or not tail.valid or data.status != "valid" else "ok",
    )
