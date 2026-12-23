from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field


@dataclass(frozen=True)
class PositioningContractSpec:
    symbol: str
    cftc_code: str
    report_type: str  # "tff" | "disaggregated"
    asset_class: str  # "equities" | "rates" | "commodities" | "fx"
    name_zh: str
    name_en: str
    yahoo_symbol: Optional[str]
    notional_multiplier: Optional[float]  # USD notional = contracts * multiplier * yahoo_price
    in_cta_model: bool = True
    target_vol_pct: float = 15.0  # Annualized CTA volatility target (%)
    equity_cta_weight: float = 0.0  # Weight in US Equity Composite CTA Index
    note_zh: Optional[str] = None
    note_en: Optional[str] = None


POSITIONING_CONTRACTS: Tuple[PositioningContractSpec, ...] = (
    # ---------------- US Equity Indices (CFTC TFF: Leveraged Funds) ----------------
    PositioningContractSpec(
        symbol="ES",
        cftc_code="13874A",
        report_type="tff",
        asset_class="equities",
        name_zh="标普500 E-mini (ES)",
        name_en="E-mini S&P 500 (ES)",
        yahoo_symbol="ES=F",
        notional_multiplier=50.0,
        in_cta_model=True,
        target_vol_pct=15.0,
        equity_cta_weight=0.50,
    ),
    PositioningContractSpec(
        symbol="NQ",
        cftc_code="209742",
        report_type="tff",
        asset_class="equities",
        name_zh="纳斯达克100 E-mini (NQ)",
        name_en="E-mini Nasdaq-100 (NQ)",
        yahoo_symbol="NQ=F",
        notional_multiplier=20.0,
        in_cta_model=True,
        target_vol_pct=18.0,
        equity_cta_weight=0.25,
    ),
    PositioningContractSpec(
        symbol="RTY",
        cftc_code="239742",
        report_type="tff",
        asset_class="equities",
        name_zh="罗素2000 E-mini (RTY)",
        name_en="E-mini Russell 2000 (RTY)",
        yahoo_symbol="RTY=F",
        notional_multiplier=50.0,
        in_cta_model=True,
        target_vol_pct=18.0,
        equity_cta_weight=0.15,
    ),
    PositioningContractSpec(
        symbol="YM",
        cftc_code="124603",
        report_type="tff",
        asset_class="equities",
        name_zh="道琼斯 E-mini (YM)",
        name_en="E-mini Dow ($5) (YM)",
        yahoo_symbol="YM=F",
        notional_multiplier=5.0,
        in_cta_model=True,
        target_vol_pct=14.0,
        equity_cta_weight=0.10,
    ),
    PositioningContractSpec(
        symbol="VX",
        cftc_code="1170E1",
        report_type="tff",
        asset_class="equities",
        name_zh="CBOE VIX 波动率期货 (VX)",
        name_en="CBOE VIX Futures (VX)",
        yahoo_symbol="^VIX",
        notional_multiplier=1000.0,
        in_cta_model=False,
        target_vol_pct=20.0,
        note_zh="杠杆基金做空 VIX 期货通常代表隐含波动率做空（Short Vol）套利盘；净多头抬升意味着尾部对冲升温。",
        note_en="Leveraged Funds net short VIX reflects systematic short-vol carry; net long surges signal tail hedging.",
    ),
    # ---------------- US Rates & Treasuries (CFTC TFF: Leveraged Funds) ----------------
    PositioningContractSpec(
        symbol="ZN",
        cftc_code="043602",
        report_type="tff",
        asset_class="rates",
        name_zh="10年期美债期货 (ZN)",
        name_en="US 10Y T-Note (ZN)",
        yahoo_symbol="ZN=F",
        notional_multiplier=1000.0,
        in_cta_model=True,
        target_vol_pct=8.0,
        note_zh="美债期货杠杆基金深度净空头中包含大量对冲基金“现券-期货基差套利（Basis Trade）”头寸（买入现券+做空期货），需结合资产管理公司净多头同步解读。",
        note_en="Deep Leveraged Funds shorts in UST futures largely reflect hedge-fund Cash-Futures Basis Trades (long cash Treasury vs short futures) opposite Asset Manager longs.",
    ),
    PositioningContractSpec(
        symbol="ZT",
        cftc_code="042601",
        report_type="tff",
        asset_class="rates",
        name_zh="2年期美债期货 (ZT)",
        name_en="US 2Y T-Note (ZT)",
        yahoo_symbol="ZT=F",
        notional_multiplier=2000.0,
        in_cta_model=True,
        target_vol_pct=4.0,
        note_zh="含短端利率基差套利头寸（合约面值 $200,000）。",
        note_en="Includes front-end Treasury basis-trade shorts ($200k face value per contract).",
    ),
    PositioningContractSpec(
        symbol="ZF",
        cftc_code="044601",
        report_type="tff",
        asset_class="rates",
        name_zh="5年期美债期货 (ZF)",
        name_en="US 5Y T-Note (ZF)",
        yahoo_symbol="ZF=F",
        notional_multiplier=1000.0,
        in_cta_model=True,
        target_vol_pct=6.0,
        note_zh="含美债基差套利头寸，对美联储中期利率路径高度敏感。",
        note_en="Contains UST basis-trade activity; sensitive to medium-term Fed path.",
    ),
    PositioningContractSpec(
        symbol="ZB",
        cftc_code="020601",
        report_type="tff",
        asset_class="rates",
        name_zh="30年期美债期货 (ZB)",
        name_en="US 30Y T-Bond (ZB)",
        yahoo_symbol="ZB=F",
        notional_multiplier=1000.0,
        in_cta_model=True,
        target_vol_pct=12.0,
        note_zh="长久期美债期货，同时受期限溢价与基差套利驱动。",
        note_en="Long-duration UST contract driven by term premium and basis trades.",
    ),
    PositioningContractSpec(
        symbol="UB",
        cftc_code="020604",
        report_type="tff",
        asset_class="rates",
        name_zh="超长期美债期货 (UB)",
        name_en="Ultra US T-Bond (UB)",
        yahoo_symbol=None,
        notional_multiplier=None,
        in_cta_model=False,
        target_vol_pct=14.0,
        note_zh="养老金/资管长久期对冲核心品种，杠杆基金常作为基差对手盘。",
        note_en="Core long-duration hedge for Asset Managers; Leveraged Funds act as basis counterparty.",
    ),
    PositioningContractSpec(
        symbol="SR3",
        cftc_code="134741",
        report_type="tff",
        asset_class="rates",
        name_zh="CME 3个月 SOFR 利率期货 (SR3)",
        name_en="CME 3M SOFR Futures (SR3)",
        yahoo_symbol=None,
        notional_multiplier=None,
        in_cta_model=False,
        target_vol_pct=5.0,
        note_zh="反映市场对美联储降息/加息节奏与货币市场利率曲线的博弈。",
        note_en="Captures front-end Fed rate-path bets across the SOFR futures strip.",
    ),
    # ---------------- Commodities (CFTC Disaggregated: Managed Money / CTA) ----------------
    PositioningContractSpec(
        symbol="GC",
        cftc_code="088691",
        report_type="disaggregated",
        asset_class="commodities",
        name_zh="COMEX 黄金期货 (GC)",
        name_en="COMEX Gold (GC)",
        yahoo_symbol="GC=F",
        notional_multiplier=100.0,
        in_cta_model=True,
        target_vol_pct=15.0,
    ),
    PositioningContractSpec(
        symbol="SI",
        cftc_code="084691",
        report_type="disaggregated",
        asset_class="commodities",
        name_zh="COMEX 白银期货 (SI)",
        name_en="COMEX Silver (SI)",
        yahoo_symbol="SI=F",
        notional_multiplier=5000.0,
        in_cta_model=True,
        target_vol_pct=22.0,
    ),
    PositioningContractSpec(
        symbol="CL",
        cftc_code="067651",
        report_type="disaggregated",
        asset_class="commodities",
        name_zh="NYMEX WTI 原油期货 (CL)",
        name_en="NYMEX WTI Crude Oil (CL)",
        yahoo_symbol="CL=F",
        notional_multiplier=1000.0,
        in_cta_model=True,
        target_vol_pct=24.0,
    ),
    PositioningContractSpec(
        symbol="HG",
        cftc_code="085692",
        report_type="disaggregated",
        asset_class="commodities",
        name_zh="COMEX 铜期货 (HG)",
        name_en="COMEX Copper (HG)",
        yahoo_symbol="HG=F",
        notional_multiplier=25000.0,
        in_cta_model=True,
        target_vol_pct=20.0,
    ),
    PositioningContractSpec(
        symbol="NG",
        cftc_code="023651",
        report_type="disaggregated",
        asset_class="commodities",
        name_zh="NYMEX 天然气期货 (NG)",
        name_en="NYMEX Natural Gas (NG)",
        yahoo_symbol="NG=F",
        notional_multiplier=10000.0,
        in_cta_model=True,
        target_vol_pct=30.0,
    ),
    # ---------------- FX & Crypto (CFTC TFF: Leveraged Funds) ----------------
    PositioningContractSpec(
        symbol="DXY",
        cftc_code="098662",
        report_type="tff",
        asset_class="fx",
        name_zh="ICE 美元指数 (DXY)",
        name_en="ICE US Dollar Index (DXY)",
        yahoo_symbol="DX-Y.NYB",
        notional_multiplier=1000.0,
        in_cta_model=True,
        target_vol_pct=9.0,
    ),
    PositioningContractSpec(
        symbol="6E",
        cftc_code="099741",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 欧元期货 (6E)",
        name_en="CME Euro FX (6E)",
        yahoo_symbol="6E=F",
        notional_multiplier=125000.0,
        in_cta_model=True,
        target_vol_pct=9.0,
    ),
    PositioningContractSpec(
        symbol="6J",
        cftc_code="097741",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 日元期货 (6J)",
        name_en="CME Japanese Yen (6J)",
        yahoo_symbol="6J=F",
        notional_multiplier=12500000.0,
        in_cta_model=True,
        target_vol_pct=10.0,
    ),
    PositioningContractSpec(
        symbol="6B",
        cftc_code="096742",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 英镑期货 (6B)",
        name_en="CME British Pound (6B)",
        yahoo_symbol="6B=F",
        notional_multiplier=62500.0,
        in_cta_model=True,
        target_vol_pct=10.0,
    ),
    PositioningContractSpec(
        symbol="6A",
        cftc_code="232741",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 澳元期货 (6A)",
        name_en="CME Australian Dollar (6A)",
        yahoo_symbol="6A=F",
        notional_multiplier=100000.0,
        in_cta_model=True,
        target_vol_pct=11.0,
    ),
    PositioningContractSpec(
        symbol="6C",
        cftc_code="090741",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 加元期货 (6C)",
        name_en="CME Canadian Dollar (6C)",
        yahoo_symbol="6C=F",
        notional_multiplier=100000.0,
        in_cta_model=False,
        target_vol_pct=8.0,
    ),
    PositioningContractSpec(
        symbol="6S",
        cftc_code="092741",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 瑞郎期货 (6S)",
        name_en="CME Swiss Franc (6S)",
        yahoo_symbol="6S=F",
        notional_multiplier=125000.0,
        in_cta_model=False,
        target_vol_pct=9.0,
    ),
    PositioningContractSpec(
        symbol="BTC",
        cftc_code="133741",
        report_type="tff",
        asset_class="fx",
        name_zh="CME 比特币期货 (BTC)",
        name_en="CME Bitcoin Futures (BTC)",
        yahoo_symbol="BTC=F",
        notional_multiplier=5.0,
        in_cta_model=False,
        target_vol_pct=45.0,
        note_zh="CME 比特币期货杠杆基金净空头大量对应现货 ETF (IBIT/FBTC) 基差套利盘。",
        note_en="Leveraged Funds net shorts in CME Bitcoin futures largely represent cash-and-carry basis trades against Spot Bitcoin ETFs.",
    ),
)

CONTRACT_BY_SYMBOL: Dict[str, PositioningContractSpec] = {c.symbol: c for c in POSITIONING_CONTRACTS}
CONTRACT_BY_CFTC_CODE: Dict[str, PositioningContractSpec] = {c.cftc_code: c for c in POSITIONING_CONTRACTS}
CTA_CONTRACTS: Tuple[PositioningContractSpec, ...] = tuple(c for c in POSITIONING_CONTRACTS if c.in_cta_model)

BENCHMARK_CTA_ETFS: Tuple[Dict[str, str], ...] = (
    {
        "ticker": "DBMF",
        "name_zh": "iMGP DBi 管理期货 CTA 复制 ETF",
        "name_en": "iMGP DBi Managed Futures Strategy ETF (SG CTA Replication)",
    },
    {
        "ticker": "KMLM",
        "name_zh": "KFA Mount Lucas 趋势跟踪 CTA ETF",
        "name_en": "KFA Mount Lucas Managed Futures Index ETF",
    },
    {
        "ticker": "CTA",
        "name_zh": "Simplify 管理期货策略 ETF",
        "name_en": "Simplify Managed Futures Strategy ETF (Altis Partners)",
    },
)


AssetClass = Literal["equities", "rates", "commodities", "fx", "composite"]
CftcReportMode = Literal["futures_only", "combined"]
CftcFocusGroup = Literal["leveraged_funds", "managed_money"]
PositioningRegime = Literal[
    "max_long",
    "long",
    "neutral",
    "short",
    "max_short",
    "crowded_long",
    "bullish",
    "bearish",
    "crowded_short",
    "unavailable",
]


# ---------------------------------------------------------------------------
# Raw Provider DTOs (normalized, provider-independent)
# ---------------------------------------------------------------------------

class RawFuturesBar(BaseModel):
    obs_date: str
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    close: float
    volume: Optional[float] = None


class RawFuturesHistory(BaseModel):
    symbol: str  # internal code e.g. ES, NQ, ZN, GC
    yahoo_symbol: str  # e.g. ES=F
    bars: List[RawFuturesBar] = Field(default_factory=list)
    live_price: Optional[float] = None
    live_prev_close: Optional[float] = None
    live_change_pct: Optional[float] = None
    live_timestamp_utc: Optional[str] = None
    market_state: Optional[str] = None  # REGULAR | PRE | POST | CLOSED | etc.
    currency: str = "USD"
    source: str = "Yahoo Finance Live Futures"


class RawCftcObservation(BaseModel):
    symbol: str
    cftc_code: str
    report_type: Literal["tff", "disaggregated"]
    report_mode: CftcReportMode
    report_date: str  # YYYY-MM-DD (Tuesday)
    market_name: str
    asset_class: Literal["equities", "rates", "fx", "commodities"]
    open_interest: Optional[float] = None
    focus_group: CftcFocusGroup
    focus_long: Optional[float] = None
    focus_short: Optional[float] = None
    focus_spread: Optional[float] = None
    focus_net: Optional[float] = None
    focus_pct_oi_long: Optional[float] = None
    focus_pct_oi_short: Optional[float] = None
    focus_pct_oi_net: Optional[float] = None
    focus_change_long: Optional[float] = None
    focus_change_short: Optional[float] = None
    focus_change_net: Optional[float] = None
    traders_focus_long: Optional[int] = None
    traders_focus_short: Optional[int] = None
    asset_mgr_long: Optional[float] = None
    asset_mgr_short: Optional[float] = None
    asset_mgr_net: Optional[float] = None
    dealer_long: Optional[float] = None
    dealer_short: Optional[float] = None
    dealer_net: Optional[float] = None
    other_long: Optional[float] = None
    other_short: Optional[float] = None
    other_net: Optional[float] = None
    source_dataset: str


class SimplifyCtaHolding(BaseModel):
    contract_name: str
    ticker: str
    direction: Literal["long", "short"]
    quantity: float
    price: Optional[float] = None
    notional_usd: float
    weight_pct: float  # % of fund NAV (e.g., +15.7% or -152.2%)
    vol_contrib_pct: Optional[float] = None
    asset_bucket: str  # rates | energy | metals | ags | other


class SimplifyCtaBook(BaseModel):
    as_of_date: str
    fund_ticker: str = "CTA"
    fund_name: str = "Simplify Managed Futures Strategy ETF"
    aum_usd_m: Optional[float] = None
    nav: Optional[float] = None
    holdings: List[SimplifyCtaHolding] = Field(default_factory=list)
    source_url: Optional[str] = None


class BenchmarkCtaEtfCard(BaseModel):
    ticker: str
    name_zh: str
    name_en: str
    price: Optional[float] = None
    change_1d_pct: Optional[float] = None
    return_1m_pct: Optional[float] = None
    return_3m_pct: Optional[float] = None
    return_ytd_pct: Optional[float] = None
    corr_to_cta_model_1y: Optional[float] = None
    as_of_date: Optional[str] = None


# ---------------------------------------------------------------------------
# CTA Systematic Positioning API Schemas
# ---------------------------------------------------------------------------

class CtaScenarioStep(BaseModel):
    scenario_key: Literal["down_2sigma", "down_1sigma", "flat", "up_1sigma", "up_2sigma"]
    label_zh: str
    label_en: str
    shock_pct: float
    projected_price: Optional[float] = None
    projected_position_pct: Optional[float] = None
    delta_position_pct: Optional[float] = None


class CtaHistoryPoint(BaseModel):
    obs_date: str
    close_price: Optional[float] = None
    cta_position_pct: Optional[float] = None
    short_signal: Optional[float] = None
    med_signal: Optional[float] = None
    long_signal: Optional[float] = None
    composite_signal: Optional[float] = None
    realized_vol_pct: Optional[float] = None
    vol_scalar: Optional[float] = None
    cftc_pct_oi_net: Optional[float] = None  # aligned weekly official CFTC overlay if available


class CtaContractCard(BaseModel):
    symbol: str
    yahoo_symbol: str
    name_zh: str
    name_en: str
    asset_class: AssetClass
    as_of_date: Optional[str] = None
    is_live_quote: bool = False
    quote_timestamp: Optional[str] = None
    price: Optional[float] = None
    change_1d_pct: Optional[float] = None

    cta_position_pct: Optional[float] = None  # -100 to +100
    change_1d_pos: Optional[float] = None
    change_5d_pos: Optional[float] = None
    change_20d_pos: Optional[float] = None
    samples_1y: int = 0
    samples_3y: int = 0
    percentile_3y: Optional[float] = None
    percentile_1y: Optional[float] = None

    short_signal: Optional[float] = None
    med_signal: Optional[float] = None
    long_signal: Optional[float] = None
    composite_signal: Optional[float] = None
    realized_vol_pct: Optional[float] = None
    target_vol_pct: Optional[float] = None
    vol_scalar: Optional[float] = None

    pivot_short: Optional[float] = None
    pivot_med: Optional[float] = None
    pivot_long: Optional[float] = None
    nearest_pivot_price: Optional[float] = None
    nearest_pivot_horizon: Optional[str] = None
    nearest_pivot_dist_pct: Optional[float] = None

    regime: PositioningRegime = "unavailable"
    regime_label_zh: str = "暂无数据"
    regime_label_en: str = "N/A"
    scenarios_1w: List[CtaScenarioStep] = Field(default_factory=list)
    corr_to_cftc_1y: Optional[float] = None


# ---------------------------------------------------------------------------
# CFTC Leveraged Funds & Managed Money API Schemas
# ---------------------------------------------------------------------------

class CftcHistoryPoint(BaseModel):
    report_date: str
    open_interest: Optional[float] = None
    focus_long: Optional[float] = None
    focus_short: Optional[float] = None
    focus_spread: Optional[float] = None
    focus_net: Optional[float] = None
    focus_pct_oi_net: Optional[float] = None
    focus_change_net: Optional[float] = None
    asset_mgr_net: Optional[float] = None
    dealer_net: Optional[float] = None
    other_net: Optional[float] = None
    underlying_price: Optional[float] = None
    est_notional_b: Optional[float] = None


class CftcContractCard(BaseModel):
    symbol: str
    cftc_code: str
    name_zh: str
    name_en: str
    market_name: str
    asset_class: Literal["equities", "rates", "fx", "commodities"]
    report_type: Literal["tff", "disaggregated"]
    report_mode: CftcReportMode
    focus_group: CftcFocusGroup
    focus_group_label_zh: str
    focus_group_label_en: str
    report_date: Optional[str] = None
    is_stale: bool = False

    open_interest: Optional[float] = None
    focus_long: Optional[float] = None
    focus_short: Optional[float] = None
    focus_spread: Optional[float] = None
    focus_net: Optional[float] = None
    focus_pct_oi_net: Optional[float] = None
    wow_change_net: Optional[float] = None
    wow_change_pct_oi: Optional[float] = None
    change_4w_net: Optional[float] = None

    underlying_price: Optional[float] = None
    est_notional_b: Optional[float] = None
    wow_notional_change_b: Optional[float] = None

    stat_unit: Optional[Literal["pct_oi", "contracts"]] = None
    samples_1y: int = 0
    samples_3y: int = 0
    zscore_3y: Optional[float] = None
    percentile_3y: Optional[float] = None
    percentile_1y: Optional[float] = None
    traders_long: Optional[int] = None
    traders_short: Optional[int] = None

    asset_mgr_net: Optional[float] = None
    asset_mgr_pct_oi: Optional[float] = None
    dealer_net: Optional[float] = None
    other_net: Optional[float] = None

    regime: PositioningRegime = "unavailable"
    regime_label_zh: str = "暂无数据"
    regime_label_en: str = "N/A"
    note_zh: Optional[str] = None
    note_en: Optional[str] = None
    source_dataset: str = "gpe5-46if"


class EquityAggregateCftcPoint(BaseModel):
    report_date: str
    report_mode: CftcReportMode = "futures_only"
    lev_missing: List[str] = Field(default_factory=list)
    asset_mgr_missing: List[str] = Field(default_factory=list)
    dealer_missing: List[str] = Field(default_factory=list)
    lev_funds_net_notional_b: Optional[float] = None
    asset_mgr_net_notional_b: Optional[float] = None
    dealer_net_notional_b: Optional[float] = None
    es_net_b: Optional[float] = None
    nq_net_b: Optional[float] = None
    rty_net_b: Optional[float] = None
    ym_net_b: Optional[float] = None
    spx_price: Optional[float] = None


class AssetClassSummaryCard(BaseModel):
    asset_class: Literal["equities", "rates", "commodities", "fx"]
    label_zh: str
    label_en: str
    cta_avg_position_pct: Optional[float] = None
    cta_change_5d: Optional[float] = None
    cta_regime: PositioningRegime = "unavailable"
    cftc_avg_percentile: Optional[float] = None
    cftc_total_notional_b: Optional[float] = None
    cftc_crowded_count: Optional[int] = 0
    contract_count: int = 0


class PositioningExecutiveDiagnosis(BaseModel):
    equity_cta_position_pct: Optional[float] = None
    equity_cta_change_1d: Optional[float] = None
    equity_cta_change_5d: Optional[float] = None
    equity_cta_percentile_3y: Optional[float] = None
    equity_cta_regime: PositioningRegime = "unavailable"
    equity_cta_regime_zh: str = "暂无数据"
    equity_cta_regime_en: str = "N/A"

    equity_lev_missing: Optional[List[str]] = None
    equity_lev_notional_b: Optional[float] = None
    equity_lev_wow_b: Optional[float] = None
    equity_lev_percentile_3y: Optional[float] = None
    equity_lev_zscore_3y: Optional[float] = None
    equity_lev_regime: PositioningRegime = "unavailable"
    equity_lev_regime_zh: str = "暂无数据"
    equity_lev_regime_en: str = "N/A"

    headline_zh: str = ""
    headline_en: str = ""
    narrative_zh: str = ""
    narrative_en: str = ""
    watchpoints_zh: List[str] = Field(default_factory=list)
    watchpoints_en: List[str] = Field(default_factory=list)
    signals_zh: List[str] = Field(default_factory=list)
    signals_en: List[str] = Field(default_factory=list)


class PositioningMetadata(BaseModel):
    cta_source: str = "YAHOO LIVE FUTURES -> SYSTEMATIC CTA TREND MODEL (LOCAL)"
    cftc_source: str = "U.S. CFTC OFFICIAL SOCRATA API (TFF & DISAGGREGATED)"
    cta_etf_source: str = "SIMPLIFY ASSET MANAGEMENT OFFICIAL DAILY EOD TRACKER"
    cftc_cadence: str = "WEEKLY (TUESDAY SNAPSHOT · RELEASED FRIDAY 15:30 ET)"
    cta_cadence: str = "LIVE / DAILY REAL FUTURES PRICES · MODEL-DERIVED ESTIMATE"
    cta_as_of_date: Optional[str] = None
    cta_live_timestamp: Optional[str] = None
    cftc_as_of_date: Optional[str] = None
    simplify_as_of_date: Optional[str] = None
    cftc_report_mode: CftcReportMode = "futures_only"
    warnings: List[str] = Field(default_factory=list)
    is_cftc_stale: Optional[bool] = False
    is_cta_stale: Optional[bool] = False
    model_etf_validation_corr: Optional[float] = None
    model_cftc_validation_corr: Optional[float] = None


class PositioningDashboardResponse(BaseModel):
    metadata: PositioningMetadata
    diagnosis: PositioningExecutiveDiagnosis
    asset_classes: List[AssetClassSummaryCard] = Field(default_factory=list)
    cta_composite_card: Optional[CtaContractCard] = None
    cta_contracts: List[CtaContractCard] = Field(default_factory=list)
    cta_default_history: Dict[str, List[CtaHistoryPoint]] = Field(default_factory=dict)
    cftc_contracts: List[CftcContractCard] = Field(default_factory=list)
    cftc_equity_aggregate: List[EquityAggregateCftcPoint] = Field(default_factory=list)
    cftc_default_history: Dict[str, List[CftcHistoryPoint]] = Field(default_factory=dict)
    simplify_cta_book: Optional[SimplifyCtaBook] = None
    benchmark_etfs: List[BenchmarkCtaEtfCard] = Field(default_factory=list)
    last_synced_at: Optional[str] = None
    status_message: Optional[str] = None
    status_message_en: Optional[str] = None


class CtaHistoryResponse(BaseModel):
    symbol: str
    card: Optional[CtaContractCard] = None
    history: List[CtaHistoryPoint] = Field(default_factory=list)


class CftcHistoryResponse(BaseModel):
    symbol: str
    report_mode: CftcReportMode
    card: Optional[CftcContractCard] = None
    history: List[CftcHistoryPoint] = Field(default_factory=list)
