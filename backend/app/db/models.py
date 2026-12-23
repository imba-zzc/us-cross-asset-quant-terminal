from __future__ import annotations
import datetime
from sqlalchemy import (
    Column, LargeBinary,
    Integer,
    String,
    Float,
    DateTime,
    Text,
    UniqueConstraint,
    Index,
)
from .database import Base

class OptionSkewRecordDB(Base):
    __tablename__ = "option_skew_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(16), nullable=False, index=True)
    valuation_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD

    underlying_price = Column(Float, nullable=True)
    underlying_price_source = Column(String(32), nullable=True)

    term_method = Column(String(40), nullable=False, default="single_expiry", server_default="single_expiry")
    term_inputs_json = Column(Text, nullable=True)
    expiration = Column(String(10), nullable=True)
    dte = Column(Integer, nullable=True)

    risk_free_rate = Column(Float, nullable=True)
    rate_source = Column(String(32), nullable=True)

    implied_forward = Column(Float, nullable=True)
    implied_carry = Column(Float, nullable=True)

    put_25d_iv = Column(Float, nullable=True)
    put_25d_delta = Column(Float, nullable=True)

    call_25d_iv = Column(Float, nullable=True)
    call_25d_delta = Column(Float, nullable=True)

    atm_iv = Column(Float, nullable=True)
    atm_method = Column(String(32), nullable=True)

    raw_put_skew = Column(Float, nullable=True)
    raw_put_skew_vol_points = Column(Float, nullable=True)

    skew_score = Column(Float, nullable=True)
    historical_percentile_1y = Column(Float, nullable=True)
    classification = Column(String(16), nullable=False, default="unavailable")
    skew_52w_low = Column(Float, nullable=True)
    skew_52w_high = Column(Float, nullable=True)

    # IV Rank fields
    iv_rank = Column(Float, nullable=True)
    iv_classification = Column(String(16), nullable=False, default="unavailable")
    iv_52w_low = Column(Float, nullable=True)
    iv_52w_high = Column(Float, nullable=True)

    # Term structure (30D vs 90D ATM IV) & Range Provenance
    iv_90d = Column(Float, nullable=True)
    term_slope_30_90 = Column(Float, nullable=True)
    term_expiration = Column(String(10), nullable=True)
    term_dte = Column(Integer, nullable=True)
    range_source = Column(String(32), nullable=True)

    # Enriched Volatility, Smile & EOD Volume Analytics
    butterfly_25d_vol_points = Column(Float, nullable=True)
    normalized_skew = Column(Float, nullable=True)
    put_volume = Column(Integer, nullable=True)
    call_volume = Column(Integer, nullable=True)
    put_call_volume_ratio = Column(Float, nullable=True)
    chains_v2 = Column(LargeBinary, nullable=True)
    smile_points_json = Column(Text, nullable=True)

    iv_method = Column(String(32), nullable=False, default="local_bsm")
    delta_method = Column(String(32), nullable=False, default="local_bsm")
    carry_method = Column(String(32), nullable=False, default="put_call_parity")

    status = Column(String(64), nullable=False, default="valid")
    warnings = Column(Text, nullable=True)  # JSON array

    forward_sample_count = Column(Integer, nullable=True)
    forward_dispersion = Column(Float, nullable=True)

    put_contract_details_json = Column(Text, nullable=True)
    call_contract_details_json = Column(Text, nullable=True)

    provider = Column(String(32), nullable=False, default="thetadata")
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("symbol", "valuation_date", name="uq_symbol_valuation_date"),
        Index("idx_val_date_symbol", "valuation_date", "symbol"),
    )


class CdsSpreadRecordDB(Base):
    __tablename__ = "cds_spread_records_v2"
    direct_anchor_bps = Column(Float)
    resolution_json = Column(Text)
    tape_json = Column(Text)

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(24), nullable=False, index=True)
    entity_name = Column(String(128), nullable=False)
    category = Column(String(24), nullable=False, index=True)  # big_tech | neocloud | benchmark
    trade_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD

    par_spread_bps = Column(Float, nullable=True)
    spread_min_bps = Column(Float, nullable=True)
    spread_max_bps = Column(Float, nullable=True)
    upfront_pct = Column(Float, nullable=True)  # clean upfront in % of notional
    standard_coupon_bps = Column(Float, nullable=True)
    implied_pd_5y_pct = Column(Float, nullable=True)

    tenor_label = Column(String(16), nullable=False, default="5Y")
    maturity_date = Column(String(10), nullable=True)
    tenor_years = Column(Float, nullable=True)

    # Multi-tenor credit curve (1Y / 3Y / 10Y)
    spread_1y_bps = Column(Float, nullable=True)
    spread_3y_bps = Column(Float, nullable=True)
    spread_10y_bps = Column(Float, nullable=True)
    slope_1s5s_bps = Column(Float, nullable=True)
    slope_5s10s_bps = Column(Float, nullable=True)

    trade_count = Column(Integer, nullable=False, default=0)
    direct_spread_count = Column(Integer, nullable=False, default=0)
    upfront_implied_count = Column(Integer, nullable=False, default=0)

    pricing_method = Column(String(48), nullable=False, default="unavailable")
    risk_free_rate = Column(Float, nullable=True)
    rate_source = Column(String(32), nullable=True)
    recovery_rate = Column(Float, nullable=False, default=0.40)

    red_code = Column(String(32), nullable=True)
    data_source = Column(String(64), nullable=False, default="DTCC_SEC_SBSDR")
    status = Column(String(48), nullable=False, default="valid")
    warnings = Column(Text, nullable=True)  # JSON array
    sample_trades_json = Column(Text, nullable=True)  # JSON list of sample DTCC audit prints

    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("symbol", "trade_date", name="uq_cds_symbol_trade_date"),
        Index("idx_cds_v2_date_symbol", "trade_date", "symbol"),
    )


class EventAnnotationDB(Base):
    __tablename__ = "event_annotations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    scope = Column(String(32), nullable=False, default="global", index=True)  # global | options | cds | <SYMBOL>
    label = Column(String(120), nullable=False)
    category = Column(String(32), nullable=False, default="macro")  # macro | earnings | debt | policy | custom
    color = Column(String(16), nullable=False, default="#f59e0b")
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class MacroLiquidityRecordDB(Base):
    """
    Persisted real-data time-series observations for US Macro Market Liquidity indicators
    (FRED, Federal Reserve Bank of New York, Federal Reserve Board, U.S. Treasury OFR, ICE/Yahoo MOVE).
    """
    __tablename__ = "macro_liquidity_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    series_id = Column(String(48), nullable=False, index=True)
    obs_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    value = Column(Float, nullable=True)  # Strictly NULL when missing/N/A; never coerced to 0
    meta_json = Column(Text, nullable=True)  # JSON dict of audit components / credible intervals / sub-factors
    source = Column(String(96), nullable=False, default="unknown")
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("series_id", "obs_date", name="uq_liquidity_series_obs_date"),
        Index("idx_liquidity_series_date", "series_id", "obs_date"),
    )


class WatchlistGroupDB(Base):
    """Persisted multi-group user watchlists stored in SQLite (replaces localStorage-only silo)."""
    __tablename__ = "watchlist_groups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    group_id = Column(String(64), nullable=False, unique=True, index=True)
    name = Column(String(80), nullable=False)
    symbols_json = Column(Text, nullable=False, default="[]")
    sort_order = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class AlertRuleDB(Base):
    """User-defined multi-pillar custom alert rules evaluated on sync or on demand."""
    __tablename__ = "alert_rules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(120), nullable=False)
    scope = Column(String(24), nullable=False, default="universe")  # universe | watchlist | symbol | cds | liquidity
    target = Column(String(64), nullable=True)  # ticker / watchlist group_id / cds symbol / liquidity indicator_id
    metric = Column(String(48), nullable=False)  # skew_score | iv_rank | vrp_vol_points | term_slope_30_90 | cds_5y_bps | cds_change_5d_bps | composite_stress | indicator_value
    operator = Column(String(8), nullable=False, default=">=")  # >= | <= | > | <
    threshold = Column(Float, nullable=False)
    secondary_metric = Column(String(48), nullable=True)
    secondary_operator = Column(String(8), nullable=True)
    secondary_threshold = Column(Float, nullable=True)
    severity = Column(String(16), nullable=False, default="warning")  # info | warning | critical
    enabled = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class AlertHistoryDB(Base):
    """Auditable trigger log for custom alert rules."""
    __tablename__ = "alert_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    rule_id = Column(Integer, nullable=True, index=True)
    rule_name = Column(String(120), nullable=False)
    scope = Column(String(24), nullable=False)
    target = Column(String(64), nullable=False)
    valuation_date = Column(String(10), nullable=True, index=True)
    metric_summary = Column(Text, nullable=False)
    severity = Column(String(16), nullable=False, default="warning")
    delivered_channels_json = Column(Text, nullable=True)
    triggered_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc), index=True)


class PortfolioPositionDB(Base):
    """Local portfolio / paper-book holdings for cross-asset risk & tail-hedge overlays."""
    __tablename__ = "portfolio_positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(16), nullable=False, index=True)
    asset_type = Column(String(16), nullable=False, default="stock")  # stock | option
    option_type = Column(String(8), nullable=True)  # call | put
    strike = Column(Float, nullable=True)
    expiration = Column(String(10), nullable=True)  # YYYY-MM-DD
    quantity = Column(Float, nullable=False)  # shares for stock; contracts (+ long / - short) for option
    avg_cost = Column(Float, nullable=True)
    notes = Column(String(240), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class CalendarEventDB(Base):
    """Persisted macro policy/liquidity events and per-ticker earnings dates."""
    __tablename__ = "calendar_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    event_type = Column(String(24), nullable=False, index=True)  # fomc | cpi | nfp | tax | qra | earnings
    symbol = Column(String(16), nullable=True, index=True)  # NULL for macro events
    title = Column(String(160), nullable=False)
    title_zh = Column(String(160), nullable=True)
    timing = Column(String(24), nullable=True)  # bmo | amc | tbd | intraday
    importance = Column(String(16), nullable=False, default="high")  # high | medium
    source = Column(String(64), nullable=False, default="official_schedule")
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("event_date", "event_type", "symbol", "title", name="uq_calendar_event_key"),
        Index("idx_calendar_date_type", "event_date", "event_type"),
    )


class ResearchInputDB(Base):
    """Compressed normalized inputs for the latest valuation refresh and replay checkpoints."""
    __tablename__ = "research_inputs_v2"
    name = Column(String, primary_key=True)
    payload = Column(LargeBinary, nullable=False)


class IndexValuationSeriesDB(Base):
    """
    Persisted weekly historical valuation multiples and aggregate fundamentals for
    Nasdaq 100 (NDX), S&P 500 (SPX), and Dow Jones 30 (DJI), derived strictly from
    real U.S. SEC EDGAR XBRL filings + official ETF constituents + historical market prices.
    """
    __tablename__ = "index_valuation_series_v2"

    id = Column(Integer, primary_key=True, autoincrement=True)
    index_id = Column(String(12), nullable=False, index=True)  # NDX | SPX | DJI
    basis = Column(String(20), nullable=False, index=True)  # ex_financials | all
    obs_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD

    index_price = Column(Float, nullable=True)

    # Valuation Multiples (strictly NULL when N/A; never coerced to 0)
    pe = Column(Float, nullable=True)
    ps = Column(Float, nullable=True)
    pb = Column(Float, nullable=True)
    pcf = Column(Float, nullable=True)
    p_fcf = Column(Float, nullable=True)
    fcf_yield_pct = Column(Float, nullable=True)

    # Underlying Aggregate Dollar Fundamentals ($B / $T) for auditability & FCF trend decomposition
    total_market_cap_t = Column(Float, nullable=True)
    ttm_net_income_b = Column(Float, nullable=True)
    ttm_revenue_b = Column(Float, nullable=True)
    book_equity_b = Column(Float, nullable=True)
    ttm_ocf_b = Column(Float, nullable=True)
    ttm_capex_b = Column(Float, nullable=True)
    ttm_fcf_b = Column(Float, nullable=True)

    # Coverage diagnostics
    constituent_count = Column(Integer, nullable=False, default=0)
    covered_pe = Column(Integer, nullable=False, default=0)
    covered_ps = Column(Integer, nullable=False, default=0)
    covered_pb = Column(Integer, nullable=False, default=0)
    covered_pcf = Column(Integer, nullable=False, default=0)
    covered_fcf = Column(Integer, nullable=False, default=0)

    weighting_method = Column(String(32), nullable=False, default="market_cap")
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("index_id", "basis", "obs_date", name="uq_index_val_series_key"),
        Index("idx_index_val_lookup_v2", "index_id", "basis", "obs_date"),
    )


class IndexConstituentSnapshotDB(Base):
    """
    Latest auditable per-constituent SEC EDGAR XBRL & valuation snapshot for NDX, SPX, and DJI.
    """
    __tablename__ = "index_constituent_snapshots_v2"

    id = Column(Integer, primary_key=True, autoincrement=True)
    index_id = Column(String(12), nullable=False, index=True)  # NDX | SPX | DJI
    cik = Column(String(16), nullable=False, index=True)
    ticker = Column(String(16), nullable=False, index=True)
    company_name = Column(String(160), nullable=False)
    sector = Column(String(64), nullable=True)
    is_financial = Column(Integer, nullable=False, default=0)

    etf_weight_pct = Column(Float, nullable=True)
    price_usd = Column(Float, nullable=True)
    price_date = Column(String(10), nullable=True)
    market_cap_b = Column(Float, nullable=True)

    ttm_revenue_b = Column(Float, nullable=True)
    ttm_net_income_b = Column(Float, nullable=True)
    book_equity_b = Column(Float, nullable=True)
    ttm_ocf_b = Column(Float, nullable=True)
    ttm_capex_b = Column(Float, nullable=True)
    ttm_fcf_b = Column(Float, nullable=True)

    pe = Column(Float, nullable=True)
    ps = Column(Float, nullable=True)
    pb = Column(Float, nullable=True)
    pcf = Column(Float, nullable=True)
    p_fcf = Column(Float, nullable=True)
    fcf_yield_pct = Column(Float, nullable=True)

    latest_period_end = Column(String(10), nullable=True)
    filing_audit_json = Column(Text, nullable=True)
    latest_filed = Column(String(10), nullable=True)
    reporting_currency = Column(String(8), nullable=False, default="USD")
    share_calibration = Column(String(64), nullable=False, default="sec_as_filed")
    holdings_source = Column(String(64), nullable=False, default="official_etf")
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("index_id", "cik", name="uq_index_constituent_key"),
        Index("idx_index_constituent_weight_v2", "index_id", "etf_weight_pct"),
    )


class CftcPositioningRecordDB(Base):
    """
    Persisted official weekly CFTC Commitments of Traders (COT) positioning observations:
      - Financial contracts from CFTC Traders in Financial Futures (TFF: gpe5-46if / yw9f-hn96)
        tracking Leveraged Funds, Asset Managers, Dealers, and Other Reportables.
      - Commodity contracts from CFTC Disaggregated COT (72hh-3qpy / kh3c-gbw2)
        tracking Managed Money (CTAs, CPOs & commodity hedge funds), Swap Dealers, and Producers.
    All numeric fields remain NULL when absent; never coerced to 0.
    """
    __tablename__ = "cftc_positioning_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(16), nullable=False, index=True)  # ES, NQ, RTY, YM, VX, ZN, ...
    cftc_code = Column(String(16), nullable=False, index=True)
    report_type = Column(String(16), nullable=False, index=True)  # tff | disaggregated
    report_mode = Column(String(16), nullable=False, index=True)  # futures_only | combined
    report_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD (Tuesday snapshot)

    market_name = Column(String(160), nullable=False)
    asset_class = Column(String(24), nullable=False, index=True)  # equities | rates | fx | commodities
    open_interest = Column(Float, nullable=True)

    # Primary focus group: Leveraged Funds (TFF) or Managed Money (Disaggregated)
    focus_group = Column(String(32), nullable=False, default="leveraged_funds")  # leveraged_funds | managed_money
    focus_long = Column(Float, nullable=True)
    focus_short = Column(Float, nullable=True)
    focus_spread = Column(Float, nullable=True)
    focus_net = Column(Float, nullable=True)
    focus_pct_oi_long = Column(Float, nullable=True)
    focus_pct_oi_short = Column(Float, nullable=True)
    focus_pct_oi_net = Column(Float, nullable=True)
    focus_change_long = Column(Float, nullable=True)
    focus_change_short = Column(Float, nullable=True)
    focus_change_net = Column(Float, nullable=True)
    traders_focus_long = Column(Integer, nullable=True)
    traders_focus_short = Column(Integer, nullable=True)

    # Institutional Counterparties (Asset Managers / Producers & Dealers / Swap Dealers)
    asset_mgr_long = Column(Float, nullable=True)
    asset_mgr_short = Column(Float, nullable=True)
    asset_mgr_net = Column(Float, nullable=True)
    dealer_long = Column(Float, nullable=True)
    dealer_short = Column(Float, nullable=True)
    dealer_net = Column(Float, nullable=True)
    other_long = Column(Float, nullable=True)
    other_short = Column(Float, nullable=True)
    other_net = Column(Float, nullable=True)

    # Matching Tuesday futures price & Estimated Dollar Notional ($B)
    underlying_price = Column(Float, nullable=True)
    est_notional_b = Column(Float, nullable=True)

    source_dataset = Column(String(32), nullable=False, default="gpe5-46if")
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("symbol", "report_mode", "report_date", name="uq_cftc_sym_mode_date"),
        Index("idx_cftc_mode_date", "report_mode", "report_date"),
        Index("idx_cftc_sym_mode_date", "symbol", "report_mode", "report_date"),
    )


class CtaPositioningRecordDB(Base):
    """
    Persisted daily & live systematic CTA trend-following positioning series computed strictly
    from real futures market OHLCV & live quotes (Yahoo Finance).
    Explicitly labeled model-derived from real futures prices.
    """
    __tablename__ = "cta_positioning_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(24), nullable=False, index=True)  # ES, NQ, RTY, YM, US_EQ_COMP, ZN, GC, CL, ...
    asset_class = Column(String(24), nullable=False, index=True)  # equities | rates | commodities | fx | composite
    obs_date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD

    close_price = Column(Float, nullable=True)
    daily_return_pct = Column(Float, nullable=True)

    # Multi-horizon volatility-adjusted trend signals [-100, +100]
    short_signal = Column(Float, nullable=True)
    med_signal = Column(Float, nullable=True)
    long_signal = Column(Float, nullable=True)
    composite_signal = Column(Float, nullable=True)  # unscaled trend signal [-100, +100]

    # Volatility targeting overlay & final CTA position [-100, +100]
    realized_vol_pct = Column(Float, nullable=True)
    vol_scalar = Column(Float, nullable=True)
    cta_position_pct = Column(Float, nullable=True)

    # Trigger pivot levels (exact price where trend flips)
    pivot_short = Column(Float, nullable=True)
    pivot_med = Column(Float, nullable=True)
    pivot_long = Column(Float, nullable=True)

    is_live_quote = Column(Integer, nullable=False, default=0)
    quote_timestamp = Column(String(40), nullable=True)
    source = Column(String(64), nullable=False, default="yahoo_futures_cta_model")
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("symbol", "obs_date", name="uq_cta_sym_date"),
        Index("idx_cta_sym_date", "symbol", "obs_date"),
    )


class CtaReferenceSnapshotDB(Base):
    """
    Persisted official real-money CTA ETF daily disclosures & benchmark tracking:
      - Simplify Managed Futures Strategy ETF (`CTA`) official daily futures book from simplify.us
      - Benchmark Managed Futures ETF daily prices (`DBMF`, `KMLM`, `CTA`) for empirical model validation
    """
    __tablename__ = "cta_reference_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    snapshot_type = Column(String(32), nullable=False, index=True)  # simplify_cta_book | cta_benchmark_etfs
    as_of_date = Column(String(10), nullable=False, index=True)
    payload_json = Column(Text, nullable=False)
    source_url = Column(String(256), nullable=True)
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

    __table_args__ = (
        UniqueConstraint("snapshot_type", "as_of_date", name="uq_cta_ref_type_date"),
    )
