from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LiquidityRawPoint(BaseModel):
    """Normalized provider-independent observation for a macro liquidity series."""
    series_id: str
    obs_date: str  # YYYY-MM-DD
    value: Optional[float] = None  # Strictly None when unavailable; never 0
    meta: Dict[str, Any] = Field(default_factory=dict)
    source: str = "unknown"


class LiquiditySparkPoint(BaseModel):
    date: str
    value: float
    meta: Optional[Dict[str, Any]] = None


class LiquidityThresholdBand(BaseModel):
    regime: str  # loose | normal | caution | stress
    label_zh: str
    label_en: str = ""
    range_text: str
    meaning_zh: str
    meaning_en: str = ""


class LiquidityAuditComponent(BaseModel):
    label: str
    label_en: Optional[str] = None
    value_text: str
    date: Optional[str] = None
    note: Optional[str] = None
    note_en: Optional[str] = None


class LiquidityIndicatorCard(BaseModel):
    id: str
    name_zh: str
    name_en: str
    short_label: str
    short_label_en: str = ""
    pillar: str  # money_market | balance_sheet | credit_funding | treasury_depth | systemic_stress
    pillar_zh: str
    pillar_en: str = ""
    is_core: bool = True  # True for all 12 indicators requested in user's reference image
    direction: str = "higher_is_worse"  # higher_is_worse | lower_is_worse | contextual
    frequency: str = "daily"  # daily | weekly | monthly
    unit: str = ""
    decimals: int = 2

    # Current snapshot
    status: str = "unavailable"  # loose | normal | caution | stress | contextual | unavailable
    status_label_zh: str = "数据缺失"
    status_label_en: str = "Unavailable"
    latest_value: Optional[float] = None
    display_value: str = "N/A"
    latest_date: Optional[str] = None
    is_stale: bool = False
    stale_days: Optional[int] = None

    # Historical deltas & distribution
    prev_value: Optional[float] = None
    change_1p: Optional[float] = None
    change_1p_text: Optional[str] = None
    change_1m: Optional[float] = None
    change_1m_text: Optional[str] = None
    change_3m: Optional[float] = None
    percentile_1y: Optional[float] = None  # 0-100 empirical 1Y percentile
    stress_score: Optional[float] = None  # 0-100 normalized stress (0=loose, 100=severe stress)
    min_1y: Optional[float] = None
    max_1y: Optional[float] = None
    median_1y: Optional[float] = None
    sample_count: int = 0

    # Dynamic reading interpretation & educational guides (Bilingual ZH + EN)
    reading_headline_zh: str = ""
    reading_headline_en: str = ""
    reading_interpretation_zh: str = ""
    reading_interpretation_en: str = ""
    what_it_measures_zh: str = ""
    what_it_measures_en: str = ""
    how_to_read_zh: str = ""
    how_to_read_en: str = ""
    caveat_zh: Optional[str] = None
    caveat_en: Optional[str] = None
    threshold_bands: List[LiquidityThresholdBand] = Field(default_factory=list)
    reference_lines: List[Dict[str, Any]] = Field(default_factory=list)

    # Audit & Provenance
    source_name: str = ""
    source_series: str = ""
    source_url: Optional[str] = None
    formula_text: Optional[str] = None
    components: List[LiquidityAuditComponent] = Field(default_factory=list)
    latest_meta: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    warnings_en: List[str] = Field(default_factory=list)

    # Mini sparkline for card
    sparkline: List[LiquiditySparkPoint] = Field(default_factory=list)


class LiquidityPillarSummary(BaseModel):
    pillar: str
    name_zh: str
    name_en: str
    stress_score: Optional[float] = None  # 0-100
    status: str = "unavailable"
    status_label_zh: str = "N/A"
    status_label_en: str = "N/A"
    valid_count: int = 0
    total_count: int = 0
    summary_zh: str = ""
    summary_en: str = ""


class LiquidityExecutiveDiagnosis(BaseModel):
    composite_stress_score: Optional[float] = None  # 0-100 (0=abundant/loose, 100=acute crisis)
    regime: str = "unavailable"  # loose | normal | caution | stress | unavailable
    regime_label_zh: str = "数据未同步"
    regime_label_en: str = "Not Synced"
    headline_zh: str = ""
    headline_en: str = ""
    narrative_zh: str = ""
    narrative_en: str = ""
    key_signals_zh: List[str] = Field(default_factory=list)
    key_signals_en: List[str] = Field(default_factory=list)
    watchpoints_zh: List[str] = Field(default_factory=list)
    watchpoints_en: List[str] = Field(default_factory=list)
    core_available_count: int = 0
    core_total_count: int = 12
    total_available_count: int = 0
    total_indicator_count: int = 0


class LiquidityStructuralSnapshots(BaseModel):
    """Dedicated structured histories powering the interactive multi-panel charts."""
    net_liquidity_series: List[Dict[str, Any]] = Field(default_factory=list)
    rde_band_series: List[Dict[str, Any]] = Field(default_factory=list)
    money_market_series: List[Dict[str, Any]] = Field(default_factory=list)
    ofr_components_series: List[Dict[str, Any]] = Field(default_factory=list)
    treasury_depth_series: List[Dict[str, Any]] = Field(default_factory=list)
    yield_curve_snapshots: List[Dict[str, Any]] = Field(default_factory=list)
    real_rates_series: List[Dict[str, Any]] = Field(default_factory=list)


class LiquidityMetadata(BaseModel):
    sources: List[str] = Field(default_factory=list)
    delay_label: str = "OFFICIAL PUBLIC FEEDS (T-1 / WEEKLY H.4.1 / MONTHLY RDE)"
    methodology_version: str = "1.0.0"
    lookback_days: int = 365
    zero_fabrication_policy: str = "All readings strictly sourced from FRED, NY Fed, Federal Reserve Board, U.S. Treasury OFR, and ICE/Yahoo ^MOVE. Missing data displays N/A."


class LiquidityDashboardResponse(BaseModel):
    as_of_date: Optional[str] = None
    last_synced_at: Optional[str] = None
    status_message: Optional[str] = None
    status_message_en: Optional[str] = None
    diagnosis: LiquidityExecutiveDiagnosis
    pillars: List[LiquidityPillarSummary] = Field(default_factory=list)
    indicators: List[LiquidityIndicatorCard] = Field(default_factory=list)
    structural: LiquidityStructuralSnapshots = Field(default_factory=LiquidityStructuralSnapshots)
    metadata: LiquidityMetadata = Field(default_factory=LiquidityMetadata)


class LiquidityIndicatorHistoryResponse(BaseModel):
    indicator: LiquidityIndicatorCard
    history: List[LiquiditySparkPoint] = Field(default_factory=list)
    lookback_days: int = 730
