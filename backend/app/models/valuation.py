from __future__ import annotations
from typing import Any, Dict, List, Optional, Tuple
from datetime import date, datetime
from ..config import VALUATION_METHOD_VERSION
from pydantic import BaseModel, Field, model_validator, AliasChoices, computed_field
from ..analytics.market_calendar import US_EASTERN, add_us_business_days, equity_close, is_us_equity_trading_day


# ---------------------------------------------------------------------------
# Normalized Provider / Analytics Internal Models (Provider-Independent)
# ---------------------------------------------------------------------------

class IndexConstituentHolding(BaseModel):
    index_id: str  # NDX | SPX | DJI
    ticker: str
    cik: str
    company_name: str
    etf_weight_pct: float
    sector: Optional[str] = None
    all_tickers: List[str] = Field(default_factory=list)
    holdings_source: str = "official_etf"
    holdings_as_of: Optional[str] = None


class Filing(BaseModel):
    end_date: str = Field(validation_alias=AliasChoices("end_date", "period_end"))
    period_start: Optional[str] = None
    filed_date: Optional[str] = None
    available_at: Optional[str] = None
    available_date: Optional[str] = None
    accession_number: Optional[str] = None
    statement_type: Optional[str] = None
    source: str = "SEC CompanyFacts"
    revision_version: str = ""
    priority: int = 0
    components: List[dict] = Field(default_factory=list)

    @computed_field
    @property
    def period_end(self) -> str:
        return self.end_date

    @model_validator(mode="after")
    def availability(self):
        try:
            end = date.fromisoformat(self.end_date)
            if self.period_start and date.fromisoformat(self.period_start) > end:
                raise ValueError
            if self.available_at:
                stamp = datetime.fromisoformat(self.available_at)
                if stamp.tzinfo is None:
                    raise ValueError
                local = stamp.astimezone(US_EASTERN)
                day = local.date()
                if not is_us_equity_trading_day(day) or local.time() > equity_close(day):
                    day = add_us_business_days(day, 1)
                self.filed_date = self.filed_date or local.date().isoformat()
            else:
                day = add_us_business_days(date.fromisoformat(self.filed_date), 1)
            if self.available_date:
                day = max(day, date.fromisoformat(self.available_date))
            if day < end:
                raise ValueError
            self.available_date = day.isoformat()
            self.revision_version = self.revision_version or self.accession_number or self.available_at or self.filed_date
        except (ValueError, TypeError, OverflowError):
            self.available_date = None
        return self

    def sequence(self):
        return (self.available_date or "", self.filed_date or "",
                datetime.fromisoformat(self.available_at).timestamp() if self.available_at and self.available_date else 0,
                self.revision_version, -self.priority)


class FundamentalObservation(Filing):
    value: float
    currency: str = "USD"


class ShareObservation(Filing):
    shares: float


class CompanyFundamentals(BaseModel):
    cik: str
    entity_name: str = ""
    is_financial_xbrl: bool = False
    financial_since: Optional[str] = None
    raw_facts: Dict[str, List[FundamentalObservation]] = Field(default_factory=dict)
    rejected_undated: int = 0
    revenue_ttm: List[FundamentalObservation] = Field(default_factory=list)
    net_income_ttm: List[FundamentalObservation] = Field(default_factory=list)
    book_equity: List[FundamentalObservation] = Field(default_factory=list)
    ocf_ttm: List[FundamentalObservation] = Field(default_factory=list)
    capex_ttm: List[FundamentalObservation] = Field(default_factory=list)
    shares: List[ShareObservation] = Field(default_factory=list)


class PricePoint(BaseModel):
    date: str  # YYYY-MM-DD
    close: float  # split-adjusted close from market feed


class StockPriceHistory(BaseModel):
    split_adjusted: bool = False
    ticker: str
    prices: List[PricePoint] = Field(default_factory=list)
    # List of (split_date YYYY-MM-DD, numerator / denominator ratio)
    splits: List[Tuple[str, float]] = Field(default_factory=list)


class IndexValuationPoint(BaseModel):
    index_id: str  # NDX | SPX | DJI
    basis: str  # ex_financials | all
    obs_date: str  # YYYY-MM-DD
    index_price: Optional[float] = None

    pe: Optional[float] = None
    ps: Optional[float] = None
    pb: Optional[float] = None
    pcf: Optional[float] = None
    p_fcf: Optional[float] = None
    fcf_yield_pct: Optional[float] = None

    total_market_cap_t: Optional[float] = None
    ttm_net_income_b: Optional[float] = None
    ttm_revenue_b: Optional[float] = None
    book_equity_b: Optional[float] = None
    ttm_ocf_b: Optional[float] = None
    ttm_capex_b: Optional[float] = None
    ttm_fcf_b: Optional[float] = None

    constituent_count: int = 0
    covered_pe: int = 0
    covered_ps: int = 0
    covered_pb: int = 0
    covered_pcf: int = 0
    covered_fcf: int = 0

    weighting_method: str = "market_cap"


class ConstituentSnapshot(BaseModel):
    filing_audit: Dict[str, Any] = Field(default_factory=dict)
    index_id: str
    cik: str
    ticker: str
    company_name: str
    sector: Optional[str] = None
    is_financial: bool = False

    etf_weight_pct: Optional[float] = None
    price_usd: Optional[float] = None
    price_date: Optional[str] = None
    market_cap_b: Optional[float] = None

    ttm_revenue_b: Optional[float] = None
    ttm_net_income_b: Optional[float] = None
    book_equity_b: Optional[float] = None
    ttm_ocf_b: Optional[float] = None
    ttm_capex_b: Optional[float] = None
    ttm_fcf_b: Optional[float] = None

    pe: Optional[float] = None
    ps: Optional[float] = None
    pb: Optional[float] = None
    pcf: Optional[float] = None
    p_fcf: Optional[float] = None
    fcf_yield_pct: Optional[float] = None

    latest_period_end: Optional[str] = None
    latest_filed: Optional[str] = None
    reporting_currency: str = "USD"
    share_calibration: str = "sec_as_filed"
    holdings_source: str = "official_etf"


# ---------------------------------------------------------------------------
# Public API Response Models
# ---------------------------------------------------------------------------

class MetricSummaryStats(BaseModel):
    metric: str  # pe | ps | pb | pcf | p_fcf | fcf_yield_pct | ttm_fcf_b
    latest: Optional[float] = None
    change_1w: Optional[float] = None
    change_1m: Optional[float] = None
    change_1y: Optional[float] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    std: Optional[float] = None
    plus_1sd: Optional[float] = None
    minus_1sd: Optional[float] = None
    min_val: Optional[float] = None
    max_val: Optional[float] = None
    percentile: Optional[float] = None  # 0-100 within selected window
    regime: str = "unavailable"  # low | fair | elevated | extreme | unavailable
    sample_count: int = 0


class IndexValuationSummaryCard(BaseModel):
    index_id: str  # NDX | SPX | DJI
    name_zh: str
    name_en: str
    benchmark_ticker: str  # ^NDX | ^GSPC | ^DJI
    etf_proxy: str  # QQQ/XQQ | SPY | DIA
    weighting_label_zh: str
    weighting_label_en: str

    as_of_date: Optional[str] = None
    index_price: Optional[float] = None
    price_change_1y_pct: Optional[float] = None
    total_market_cap_t: Optional[float] = None
    ttm_revenue_b: Optional[float] = None
    ttm_net_income_b: Optional[float] = None
    book_equity_b: Optional[float] = None
    ttm_ocf_b: Optional[float] = None
    ttm_capex_b: Optional[float] = None
    ttm_fcf_b: Optional[float] = None

    constituent_count: int = 0
    covered_pe: int = 0
    covered_ps: int = 0
    covered_pb: int = 0
    covered_pcf: int = 0
    covered_fcf: int = 0

    pe: MetricSummaryStats
    ps: MetricSummaryStats
    pb: MetricSummaryStats
    pcf: MetricSummaryStats
    p_fcf: MetricSummaryStats
    fcf_yield_pct: MetricSummaryStats
    ttm_fcf: MetricSummaryStats


class MultiIndexChartRow(BaseModel):
    date: str
    ndx: Optional[float] = None
    spx: Optional[float] = None
    dji: Optional[float] = None


class FcfBreakdownRow(BaseModel):
    date: str
    ocf_b: Optional[float] = None
    capex_b: Optional[float] = None
    fcf_b: Optional[float] = None
    fcf_yield_pct: Optional[float] = None
    p_fcf: Optional[float] = None


class SpreadChartRow(BaseModel):
    date: str
    ndx_minus_spx_pe: Optional[float] = None
    spx_minus_dji_pe: Optional[float] = None
    ndx_minus_spx_ps: Optional[float] = None
    ndx_minus_spx_fcf_yield: Optional[float] = None


class IndexValuationCharts(BaseModel):
    pe: List[MultiIndexChartRow] = Field(default_factory=list)
    ps: List[MultiIndexChartRow] = Field(default_factory=list)
    pb: List[MultiIndexChartRow] = Field(default_factory=list)
    pcf: List[MultiIndexChartRow] = Field(default_factory=list)
    p_fcf: List[MultiIndexChartRow] = Field(default_factory=list)
    fcf_yield_pct: List[MultiIndexChartRow] = Field(default_factory=list)
    ttm_fcf_b: List[MultiIndexChartRow] = Field(default_factory=list)
    index_price_rebased: List[MultiIndexChartRow] = Field(default_factory=list)
    spreads: List[SpreadChartRow] = Field(default_factory=list)
    fcf_breakdown_by_index: Dict[str, List[FcfBreakdownRow]] = Field(default_factory=dict)


class ValuationMetadata(BaseModel):
    mode: str = "point_in_time"
    method_version: str = VALUATION_METHOD_VERSION
    survivorship_bias: bool = True
    sources: List[str] = Field(default_factory=list)
    methodology_summary_zh: str = ""
    methodology_summary_en: str = ""
    basis: str = "ex_financials"
    years: int = 5
    is_stale: bool = False
    warnings: List[str] = Field(default_factory=list)


class ValuationDashboardResponse(BaseModel):
    as_of_date: Optional[str] = None
    last_synced_at: Optional[str] = None
    basis: str = "ex_financials"
    years: int = 5
    indices: List[IndexValuationSummaryCard] = Field(default_factory=list)
    charts: IndexValuationCharts
    metadata: ValuationMetadata
    status_message: Optional[str] = None
    status_message_en: Optional[str] = None


class ValuationConstituentsResponse(BaseModel):
    index_id: str
    as_of_date: Optional[str] = None
    total_count: int = 0
    financial_count: int = 0
    constituents: List[ConstituentSnapshot] = Field(default_factory=list)
