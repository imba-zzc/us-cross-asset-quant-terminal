from __future__ import annotations
from typing import Optional, List, Literal, Any, Dict
from pydantic import BaseModel, Field
from .market_data import ProviderMetadata

class ContractDetail(BaseModel):
    strike: float
    option_type: Literal["call", "put"]
    bid: float
    ask: float
    mid: float
    iv: float
    delta: float


class SmilePoint(BaseModel):
    strike: float
    moneyness_pct: float
    delta: float
    iv: float
    option_type: Literal["call", "put"]
    bid: Optional[float] = None
    ask: Optional[float] = None
    bucket: Optional[str] = None


TermMethod = Literal["single_expiry", "constant_maturity_total_variance"]


class WingEvidence(BaseModel):
    target_delta: float
    effective_delta: Optional[float] = None
    iv: Optional[float] = None
    selection_method: Literal["interpolated", "nearest", "none"] = "none"
    source_contracts: List[ContractDetail] = Field(default_factory=list)


class TermInput(BaseModel):
    expiration: str
    dte: int
    weight: float
    implied_forward: Optional[float]
    implied_carry: Optional[float]
    risk_free_rate: Optional[float]
    atm_iv: Optional[float]
    put_25d_iv: Optional[float]
    call_25d_iv: Optional[float]
    put_contract_details: Optional[WingEvidence]
    call_contract_details: Optional[WingEvidence]
    forward_sample_count: Optional[int]
    forward_dispersion: Optional[float]
    raw_put_skew: Optional[float]
    status: str
    warnings: List[str]


class OptionContractSummary(WingEvidence):
    selection_method: Literal["interpolated", "nearest", "none", "total_variance"] = "none"
    term_method: TermMethod = "single_expiry"
    term_inputs: List[TermInput] = Field(default_factory=list)


class Chain(BaseModel):
    expiration: str
    forward: float
    rate: float
    carry: float
    quality: str = "filtered_nbbo_local_bsm"
    quotes: List[ContractDetail]
    forward_sample_count: Optional[int] = None
    forward_warnings: List[str] = Field(default_factory=list)
    dte: Optional[int] = None


class TickerSkewRecord(BaseModel):
    term_method: TermMethod = "single_expiry"
    term_inputs: List[TermInput] = Field(default_factory=list)
    chains: List[Chain] = Field(default_factory=list, exclude=True)
    symbol: str
    valuation_date: str

    underlying_price: Optional[float] = None
    underlying_price_source: Optional[str] = None

    expiration: Optional[str] = None
    dte: Optional[int] = None

    risk_free_rate: Optional[float] = None
    rate_source: Optional[str] = None

    implied_forward: Optional[float] = None
    implied_carry: Optional[float] = None

    put_25d_iv: Optional[float] = None
    put_25d_delta: Optional[float] = None

    call_25d_iv: Optional[float] = None
    call_25d_delta: Optional[float] = None

    atm_iv: Optional[float] = None
    atm_method: Optional[str] = None

    raw_put_skew: Optional[float] = None
    raw_put_skew_vol_points: Optional[float] = None

    skew_score: Optional[float] = None
    skew_score_method: Optional[Literal["52w_rank", "cross_sectional_percentile"]] = None
    cross_sectional_percentile: Optional[float] = None
    skew_rank_52w: Optional[float] = None
    skew_range_source: Optional[str] = None
    historical_percentile_1y: Optional[float] = None
    skew_52w_low: Optional[float] = None
    skew_52w_high: Optional[float] = None

    classification: Literal["high", "balanced", "low", "unavailable"] = "unavailable"

    # IV Rank Metrics
    iv_rank: Optional[float] = None
    iv_classification: Literal["high", "neutral", "low", "unavailable"] = "unavailable"
    iv_52w_low: Optional[float] = None
    iv_52w_high: Optional[float] = None

    # Volatility Term Structure (30D vs 90D ATM IV)
    iv_90d: Optional[float] = None
    term_slope_30_90: Optional[float] = None  # (atm_iv - iv_90d) * 100 in vol points (>0 = backwardation)
    term_expiration: Optional[str] = None
    term_dte: Optional[int] = None

    # Enriched Volatility & Flow Analytics (Free EOD + Local History)
    hv20: Optional[float] = None
    hv30: Optional[float] = None
    vrp_vol_points: Optional[float] = None  # (atm_iv - hv20) * 100
    iv_rv_ratio: Optional[float] = None     # atm_iv / hv20
    butterfly_25d_vol_points: Optional[float] = None  # (0.5*(put25+call25) - atm) * 100
    normalized_skew: Optional[float] = None  # raw_put_skew / atm_iv
    implied_move_pct: Optional[float] = None
    implied_move_usd: Optional[float] = None
    put_volume: Optional[int] = None
    call_volume: Optional[int] = None
    put_call_volume_ratio: Optional[float] = None
    volume_spike_ratio: Optional[float] = None  # today total opt vol / trailing 20D avg
    smile_points: List[SmilePoint] = Field(default_factory=list)
    smile_source: Optional[str] = None  # "full_chain_smile" | "3pt_anchor"

    # Dynamic 1D / 5D Movers & Regime Shift Tracking
    skew_score_chg_1d: Optional[float] = None
    skew_score_chg_5d: Optional[float] = None
    iv_rank_chg_1d: Optional[float] = None
    iv_rank_chg_5d: Optional[float] = None
    raw_skew_chg_1d: Optional[float] = None
    term_slope_chg_1d: Optional[float] = None
    regime_key: Optional[str] = None
    prev_regime_key: Optional[str] = None
    regime_shifted: bool = False

    # Cross-Asset 5Y CDS Linkage (populated when symbol overlaps CDS universe)
    cds_symbol: Optional[str] = None
    cds_5y_bps: Optional[float] = None
    cds_change_5d_bps: Optional[float] = None
    cds_change_30d_bps: Optional[float] = None

    # Forward Volatility, Local Second-Order Greeks, Risk-Neutral Tail & Earnings Calendar
    forward_vol_30_90_pct: Optional[float] = None
    is_calendar_arb: bool = False
    next_earnings_date: Optional[str] = None
    days_to_earnings: Optional[int] = None
    earnings_implied_move_pct: Optional[float] = None
    local_greeks: Optional[Dict[str, Any]] = None  # atm / put_25d / call_25d local BSM Greeks
    tail_probs: Optional[Dict[str, Any]] = None    # Breeden-Litzenberger P(<-10%), P(<-20%), PDF points

    # Metadata & Provenance
    range_source: Optional[str] = None  # "db_rolling_52w" | "config_baseline"
    sector: Optional[str] = None

    iv_method: str = "local_bsm"
    delta_method: str = "local_bsm"
    carry_method: str = "put_call_parity"

    status: str = "valid"
    warnings: List[str] = Field(default_factory=list)

    put_contract_details: Optional[OptionContractSummary] = None
    call_contract_details: Optional[OptionContractSummary] = None

    forward_sample_count: Optional[int] = None
    forward_dispersion: Optional[float] = None
    provider: str = "thetadata"

class DashboardSummary(BaseModel):
    # Put Skew Summary
    high: int = 0
    balanced: int = 0
    low: int = 0
    unavailable: int = 0
    high_pct: float = 0.0
    balanced_pct: float = 0.0
    low_pct: float = 0.0

    # IV Rank Summary (High Vol >= 60, Neutral 30-60, Low Vol < 30)
    iv_high: int = 0
    iv_neutral: int = 0
    iv_low: int = 0
    iv_unavailable: int = 0
    iv_high_pct: float = 0.0
    iv_neutral_pct: float = 0.0
    iv_low_pct: float = 0.0

class DashboardResponse(BaseModel):
    coverage: Optional[Dict[str, Any]] = None
    skew_score_method: Literal["52w_rank", "cross_sectional_percentile"]
    provider: ProviderMetadata
    valuation_date: Optional[str] = None
    summary: DashboardSummary
    items: List[TickerSkewRecord]
    is_stale: bool = False
    status_message: Optional[str] = None

class HistoricalSkewPoint(BaseModel):
    term_method: TermMethod = "single_expiry"
    valuation_date: str
    expiration: Optional[str] = None
    dte: Optional[int] = None
    raw_put_skew_vol_points: Optional[float] = None
    skew_score: Optional[float] = None
    skew_score_method: Optional[Literal["52w_rank", "cross_sectional_percentile"]] = None
    cross_sectional_percentile: Optional[float] = None
    skew_rank_52w: Optional[float] = None
    skew_range_source: Optional[str] = None
    iv_rank: Optional[float] = None
    atm_iv: Optional[float] = None
    put_25d_iv: Optional[float] = None
    call_25d_iv: Optional[float] = None
    iv_90d: Optional[float] = None
    term_slope_30_90: Optional[float] = None
    underlying_price: Optional[float] = None
    hv20: Optional[float] = None
    vrp_vol_points: Optional[float] = None
    butterfly_25d_vol_points: Optional[float] = None
    normalized_skew: Optional[float] = None
    put_call_volume_ratio: Optional[float] = None
    smile_points: List[SmilePoint] = Field(default_factory=list)
    smile_source: Optional[str] = None


class TickerHistoryResponse(BaseModel):
    comparison_dates: Dict[str, str] = Field(default_factory=dict)
    symbol: str
    history: List[HistoricalSkewPoint]
    message: Optional[str] = None
