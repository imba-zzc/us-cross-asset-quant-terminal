from __future__ import annotations
from typing import Optional, List, Literal, Dict, Any
from pydantic import BaseModel, Field


class CdsEntityConfig(BaseModel):
    symbol: str
    name: str
    category: Literal["big_tech", "neocloud", "benchmark"]
    subsector: str
    red_code: Optional[str] = None
    standard_coupon_bps: float = 100.0
    default_regime: Literal["above_coupon", "below_coupon"] = "below_coupon"
    is_points_upfront: bool = False
    color: str = "#38bdf8"
    match_patterns: List[str] = Field(default_factory=list)
    coverage_note: Optional[str] = None


class CdsSampleTrade(BaseModel):
    dissemination_id: Optional[str] = None
    execution_timestamp: Optional[str] = None
    maturity_date: Optional[str] = None
    tenor_years: Optional[float] = None
    notional_display: Optional[str] = None
    coupon_bps: Optional[float] = None
    upfront_amount: Optional[float] = None
    upfront_pct: Optional[float] = None
    reported_spread_bps: Optional[float] = None
    derived_par_spread_bps: Optional[float] = None
    method: str = "isda_upfront_implied"
    platform: Optional[str] = None
    cleared: Optional[str] = None


class CdsDailyObservation(BaseModel):
    mode: Literal["causal"] = "causal"
    method_version: Literal["cds-v2"] = "cds-v2"
    direct_anchor_bps: Optional[float] = None
    anchor_date: Optional[str] = None
    anchor_age_days: Optional[int] = None
    anchor_bps: Optional[float] = None
    confidence: str = "high"
    directions: List[dict] = Field(default_factory=list)
    symbol: str
    entity_name: str
    category: Literal["big_tech", "neocloud", "benchmark"]
    trade_date: str

    par_spread_bps: Optional[float] = None
    spread_min_bps: Optional[float] = None
    spread_max_bps: Optional[float] = None
    upfront_pct: Optional[float] = None
    standard_coupon_bps: Optional[float] = None
    implied_pd_5y_pct: Optional[float] = None

    tenor_label: str = "5Y"
    maturity_date: Optional[str] = None
    tenor_years: Optional[float] = None

    # Multi-tenor credit curve (extracted from same DTCC SEC SBSDR tape when trades exist)
    spread_1y_bps: Optional[float] = None
    spread_3y_bps: Optional[float] = None
    spread_10y_bps: Optional[float] = None
    slope_1s5s_bps: Optional[float] = None   # 5Y - 1Y (< 0 = inverted stress)
    slope_5s10s_bps: Optional[float] = None  # 10Y - 5Y

    trade_count: int = 0
    direct_spread_count: int = 0
    upfront_implied_count: int = 0

    pricing_method: str = "unavailable"
    risk_free_rate: Optional[float] = None
    rate_source: Optional[str] = None
    recovery_rate: float = 0.40

    red_code: Optional[str] = None
    data_source: str = "DTCC_SEC_SBSDR"
    status: str = "valid"
    warnings: List[str] = Field(default_factory=list)
    sample_trades: List[CdsSampleTrade] = Field(default_factory=list)


class CdsSparkPoint(BaseModel):
    trade_date: str
    par_spread_bps: float


class CdsEntityOverview(BaseModel):
    symbol: str
    name: str
    category: Literal["big_tech", "neocloud", "benchmark"]
    subsector: str
    red_code: Optional[str] = None
    color: str = "#38bdf8"
    standard_coupon_bps: float = 100.0

    latest_date: Optional[str] = None
    par_spread_bps: Optional[float] = None
    upfront_pct: Optional[float] = None
    implied_pd_5y_pct: Optional[float] = None
    tenor_label: str = "5Y"
    maturity_date: Optional[str] = None

    change_1d_bps: Optional[float] = None
    change_5d_bps: Optional[float] = None
    change_30d_bps: Optional[float] = None
    period_low_bps: Optional[float] = None
    period_high_bps: Optional[float] = None

    # Multi-tenor Credit Curve & Inversion
    spread_1y_bps: Optional[float] = None
    spread_3y_bps: Optional[float] = None
    spread_10y_bps: Optional[float] = None
    slope_1s5s_bps: Optional[float] = None
    slope_5s10s_bps: Optional[float] = None
    is_curve_inverted: bool = False

    # Excess Credit Spread vs Benchmark Basis
    spread_vs_ig_bps: Optional[float] = None
    spread_vs_hy_bps: Optional[float] = None

    # Cross-Asset Options Linkage (when overlapping with Options universe)
    options_symbol: Optional[str] = None
    options_iv_rank: Optional[float] = None
    options_skew_score: Optional[float] = None
    options_raw_skew_vol: Optional[float] = None
    options_atm_iv: Optional[float] = None

    # Forward Hazard Curve & Merton Structural Fair-Value CDS Benchmark
    forward_hazard_curve: Optional[Dict[str, Any]] = None
    merton_fair_cds_bps: Optional[float] = None
    merton_residual_bps: Optional[float] = None
    merton_implied_leverage: Optional[float] = None

    active_days_count: int = 0
    total_trades_count: int = 0
    latest_trade_count: int = 0
    pricing_method: str = "unavailable"
    data_source: str = "DTCC_SEC_SBSDR"
    status: Literal["active", "sparse", "unavailable"] = "unavailable"
    is_stale: bool = False
    stale_days: Optional[int] = None
    coverage_note: Optional[str] = None
    sparkline: List[CdsSparkPoint] = Field(default_factory=list)


class CdsDashboardSummary(BaseModel):
    big_tech_median_bps: Optional[float] = None
    big_tech_active_count: int = 0
    big_tech_total_count: int = 0

    neocloud_leader_symbol: Optional[str] = None
    neocloud_leader_bps: Optional[float] = None
    neocloud_active_count: int = 0
    neocloud_total_count: int = 0

    widest_mover_symbol: Optional[str] = None
    widest_mover_30d_bps: Optional[float] = None

    cdx_ig_bps: Optional[float] = None
    cdx_hy_bps: Optional[float] = None
    total_trade_prints: int = 0


class CdsMetadata(BaseModel):
    mode: str = "causal"
    method_version: str = "cds-v2"
    anchor_max_age_days: Optional[int] = None
    primary_source: str = "DTCC SEC SBSDR Public Price Dissemination"
    benchmark_source: str = "DTCC CFTC Public Price Dissemination (CDX.NA.IG / CDX.NA.HY)"
    rate_source: str = "U.S. Department of the Treasury 5Y Par Yield"
    pricing_model: str = "ISDA CDS Standard Model (Flat Hazard Rate, 40% Recovery)"
    feed_type: str = "EOD CUMULATIVE TRADE TAPE"
    delay_label: str = "T-1 EOD DISSEMINATED"
    recovery_rate: float = 0.40


class CdsDashboardResponse(BaseModel):
    metadata: CdsMetadata
    as_of_date: Optional[str] = None
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None
    lookback_days: int = 90
    summary: CdsDashboardSummary
    entities: List[CdsEntityOverview]
    series: List[Dict[str, Any]]  # [{ "date": "YYYY-MM-DD", "ORCL": 365.0, "CRWV": 1386.4, ... }]
    basis_series: List[Dict[str, Any]] = Field(default_factory=list)  # spread minus CDX.NA.IG per date
    status_message: Optional[str] = None


class CdsEntityHistoryResponse(BaseModel):
    entity: CdsEntityOverview
    history: List[CdsDailyObservation]
    message: Optional[str] = None
