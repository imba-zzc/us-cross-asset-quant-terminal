from __future__ import annotations
import datetime
import math
import statistics
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..models.liquidity import (
    LiquidityAuditComponent,
    LiquidityDashboardResponse,
    LiquidityExecutiveDiagnosis,
    LiquidityIndicatorCard,
    LiquidityMetadata,
    LiquidityPillarSummary,
    LiquidityRawPoint,
    LiquiditySparkPoint,
    LiquidityStructuralSnapshots,
    LiquidityThresholdBand,
)
from .liquidity_i18n import (
    INDICATOR_EN_META,
    STATUS_LABELS_EN,
    build_dynamic_interpretation_en,
    build_executive_diagnosis_en,
    build_pillar_summary_en,
    enrich_threshold_bands_en,
    get_short_label_en,
    score_to_regime_en,
)


PILLAR_META: List[Tuple[str, str, str, float]] = [
    ("money_market", "货币市场与准备金", "Money Market & Reserves", 0.25),
    ("balance_sheet", "美联储净流动性", "Fed Balance Sheet & Net Liquidity", 0.20),
    ("credit_funding", "信用与短期融资利差", "Credit & Funding Spreads", 0.20),
    ("treasury_depth", "美债深度与利率波动", "Treasury Depth & Rate Volatility", 0.20),
    ("systemic_stress", "系统性金融压力", "Systemic Financial Conditions", 0.15),
]
PILLAR_ZH_MAP: Dict[str, str] = {p[0]: p[1] for p in PILLAR_META}
PILLAR_EN_MAP: Dict[str, str] = {p[0]: p[2] for p in PILLAR_META}
PILLAR_WEIGHT_MAP: Dict[str, float] = {p[0]: p[3] for p in PILLAR_META}

DEFAULT_THRESHOLDS: Dict[str, Dict[str, float]] = {
    "sofr_iorb": {"loose_max": -2.0, "normal_max": 1.0, "caution_max": 8.0},
    "effr_iorb": {"loose_max": -6.0, "normal_max": -2.0, "caution_max": 1.0},
    "sofr_effr": {"loose_max": 0.0, "normal_max": 4.0, "caution_max": 12.0},
    "hy_oas": {"loose_max": 350.0, "normal_max": 450.0, "caution_max": 600.0},
    "ig_oas": {"loose_max": 100.0, "normal_max": 135.0, "caution_max": 180.0},
    "cp_tbill_spread": {"loose_max": 10.0, "normal_max": 25.0, "caution_max": 50.0},
    "rde": {"loose_min": -0.10, "normal_min": -0.25, "caution_min": -0.50},
    "srf_usage": {"loose_max": 0.0, "normal_max": 1.0, "caution_max": 10.0},
    "bank_reserves": {"loose_min": 3.30, "normal_min": 3.00, "caution_min": 2.75},
    "fed_net_liquidity": {"loose_min": 6.10, "normal_min": 5.65, "caution_min": 5.20},
    "tga_balance": {"loose_max": 500.0, "normal_max": 800.0, "caution_max": 950.0},
    "on_rrp": {"loose_min": 400.0, "normal_min": 100.0, "caution_min": 20.0},
    "treasury_market_depth": {"loose_max": 3.2, "normal_max": 4.8, "caution_max": 6.5},
    "move_index": {"loose_max": 85.0, "normal_max": 110.0, "caution_max": 135.0},
    "treasury_fails": {"loose_max": 25.0, "normal_max": 60.0, "caution_max": 120.0},
    "ofr_fsi": {"loose_max": -0.5, "normal_max": 1.0, "caution_max": 3.5},
    "nfci": {"loose_max": -0.35, "normal_max": 0.0, "caution_max": 0.45},
    "stlfsi4": {"loose_max": -0.30, "normal_max": 0.25, "caution_max": 1.0},
    "vix": {"loose_max": 15.0, "normal_max": 22.0, "caution_max": 30.0},
    "sofr_dispersion": {"loose_max": 8.0, "normal_max": 16.0, "caution_max": 30.0},
    "real_yield_10y": {"loose_max": 1.50, "normal_max": 2.10, "caution_max": 2.50},
}

STATUS_LABELS_ZH: Dict[str, str] = {
    "loose": "充裕 / 宽松",
    "normal": "中性 / 正常",
    "caution": "边际偏紧",
    "stress": "压力警示",
    "contextual": "结构参考",
    "unavailable": "数据缺失",
}


@dataclass(frozen=True)
class IndicatorSpec:
    id: str
    name_zh: str
    name_en: str
    short_label: str
    pillar: str
    is_core: bool
    direction: str  # higher_is_worse | lower_is_worse | contextual
    frequency: str  # daily | weekly | monthly
    unit: str
    decimals: int
    source_name: str
    source_series: str
    source_url: str
    formula_text: Optional[str]
    what_it_measures_zh: str
    how_to_read_zh: str
    caveat_zh: Optional[str] = None
    threshold_bands: Tuple[LiquidityThresholdBand, ...] = field(default_factory=tuple)


INDICATOR_SPECS: List[IndicatorSpec] = [
    # --- PILLAR 1: Money Market & Reserves ---
    IndicatorSpec(
        id="sofr_iorb",
        name_zh="SOFR − IORB 利差",
        name_en="SOFR minus IORB Spread",
        short_label="SOFR-IORB",
        pillar="money_market",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=1,
        source_name="FRED / NY Fed",
        source_series="SOFR − IORB",
        source_url="https://fred.stlouisfed.org/series/SOFR",
        formula_text="(SOFR − IORB) × 100 bps",
        what_it_measures_zh="衡量有国债抵押的隔夜回购融资利率（SOFR）相对美联储超额准备金利率（IORB）的溢价，是观察货币市场抵押品供需与回购管道拥挤度的最敏锐日频指针。",
        how_to_read_zh="常规充裕状态下 SOFR 通常低于 IORB（利差为负）。一旦 SOFR 升破 IORB（> 0 bps），意味着银行与一级交易商回购融资成本抬升、准备金边际偏紧或月末/税期美债抵押品供给过大；若持续高于 +8 bps 甚至突破 +15 bps，则预示明显回购压力。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="充裕宽松", range_text="< -2 bps", meaning_zh="资金充沛，抵押融资利率明显低于准备金利率"),
            LiquidityThresholdBand(regime="normal", label_zh="中性正常", range_text="-2 ~ +1 bps", meaning_zh="隔夜回购供需基本平衡"),
            LiquidityThresholdBand(regime="caution", label_zh="边际偏紧", range_text="+1 ~ +8 bps", meaning_zh="回购市场出现边际摩擦或缴税/季末挤压"),
            LiquidityThresholdBand(regime="stress", label_zh="压力警示", range_text="> +8 bps", meaning_zh="短期融资明显紧张，可能触发 SRF 兜底"),
        ),
    ),
    IndicatorSpec(
        id="effr_iorb",
        name_zh="EFFR − IORB 利差",
        name_en="EFFR minus IORB Spread",
        short_label="EFFR-IORB",
        pillar="money_market",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=1,
        source_name="FRED / NY Fed",
        source_series="EFFR − IORB",
        source_url="https://fred.stlouisfed.org/series/EFFR",
        formula_text="(EFFR − IORB) × 100 bps",
        what_it_measures_zh="衡量无担保联邦基金有效利率（EFFR）与准备金利率（IORB）之差，直接反映银行体系对联邦基金借入需求与联邦住房贷款银行（FHLB）套利空间。",
        how_to_read_zh="在准备金充裕机制下，FHLB 等无法获得 IORB 的机构会以低于 IORB 的利率拆出资金，使 EFFR−IORB 稳定在 -7 ~ -10 bps 附近。当该利差持续向 0 bps 靠拢甚至转正，说明银行被迫以更高价格竞争准备金，是准备金由“充裕”走向“稀缺”的核心警报。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="充裕宽松", range_text="< -6 bps", meaning_zh="准备金高度充裕，套利利差稳定"),
            LiquidityThresholdBand(regime="normal", label_zh="中性正常", range_text="-6 ~ -2 bps", meaning_zh="银行间准备金供需均衡"),
            LiquidityThresholdBand(regime="caution", label_zh="边际偏紧", range_text="-2 ~ +1 bps", meaning_zh="EFFR 贴近 IORB，银行开始竞价吸收准备金"),
            LiquidityThresholdBand(regime="stress", label_zh="压力警示", range_text="> +1 bps", meaning_zh="EFFR 突破 IORB，准备金稀缺信号强烈"),
        ),
    ),
    IndicatorSpec(
        id="rde",
        name_zh="银行准备金需求弹性 RDE",
        name_en="NY Fed Reserve Demand Elasticity",
        short_label="RDE",
        pillar="money_market",
        is_core=True,
        direction="lower_is_worse",
        frequency="monthly",
        unit="bps/1%",
        decimals=2,
        source_name="Federal Reserve Bank of New York",
        source_series="NY Fed Official RDE CSV (50th / 68% / 95% CI)",
        source_url="https://www.newyorkfed.org/research/reserve-demand-elasticity",
        formula_text="∂(EFFR − IORB) / ∂ln(Reserves / Bank Assets)",
        what_it_measures_zh="纽约联储官方发布的准备金需求曲线斜率指标，测算银行准备金每下降 1%（相对于银行总资产）会导致联邦基金利率相对 IORB 抬升多少个基点。",
        how_to_read_zh="RDE 越接近 0，说明处于需求曲线平坦段（准备金“充裕 Abundant”）；RDE 越负且置信区间整体落于 0 以下，说明需求曲线已明显向下倾斜，准备金滑向“适度偏紧/稀缺（Ample → Scarce）”区域，美联储通常会在 RDE 显著为负时放缓或停止缩表（QT）。",
        caveat_zh="纽约联储通常在每月第三个周四更新该研究数据，发布频率为月度/不定期，附带 68% 与 95% 置信区间。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="准备金充裕", range_text="> -0.10", meaning_zh="处于需求曲线平坦区，利率对准备金变化不敏感"),
            LiquidityThresholdBand(regime="normal", label_zh="适度过渡", range_text="-0.25 ~ -0.10", meaning_zh="需求曲线开始显现轻微斜率"),
            LiquidityThresholdBand(regime="caution", label_zh="边际趋紧", range_text="-0.50 ~ -0.25", meaning_zh="准备金弹性明显转负，缩表敏感度上升"),
            LiquidityThresholdBand(regime="stress", label_zh="稀缺警示", range_text="< -0.50", meaning_zh="陡峭区段，小幅准备金流失即可触发资金利率跳升"),
        ),
    ),
    IndicatorSpec(
        id="srf_usage",
        name_zh="SRF 常备回购便利使用量",
        name_en="Standing Repo Facility (SRF) Usage",
        short_label="SRF 使用量",
        pillar="money_market",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="$B",
        decimals=2,
        source_name="NY Fed Markets API",
        source_series="NY Fed Repo Operations (Daily Accepted Sum)",
        source_url="https://markets.newyorkfed.org/markets/desk-operations/repo",
        formula_text="Daily Sum(totalAmtAccepted) across AM + PM SRF Operations ($B)",
        what_it_measures_zh="一级交易商及合格银行通过美联储常备回购便利（SRF）以国债/机构债抵押直接向美联储拆借隔夜现金的规模，是回购利率的政策“上限安全阀”。",
        how_to_read_zh="正常时期由于 SRF 最低投标利率位于联邦基金目标区间上沿，机构不会使用（读数为 $0.00B）。若月末/季末/国债大额结算日出现数亿至数十亿美元启用，代表私募回购市场融资利率已逼近政策上限；若连续多日超过 $10B，说明银行间回购流动性已出现明显缺口。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="无使用/充裕", range_text="$0.00B", meaning_zh="市场融资成本低于政策上限，无需央行兜底"),
            LiquidityThresholdBand(regime="normal", label_zh="微量测试/零星", range_text="$0 ~ $1B", meaning_zh="偶发小额使用或结算日局部摩擦"),
            LiquidityThresholdBand(regime="caution", label_zh="边际启用", range_text="$1B ~ $10B", meaning_zh="回购市场阶段性偏紧，交易商动用上限工具"),
            LiquidityThresholdBand(regime="stress", label_zh="显著抽水压力", range_text="> $10B", meaning_zh="资金面存在实质性短缺，央行安全阀高负荷介入"),
        ),
    ),
    IndicatorSpec(
        id="bank_reserves",
        name_zh="银行准备金余额",
        name_en="Bank Reserve Balances (H.4.1)",
        short_label="银行准备金",
        pillar="money_market",
        is_core=True,
        direction="lower_is_worse",
        frequency="weekly",
        unit="$T",
        decimals=2,
        source_name="FRED / Federal Reserve H.4.1",
        source_series="WRESBAL",
        source_url="https://fred.stlouisfed.org/series/WRESBAL",
        formula_text="WRESBAL ($M) / 1,000,000 → $T (Week Average)",
        what_it_measures_zh="美国存款机构存放在美联储的准备金总余额（H.4.1 周度均值），是银行体系最核心的高能流动性缓冲垫。",
        how_to_read_zh="当准备金充裕（通常 > $3.3T 或占名义 GDP 11%+）时，货币市场平稳运行；当跌入 $2.75T–$3.00T 区间，即逼近市场普遍估算的“最低舒适准备金水平（LCLoR）”，此时季末和国债结算日极易引发 SOFR 跳涨与 SRF 启用。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="充裕安全", range_text="> $3.30T", meaning_zh="远高于最低舒适准备金阈值（LCLoR）"),
            LiquidityThresholdBand(regime="normal", label_zh="适度区间", range_text="$3.00T ~ $3.30T", meaning_zh="准备金整体充足，但需留意 TGA 吸收节奏"),
            LiquidityThresholdBand(regime="caution", label_zh="逼近 LCLoR", range_text="$2.75T ~ $3.00T", meaning_zh="接近银行体系舒适下限，货币市场弹性上升"),
            LiquidityThresholdBand(regime="stress", label_zh="偏低警示", range_text="< $2.75T", meaning_zh="低于传统舒适区，流动性冲击放大风险高"),
        ),
    ),
    IndicatorSpec(
        id="sofr_effr",
        name_zh="SOFR − EFFR 利差",
        name_en="SOFR minus EFFR Spread",
        short_label="SOFR-EFFR",
        pillar="money_market",
        is_core=False,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=1,
        source_name="FRED / NY Fed",
        source_series="SOFR − EFFR",
        source_url="https://fred.stlouisfed.org/series/SOFR",
        formula_text="(SOFR − EFFR) × 100 bps",
        what_it_measures_zh="衡量有担保隔夜回购利率（SOFR）相对无担保联邦基金利率（EFFR）的溢价，用于隔离“美债抵押品供给拥堵”与“单纯银行准备金短缺”。",
        how_to_read_zh="理论上国债抵押借款应低于无担保拆借（SOFR ≤ EFFR）。若 SOFR 持续高于 EFFR 超过 +4 bps，表明一级交易商资产负债表被海量美债库存占满，回购中介能力受限。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="抵押充裕", range_text="≤ 0 bps", meaning_zh="回购融资成本低于无担保拆借，渠道畅通"),
            LiquidityThresholdBand(regime="normal", label_zh="轻度溢价", range_text="0 ~ +4 bps", meaning_zh="正常国债发行吸收节奏"),
            LiquidityThresholdBand(regime="caution", label_zh="抵押拥堵", range_text="+4 ~ +12 bps", meaning_zh="交易商资产负债表受挤压，回购利率上飘"),
            LiquidityThresholdBand(regime="stress", label_zh="严重拥堵", range_text="> +12 bps", meaning_zh="回购市场失衡，抵押品融资承压"),
        ),
    ),

    # --- PILLAR 2: Fed Balance Sheet & Net Liquidity ---
    IndicatorSpec(
        id="fed_net_liquidity",
        name_zh="美联储净流动性",
        name_en="Fed Net Liquidity (WALCL − TGA − ON RRP)",
        short_label="美联储净流动性",
        pillar="balance_sheet",
        is_core=True,
        direction="lower_is_worse",
        frequency="weekly",
        unit="$T",
        decimals=2,
        source_name="FRED / Federal Reserve H.4.1",
        source_series="WALCL − WTREGEN − RRPONTSYD",
        source_url="https://fred.stlouisfed.org/series/WALCL",
        formula_text="(WALCL − WTREGEN − RRPONTSYD×1000) / 1,000,000 ($T)",
        what_it_measures_zh="全球宏观交易最常用的美元基础流动性总量指标：用美联储总资产（WALCL）扣除财政部一般账户余额（TGA，财政锁仓资金）与隔夜逆回购余额（ON RRP，货币基金回笼资金），衡量实际留在金融体系中的美元基础流动性。",
        how_to_read_zh="绝对水平与边际变化（近1月/3月增减）同等重要。当美联储缩表、或财政部发债补充 TGA（抽水）时，净流动性收缩，往往对高估值风险资产形成估值压制；反之 TGA 释放或扩表则注入流动性。当 ON RRP 耗尽后，TGA 波动将 1:1 直接冲击银行准备金。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="宽裕水位", range_text="> $6.10T", meaning_zh="美元广义基础流动性充沛"),
            LiquidityThresholdBand(regime="normal", label_zh="中性水位", range_text="$5.65T ~ $6.10T", meaning_zh="净流动性维持常态区间，重点看月度斜率"),
            LiquidityThresholdBand(regime="caution", label_zh="边际收缩", range_text="$5.20T ~ $5.65T", meaning_zh="基础流动性偏紧，风险资产对利率波动更敏感"),
            LiquidityThresholdBand(regime="stress", label_zh="显著紧缩", range_text="< $5.20T", meaning_zh="广义基础流动性明显抽离"),
        ),
    ),
    IndicatorSpec(
        id="fed_total_assets",
        name_zh="美联储总资产 (WALCL)",
        name_en="Federal Reserve Total Assets",
        short_label="美联储总资产",
        pillar="balance_sheet",
        is_core=False,
        direction="contextual",
        frequency="weekly",
        unit="$T",
        decimals=2,
        source_name="FRED / Federal Reserve H.4.1",
        source_series="WALCL",
        source_url="https://fred.stlouisfed.org/series/WALCL",
        formula_text="WALCL ($M) / 1,000,000 → $T",
        what_it_measures_zh="美联储资产负债表总规模（包含国债、MBS 与紧急贷款工具），决定美元基础货币供给的总天花板。",
        how_to_read_zh="持续下行代表量化紧缩（QT）推进；走平或回升代表停止缩表、储备管理购买（RMP）或应急流动性工具扩张。需结合 TGA 与 ON RRP 综合判断净流动性效应。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="趋势观测", range_text="结合1M/3M变化", meaning_zh="关注缩表斜率是否放缓或转向扩表"),
        ),
    ),
    IndicatorSpec(
        id="tga_balance",
        name_zh="财政部一般账户 TGA",
        name_en="Treasury General Account (WTREGEN)",
        short_label="TGA 余额",
        pillar="balance_sheet",
        is_core=False,
        direction="higher_is_worse",
        frequency="weekly",
        unit="$B",
        decimals=0,
        source_name="FRED / U.S. Treasury H.4.1",
        source_series="WTREGEN",
        source_url="https://fred.stlouisfed.org/series/WTREGEN",
        formula_text="WTREGEN ($M) / 1,000 → $B",
        what_it_measures_zh="美国财政部在美联储开设的“现金支票账户”余额。发债回笼或缴税使 TGA 上升（从金融体系抽水）；财政支出使 TGA 下降（向市场注水）。",
        how_to_read_zh="TGA 超过 $800B–$950B 高位且快速拉升阶段，会显著吸走银行准备金与市场流动性；当 TGA 从高位回落时则形成阶段性流动性顺风。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="低位释放", range_text="< $500B", meaning_zh="财政现金锁仓较少，对准备金挤压低"),
            LiquidityThresholdBand(regime="normal", label_zh="常规合意", range_text="$500B ~ $800B", meaning_zh="符合财政部季度再融资目标区间"),
            LiquidityThresholdBand(regime="caution", label_zh="高位抽水", range_text="$800B ~ $950B", meaning_zh="财政账户锁仓偏高，挤压银行准备金"),
            LiquidityThresholdBand(regime="stress", label_zh="极高锁仓", range_text="> $950B", meaning_zh="巨额财政现金滞留美联储，对体系抽水显著"),
        ),
    ),
    IndicatorSpec(
        id="on_rrp",
        name_zh="隔夜逆回购余额 ON RRP",
        name_en="Overnight Reverse Repo Facility (ON RRP)",
        short_label="ON RRP",
        pillar="balance_sheet",
        is_core=False,
        direction="lower_is_worse",
        frequency="daily",
        unit="$B",
        decimals=1,
        source_name="FRED / NY Fed",
        source_series="RRPONTSYD",
        source_url="https://fred.stlouisfed.org/series/RRPONTSYD",
        formula_text="RRPONTSYD ($B)",
        what_it_measures_zh="货币市场基金（MMF）停泊在美联储隔夜逆回购工具中的多余现金规模，过去数年扮演着吸收缩表与发债冲击的“流动性蓄水池”。",
        how_to_read_zh="当 ON RRP 高企（> $400B）时，体系存在充裕过剩缓冲；当 ON RRP 跌至 $20B 以下接近枯竭，蓄水池已见底，后续任何 QT 缩表或 TGA 补库都将直接消耗银行准备金。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="缓冲充沛", range_text="> $400B", meaning_zh="过剩流动性的蓄水池充足"),
            LiquidityThresholdBand(regime="normal", label_zh="缓冲下降", range_text="$100B ~ $400B", meaning_zh="多余现金逐步回流至短债市场"),
            LiquidityThresholdBand(regime="caution", label_zh="缓冲见底", range_text="$20B ~ $100B", meaning_zh="安全垫薄弱，准备金即将直接承受冲击"),
            LiquidityThresholdBand(regime="stress", label_zh="蓄水池枯竭", range_text="< $20B", meaning_zh="过剩缓冲基本耗尽，体系流动性边际弹性变脆"),
        ),
    ),

    # --- PILLAR 3: Credit & Short-Term Funding Spreads ---
    IndicatorSpec(
        id="hy_oas",
        name_zh="HY OAS 高收益债利差",
        name_en="ICE BofA US High Yield OAS",
        short_label="HY OAS",
        pillar="credit_funding",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=0,
        source_name="FRED / ICE BofA",
        source_series="BAMLH0A0HYM2",
        source_url="https://fred.stlouisfed.org/series/BAMLH0A0HYM2",
        formula_text="BAMLH0A0HYM2 (%) × 100 bps",
        what_it_measures_zh="美国高收益（垃圾级）公司债相对同期限国债的期权调整利差，综合定价企业违约风险、信用融资可获得性与整体风险偏好。",
        how_to_read_zh="低于 350 bps 表示信用市场融资极其畅通、风险偏好强劲；350–450 bps 为历史常态；突破 450–600 bps 提示高杠杆企业再融资成本显著抬升；超过 600 bps 往往对应信用紧缩或经济衰退交易。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="信用宽松", range_text="< 350 bps", meaning_zh="高收益债融资顺畅，市场风险偏好高"),
            LiquidityThresholdBand(regime="normal", label_zh="历史常态", range_text="350 ~ 450 bps", meaning_zh="信用风险定价处于长期均衡附近"),
            LiquidityThresholdBand(regime="caution", label_zh="利差走阔", range_text="450 ~ 600 bps", meaning_zh="信用风险溢价抬升，弱资质主体融资承压"),
            LiquidityThresholdBand(regime="stress", label_zh="信用紧缩", range_text="> 600 bps", meaning_zh="显著违约担忧或流动性抛售阶段"),
        ),
    ),
    IndicatorSpec(
        id="cp_tbill_spread",
        name_zh="CP − T-Bill 利差",
        name_en="3M AA Financial CP minus 3M T-Bill Spread",
        short_label="CP-T-Bill",
        pillar="credit_funding",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=1,
        source_name="FRED / Federal Reserve H.15",
        source_series="DCPF3M − DTB3",
        source_url="https://fred.stlouisfed.org/series/DCPF3M",
        formula_text="(DCPF3M − DTB3) × 100 bps (3M Discount Basis)",
        what_it_measures_zh="3个月 AA 级金融商业票据利率（DCPF3M）减去 3个月美国国库券二级市场利率（DTB3），直接刻画金融机构与货币市场基金在短期无担保信用拆借中的流动性溢价。",
        how_to_read_zh="正常时期该利差多在 0–25 bps 之间（若短端国库券供给激增导致 T-Bill 收益率上行，利差偶尔会短暂为负）。一旦跃升至 30–50 bps 以上，表明商业票据承接疲软、银行短期批发融资出现压力；极端危机（如 2008/2020）可飙升至 100 bps 以上。",
        caveat_zh="采用美联储 H.15 同为贴现基准（Discount Basis）的 DCPF3M 与 DTB3 匹配计算；若个别交易日 AA 级 3M 金融商票成交样本不足，FRED 仅在有效成交日公布读数。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="融资顺畅", range_text="< 10 bps", meaning_zh="货币市场对金融商票承接极佳"),
            LiquidityThresholdBand(regime="normal", label_zh="中性正常", range_text="10 ~ 25 bps", meaning_zh="短期商业票据信用与流动性溢价温和"),
            LiquidityThresholdBand(regime="caution", label_zh="批发融资偏紧", range_text="25 ~ 50 bps", meaning_zh="机构短期无担保融资成本抬升"),
            LiquidityThresholdBand(regime="stress", label_zh="融资压力", range_text="> 50 bps", meaning_zh="商票市场承压，货币基金偏好转向纯国库券"),
        ),
    ),
    IndicatorSpec(
        id="ig_oas",
        name_zh="IG OAS 投资级债利差",
        name_en="ICE BofA US Investment Grade OAS",
        short_label="IG OAS",
        pillar="credit_funding",
        is_core=False,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=0,
        source_name="FRED / ICE BofA",
        source_series="BAMLC0A0CM",
        source_url="https://fred.stlouisfed.org/series/BAMLC0A0CM",
        formula_text="BAMLC0A0CM (%) × 100 bps",
        what_it_measures_zh="美国投资级企业债相对国债的期权调整利差，衡量核心蓝筹企业债的融资成本与机构配置流动性。",
        how_to_read_zh="低于 100 bps 处于历史低位/极度宽松；100–135 bps 为常态区间；若突破 150–180 bps，说明系统性信用压力已从垃圾债蔓延至核心投资级资产。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="极度宽松", range_text="< 100 bps", meaning_zh="蓝筹信用利差紧致"),
            LiquidityThresholdBand(regime="normal", label_zh="中性正常", range_text="100 ~ 135 bps", meaning_zh="投资级信用定价平稳"),
            LiquidityThresholdBand(regime="caution", label_zh="利差扩张", range_text="135 ~ 180 bps", meaning_zh="机构避险情绪升温"),
            LiquidityThresholdBand(regime="stress", label_zh="广泛压力", range_text="> 180 bps", meaning_zh="信用冲击波及高等级核心资产"),
        ),
    ),

    # --- PILLAR 4: Treasury Market Depth & Rate Volatility ---
    IndicatorSpec(
        id="treasury_market_depth",
        name_zh="美债市场深度 (曲线拟合噪声)",
        name_en="US Treasury Market Depth Proxy (Curve Fitting Noise)",
        short_label="美债市场深度",
        pillar="treasury_depth",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=2,
        source_name="Federal Reserve Board & FRED",
        source_series="FEDS 2006-28 SVENPY vs CMT (2Y/5Y/10Y/20Y/30Y RMSE)",
        source_url="https://www.federalreserve.gov/data/nominal-yield-curve.htm",
        formula_text="RMSE(CMT_m − SVENPY_m) × 100 bps, m ∈ {2Y, 5Y, 10Y, 20Y, 30Y}",
        what_it_measures_zh="基于 Hu, Pan & Wang (2013, Journal of Finance) 与彭博美债流动性指数（GVLQUSD）同源方法论，测算官方美债各关键期限收益率（2Y/5Y/10Y/20Y/30Y）相对美联储 Svensson 平滑理论曲线的均方根偏离（RMSE）。当一级交易商做市深度变浅、套利资本受限时，各期限国债定价离散度扩大，拟合噪声飙升。",
        how_to_read_zh="读数越低代表美债市场深度越厚、跨期限套利效率越高（< 3.2 bps 为高深度）；3.2–4.8 bps 为正常；超过 4.8–6.5 bps 表明美债市场深度趋浅、定价摩擦上升；高于 6.5 bps 警示国债市场流动性恶化（建议同步参考下方一级交易商结算失败量与 MOVE 指数）。",
        caveat_zh="注：BrokerTec / J.P. Morgan 盘口前三档挂单金额为商业付费数据，本系统遵循零伪造原则，采用美联储官方 Svensson 拟合误差（国际主流学术与彭博 GVLQ 同源口径）并联动纽约联储一级交易商美债成交量、净持仓与结算失败量作为 100% 真实公开数据代理。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="深度充足", range_text="< 3.2 bps", meaning_zh="美债曲线平滑，跨期限做市与套利充分"),
            LiquidityThresholdBand(regime="normal", label_zh="正常深度", range_text="3.2 ~ 4.8 bps", meaning_zh="市场深度处于近年常规水平"),
            LiquidityThresholdBand(regime="caution", label_zh="深度趋浅", range_text="4.8 ~ 6.5 bps", meaning_zh="定价偏离扩大，做市商承接意愿转弱"),
            LiquidityThresholdBand(regime="stress", label_zh="深度脆弱", range_text="> 6.5 bps", meaning_zh="美债市场出现明显流动性摩擦与定价失真"),
        ),
    ),
    IndicatorSpec(
        id="move_index",
        name_zh="MOVE 美债波动率指数",
        name_en="ICE BofA MOVE Index",
        short_label="MOVE 指数",
        pillar="treasury_depth",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="pts",
        decimals=1,
        source_name="ICE BofA / Yahoo Finance",
        source_series="^MOVE",
        source_url="https://finance.yahoo.com/quote/%5EMOVE/",
        formula_text="1M Implied Yield Volatility Basket (2Y/5Y/10Y/30Y US Treasuries)",
        what_it_measures_zh="债市版“恐慌指数”，衡量未来1个月美国国债（2Y/5Y/10Y/30Y 加权）期权隐含的收益率年化波动率（以基点计）。",
        how_to_read_zh="美债作为全球抵押品定价锚，MOVE 上升会直接迫使回购市场提高质押折扣率（Haircut）并压缩做市商风险预算，从而反向削弱美债市场深度。低于 85 属平静区；85–110 为常态；110–135 提示利率波动扰动抵押品体系；超过 135 往往对应宏观政策剧烈重定价或债市去杠杆。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="债市平静", range_text="< 85", meaning_zh="利率波动温和，抵押品估值稳定"),
            LiquidityThresholdBand(regime="normal", label_zh="常态波动", range_text="85 ~ 110", meaning_zh="正常宏观数据与利率预期博弈区间"),
            LiquidityThresholdBand(regime="caution", label_zh="波动抬升", range_text="110 ~ 135", meaning_zh="利率不确定性加剧，挤压做市深度与杠杆"),
            LiquidityThresholdBand(regime="stress", label_zh="债市动荡", range_text="> 135", meaning_zh="高危利率波动区间，抵押品去杠杆风险大增"),
        ),
    ),
    IndicatorSpec(
        id="treasury_fails",
        name_zh="美债结算失败量 (Fails)",
        name_en="Primary Dealer Treasury Fails-to-Deliver",
        short_label="美债结算失败",
        pillar="treasury_depth",
        is_core=False,
        direction="higher_is_worse",
        frequency="weekly",
        unit="$B",
        decimals=1,
        source_name="NY Fed Primary Dealer API",
        source_series="PDFTD-USTET (FR 2004)",
        source_url="https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics",
        formula_text="Weekly Cumulative Treasury Fails-to-Deliver ex-TIPS ($B)",
        what_it_measures_zh="纽约联储 FR 2004 统计的一级交易商美国国债（不含 TIPS）交割失败总额，直接映射回购市场中特定美债抵押品的短缺（Specialness）与清算阻塞。",
        how_to_read_zh="常态下每周结算失败多在 $25B–$60B 以下；若飙升至 $60B–$120B 以上，说明现券/回购市场出现特定新券逼空或清算拥堵，往往伴随美债市场深度恶化。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="交割顺畅", range_text="< $25B", meaning_zh="国债抵押品流转顺畅"),
            LiquidityThresholdBand(regime="normal", label_zh="常规摩擦", range_text="$25B ~ $60B", meaning_zh="正常新老券切换与结算周期波动"),
            LiquidityThresholdBand(regime="caution", label_zh="抵押偏紧", range_text="$60B ~ $120B", meaning_zh="部分期限国债稀缺，回购交割摩擦上升"),
            LiquidityThresholdBand(regime="stress", label_zh="交割拥堵", range_text="> $120B", meaning_zh="国债抵押品链条显著阻塞"),
        ),
    ),
    IndicatorSpec(
        id="dealer_treasury_turnover",
        name_zh="一级交易商美债成交与库存",
        name_en="Primary Dealer Treasury Volume & Net Position",
        short_label="交易商美债成交",
        pillar="treasury_depth",
        is_core=False,
        direction="contextual",
        frequency="weekly",
        unit="$B",
        decimals=1,
        source_name="NY Fed Primary Dealer API",
        source_series="PDGSWOEXTTOT & PDPOSGST-TOT (FR 2004)",
        source_url="https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics",
        formula_text="Daily Avg Outright Treasury Volume ($B) + Net Position ($B)",
        what_it_measures_zh="一级交易商每周日均美债现券成交量，并同步审计交易商净国债库存头寸（PDPOSGST-TOT），衡量华尔街核心做市商的中介吞吐与资产负债表承载压力。",
        how_to_read_zh="高成交量伴随平稳净库存反映市场换手健康；若一级交易商净持仓持续攀升至高位（如 > $400B–$500B），说明 SLR 杠杆率与资产负债表空间日趋饱和，会直接制约美债二级市场挂单深度。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="结构参考", range_text="配合净持仓观察", meaning_zh="净持仓越高代表交易商资产负债表承压越重"),
        ),
    ),

    # --- PILLAR 5: Systemic Financial Stress & Conditions ---
    IndicatorSpec(
        id="ofr_fsi",
        name_zh="OFR FSI 金融压力指数",
        name_en="OFR Financial Stress Index",
        short_label="OFR FSI",
        pillar="systemic_stress",
        is_core=True,
        direction="higher_is_worse",
        frequency="daily",
        unit="σ",
        decimals=2,
        source_name="U.S. Treasury OFR",
        source_series="OFR FSI (33 Global Market Variables / 5 Pillars)",
        source_url="https://www.financialresearch.gov/financial-stress-index/",
        formula_text="Sum(Credit + Equity Valuation + Safe Assets + Funding + Volatility)",
        what_it_measures_zh="美国财政部金融研究办公室（OFR）编制的日频系统性金融压力指数，汇总全球 33 项金融市场指标并拆解为“信用、股市估值、避险资产、融资、波动率”五大贡献分项。",
        how_to_read_zh="0 代表历史平均压力水平。负值（< -0.5）表明金融市场整体低压力、流动性友好；0 至 +1.0 为温和关注；+1.0 至 +3.5 表明压力明显升温；高于 +3.5 提示系统性压力事件。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="低压力/宽松", range_text="< -0.50σ", meaning_zh="全球金融压力显著低于历史均值"),
            LiquidityThresholdBand(regime="normal", label_zh="均值附近", range_text="-0.50 ~ +1.00σ", meaning_zh="系统性压力处于常规波动范围"),
            LiquidityThresholdBand(regime="caution", label_zh="压力升温", range_text="+1.00 ~ +3.50σ", meaning_zh="多资产维度出现同步紧张信号"),
            LiquidityThresholdBand(regime="stress", label_zh="系统性压力", range_text="> +3.50σ", meaning_zh="接近或进入金融危机级压力区间"),
        ),
    ),
    IndicatorSpec(
        id="nfci",
        name_zh="NFCI 芝加哥联储金融状况指数",
        name_en="Chicago Fed National Financial Conditions Index",
        short_label="NFCI",
        pillar="systemic_stress",
        is_core=True,
        direction="higher_is_worse",
        frequency="weekly",
        unit="σ",
        decimals=3,
        source_name="FRED / Chicago Fed",
        source_series="NFCI (with ANFCI Audit)",
        source_url="https://fred.stlouisfed.org/series/NFCI",
        formula_text="Weekly Weighted Index of 105 Money, Debt & Equity Indicators",
        what_it_measures_zh="芝加哥联储基于 105 项美国货币市场、债券市场、股票市场及传统/影子银行体系指标构建的周频金融状况综合指数。",
        how_to_read_zh="以 0 为长期均值：负值代表金融条件比历史平均水平更宽松，正值代表偏紧。除绝对值外，连续上行斜率同样关键（即便仍处负区间，若快速向 0 攀升也意味着边际收紧）。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="金融宽松", range_text="< -0.35σ", meaning_zh="跨市场金融条件明显宽松"),
            LiquidityThresholdBand(regime="normal", label_zh="温和中性", range_text="-0.35 ~ 0.00σ", meaning_zh="略宽于或接近历史长期均值"),
            LiquidityThresholdBand(regime="caution", label_zh="条件收紧", range_text="0.00 ~ +0.45σ", meaning_zh="金融条件已紧于历史均值"),
            LiquidityThresholdBand(regime="stress", label_zh="显著紧缩", range_text="> +0.45σ", meaning_zh="广义融资与市场流动性全面趋紧"),
        ),
    ),
    IndicatorSpec(
        id="stlfsi4",
        name_zh="STLFSI4 圣路易斯联储压力指数",
        name_en="St. Louis Fed Financial Stress Index",
        short_label="STLFSI4",
        pillar="systemic_stress",
        is_core=False,
        direction="higher_is_worse",
        frequency="weekly",
        unit="σ",
        decimals=2,
        source_name="FRED / St. Louis Fed",
        source_series="STLFSI4",
        source_url="https://fred.stlouisfed.org/series/STLFSI4",
        formula_text="Weekly Principal Component of 18 Interest Rate, Spread & Vol Series",
        what_it_measures_zh="圣路易斯联储基于 18 项美债利率、信用利差与波动率序列主成分提取的周频金融压力指标，可与 OFR FSI 和 NFCI 形成交叉验证。",
        how_to_read_zh="0 为正常金融市场压力基准；负值意味着压力低于均值，高于 +0.25 提示压力抬头，突破 +1.00 为显著金融压力。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="低压力", range_text="< -0.30σ", meaning_zh="压力显著低于均值"),
            LiquidityThresholdBand(regime="normal", label_zh="正常水平", range_text="-0.30 ~ +0.25σ", meaning_zh="处于历史基准压力附近"),
            LiquidityThresholdBand(regime="caution", label_zh="压力抬头", range_text="+0.25 ~ +1.00σ", meaning_zh="风险溢价与利率压力同步上升"),
            LiquidityThresholdBand(regime="stress", label_zh="高压力", range_text="> +1.00σ", meaning_zh="进入显著系统性压力状态"),
        ),
    ),
    IndicatorSpec(
        id="vix",
        name_zh="VIX 股市波动率指数",
        name_en="CBOE Volatility Index (VIX)",
        short_label="VIX",
        pillar="systemic_stress",
        is_core=False,
        direction="higher_is_worse",
        frequency="daily",
        unit="pts",
        decimals=2,
        source_name="FRED / CBOE",
        source_series="VIXCLS",
        source_url="https://fred.stlouisfed.org/series/VIXCLS",
        formula_text="S&P 500 30-Day Model-Free Implied Volatility",
        what_it_measures_zh="标普 500 指数未来 30 天隐含波动率，反映股票市场避险需求与做市商风险偏好，可与债市 MOVE 指数对比判断“股债压力谁在主导”。",
        how_to_read_zh="低于 15 属低波自满；15–22 为常规区间；22–30 表明风险资产去杠杆压力显现；突破 30 通常伴随跨资产流动性急剧收紧。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="低波平静", range_text="< 15", meaning_zh="权益市场情绪平稳"),
            LiquidityThresholdBand(regime="normal", label_zh="常态波动", range_text="15 ~ 22", meaning_zh="常规权益波动水平"),
            LiquidityThresholdBand(regime="caution", label_zh="情绪承压", range_text="22 ~ 30", meaning_zh="避险需求明显升温"),
            LiquidityThresholdBand(regime="stress", label_zh="恐慌去杠杆", range_text="> 30", meaning_zh="权益流动性显著恶化"),
        ),
    ),
    IndicatorSpec(
        id="curve_10y2y",
        name_zh="10Y − 2Y 美债收益率利差",
        name_en="10-Year minus 2-Year Treasury Spread",
        short_label="10Y-2Y 利差",
        pillar="systemic_stress",
        is_core=False,
        direction="contextual",
        frequency="daily",
        unit="%",
        decimals=2,
        source_name="FRED / U.S. Treasury",
        source_series="T10Y2Y",
        source_url="https://fred.stlouisfed.org/series/T10Y2Y",
        formula_text="DGS10 − DGS2 (%)",
        what_it_measures_zh="10年期与2年期美国国债收益率之差，刻画银行借短贷长净息差环境与宏观货币周期位置。",
        how_to_read_zh="倒挂（< 0%）压制银行信贷派生意愿，反映紧缩政策深度；由倒挂重新陡峭化（> 0%）需区分“降息驱动的牛陡”还是“通胀/赤字驱动的熊陡”。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="宏观周期参考", range_text="< 0% 倒挂 / > 0% 正斜率", meaning_zh="影响银行信贷创造与长端期限溢价"),
        ),
    ),
    IndicatorSpec(
        id="sofr_dispersion",
        name_zh="SOFR 99%−1% 分位离散度",
        name_en="SOFR 99th−1st Percentile Tail Dispersion",
        short_label="SOFR 尾部分散",
        pillar="money_market",
        is_core=False,
        direction="higher_is_worse",
        frequency="daily",
        unit="bps",
        decimals=1,
        source_name="NY Fed Markets API",
        source_series="SOFR (99th − 1st Percentile)",
        source_url="https://www.newyorkfed.org/markets/reference-rates/sofr",
        formula_text="(SOFR_p99 − SOFR_p1) × 100 bps",
        what_it_measures_zh="衡量隔夜美债回购市场第 99 分位最高成交利率与第 1 分位最低成交利率之差，用于捕捉 SOFR 中位数尚未跳升前就已显现的边缘机构融资挤兑与抵押品分层。",
        how_to_read_zh="常态充裕环境下尾部分散度仅 5–12 bps；一旦季末、缴税日或交易商资产负债表拥挤导致离散度升破 16–30 bps，意味着边缘参与者被迫高价抢钱，是回购管道摩擦的敏锐先行指标。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="分布紧致", range_text="< 8 bps", meaning_zh="全市场回购成交价格高度一致，资金分配顺畅"),
            LiquidityThresholdBand(regime="normal", label_zh="常规离散", range_text="8 ~ 16 bps", meaning_zh="正常机构分层与日内波动"),
            LiquidityThresholdBand(regime="caution", label_zh="尾部走阔", range_text="16 ~ 30 bps", meaning_zh="季末/结算日边缘融资成本显著抬升"),
            LiquidityThresholdBand(regime="stress", label_zh="挤兑预警", range_text="> 30 bps", meaning_zh="回购尾部严重撕裂，交易商资产负债表承压"),
        ),
    ),
    IndicatorSpec(
        id="curve_3m10y",
        name_zh="10Y − 3M 美债期限利差",
        name_en="10-Year minus 3-Month Treasury Spread",
        short_label="10Y-3M 利差",
        pillar="treasury_depth",
        is_core=False,
        direction="contextual",
        frequency="daily",
        unit="%",
        decimals=2,
        source_name="FRED / U.S. Treasury",
        source_series="DGS10 − DTB3",
        source_url="https://fred.stlouisfed.org/series/DGS10",
        formula_text="DGS10 − DTB3 (%)",
        what_it_measures_zh="纽约联储衰退概率模型首选的 10 年期国债与 3 个月国库券利差，反映政策短端利率与长期增长/期限溢价之间的张力。",
        how_to_read_zh="深度倒挂（< 0%）说明货币政策显著紧缩；重新转正并持续走陡时需结合实际利率判断是宽松预期驱动还是财政期限溢价抬升。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="曲线形态参考", range_text="< 0% 倒挂 / > 0% 正斜率", meaning_zh="反映政策利率约束与长期增长定价"),
        ),
    ),
    IndicatorSpec(
        id="curve_2s5s10s",
        name_zh="2s5s10s 美债蝶式利差",
        name_en="2s5s10s Treasury Butterfly Curvature",
        short_label="2s5s10s 蝶式",
        pillar="treasury_depth",
        is_core=False,
        direction="contextual",
        frequency="daily",
        unit="bps",
        decimals=1,
        source_name="FRED / U.S. Treasury",
        source_series="2×DGS5 − DGS2 − DGS10",
        source_url="https://fred.stlouisfed.org/series/DGS5",
        formula_text="(2 × DGS5 − DGS2 − DGS10) × 100 bps",
        what_it_measures_zh="衡量美债收益率曲线 5 年期“腹部（Belly）”相对 2Y 与 10Y 两翼的凸度，高度敏感于美联储路径预期转折与债市头寸拥挤度。",
        how_to_read_zh="正值扩大意味着 5Y 相对昂贵或抛压集中于中段（通常伴随鹰派重新定价）；深度负值意味着 5Y 相对受追捧（降息周期预期提前定价）。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="曲线凸度参考", range_text="围绕 0 bps 波动", meaning_zh="刻画 5Y 中段相对 2Y/10Y 的货币政策敏感度"),
        ),
    ),
    IndicatorSpec(
        id="real_yield_10y",
        name_zh="10Y TIPS 实际利率",
        name_en="10-Year TIPS Real Yield",
        short_label="10Y 实际利率",
        pillar="treasury_depth",
        is_core=False,
        direction="higher_is_worse",
        frequency="daily",
        unit="%",
        decimals=2,
        source_name="FRED / U.S. Treasury",
        source_series="DFII10",
        source_url="https://fred.stlouisfed.org/series/DFII10",
        formula_text="10-Year Treasury Inflation-Indexed Constant Maturity (%)",
        what_it_measures_zh="扣除通胀预期后的美国 10 年期无风险实际融资成本，是美股长久期成长股（Mag 7 / AI）估值折现率与黄金（GLD）定价的核心宏观锚。",
        how_to_read_zh="实际利率低于 1.50% 对风险资产估值友好；抬升至 2.10% 以上将持续压制高估值科技股倍数并抬高实体再融资门槛；突破 2.50% 往往引发跨资产估值重估。",
        threshold_bands=(
            LiquidityThresholdBand(regime="loose", label_zh="估值友好", range_text="< 1.50%", meaning_zh="实际折现率较低，利好长久期权益与黄金"),
            LiquidityThresholdBand(regime="normal", label_zh="中性偏紧", range_text="1.50% ~ 2.10%", meaning_zh="常规正实际利率区间"),
            LiquidityThresholdBand(regime="caution", label_zh="估值承压", range_text="2.10% ~ 2.50%", meaning_zh="高实际利率压制科技成长估值倍数"),
            LiquidityThresholdBand(regime="stress", label_zh="显著紧缩", range_text="> 2.50%", meaning_zh="强紧缩金融条件，跨资产去杠杆风险上升"),
        ),
    ),
    IndicatorSpec(
        id="breakeven_10y",
        name_zh="10Y 盈亏平衡通胀预期",
        name_en="10-Year Breakeven Inflation Rate",
        short_label="10Y 通胀预期",
        pillar="systemic_stress",
        is_core=False,
        direction="contextual",
        frequency="daily",
        unit="%",
        decimals=2,
        source_name="FRED / St. Louis Fed",
        source_series="T10YIE",
        source_url="https://fred.stlouisfed.org/series/T10YIE",
        formula_text="DGS10 − DFII10 (%)",
        what_it_measures_zh="市场通过名义美债与 TIPS 利差定价的未来 10 年年均 CPI 通胀预期，用于拆解名义利率上行究竟源于“实际利率紧缩”还是“再通胀预期”。",
        how_to_read_zh="锚定在 2.0%–2.5% 附近代表美联储通胀信誉稳固；若快速跌破 2.0% 暗示通缩/衰退担忧，若突破 2.6% 则约束美联储宽松空间。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="通胀锚定参考", range_text="2.0% ~ 2.5% 稳态区", meaning_zh="拆解名义利率变化中的通胀与实际利率贡献"),
        ),
    ),
    IndicatorSpec(
        id="usd_broad",
        name_zh="广义贸易加权美元指数",
        name_en="Nominal Broad U.S. Dollar Index",
        short_label="广义美元",
        pillar="systemic_stress",
        is_core=False,
        direction="contextual",
        frequency="daily",
        unit="idx",
        decimals=2,
        source_name="FRED / Federal Reserve Board",
        source_series="DTWEXBGS",
        source_url="https://fred.stlouisfed.org/series/DTWEXBGS",
        formula_text="Fed Trade-Weighted Broad Dollar Index (Jan 2006 = 100)",
        what_it_measures_zh="美联储官方编制的广义贸易加权美元指数，覆盖主要发达及新兴经济体货币，是全球离岸美元流动性松紧的直观风向标。",
        how_to_read_zh="美元快速单边走强往往伴随全球美元融资收紧与风险资产回撤；美元回落则缓解跨国企业汇兑压力与全球美元流动性约束。",
        threshold_bands=(
            LiquidityThresholdBand(regime="normal", label_zh="全球流动性参考", range_text="关注 1M / 3M 变化方向", meaning_zh="强美元收紧全球美元信用，弱美元边际放松金融条件"),
        ),
    ),
]

INDICATOR_SPEC_MAP: Dict[str, IndicatorSpec] = {s.id: s for s in INDICATOR_SPECS}


# ------------------------------------------------------------------
# Alignment & Derived Time-Series Builders (Pure, Provider-Independent)
# ------------------------------------------------------------------
def _to_date_map(points: Sequence[LiquidityRawPoint]) -> Dict[str, LiquidityRawPoint]:
    out: Dict[str, LiquidityRawPoint] = {}
    for p in points:
        if p.value is not None and math.isfinite(p.value):
            out[p.obs_date] = p
    return out


def _find_nearest_prior(
    target_date: str,
    sorted_dates: List[str],
    date_map: Dict[str, LiquidityRawPoint],
    max_gap_days: int = 7,
) -> Optional[LiquidityRawPoint]:
    if target_date in date_map:
        return date_map[target_date]
    if not sorted_dates:
        return None
    try:
        t_dt = datetime.date.fromisoformat(target_date)
    except ValueError:
        return None

    # Binary search for rightmost date <= target_date
    lo, hi = 0, len(sorted_dates) - 1
    best_idx = -1
    while lo <= hi:
        mid = (lo + hi) // 2
        if sorted_dates[mid] <= target_date:
            best_idx = mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best_idx == -1:
        return None
    cand_date = sorted_dates[best_idx]
    try:
        gap = (t_dt - datetime.date.fromisoformat(cand_date)).days
    except ValueError:
        return None
    if 0 <= gap <= max_gap_days:
        return date_map[cand_date]
    return None


def compute_derived_series_map(
    raw_map: Dict[str, List[LiquidityRawPoint]]
) -> Dict[str, List[LiquidityRawPoint]]:
    """
    Constructs all 22 normalized indicator time series strictly from raw stored series.
    Missing upstream data produces empty lists (never fabricated values).
    """
    derived: Dict[str, List[LiquidityRawPoint]] = {}

    sofr_map = _to_date_map(raw_map.get("fred_sofr", []))
    iorb_map = _to_date_map(raw_map.get("fred_iorb", []))
    iorb_dates = sorted(iorb_map.keys())
    effr_map = _to_date_map(raw_map.get("fred_effr", []))

    # 1. SOFR - IORB (bps)
    pts: List[LiquidityRawPoint] = []
    for d in sorted(sofr_map.keys()):
        iorb = _find_nearest_prior(d, iorb_dates, iorb_map, max_gap_days=7)
        if iorb is not None and iorb.value is not None and sofr_map[d].value is not None:
            spread_bps = (sofr_map[d].value - iorb.value) * 100.0
            pts.append(
                LiquidityRawPoint(
                    series_id="sofr_iorb",
                    obs_date=d,
                    value=round(spread_bps, 2),
                    meta={"sofr_pct": round(sofr_map[d].value, 3), "iorb_pct": round(iorb.value, 3), "iorb_date": iorb.obs_date},
                    source="FRED:SOFR-IORB",
                )
            )
    derived["sofr_iorb"] = pts

    # 2. EFFR - IORB (bps)
    pts = []
    for d in sorted(effr_map.keys()):
        iorb = _find_nearest_prior(d, iorb_dates, iorb_map, max_gap_days=7)
        if iorb is not None and iorb.value is not None and effr_map[d].value is not None:
            spread_bps = (effr_map[d].value - iorb.value) * 100.0
            pts.append(
                LiquidityRawPoint(
                    series_id="effr_iorb",
                    obs_date=d,
                    value=round(spread_bps, 2),
                    meta={"effr_pct": round(effr_map[d].value, 3), "iorb_pct": round(iorb.value, 3), "iorb_date": iorb.obs_date},
                    source="FRED:EFFR-IORB",
                )
            )
    derived["effr_iorb"] = pts

    # 3. SOFR - EFFR (bps)
    pts = []
    for d in sorted(sofr_map.keys()):
        if d in effr_map and sofr_map[d].value is not None and effr_map[d].value is not None:
            spread_bps = (sofr_map[d].value - effr_map[d].value) * 100.0
            pts.append(
                LiquidityRawPoint(
                    series_id="sofr_effr",
                    obs_date=d,
                    value=round(spread_bps, 2),
                    meta={"sofr_pct": round(sofr_map[d].value, 3), "effr_pct": round(effr_map[d].value, 3)},
                    source="FRED:SOFR-EFFR",
                )
            )
    derived["sofr_effr"] = pts

    # 4. RDE (NY Fed official)
    derived["rde"] = [
        LiquidityRawPoint(
            series_id="rde",
            obs_date=p.obs_date,
            value=round(p.value, 4),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("nyfed_rde", [])
        if p.value is not None
    ]

    # 5. SRF Usage ($B): Prefer NY Fed Repo API, fallback to FRED RPONTSYD
    # Prefer NY Fed on the same observation date only. Zero is an observation.
    srf = _to_date_map(raw_map.get("fred_rpontsyd", []))
    srf.update(_to_date_map(raw_map.get("nyfed_srf", [])))
    derived["srf_usage"] = [
        LiquidityRawPoint(
            series_id="srf_usage",
            obs_date=p.obs_date,
            value=round(p.value, 4),
            meta={**p.meta, "source_series": p.series_id, "source_date": p.obs_date,
                  "fallback": p.series_id == "fred_rpontsyd"},
            source=p.source,
        )
        for _, p in sorted(srf.items())
    ]

    # 6. Bank Reserves ($T)
    derived["bank_reserves"] = [
        LiquidityRawPoint(
            series_id="bank_reserves",
            obs_date=p.obs_date,
            value=round(p.value / 1_000_000.0, 4),
            meta={"millions_usd": round(p.value, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_wresbal", [])
        if p.value is not None
    ]

    # 7. Fed Net Liquidity ($T) = (WALCL - WTREGEN - RRPONTSYD*1000) / 1e6
    walcl_map = _to_date_map(raw_map.get("fred_walcl", []))
    tga_map = _to_date_map(raw_map.get("fred_wtregen", []))
    tga_dates = sorted(tga_map.keys())
    rrp_map = _to_date_map(raw_map.get("fred_rrpontsyd", []))
    rrp_dates = sorted(rrp_map.keys())
    net_liq_pts: List[LiquidityRawPoint] = []
    for d in sorted(walcl_map.keys()):
        w_pt = walcl_map[d]
        t_pt = _find_nearest_prior(d, tga_dates, tga_map, max_gap_days=7)
        r_pt = _find_nearest_prior(d, rrp_dates, rrp_map, max_gap_days=7)
        if w_pt.value is not None and t_pt is not None and t_pt.value is not None and r_pt is not None and r_pt.value is not None:
            net_millions = w_pt.value - t_pt.value - (r_pt.value * 1000.0)
            net_liq_pts.append(
                LiquidityRawPoint(
                    series_id="fed_net_liquidity",
                    obs_date=d,
                    value=round(net_millions / 1_000_000.0, 4),
                    meta={
                        "walcl_t": round(w_pt.value / 1_000_000.0, 4),
                        "tga_b": round(t_pt.value / 1_000.0, 2),
                        "rrp_b": round(r_pt.value, 3),
                        "rrp_date": r_pt.obs_date,
                    },
                    source="FRED:WALCL-WTREGEN-RRPONTSYD",
                )
            )
    derived["fed_net_liquidity"] = net_liq_pts

    # 8-10. Fed Total Assets ($T), TGA ($B), ON RRP ($B)
    derived["fed_total_assets"] = [
        LiquidityRawPoint(
            series_id="fed_total_assets",
            obs_date=p.obs_date,
            value=round(p.value / 1_000_000.0, 4),
            meta={"millions_usd": round(p.value, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_walcl", [])
        if p.value is not None
    ]
    derived["tga_balance"] = [
        LiquidityRawPoint(
            series_id="tga_balance",
            obs_date=p.obs_date,
            value=round(p.value / 1_000.0, 2),
            meta={"millions_usd": round(p.value, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_wtregen", [])
        if p.value is not None
    ]
    derived["on_rrp"] = [
        LiquidityRawPoint(
            series_id="on_rrp",
            obs_date=p.obs_date,
            value=round(p.value, 3),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_rrpontsyd", [])
        if p.value is not None
    ]

    # 11. HY OAS (bps) & 12. IG OAS (bps)
    derived["hy_oas"] = [
        LiquidityRawPoint(
            series_id="hy_oas",
            obs_date=p.obs_date,
            value=round(p.value * 100.0, 1),
            meta={"pct": round(p.value, 3)},
            source=p.source,
        )
        for p in raw_map.get("fred_hy_oas", [])
        if p.value is not None
    ]
    derived["ig_oas"] = [
        LiquidityRawPoint(
            series_id="ig_oas",
            obs_date=p.obs_date,
            value=round(p.value * 100.0, 1),
            meta={"pct": round(p.value, 3)},
            source=p.source,
        )
        for p in raw_map.get("fred_ig_oas", [])
        if p.value is not None
    ]

    # 13. CP - T-Bill Spread (bps): DCPF3M - DTB3
    cp_map = _to_date_map(raw_map.get("fred_dcpf3m", []))
    tb_map = _to_date_map(raw_map.get("fred_dtb3", []))
    tb_dates = sorted(tb_map.keys())
    cp_pts: List[LiquidityRawPoint] = []
    for d in sorted(cp_map.keys()):
        tb = _find_nearest_prior(d, tb_dates, tb_map, max_gap_days=3)
        if tb is not None and tb.value is not None and cp_map[d].value is not None:
            cp_pts.append(
                LiquidityRawPoint(
                    series_id="cp_tbill_spread",
                    obs_date=d,
                    value=round((cp_map[d].value - tb.value) * 100.0, 2),
                    meta={"cp_3m_pct": round(cp_map[d].value, 3), "tbill_3m_pct": round(tb.value, 3)},
                    source="FRED:DCPF3M-DTB3",
                )
            )
    derived["cp_tbill_spread"] = cp_pts

    # 14. Treasury Market Depth Proxy: Curve Fitting Noise RMSE (bps) = RMSE(CMT - SVENPY)
    sven_map = _to_date_map(raw_map.get("fed_svenpy", []))
    cmt_maps = {
        "02": _to_date_map(raw_map.get("fred_dgs2", [])),
        "05": _to_date_map(raw_map.get("fred_dgs5", [])),
        "10": _to_date_map(raw_map.get("fred_dgs10", [])),
        "20": _to_date_map(raw_map.get("fred_dgs20", [])),
        "30": _to_date_map(raw_map.get("fred_dgs30", [])),
    }
    depth_pts: List[LiquidityRawPoint] = []
    for d in sorted(sven_map.keys()):
        sv_meta = sven_map[d].meta or {}
        diffs: List[float] = []
        residuals: Dict[str, float] = {}
        for tenor in ("02", "05", "10", "20", "30"):
            sv = sv_meta.get(tenor)
            cmt_pt = cmt_maps[tenor].get(d)
            if sv is not None and cmt_pt is not None and cmt_pt.value is not None:
                diff_bps = (cmt_pt.value - float(sv)) * 100.0
                diffs.append(diff_bps)
                residuals[f"r{tenor}_bps"] = round(diff_bps, 2)
        if len(diffs) >= 4:
            rmse = math.sqrt(sum(x * x for x in diffs) / len(diffs))
            depth_pts.append(
                LiquidityRawPoint(
                    series_id="treasury_market_depth",
                    obs_date=d,
                    value=round(rmse, 3),
                    meta=residuals,
                    source="FED_BOARD:SVENPY_VS_FRED_CMT",
                )
            )
    derived["treasury_market_depth"] = depth_pts

    # 15. MOVE Index
    derived["move_index"] = [
        LiquidityRawPoint(
            series_id="move_index",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("yahoo_move", [])
        if p.value is not None
    ]

    # 16-17. Primary Dealer Treasury Fails ($B) & Turnover ($B)
    derived["treasury_fails"] = [
        LiquidityRawPoint(
            series_id="treasury_fails",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("nyfed_pd_treasury_fails", [])
        if p.value is not None
    ]

    pos_map = _to_date_map(raw_map.get("nyfed_pd_treasury_positions", []))
    pos_dates = sorted(pos_map.keys())
    turnover_pts: List[LiquidityRawPoint] = []
    for p in raw_map.get("nyfed_pd_treasury_volume", []):
        if p.value is None:
            continue
        pos_pt = _find_nearest_prior(p.obs_date, pos_dates, pos_map, max_gap_days=7)
        meta: Dict[str, Any] = {}
        if pos_pt is not None and pos_pt.value is not None:
            meta["net_position_b"] = round(pos_pt.value, 2)
        turnover_pts.append(
            LiquidityRawPoint(
                series_id="dealer_treasury_turnover",
                obs_date=p.obs_date,
                value=round(p.value, 2),
                meta=meta,
                source=p.source,
            )
        )
    derived["dealer_treasury_turnover"] = turnover_pts

    # 18. OFR FSI
    derived["ofr_fsi"] = [
        LiquidityRawPoint(
            series_id="ofr_fsi",
            obs_date=p.obs_date,
            value=round(p.value, 3),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("ofr_fsi", [])
        if p.value is not None
    ]

    # 19. NFCI (with ANFCI audit)
    anfci_map = _to_date_map(raw_map.get("fred_anfci", []))
    nfci_pts: List[LiquidityRawPoint] = []
    for p in raw_map.get("fred_nfci", []):
        if p.value is None:
            continue
        meta = {}
        ap = anfci_map.get(p.obs_date)
        if ap is not None and ap.value is not None:
            meta["anfci"] = round(ap.value, 3)
        nfci_pts.append(
            LiquidityRawPoint(
                series_id="nfci",
                obs_date=p.obs_date,
                value=round(p.value, 3),
                meta=meta,
                source=p.source,
            )
        )
    derived["nfci"] = nfci_pts

    # 20. STLFSI4
    derived["stlfsi4"] = [
        LiquidityRawPoint(series_id="stlfsi4", obs_date=p.obs_date, value=round(p.value, 3), meta={}, source=p.source)
        for p in raw_map.get("fred_stlfsi4", [])
        if p.value is not None
    ]

    # 21. VIX
    derived["vix"] = [
        LiquidityRawPoint(series_id="vix", obs_date=p.obs_date, value=round(p.value, 2), meta={}, source=p.source)
        for p in raw_map.get("fred_vixcls", [])
        if p.value is not None
    ]

    # 22. 10Y-2Y Curve (%)
    derived["curve_10y2y"] = [
        LiquidityRawPoint(
            series_id="curve_10y2y",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={"bps": round(p.value * 100.0, 1)},
            source=p.source,
        )
        for p in raw_map.get("fred_t10y2y", [])
        if p.value is not None
    ]

    # 23. SOFR 99th - 1st Percentile Tail Dispersion (bps)
    derived["sofr_dispersion"] = [
        LiquidityRawPoint(
            series_id="sofr_dispersion",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta=dict(p.meta),
            source=p.source,
        )
        for p in raw_map.get("nyfed_sofr_dist", [])
        if p.value is not None
    ]

    # 24. 10Y - 3M Treasury Spread (%) from DGS10 - DTB3
    dgs10_map = _to_date_map(raw_map.get("fred_dgs10", []))
    dgs2_map = _to_date_map(raw_map.get("fred_dgs2", []))
    dgs5_map = _to_date_map(raw_map.get("fred_dgs5", []))
    c3m10_pts: List[LiquidityRawPoint] = []
    for d in sorted(dgs10_map.keys()):
        tb = _find_nearest_prior(d, tb_dates, tb_map, max_gap_days=3)
        if tb is not None and tb.value is not None and dgs10_map[d].value is not None:
            sp = dgs10_map[d].value - tb.value
            c3m10_pts.append(
                LiquidityRawPoint(
                    series_id="curve_3m10y",
                    obs_date=d,
                    value=round(sp, 2),
                    meta={
                        "dgs10_pct": round(dgs10_map[d].value, 3),
                        "dtb3_pct": round(tb.value, 3),
                        "bps": round(sp * 100.0, 1),
                    },
                    source="FRED:DGS10-DTB3",
                )
            )
    derived["curve_3m10y"] = c3m10_pts

    # 25. 2s5s10s Treasury Butterfly Curvature (bps) = (2*DGS5 - DGS2 - DGS10)*100
    fly_pts: List[LiquidityRawPoint] = []
    for d in sorted(dgs5_map.keys()):
        if d in dgs2_map and d in dgs10_map:
            v2, v5, v10 = dgs2_map[d].value, dgs5_map[d].value, dgs10_map[d].value
            if v2 is not None and v5 is not None and v10 is not None:
                fly_bps = (2.0 * v5 - v2 - v10) * 100.0
                fly_pts.append(
                    LiquidityRawPoint(
                        series_id="curve_2s5s10s",
                        obs_date=d,
                        value=round(fly_bps, 1),
                        meta={"dgs2": round(v2, 3), "dgs5": round(v5, 3), "dgs10": round(v10, 3)},
                        source="FRED:2xDGS5-DGS2-DGS10",
                    )
                )
    derived["curve_2s5s10s"] = fly_pts

    # 26. 10Y TIPS Real Yield (%)
    derived["real_yield_10y"] = [
        LiquidityRawPoint(
            series_id="real_yield_10y",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_dfii10", [])
        if p.value is not None
    ]

    # 27. 10Y Breakeven Inflation (%)
    derived["breakeven_10y"] = [
        LiquidityRawPoint(
            series_id="breakeven_10y",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_t10yie", [])
        if p.value is not None
    ]

    # 28. Trade-Weighted US Dollar Broad Index
    derived["usd_broad"] = [
        LiquidityRawPoint(
            series_id="usd_broad",
            obs_date=p.obs_date,
            value=round(p.value, 2),
            meta={},
            source=p.source,
        )
        for p in raw_map.get("fred_dtwexbgs", [])
        if p.value is not None
    ]

    return derived


# ------------------------------------------------------------------
# Classification, Stress Scoring & Formatting Helpers
# ------------------------------------------------------------------
def classify_and_score(
    indicator_id: str,
    value: Optional[float],
    direction: str,
    thresholds_override: Optional[Dict[str, Dict[str, float]]] = None,
) -> Tuple[str, Optional[float], List[Dict[str, Any]]]:
    """
    Classifies an indicator reading into `loose | normal | caution | stress | contextual | unavailable`
    and computes a deterministic 0–100 normalized stress score (0=loose, 100=severe stress).
    """
    if value is None or not math.isfinite(value):
        return "unavailable", None, []
    if direction == "contextual":
        return "contextual", None, []

    cfg = (thresholds_override or {}).get(indicator_id) or DEFAULT_THRESHOLDS.get(indicator_id)
    if not cfg:
        return "contextual", None, []

    ref_lines: List[Dict[str, Any]] = []

    if direction == "higher_is_worse":
        lo = float(cfg["loose_max"])
        nm = float(cfg["normal_max"])
        ca = float(cfg["caution_max"])
        ref_lines = [
            {"value": nm, "label": "关注线", "label_en": "Caution", "color": "#f59e0b"},
            {"value": ca, "label": "压力线", "label_en": "Stress", "color": "#f43f5e"},
        ]

        # Special clean handling for SRF where loose_max == 0.0
        if indicator_id == "srf_usage":
            if value <= 0.005:
                return "loose", 0.0, ref_lines
            if value <= nm:
                score = 25.0 + 25.0 * (value / max(nm, 1e-6))
                return "normal", round(min(50.0, score), 1), ref_lines
            if value <= ca:
                score = 50.0 + 25.0 * ((value - nm) / max(ca - nm, 1e-6))
                return "caution", round(min(75.0, score), 1), ref_lines
            span = max(ca - nm, 10.0)
            score = 75.0 + 25.0 * min(1.0, (value - ca) / span)
            return "stress", round(min(100.0, score), 1), ref_lines

        span_low = max(nm - lo, 1e-6)
        span_mid = max(ca - nm, 1e-6)
        if value <= lo:
            ratio = max(0.0, 1.0 - (lo - value) / span_low)
            return "loose", round(25.0 * ratio, 1), ref_lines
        if value <= nm:
            score = 25.0 + 25.0 * ((value - lo) / span_low)
            return "normal", round(score, 1), ref_lines
        if value <= ca:
            score = 50.0 + 25.0 * ((value - nm) / span_mid)
            return "caution", round(score, 1), ref_lines
        score = 75.0 + 25.0 * min(1.0, (value - ca) / span_mid)
        return "stress", round(min(100.0, score), 1), ref_lines

    # lower_is_worse (e.g., RDE, bank_reserves, fed_net_liquidity, on_rrp)
    lo = float(cfg["loose_min"])
    nm = float(cfg["normal_min"])
    ca = float(cfg["caution_min"])
    ref_lines = [
        {"value": nm, "label": "关注线", "label_en": "Caution", "color": "#f59e0b"},
        {"value": ca, "label": "警戒线", "label_en": "Alert", "color": "#f43f5e"},
    ]
    span_low = max(lo - nm, 1e-6)
    span_mid = max(nm - ca, 1e-6)
    if value >= lo:
        ratio = max(0.0, 1.0 - (value - lo) / span_low)
        return "loose", round(25.0 * ratio, 1), ref_lines
    if value >= nm:
        score = 25.0 + 25.0 * ((lo - value) / span_low)
        return "normal", round(score, 1), ref_lines
    if value >= ca:
        score = 50.0 + 25.0 * ((nm - value) / span_mid)
        return "caution", round(score, 1), ref_lines
    score = 75.0 + 25.0 * min(1.0, (ca - value) / span_mid)
    return "stress", round(min(100.0, score), 1), ref_lines


def _empirical_percentile(value: float, samples: Sequence[float]) -> Optional[float]:
    """Deterministic average-rank empirical percentile (0-100) matching AGENTS.md Rule #11."""
    if not samples:
        return None
    n = len(samples)
    if n == 1:
        return 50.0
    less = sum(1 for x in samples if x < value)
    equal = sum(1 for x in samples if x == value)
    # Average rank in [0, n-1]
    avg_rank = less + 0.5 * max(0, equal - 1)
    pct = (avg_rank / (n - 1)) * 100.0
    return round(max(0.0, min(100.0, pct)), 1)


def _format_value(spec: IndicatorSpec, value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    u = spec.unit
    d = spec.decimals
    if u == "$T":
        return f"${value:.{d}f}T"
    if u == "$B":
        return f"${value:,.{d}f}B"
    if u == "bps":
        sign = "+" if spec.id in ("sofr_iorb", "effr_iorb", "sofr_effr", "cp_tbill_spread", "curve_2s5s10s") and value > 0 else ""
        return f"{sign}{value:.{d}f} bps"
    if u == "%":
        sign = "+" if spec.id in ("curve_10y2y", "curve_3m10y") and value > 0 else ""
        return f"{sign}{value:.{d}f}%"
    if u == "σ":
        sign = "+" if value > 0 else ""
        return f"{sign}{value:.{d}f}σ"
    if u == "bps/1%":
        sign = "+" if value > 0 else ""
        return f"{sign}{value:.{d}f}"
    return f"{value:.{d}f}"


def _format_delta(spec: IndicatorSpec, delta: Optional[float]) -> Optional[str]:
    if delta is None:
        return None
    sign = "+" if delta > 0 else ""
    d = spec.decimals
    if spec.unit == "$T":
        # Express small $T changes in $B for intuitive readability
        delta_b = delta * 1000.0
        return f"{sign}${delta_b:,.0f}B"
    if spec.unit == "$B":
        return f"{sign}${delta:,.1f}B"
    if spec.unit == "bps":
        return f"{sign}{delta:.{d}f} bp"
    if spec.unit == "%":
        return f"{sign}{delta * 100.0:.0f} bp"
    if spec.unit == "σ":
        return f"{sign}{delta:.{d}f}σ"
    return f"{sign}{delta:.{d}f}"


def _find_past_value(points: Sequence[LiquidityRawPoint], days_back: int) -> Optional[float]:
    if len(points) < 2:
        return None
    try:
        latest_dt = datetime.date.fromisoformat(points[-1].obs_date)
    except ValueError:
        return None
    target_dt = latest_dt - datetime.timedelta(days=days_back)
    best_pt: Optional[LiquidityRawPoint] = None
    best_diff = 999999
    for pt in points[:-1]:
        if pt.value is None:
            continue
        try:
            dt = datetime.date.fromisoformat(pt.obs_date)
        except ValueError:
            continue
        if dt <= target_dt:
            diff = (target_dt - dt).days
            if diff < best_diff and diff <= max(25, days_back // 2):
                best_diff = diff
                best_pt = pt
    return best_pt.value if best_pt else None


# ------------------------------------------------------------------
# Dynamic Chinese Reading Explanation Engine
# ------------------------------------------------------------------
def _build_dynamic_interpretation(
    spec: IndicatorSpec,
    latest: Optional[LiquidityRawPoint],
    status: str,
    display_val: str,
    change_1p: Optional[float],
    change_1m: Optional[float],
    percentile_1y: Optional[float],
    all_points: Sequence[LiquidityRawPoint],
    derived_map: Dict[str, List[LiquidityRawPoint]],
) -> Tuple[str, str, List[LiquidityAuditComponent]]:
    """
    Produces `(reading_headline_zh, reading_interpretation_zh, audit_components)` strictly
    grounded in real observed values, distributions, and sub-components.
    """
    components: List[LiquidityAuditComponent] = []
    if latest is None or latest.value is None:
        return (
            "暂无真实观测数据",
            f"当前数据库缺少 {spec.name_zh} 的真实观测数据（来源：{spec.source_name}）。系统遵循零伪造原则显示 N/A，请点击【同步实时数据】拉取最新官方读数。",
            components,
        )

    v = latest.value
    meta = latest.meta or {}
    pct_str = f"处于近 1 年 {percentile_1y:.0f}% 分位" if percentile_1y is not None else ""
    d1m_str = _format_delta(spec, change_1m)
    trend_phrase = f"，近 1 月变动 {d1m_str}" if d1m_str else ""
    status_zh = STATUS_LABELS_ZH.get(status, status)

    if spec.id == "sofr_iorb":
        sofr = meta.get("sofr_pct")
        iorb = meta.get("iorb_pct")
        if sofr is not None:
            components.append(LiquidityAuditComponent(label="SOFR 隔夜担保利率", value_text=f"{sofr:.2f}%", date=latest.obs_date))
        if iorb is not None:
            components.append(LiquidityAuditComponent(label="IORB 准备金利率", value_text=f"{iorb:.2f}%", date=meta.get("iorb_date")))
        headline = f"隔夜回购利差 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"SOFR（{sofr:.2f}%）显著低于 IORB（{iorb:.2f}%），利差 {display_val}（{pct_str}{trend_phrase}），说明银行间回购市场资金充裕、国债抵押融资无明显拥堵。"
        elif status == "normal":
            detail = f"SOFR（{sofr:.2f}%）与 IORB（{iorb:.2f}%）基本贴合，利差 {display_val}（{pct_str}{trend_phrase}），货币市场供需总体平衡。"
        elif status == "caution":
            detail = f"SOFR（{sofr:.2f}%）已高于 IORB（{iorb:.2f}%），利差达 {display_val}（{pct_str}{trend_phrase}），表明隔夜回购融资需求偏旺或国债抵押品供给偏多，资金面存在边际摩擦，建议联动观察 SRF 使用量。"
        else:
            detail = f"SOFR（{sofr:.2f}%）大幅突破 IORB（{iorb:.2f}%），利差高达 {display_val}（{pct_str}{trend_phrase}），回购市场出现显著融资紧张信号，需高度警惕短期流动性挤压。"
        return headline, detail, components

    if spec.id == "effr_iorb":
        effr = meta.get("effr_pct")
        iorb = meta.get("iorb_pct")
        if effr is not None:
            components.append(LiquidityAuditComponent(label="EFFR 联邦基金利率", value_text=f"{effr:.2f}%", date=latest.obs_date))
        if iorb is not None:
            components.append(LiquidityAuditComponent(label="IORB 准备金利率", value_text=f"{iorb:.2f}%", date=meta.get("iorb_date")))
        headline = f"联邦基金利差 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"EFFR（{effr:.2f}%）稳居 IORB（{iorb:.2f}%）下方 {abs(v):.1f} bps（{pct_str}{trend_phrase}），表明 FHLB 与银行间准备金套利空间充裕，银行体系不缺准备金。"
        elif status == "normal":
            detail = f"EFFR（{effr:.2f}%）低于 IORB（{iorb:.2f}%）{abs(v):.1f} bps（{pct_str}{trend_phrase}），银行间准备金供需总体均衡，但较极度宽松期的 -7~-10 bps 已有所收窄。"
        elif status == "caution":
            detail = f"EFFR（{effr:.2f}%）已逼近甚至贴平 IORB（{iorb:.2f}%），利差 {display_val}（{pct_str}{trend_phrase}），显示银行获取准备金的边际成本抬升，是准备金由“充裕”向“适度偏紧”过渡的关键微观信号。"
        else:
            detail = f"EFFR（{effr:.2f}%）已向上突破 IORB（{iorb:.2f}%）至 {display_val}（{pct_str}{trend_phrase}），银行体系准备金稀缺警报拉响，美联储需密切应对资金利率失控风险。"
        return headline, detail, components

    if spec.id == "rde":
        p16 = meta.get("p16")
        p84 = meta.get("p84")
        p025 = meta.get("p025")
        p975 = meta.get("p975")
        if p16 is not None and p84 is not None:
            components.append(LiquidityAuditComponent(label="68% 置信区间 (16th–84th)", value_text=f"[{p16:.2f}, {p84:.2f}]"))
        if p025 is not None and p975 is not None:
            components.append(LiquidityAuditComponent(label="95% 置信区间 (2.5th–97.5th)", value_text=f"[{p025:.2f}, {p975:.2f}]"))
        ci68_neg = (p84 is not None and p84 < 0)
        ci95_neg = (p975 is not None and p975 < 0)
        sig_note = (
            "95% 置信区间整体位于零下方、统计高度显著"
            if ci95_neg
            else ("68% 置信区间整体位于零下方、呈现统计负斜率" if ci68_neg else "置信区间横跨零轴、尚未呈现极端陡峭")
        )
        headline = f"准备金需求斜率 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"纽约联储最新 RDE 中位数为 {display_val}（{sig_note}），处于需求曲线平坦区，说明每变动 1% 准备金几乎不引发资金利率波动，准备金高度充裕。"
        elif status == "normal":
            detail = f"最新 RDE 为 {display_val}（{sig_note}{trend_phrase}），意味着准备金每减少 1%，EFFR-IORB 预计上行约 {abs(v):.2f} bps，正处于由“充裕”向“适度”过渡的温和斜率区。"
        elif status == "caution":
            detail = f"最新 RDE 已下探至 {display_val}（{sig_note}{trend_phrase}），准备金每下降 1% 将推升资金利差约 {abs(v):.2f} bps，表明银行体系已脱离完全充裕平坦区，继续缩表或发债抽水的利率敏感度显著增强。"
        else:
            detail = f"最新 RDE 深陷 {display_val}（{sig_note}{trend_phrase}），准备金需求曲线极度陡峭，意味着银行准备金已步入稀缺警示带，小幅资金流失就可能触发隔夜利率跳升。"
        return headline, detail, components

    if spec.id == "srf_usage":
        # Compute 5D cumulative and 30D active days
        recent_5 = [p.value for p in all_points[-5:] if p.value is not None]
        sum_5d = sum(recent_5)
        recent_30 = [p.value for p in all_points[-22:] if p.value is not None]
        active_30d = sum(1 for x in recent_30 if x >= 0.01)
        max_30d = max(recent_30) if recent_30 else 0.0
        components.append(LiquidityAuditComponent(label="近5个交易日累计启用", value_text=f"${sum_5d:.2f}B"))
        components.append(LiquidityAuditComponent(label="近1月单日峰值", value_text=f"${max_30d:.2f}B", note=f"近22交易日共有 {active_30d} 日触发启用"))
        if meta.get("award_rate_pct") is not None:
            components.append(LiquidityAuditComponent(label="SRF 最低投标/中标利率", value_text=f"{meta['award_rate_pct']:.2f}%"))
        if meta.get("operation_count") is not None:
            components.append(LiquidityAuditComponent(label="当日操作场次", value_text=f"{meta['operation_count']} 场 (AM/PM)"))

        headline = f"当日启用 {display_val} · 近5日累计 ${sum_5d:.2f}B"
        if v <= 0.005 and sum_5d < 0.5:
            detail = f"最新交易日（{latest.obs_date}）SRF 使用量为 $0.00B，近 5 日累计 ${sum_5d:.2f}B（近 1 月触发 {active_30d} 日），私募回购利率位于美联储上限下方，货币市场安全阀保持静默。"
        elif v <= 1.0:
            recent_warn = f"但需留意近 5 日累计使用达 ${sum_5d:.2f}B（近 1 月峰值 ${max_30d:.2f}B、共 {active_30d} 日触发），说明资金面在结算日/月末存在阶段性紧平衡。" if sum_5d >= 0.5 else f"仅属零星试探性或局部结算日使用，近 1 月峰值 ${max_30d:.2f}B。"
            detail = f"最新交易日 SRF 获配 {display_val}，当日规模温和；{recent_warn}"
        elif v <= 10.0:
            detail = f"当日 SRF 启用达 {display_val}（近 5 日累计 ${sum_5d:.2f}B、近 1 月峰值 ${max_30d:.2f}B），表明部分一级交易商在市场中难以低于上限利率拆入隔夜资金，回购管道出现明显边际紧张。"
        else:
            detail = f"当日 SRF 大额启用 {display_val}（近 5 日累计 ${sum_5d:.2f}B），美联储常备回购安全阀正在高强度向市场投放隔夜现金，标志货币市场出现实质性流动性缺口。"
        return headline, detail, components

    if spec.id == "bank_reserves":
        components.append(LiquidityAuditComponent(label="准备金周均规模 (原始)", value_text=f"${meta.get('millions_usd', v * 1e6):,.0f}M", date=latest.obs_date))
        components.append(LiquidityAuditComponent(label="市场经验 LCLoR 参考带", value_text="$2.75T ~ $3.00T", note="约占美国名义 GDP 10%~11%"))
        headline = f"准备金余额 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"美国银行体系准备金余额为 {display_val}（{pct_str}{trend_phrase}），明显高于市场估算的 $2.75T–$3.00T 最低舒适区间，银行流动性缓冲充沛。"
        elif status == "normal":
            detail = f"准备金余额为 {display_val}（{pct_str}{trend_phrase}），处于“适度充裕”区间，但若财政部发债推高 TGA 或继续缩表，需警惕其下探 $3.0T 关口。"
        elif status == "caution":
            detail = f"准备金余额回落至 {display_val}（{pct_str}{trend_phrase}），已落入 $2.75T–$3.00T 的敏感观察带（逼近 LCLoR），此时银行对日内支付与季末流动性更为谨慎，SOFR 与 RDE 的敏感度将显著上升。"
        else:
            detail = f"准备金余额降至 {display_val}（{pct_str}{trend_phrase}），已跌破 $2.75T 警戒线，银行体系面临准备金稀缺与货币市场剧烈波动的高风险。"
        return headline, detail, components

    if spec.id == "fed_net_liquidity":
        walcl_t = meta.get("walcl_t")
        tga_b = meta.get("tga_b")
        rrp_b = meta.get("rrp_b")
        if walcl_t is not None:
            components.append(LiquidityAuditComponent(label="美联储总资产 (WALCL)", value_text=f"${walcl_t:.2f}T", date=latest.obs_date))
        if tga_b is not None:
            components.append(LiquidityAuditComponent(label="− 财政部账户 (TGA)", value_text=f"-${tga_b:,.0f}B", date=latest.obs_date))
        if rrp_b is not None:
            components.append(LiquidityAuditComponent(label="− 隔夜逆回购 (ON RRP)", value_text=f"-${rrp_b:,.1f}B", date=meta.get("rrp_date")))
        rrp_note = "ON RRP 蓄水池已基本耗尽，后续 TGA 与缩表变动将 1:1 传导至银行准备金。" if (rrp_b is not None and rrp_b < 30.0) else f"ON RRP 尚存 ${rrp_b:,.1f}B 作为缓冲垫。" if rrp_b is not None else ""
        headline = f"净流动性 {display_val} · {status_zh}"
        detail = f"美联储净流动性为 {display_val}（总资产 ${walcl_t:.2f}T − TGA ${tga_b:,.0f}B − ON RRP ${rrp_b:,.1f}B，{pct_str}{trend_phrase}），当前处于【{status_zh}】区间。{rrp_note}"
        return headline, detail, components

    if spec.id == "hy_oas":
        pct_val = meta.get("pct", v / 100.0)
        components.append(LiquidityAuditComponent(label="HY OAS (百分比口径)", value_text=f"{pct_val:.2f}%", date=latest.obs_date))
        ig_list = derived_map.get("ig_oas", [])
        if ig_list and ig_list[-1].value is not None:
            hy_ig = v - ig_list[-1].value
            components.append(LiquidityAuditComponent(label="HY − IG 信用评级利差", value_text=f"{hy_ig:.0f} bps", date=ig_list[-1].obs_date))
        headline = f"高收益债利差 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"ICE BofA 高收益债 OAS 仅 {display_val}（{pct_val:.2f}%，{pct_str}{trend_phrase}），信用市场风险溢价紧致，企业债券融资渠道极为顺畅，未定价显著违约或紧缩压力。"
        elif status == "normal":
            detail = f"高收益债 OAS 为 {display_val}（{pct_str}{trend_phrase}），处于历史常态水平，企业信用融资环境整体可控。"
        elif status == "caution":
            detail = f"高收益债 OAS 走阔至 {display_val}（{pct_str}{trend_phrase}），显示风险偏好降温、高杠杆企业再融资溢价上升，需防范信用紧缩向权益市场传导。"
        else:
            detail = f"高收益债 OAS 飙升至 {display_val}（{pct_str}{trend_phrase}），信用市场已进入显著压力/去杠杆状态，弱资质企业融资通道受阻。"
        return headline, detail, components

    if spec.id == "cp_tbill_spread":
        cp_pct = meta.get("cp_3m_pct")
        tb_pct = meta.get("tbill_3m_pct")
        if cp_pct is not None:
            components.append(LiquidityAuditComponent(label="3M AA 金融商票 (DCPF3M)", value_text=f"{cp_pct:.2f}%", date=latest.obs_date))
        if tb_pct is not None:
            components.append(LiquidityAuditComponent(label="3M 国库券利率 (DTB3)", value_text=f"{tb_pct:.2f}%", date=latest.obs_date))
        headline = f"商票−国库券利差 {display_val} · {status_zh}"
        if v < 0:
            detail = f"3M AA 金融商业票据利率（{cp_pct:.2f}%）小幅低于 3M 国库券（{tb_pct:.2f}%），利差 {display_val}（{pct_str}{trend_phrase}），说明短期国库券供给充沛而金融商票信用溢价极低，货币基金批发融资渠道完全无压。"
        elif status in ("loose", "normal"):
            detail = f"3M 金融商票（{cp_pct:.2f}%）相对 3M 国库券（{tb_pct:.2f}%）利差为 {display_val}（{pct_str}{trend_phrase}），金融机构短期无担保融资成本温和，货币市场运作平稳。"
        elif status == "caution":
            detail = f"CP−T-Bill 利差走阔至 {display_val}（{pct_str}{trend_phrase}），表明机构发行短期商业票据的融资溢价抬升，货币基金风险偏好趋于谨慎。"
        else:
            detail = f"CP−T-Bill 利差跃升至 {display_val}（{pct_str}{trend_phrase}），短期批发融资市场承压明显，资金明显向纯国库券避险迁移。"
        return headline, detail, components

    if spec.id == "treasury_market_depth":
        for tenor in ("02", "05", "10", "20", "30"):
            rv = meta.get(f"r{tenor}_bps")
            if rv is not None:
                components.append(LiquidityAuditComponent(label=f"{int(tenor)}Y 曲线偏离 (CMT−Svensson)", value_text=f"{rv:+.1f} bps", date=latest.obs_date))
        # Append latest Primary Dealer Treasury microstructure for unified depth view
        fails_list = derived_map.get("treasury_fails", [])
        vol_list = derived_map.get("dealer_treasury_turnover", [])
        fails_note = ""
        if fails_list and fails_list[-1].value is not None:
            fv = fails_list[-1].value
            components.append(LiquidityAuditComponent(label="联动：一级交易商美债结算失败", value_text=f"${fv:.1f}B", date=fails_list[-1].obs_date))
            fails_note = f"同期纽约联储一级交易商美债结算失败量为 ${fv:.1f}B"
        if vol_list and vol_list[-1].value is not None:
            vv = vol_list[-1].value
            np_b = (vol_list[-1].meta or {}).get("net_position_b")
            components.append(LiquidityAuditComponent(label="联动：一级交易商美债日均成交", value_text=f"${vv:,.0f}B", date=vol_list[-1].obs_date))
            if np_b is not None:
                components.append(LiquidityAuditComponent(label="联动：一级交易商美债净持仓", value_text=f"${np_b:,.0f}B", date=vol_list[-1].obs_date))
                fails_note += f"，交易商净美债库存达 ${np_b:,.0f}B。" if fails_note else f"交易商净美债库存达 ${np_b:,.0f}B。"
        elif fails_note:
            fails_note += "。"

        headline = f"曲线拟合噪声 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"美债 2Y–30Y 相对美联储 Svensson 平滑曲线的拟合误差 RMSE 为 {display_val}（{pct_str}{trend_phrase}），各期限定价贴合度高，反映美债二级市场深度充足、套利资金顺畅。{fails_note}"
        elif status == "normal":
            detail = f"美债曲线拟合噪声为 {display_val}（{pct_str}{trend_phrase}），处于近年常态区间，美债市场深度总体维持正常但仍有一定结构性摩擦。{fails_note}"
        elif status == "caution":
            detail = f"美债曲线拟合噪声攀升至 {display_val}（{pct_str}{trend_phrase}），说明不同期限国债定价离散度扩大、市场深度趋浅，做市商库存承载能力受到考验。{fails_note}"
        else:
            detail = f"美债曲线拟合噪声高达 {display_val}（{pct_str}{trend_phrase}），跨期限套利明显受阻、美债市场深度显著恶化，需严密防范利率剧烈波动引发的流动性螺旋。{fails_note}"
        return headline, detail, components

    if spec.id == "move_index":
        if meta.get("high") is not None and meta.get("low") is not None:
            components.append(LiquidityAuditComponent(label="当日高低区间", value_text=f"{meta['low']:.1f} – {meta['high']:.1f}", date=latest.obs_date))
        vix_list = derived_map.get("vix", [])
        if vix_list and vix_list[-1].value is not None:
            ratio = v / max(vix_list[-1].value, 0.1)
            components.append(LiquidityAuditComponent(label="MOVE / VIX 债股波动比", value_text=f"{ratio:.2f}x", note="> 5.5x 常反映债市压力高于股市"))
        headline = f"美债隐含波动率 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"ICE BofA MOVE 指数为 {display_val}（{pct_str}{trend_phrase}），处于平静低波区，国债抵押品估值稳定，有利于做市商维持较厚盘口深度与较低回购 Haircut。"
        elif status == "normal":
            detail = f"MOVE 指数读数 {display_val}（{pct_str}{trend_phrase}），处于常态利率波动区间，债市对政策与通胀数据定价有序，尚未触发抵押品体系显著收紧。"
        elif status == "caution":
            detail = f"MOVE 指数升至 {display_val}（{pct_str}{trend_phrase}），美债利率波动明显抬升，往往会迫使做市商缩减报价深度并提高杠杆融资保证金要求。"
        else:
            detail = f"MOVE 指数飙升至 {display_val}（{pct_str}{trend_phrase}），债市陷入高度动荡状态，抵押品波动剧烈放大，是全球跨资产去杠杆的重要触发因子。"
        return headline, detail, components

    if spec.id == "ofr_fsi":
        factor_labels = [
            ("credit", "信用 (Credit)"),
            ("equity_valuation", "股市估值 (Equity)"),
            ("safe_assets", "避险资产 (Safe Assets)"),
            ("funding", "融资管道 (Funding)"),
            ("volatility", "市场波动 (Volatility)"),
        ]
        drivers: List[Tuple[str, float]] = []
        for k, lbl in factor_labels:
            fv = meta.get(k)
            if fv is not None:
                components.append(LiquidityAuditComponent(label=lbl, value_text=f"{fv:+.3f}σ", date=latest.obs_date))
                drivers.append((lbl, float(fv)))
        if meta.get("united_states") is not None:
            components.append(LiquidityAuditComponent(label="美国分项 (US)", value_text=f"{meta['united_states']:+.3f}σ"))
        top_driver = max(drivers, key=lambda x: x[1]) if drivers else None
        driver_note = f"五大分项中相对压力最大的是【{top_driver[0]} ({top_driver[1]:+.2f}σ)】。" if top_driver else ""
        headline = f"全球金融压力 {display_val} · {status_zh}"
        if status == "loose":
            detail = f"美国财政部 OFR FSI 读数为 {display_val}（0 为历史均值，{pct_str}{trend_phrase}），处于明显低于均值的低压力/宽松环境。{driver_note}"
        elif status == "normal":
            detail = f"OFR FSI 为 {display_val}（{pct_str}{trend_phrase}），系统性金融压力接近历史均值，未出现全面失衡。{driver_note}"
        elif status == "caution":
            detail = f"OFR FSI 升至 {display_val}（{pct_str}{trend_phrase}），跨市场金融压力已高于历史均值并开始升温。{driver_note}"
        else:
            detail = f"OFR FSI 飙升至 {display_val}（{pct_str}{trend_phrase}），全球金融体系处于高危系统性压力区间。{driver_note}"
        return headline, detail, components

    if spec.id == "nfci":
        anfci = meta.get("anfci")
        if anfci is not None:
            components.append(LiquidityAuditComponent(label="ANFCI 经济周期调整值", value_text=f"{anfci:+.3f}σ", date=latest.obs_date))
        headline = f"全美金融状况 {display_val} · {status_zh}"
        anfci_note = f"周期调整后的 ANFCI 为 {anfci:+.3f}σ，" if anfci is not None else ""
        if status == "loose":
            detail = f"芝加哥联储 NFCI 为 {display_val}（{pct_str}{trend_phrase}），{anfci_note}显著低于 0 轴，表明美国广义金融条件（含股、债、信用与影子银行）整体偏宽松。"
        elif status == "normal":
            detail = f"NFCI 读数为 {display_val}（{pct_str}{trend_phrase}），{anfci_note}位于历史长期均值略偏宽的温和区间。"
        elif status == "caution":
            detail = f"NFCI 已翻正至 {display_val}（{pct_str}{trend_phrase}），{anfci_note}表明美国广义金融状况紧于历史平均水平，融资环境呈现边际收紧。"
        else:
            detail = f"NFCI 攀升至 {display_val}（{pct_str}{trend_phrase}），{anfci_note}美国金融体系进入明显紧缩与压力状态。"
        return headline, detail, components

    # Extended indicators tailored interpretations
    if spec.id == "sofr_effr":
        if meta.get("sofr_pct") is not None:
            components.append(LiquidityAuditComponent(label="SOFR", value_text=f"{meta['sofr_pct']:.2f}%", date=latest.obs_date))
        if meta.get("effr_pct") is not None:
            components.append(LiquidityAuditComponent(label="EFFR", value_text=f"{meta['effr_pct']:.2f}%", date=latest.obs_date))
        headline = f"担保−无担保利差 {display_val} · {status_zh}"
        detail = f"SOFR 相对 EFFR 利差为 {display_val}（{pct_str}{trend_phrase}）。" + (
            "回购利率高于无担保联邦基金利率，提示国债抵押品供给偏多或交易商回购资产负债表偏紧。"
            if v > 2.0
            else "担保回购与无担保拆借定价协调，抵押融资管道畅通。"
        )
        return headline, detail, components

    if spec.id == "fed_total_assets":
        headline = f"美联储总资产 {display_val}"
        detail = f"美联储资产负债表总规模为 {display_val}（{pct_str}{trend_phrase}）。" + (
            "近 1 月资产端仍在收缩（延续 QT 路径），需结合 TGA 与 ON RRP 观察净流动性影响。"
            if (change_1m is not None and change_1m < -0.01)
            else ("近 1 月资产规模小幅回升，边际释放基础流动性。" if (change_1m is not None and change_1m > 0.01) else "近 1 月资产端基本走平，缩表影响趋于温和。")
        )
        return headline, detail, components

    if spec.id == "tga_balance":
        headline = f"财政部现金账户 {display_val} · {status_zh}"
        detail = f"财政部一般账户（TGA）余额为 {display_val}（{pct_str}{trend_phrase}）。" + (
            "当前 TGA 处于高位锁仓区间，对银行体系准备金形成显著抽水效应；后续财政支出释放将边际改善流动性。"
            if status in ("caution", "stress")
            else "TGA 余额处于温和可控区间，对市场准备金的阶段性挤压有限。"
        )
        return headline, detail, components

    if spec.id == "on_rrp":
        headline = f"隔夜逆回购 {display_val} · {status_zh}"
        detail = f"美联储 ON RRP 余额为 {display_val}（{pct_str}{trend_phrase}）。" + (
            "过剩流动性蓄水池已基本见底，意味着此后财政部发债补库或缩表几乎没有缓冲垫，将直接扣减银行准备金。"
            if v < 30.0
            else "逆回购账户仍保留一定规模多余现金，可缓冲部分短端流动性吸收。"
        )
        return headline, detail, components

    if spec.id == "ig_oas":
        components.append(LiquidityAuditComponent(label="IG OAS (百分比口径)", value_text=f"{meta.get('pct', v / 100.0):.2f}%", date=latest.obs_date))
        headline = f"投资级信用利差 {display_val} · {status_zh}"
        detail = f"ICE BofA 投资级企业债 OAS 为 {display_val}（{pct_str}{trend_phrase}），处于【{status_zh}】区间，反映高等级企业债市场流动性与信用定价{'极其稳健' if status in ('loose', 'normal') else '面临走阔压力'}。"
        return headline, detail, components

    if spec.id == "treasury_fails":
        headline = f"美债周结算失败 {display_val} · {status_zh}"
        detail = f"一级交易商美债交割失败量为 {display_val}（{pct_str}{trend_phrase}）。" + (
            "结算失败量偏高，说明部分国债抵押品出现稀缺或清算摩擦，从微观层面印证美债市场深度偏薄。"
            if status in ("caution", "stress")
            else "国债现券与回购交割整体顺畅，未现严重抵押品逼空。"
        )
        return headline, detail, components

    if spec.id == "dealer_treasury_turnover":
        np_b = meta.get("net_position_b")
        if np_b is not None:
            components.append(LiquidityAuditComponent(label="一级交易商美债净持仓", value_text=f"${np_b:,.1f}B", date=latest.obs_date, note="高净库存意味着做市商资产负债表拥挤"))
        headline = f"美债日均成交 {display_val}" + (f" · 净库存 ${np_b:,.0f}B" if np_b is not None else "")
        pos_phrase = (
            f"同时一级交易商净美债持仓高达 ${np_b:,.0f}B，资产负债表承压较重，可能制约极端行情下的做市挂单深度。"
            if (np_b is not None and np_b >= 380.0)
            else (f"同期交易商净美债库存为 ${np_b:,.0f}B，资产负债表承载处于可控范围。" if np_b is not None else "")
        )
        detail = f"纽约联储 FR 2004 统计的一级交易商美债日均成交额为 {display_val}（{pct_str}{trend_phrase}），二级市场换手活跃。{pos_phrase}"
        return headline, detail, components

    if spec.id == "stlfsi4":
        headline = f"圣路易斯压力指数 {display_val} · {status_zh}"
        detail = f"STLFSI4 读数为 {display_val}（0 为历史基准，{pct_str}{trend_phrase}），与 OFR FSI / NFCI 交叉印证当前系统性压力处于【{status_zh}】状态。"
        return headline, detail, components

    if spec.id == "vix":
        headline = f"标普隐含波动率 {display_val} · {status_zh}"
        detail = f"CBOE VIX 收报 {display_val}（{pct_str}{trend_phrase}），股票市场隐含波动处于【{status_zh}】区间，反映权益端风险偏好{'总体平稳' if status in ('loose', 'normal') else '趋于谨慎避险'}。"
        return headline, detail, components

    if spec.id == "curve_10y2y":
        bps_val = meta.get("bps", v * 100.0)
        components.append(LiquidityAuditComponent(label="利差 (基点)", value_text=f"{bps_val:+.0f} bps", date=latest.obs_date))
        headline = f"10Y−2Y 期限利差 {display_val} ({'正斜率' if v >= 0 else '倒挂'})"
        detail = f"美债 10Y−2Y 利差为 {display_val}（{bps_val:+.0f} bps，{pct_str}{trend_phrase}）。" + (
            "收益率曲线维持正斜率，有助于银行信贷中介净息差恢复。"
            if v >= 0
            else "收益率曲线处于倒挂状态，对银行借短贷长的信用派生意愿构成压制。"
        )
        return headline, detail, components

    if spec.id == "sofr_dispersion":
        p1 = meta.get("p1_pct")
        p99 = meta.get("p99_pct")
        vol_b = meta.get("volume_b")
        if p1 is not None and p99 is not None:
            components.append(LiquidityAuditComponent(label="SOFR 1% / 99% 分位", value_text=f"{p1:.2f}% / {p99:.2f}%", date=latest.obs_date))
        if vol_b is not None:
            components.append(LiquidityAuditComponent(label="SOFR 隔夜成交规模", value_text=f"${vol_b:,.0f}B", date=latest.obs_date))
        headline = f"SOFR 尾部离散度 {display_val} · {status_zh}"
        detail = f"隔夜回购第 99 与第 1 分位利率差为 {display_val}（{pct_str}{trend_phrase}）。" + (
            "回购尾部出现明显分层，边缘机构隔夜融资成本抬升，需警惕结算日挤兑。"
            if status in ("caution", "stress")
            else "回购成交分布高度紧致，隔夜资金分配顺畅。"
        )
        return headline, detail, components

    if spec.id == "curve_3m10y":
        bps_val = meta.get("bps", v * 100.0)
        d10 = meta.get("dgs10_pct")
        tb3 = meta.get("dtb3_pct")
        if d10 is not None and tb3 is not None:
            components.append(LiquidityAuditComponent(label="10Y / 3M 收益率", value_text=f"{d10:.2f}% / {tb3:.2f}%", date=latest.obs_date))
        headline = f"10Y−3M 利差 {display_val} ({'正斜率' if v >= 0 else '倒挂'})"
        detail = f"美债 10Y−3M 利差读数为 {display_val}（{bps_val:+.0f} bps，{pct_str}{trend_phrase}）。" + (
            "短端政策约束已有所缓和，曲线重归正斜率。"
            if v >= 0
            else "10Y−3M 仍处倒挂区间，提示短端利率相对长期增长预期仍具限制性。"
        )
        return headline, detail, components

    if spec.id == "curve_2s5s10s":
        d2, d5, d10 = meta.get("dgs2"), meta.get("dgs5"), meta.get("dgs10")
        if d2 is not None and d5 is not None and d10 is not None:
            components.append(LiquidityAuditComponent(label="2Y / 5Y / 10Y", value_text=f"{d2:.2f}% / {d5:.2f}% / {d10:.2f}%", date=latest.obs_date))
        headline = f"2s5s10s 蝶式利差 {display_val}"
        detail = f"美债 2s5s10s 蝶式曲线为 {display_val}（{pct_str}{trend_phrase}），反映 5Y 中段相对 2Y/10Y 两翼处于{'偏高/承压' if v > 0 else '偏低/受追捧'}位置。"
        return headline, detail, components

    if spec.id == "real_yield_10y":
        headline = f"10Y 实际利率 {display_val} · {status_zh}"
        detail = f"10年期 TIPS 实际收益率报 {display_val}（{pct_str}{trend_phrase}），处于【{status_zh}】区间。" + (
            "高实际折现率对美股长久期成长股与黄金估值形成边际压制。"
            if status in ("caution", "stress")
            else "实际融资成本温和，对权益估值与风险偏好较为友好。"
        )
        return headline, detail, components

    if spec.id == "breakeven_10y":
        headline = f"10Y 盈亏平衡通胀 {display_val}"
        detail = f"市场隐含未来 10 年年均通胀预期为 {display_val}（{pct_str}{trend_phrase}），整体{'锚定稳健' if 1.9 <= v <= 2.55 else ('高于联储舒适区' if v > 2.55 else '偏低/反映增长担忧')}。"
        return headline, detail, components

    if spec.id == "usd_broad":
        headline = f"广义美元指数 {display_val}"
        detail = f"美联储广义贸易加权美元指数报 {display_val}（{pct_str}{trend_phrase}），用于衡量离岸美元融资松紧与跨国企业盈利汇兑环境。"
        return headline, detail, components

    return f"{spec.short_label} {display_val}", f"当前读数 {display_val}（{status_zh}，{pct_str}{trend_phrase}）。", components


# ------------------------------------------------------------------
# Main Dashboard & History Snapshot Builder
# ------------------------------------------------------------------
def _staleness_limit(frequency: str, stale_daily: int, stale_weekly: int, stale_monthly: int) -> int:
    if frequency == "weekly":
        return stale_weekly
    if frequency == "monthly":
        return stale_monthly
    return stale_daily


def build_indicator_card(
    spec: IndicatorSpec,
    all_points: Sequence[LiquidityRawPoint],
    derived_map: Dict[str, List[LiquidityRawPoint]],
    lookback_days: int = 365,
    thresholds_override: Optional[Dict[str, Dict[str, float]]] = None,
    today: Optional[datetime.date] = None,
    stale_daily: int = 7,
    stale_weekly: int = 14,
    stale_monthly: int = 45,
) -> LiquidityIndicatorCard:
    ref_today = today or datetime.date.today()
    valid_points = [p for p in all_points if p.value is not None]
    latest = valid_points[-1] if valid_points else None
    prev = valid_points[-2] if len(valid_points) >= 2 else None

    latest_val = latest.value if latest else None
    latest_date = latest.obs_date if latest else None
    prev_val = prev.value if prev else None
    change_1p = round(latest_val - prev_val, 5) if (latest_val is not None and prev_val is not None) else None

    past_1m = _find_past_value(valid_points, 30) if valid_points else None
    past_3m = _find_past_value(valid_points, 90) if valid_points else None
    change_1m = round(latest_val - past_1m, 5) if (latest_val is not None and past_1m is not None) else None
    change_3m = round(latest_val - past_3m, 5) if (latest_val is not None and past_3m is not None) else None

    # 1-year rolling empirical distribution
    percentile_1y: Optional[float] = None
    min_1y: Optional[float] = None
    max_1y: Optional[float] = None
    median_1y: Optional[float] = None
    if latest_date and latest_val is not None:
        try:
            cutoff_1y = (datetime.date.fromisoformat(latest_date) - datetime.timedelta(days=365)).isoformat()
            vals_1y = [p.value for p in valid_points if p.value is not None and p.obs_date >= cutoff_1y]
        except ValueError:
            vals_1y = [p.value for p in valid_points if p.value is not None]
        if vals_1y:
            percentile_1y = _empirical_percentile(latest_val, vals_1y)
            min_1y = round(min(vals_1y), 4)
            max_1y = round(max(vals_1y), 4)
            median_1y = round(statistics.median(vals_1y), 4)

    # Staleness check
    stale_days: Optional[int] = None
    is_stale = False
    warnings: List[str] = []
    warnings_en: List[str] = []
    if latest_date:
        try:
            stale_days = max(0, (ref_today - datetime.date.fromisoformat(latest_date)).days)
            limit = _staleness_limit(spec.frequency, stale_daily, stale_weekly, stale_monthly)
            if stale_days > limit:
                is_stale = True
                warnings.append(f"最新观测距今 {stale_days} 天（超过 {spec.frequency} 频率常规阈值 {limit} 天）")
                warnings_en.append(f"Latest observation is {stale_days} days old (exceeds {spec.frequency} threshold of {limit}d)")
        except ValueError:
            pass
    else:
        warnings.append("尚未获取到该指标的真实数据，请执行实时数据同步")
        warnings_en.append("No official observations synced yet — run Live Data Sync")

    status, stress_score, ref_lines = classify_and_score(
        spec.id, latest_val, spec.direction, thresholds_override=thresholds_override
    )
    display_val = _format_value(spec, latest_val)

    headline_zh, interp_zh, audit_components = _build_dynamic_interpretation(
        spec=spec,
        latest=latest,
        status=status,
        display_val=display_val,
        change_1p=change_1p,
        change_1m=change_1m,
        percentile_1y=percentile_1y,
        all_points=valid_points,
        derived_map=derived_map,
    )

    fallback = spec.id == "srf_usage" and latest is not None and latest.meta.get("fallback")
    source_name = "FRED" if fallback else spec.source_name
    en_meta = INDICATOR_EN_META.get(spec.id, {})
    short_label_en = get_short_label_en(spec.id, spec.short_label)
    d1m_str = _format_delta(spec, change_1m)
    headline_en, interp_en = build_dynamic_interpretation_en(
        indicator_id=spec.id,
        name_en=spec.name_en,
        short_label_en=short_label_en,
        source_name=source_name,
        latest=latest,
        status=status,
        display_val=display_val,
        change_1m=change_1m,
        d1m_str=d1m_str,
        percentile_1y=percentile_1y,
        all_points=valid_points,
        derived_map=derived_map,
        components=audit_components,
    )

    # Sparkline slice bounded by lookback_days (capped cleanly to <= 120 evenly sampled points)
    spark_pts = valid_points
    if lookback_days > 0 and latest_date:
        try:
            cutoff = (datetime.date.fromisoformat(latest_date) - datetime.timedelta(days=lookback_days)).isoformat()
            sliced = [p for p in valid_points if p.obs_date >= cutoff]
            if sliced:
                spark_pts = sliced
        except ValueError:
            pass

    if len(spark_pts) > 90:
        step = max(1, len(spark_pts) // 90)
        sampled = list(spark_pts[::step])
        if sampled[-1].obs_date != spark_pts[-1].obs_date:
            sampled.append(spark_pts[-1])
        spark_pts = sampled

    return LiquidityIndicatorCard(
        id=spec.id,
        name_zh=spec.name_zh,
        name_en=spec.name_en,
        short_label=spec.short_label,
        short_label_en=short_label_en,
        pillar=spec.pillar,
        pillar_zh=PILLAR_ZH_MAP.get(spec.pillar, spec.pillar),
        pillar_en=PILLAR_EN_MAP.get(spec.pillar, spec.pillar),
        is_core=spec.is_core,
        direction=spec.direction,
        frequency=spec.frequency,
        unit=spec.unit,
        decimals=spec.decimals,
        status=status,
        status_label_zh=STATUS_LABELS_ZH.get(status, status),
        status_label_en=STATUS_LABELS_EN.get(status, status),
        latest_value=latest_val,
        display_value=display_val,
        latest_date=latest_date,
        is_stale=is_stale,
        stale_days=stale_days,
        prev_value=prev_val,
        change_1p=change_1p,
        change_1p_text=_format_delta(spec, change_1p),
        change_1m=change_1m,
        change_1m_text=d1m_str,
        change_3m=change_3m,
        percentile_1y=percentile_1y,
        stress_score=stress_score,
        min_1y=min_1y,
        max_1y=max_1y,
        median_1y=median_1y,
        sample_count=len(valid_points),
        reading_headline_zh=headline_zh,
        reading_headline_en=headline_en,
        reading_interpretation_zh=interp_zh,
        reading_interpretation_en=interp_en,
        what_it_measures_zh=spec.what_it_measures_zh,
        what_it_measures_en=en_meta.get("what_it_measures_en", ""),
        how_to_read_zh=spec.how_to_read_zh,
        how_to_read_en=en_meta.get("how_to_read_en", ""),
        caveat_zh=spec.caveat_zh,
        caveat_en=en_meta.get("caveat_en"),
        threshold_bands=enrich_threshold_bands_en(spec.id, spec.threshold_bands),
        reference_lines=ref_lines,
        source_name=source_name,
        source_series="RPONTSYD" if fallback else spec.source_series,
        source_url="https://fred.stlouisfed.org/series/RPONTSYD" if fallback else spec.source_url,
        formula_text="RPONTSYD ($B)" if fallback else spec.formula_text,
        components=audit_components,
        latest_meta=dict(latest.meta) if latest else {},
        warnings=warnings,
        warnings_en=warnings_en,
        sparkline=[LiquiditySparkPoint(date=p.obs_date, value=float(p.value)) for p in spark_pts if p.value is not None],
    )


def _score_to_regime(score: Optional[float]) -> Tuple[str, str]:
    if score is None:
        return "unavailable", "数据未同步"
    if score < 28.0:
        return "loose", "流动性充裕 / 宽松"
    if score < 50.0:
        return "normal", "流动性中性 / 稳健"
    if score < 72.0:
        return "caution", "流动性边际偏紧 / 关注"
    return "stress", "流动性紧张 / 压力警示"


def _build_structural_snapshots(
    derived_map: Dict[str, List[LiquidityRawPoint]],
    lookback_days: int,
    raw_map: Optional[Dict[str, List[LiquidityRawPoint]]] = None,
) -> LiquidityStructuralSnapshots:
    def _filter_lookback(pts: Sequence[LiquidityRawPoint]) -> List[LiquidityRawPoint]:
        valid = [p for p in pts if p.value is not None]
        if not valid or lookback_days <= 0:
            return valid
        try:
            cutoff = (datetime.date.fromisoformat(valid[-1].obs_date) - datetime.timedelta(days=lookback_days)).isoformat()
            out = [p for p in valid if p.obs_date >= cutoff]
            return out or valid
        except ValueError:
            return valid

    # 1. Net Liquidity & Bank Reserves weekly decomposition
    reserves_map = _to_date_map(derived_map.get("bank_reserves", []))
    reserves_dates = sorted(reserves_map.keys())
    net_series: List[Dict[str, Any]] = []
    for p in _filter_lookback(derived_map.get("fed_net_liquidity", [])):
        m = p.meta or {}
        res_pt = _find_nearest_prior(p.obs_date, reserves_dates, reserves_map, max_gap_days=7)
        net_series.append(
            {
                "date": p.obs_date,
                "net_liquidity_t": p.value,
                "walcl_t": m.get("walcl_t"),
                "tga_b": m.get("tga_b"),
                "rrp_b": m.get("rrp_b"),
                "bank_reserves_t": res_pt.value if res_pt else None,
            }
        )

    # 2. NY Fed RDE credible band fan series
    rde_series: List[Dict[str, Any]] = []
    for p in _filter_lookback(derived_map.get("rde", [])):
        m = p.meta or {}
        rde_series.append(
            {
                "date": p.obs_date,
                "p50": p.value,
                "p16": m.get("p16"),
                "p84": m.get("p84"),
                "p025": m.get("p025"),
                "p975": m.get("p975"),
            }
        )

    # 3. Money market spreads + SRF usage aligned daily
    sofr_map = _to_date_map(_filter_lookback(derived_map.get("sofr_iorb", [])))
    effr_map = _to_date_map(_filter_lookback(derived_map.get("effr_iorb", [])))
    srf_map = _to_date_map(_filter_lookback(derived_map.get("srf_usage", [])))
    mm_dates = sorted(set(sofr_map.keys()) | set(effr_map.keys()) | set(srf_map.keys()))
    mm_series = [
        {
            "date": d,
            "sofr_iorb": sofr_map[d].value if d in sofr_map else None,
            "effr_iorb": effr_map[d].value if d in effr_map else None,
            "srf_usage": srf_map[d].value if d in srf_map else None,
        }
        for d in mm_dates
    ]

    # 4. OFR FSI 5-factor breakdown
    ofr_series: List[Dict[str, Any]] = []
    for p in _filter_lookback(derived_map.get("ofr_fsi", [])):
        m = p.meta or {}
        ofr_series.append(
            {
                "date": p.obs_date,
                "ofr_fsi": p.value,
                "credit": m.get("credit"),
                "equity_valuation": m.get("equity_valuation"),
                "safe_assets": m.get("safe_assets"),
                "funding": m.get("funding"),
                "volatility": m.get("volatility"),
            }
        )

    # 5. Treasury Market Depth (Curve Noise) vs MOVE vs Primary Dealer Fails
    noise_map = _to_date_map(_filter_lookback(derived_map.get("treasury_market_depth", [])))
    move_map = _to_date_map(_filter_lookback(derived_map.get("move_index", [])))
    fails_map = _to_date_map(_filter_lookback(derived_map.get("treasury_fails", [])))
    fails_dates = sorted(fails_map.keys())
    td_dates = sorted(set(noise_map.keys()) | set(move_map.keys()))
    td_series: List[Dict[str, Any]] = []
    for d in td_dates:
        f_pt = _find_nearest_prior(d, fails_dates, fails_map, max_gap_days=8)
        td_series.append(
            {
                "date": d,
                "curve_noise_bps": noise_map[d].value if d in noise_map else None,
                "move_index": move_map[d].value if d in move_map else None,
                "treasury_fails_b": f_pt.value if f_pt else None,
            }
        )

    # 6. US Treasury Yield Curve Evolution Snapshots (Latest vs -1M vs -3M vs -1Y)
    yield_curve_snapshots: List[Dict[str, Any]] = []
    if raw_map:
        tenor_specs = [
            ("3M", "fred_dtb3"),
            ("2Y", "fred_dgs2"),
            ("5Y", "fred_dgs5"),
            ("10Y", "fred_dgs10"),
            ("20Y", "fred_dgs20"),
            ("30Y", "fred_dgs30"),
        ]
        tenor_maps = {lbl: _to_date_map(raw_map.get(sid, [])) for lbl, sid in tenor_specs}
        tenor_sorted = {lbl: sorted(m.keys()) for lbl, m in tenor_maps.items()}
        anchor_dates = tenor_sorted.get("10Y") or []
        if anchor_dates:
            latest_yc_date = anchor_dates[-1]
            try:
                ref_dt = datetime.date.fromisoformat(latest_yc_date)
                d_1m = (ref_dt - datetime.timedelta(days=30)).isoformat()
                d_3m = (ref_dt - datetime.timedelta(days=90)).isoformat()
                d_1y = (ref_dt - datetime.timedelta(days=365)).isoformat()
                for lbl, _ in tenor_specs:
                    m = tenor_maps[lbl]
                    sd = tenor_sorted[lbl]
                    p_now = _find_nearest_prior(latest_yc_date, sd, m, max_gap_days=7)
                    p_1m = _find_nearest_prior(d_1m, sd, m, max_gap_days=10)
                    p_3m = _find_nearest_prior(d_3m, sd, m, max_gap_days=14)
                    p_1y = _find_nearest_prior(d_1y, sd, m, max_gap_days=14)
                    yield_curve_snapshots.append(
                        {
                            "tenor": lbl,
                            "latest": round(p_now.value, 2) if (p_now and p_now.value is not None) else None,
                            "ago_1m": round(p_1m.value, 2) if (p_1m and p_1m.value is not None) else None,
                            "ago_3m": round(p_3m.value, 2) if (p_3m and p_3m.value is not None) else None,
                            "ago_1y": round(p_1y.value, 2) if (p_1y and p_1y.value is not None) else None,
                            "as_of_date": latest_yc_date,
                        }
                    )
            except ValueError:
                pass

    # 7. Real Yield (10Y TIPS), Breakeven Inflation, Nominal 10Y & SOFR Tail Dispersion aligned daily
    real_map = _to_date_map(_filter_lookback(derived_map.get("real_yield_10y", [])))
    be_map = _to_date_map(_filter_lookback(derived_map.get("breakeven_10y", [])))
    disp_map = _to_date_map(_filter_lookback(derived_map.get("sofr_dispersion", [])))
    nom10_map = _to_date_map(_filter_lookback((raw_map or {}).get("fred_dgs10", [])))
    rr_dates = sorted(set(real_map.keys()) | set(be_map.keys()) | set(disp_map.keys()) | set(nom10_map.keys()))
    real_rates_series = [
        {
            "date": d,
            "nominal_10y": round(nom10_map[d].value, 2) if (d in nom10_map and nom10_map[d].value is not None) else None,
            "real_yield_10y": real_map[d].value if d in real_map else None,
            "breakeven_10y": be_map[d].value if d in be_map else None,
            "sofr_dispersion_bps": disp_map[d].value if d in disp_map else None,
        }
        for d in rr_dates
    ]

    return LiquidityStructuralSnapshots(
        net_liquidity_series=net_series,
        rde_band_series=rde_series,
        money_market_series=mm_series,
        ofr_components_series=ofr_series,
        treasury_depth_series=td_series,
        yield_curve_snapshots=yield_curve_snapshots,
        real_rates_series=real_rates_series,
    )


def compute_daily_liquidity_stress_history(
    raw_map: Dict[str, List[LiquidityRawPoint]],
    thresholds_override: Optional[Dict[str, Dict[str, float]]] = None,
) -> List[Dict[str, Any]]:
    """
    Computes a chronological daily composite liquidity stress score (0-100) and macro
    liquidity regime ('loose' | 'normal' | 'caution' | 'stress') strictly from real
    persisted macro series, carrying weekly/monthly series forward only within their
    configured freshness limits.
    Powers Three-Pillar Cross-Asset Synthesis and Macro-Conditional Backtesting.
    """
    from ..config import settings
    derived_map = compute_derived_series_map(raw_map)
    scored_specs = [s for s in INDICATOR_SPECS if s.direction in ("higher_is_worse", "lower_is_worse")]

    date_maps = {s.id: _to_date_map(derived_map.get(s.id, [])) for s in scored_specs}
    sorted_dates = {s.id: sorted(m.keys()) for s, m in ((sp, date_maps[sp.id]) for sp in scored_specs)}
    net_liq_map = _to_date_map(derived_map.get("fed_net_liquidity", []))
    net_liq_dates = sorted(net_liq_map.keys())
    sofr_map = _to_date_map(derived_map.get("sofr_iorb", []))
    move_map = _to_date_map(derived_map.get("move_index", []))
    hy_map = _to_date_map(derived_map.get("hy_oas", []))

    # Daily grid anchored on high-frequency daily series dates
    daily_dates = sorted(
        set(sofr_map.keys())
        | set(move_map.keys())
        | set(hy_map.keys())
        | set(date_maps.get("ofr_fsi", {}).keys())
    )
    if not daily_dates:
        return []

    history: List[Dict[str, Any]] = []
    for d in daily_dates:
        pillar_pairs: Dict[str, List[Tuple[float, float]]] = {}
        for spec in scored_specs:
            gap = _staleness_limit(spec.frequency, settings.LIQUIDITY_STALE_DAILY_DAYS,
                                   settings.LIQUIDITY_STALE_WEEKLY_DAYS, settings.LIQUIDITY_STALE_MONTHLY_DAYS)
            pt = _find_nearest_prior(d, sorted_dates[spec.id], date_maps[spec.id], max_gap_days=gap)
            if pt is None or pt.value is None:
                continue
            _, sc, _ = classify_and_score(spec.id, pt.value, spec.direction, thresholds_override=thresholds_override)
            if sc is not None:
                pillar_pairs.setdefault(spec.pillar, []).append((sc, 1.5 if spec.is_core else 1.0))

        w_sum = 0.0
        w_tot = 0.0
        for p_id, _, _, weight in PILLAR_META:
            pairs = pillar_pairs.get(p_id)
            if pairs:
                p_sc = sum(s * w for s, w in pairs) / sum(w for _, w in pairs)
                w_sum += p_sc * weight
                w_tot += weight

        if len(pillar_pairs) < 2 or w_tot <= 0:
            continue

        comp = round(w_sum / w_tot, 1)
        reg, _ = _score_to_regime(comp)
        nl_pt = _find_nearest_prior(d, net_liq_dates, net_liq_map, max_gap_days=12)
        history.append(
            {
                "date": d,
                "coverage": len(pillar_pairs) / len(PILLAR_META),
                "composite_stress": comp,
                "regime": reg,
                "fed_net_liquidity_t": nl_pt.value if nl_pt else None,
                "sofr_iorb_bps": sofr_map[d].value if d in sofr_map else None,
                "move_index": move_map[d].value if d in move_map else None,
                "hy_oas_bps": hy_map[d].value if d in hy_map else None,
            }
        )
    return history


def build_liquidity_dashboard(
    raw_map: Dict[str, List[LiquidityRawPoint]],
    lookback_days: int = 365,
    thresholds_override: Optional[Dict[str, Dict[str, float]]] = None,
    last_synced_at: Optional[str] = None,
    today: Optional[datetime.date] = None,
    stale_daily: int = 7,
    stale_weekly: int = 14,
    stale_monthly: int = 45,
) -> LiquidityDashboardResponse:
    if today is not None:
        raw_map = {key: [p for p in rows if p.obs_date <= today.isoformat()]
                   for key, rows in raw_map.items()}
    derived_map = compute_derived_series_map(raw_map)

    cards: List[LiquidityIndicatorCard] = [
        build_indicator_card(
            spec=spec,
            all_points=derived_map.get(spec.id, []),
            derived_map=derived_map,
            lookback_days=lookback_days,
            thresholds_override=thresholds_override,
            today=today,
            stale_daily=stale_daily,
            stale_weekly=stale_weekly,
            stale_monthly=stale_monthly,
        )
        for spec in INDICATOR_SPECS
    ]

    # Build 5 pillar summaries
    pillars: List[LiquidityPillarSummary] = []
    weighted_sum = 0.0
    weight_total = 0.0
    for pillar_id, name_zh, name_en, weight in PILLAR_META:
        p_cards = [c for c in cards if c.pillar == pillar_id]
        valid_cards = [c for c in p_cards if c.latest_value is not None]
        # Core indicators carry 1.5x weight inside each pillar so the 12 core metrics anchor pillar score
        scored_pairs = [
            (c.stress_score, 1.5 if c.is_core else 1.0)
            for c in p_cards
            if c.stress_score is not None
        ]
        p_score: Optional[float] = None
        if scored_pairs:
            p_score = round(
                sum(s * w for s, w in scored_pairs) / sum(w for _, w in scored_pairs),
                1,
            )
            weighted_sum += p_score * weight
            weight_total += weight
        p_status, p_status_zh = _score_to_regime(p_score)
        p_status_en = score_to_regime_en(p_score)

        # Short pillar takeaway
        elevated_names = [c.short_label for c in p_cards if c.status in ("caution", "stress")]
        if not valid_cards:
            p_summary = "暂无该维度真实观测数据"
        elif elevated_names:
            p_summary = f"重点关注：{'、'.join(elevated_names[:3])} 读数偏紧"
        else:
            p_summary = f"{len(valid_cards)} 项真实指标均处宽松或常态区间"
        p_summary_en = build_pillar_summary_en(p_cards, len(valid_cards))

        pillars.append(
            LiquidityPillarSummary(
                pillar=pillar_id,
                name_zh=name_zh,
                name_en=name_en,
                stress_score=p_score,
                status=p_status,
                status_label_zh=p_status_zh,
                status_label_en=p_status_en,
                valid_count=len(valid_cards),
                total_count=len(p_cards),
                summary_zh=p_summary,
                summary_en=p_summary_en,
            )
        )

    # Composite Stress Score (strictly None if < 2 pillars available)
    valid_pillars = [p for p in pillars if p.stress_score is not None]
    composite_score: Optional[float] = None
    if len(valid_pillars) >= 2 and weight_total > 0:
        composite_score = round(weighted_sum / weight_total, 1)

    regime, regime_zh = _score_to_regime(composite_score)
    regime_en = score_to_regime_en(composite_score)

    core_cards = [c for c in cards if c.is_core]
    core_avail = sum(1 for c in core_cards if c.latest_value is not None)
    total_avail = sum(1 for c in cards if c.latest_value is not None)

    # Synthesize Executive Diagnosis in Chinese + English
    key_signals: List[str] = []
    watchpoints: List[str] = []
    for c in cards:
        if c.latest_value is None:
            continue
        if c.status == "stress":
            watchpoints.append(f"【压力警示】{c.short_label} = {c.display_value}（{c.reading_headline_zh}）")
        elif c.status == "caution":
            watchpoints.append(f"【边际偏紧】{c.short_label} = {c.display_value}（{c.reading_headline_zh}）")
        elif c.is_core and c.status == "loose":
            key_signals.append(f"【宽松】{c.short_label} = {c.display_value}")

    # Add special SRF 5-day usage watchpoint if recent spikes occurred even if latest day is low
    srf_recent_active = False
    srf_5d_text: Optional[str] = None
    srf_card = next((c for c in cards if c.id == "srf_usage"), None)
    if srf_card and srf_card.status in ("loose", "normal"):
        for comp in srf_card.components:
            if "近5个交易日" in comp.label and comp.value_text not in ("$0.00B", "$0.0B"):
                try:
                    num = float(comp.value_text.replace("$", "").replace("B", "").replace(",", ""))
                    if num >= 1.0:
                        srf_recent_active = True
                        srf_5d_text = comp.value_text
                        watchpoints.insert(0, f"【回购管道留意】SRF 近5日累计启用 {comp.value_text}（当日 {srf_card.display_value}），结算日存在明显融资摩擦")
                except ValueError:
                    pass
    if srf_recent_active:
        key_signals = [s for s in key_signals if "SRF" not in s]

    if composite_score is None:
        headline_zh = "尚未同步宏观流动性数据"
        narrative_zh = "本地数据库暂无已落盘的宏观流动性时间序列。请点击右上角【同步实时数据】从 FRED、纽约联储、美联储理事会、美国财政部 OFR 及 ICE/Yahoo 拉取 100% 真实公开市场数据。"
    else:
        tight_pillars = [p.name_zh for p in pillars if p.status in ("caution", "stress")]
        loose_pillars = [p.name_zh for p in pillars if p.status == "loose"]
        headline_zh = f"综合流动性压力指数 {composite_score:.0f}/100 · {regime_zh}"
        if tight_pillars and loose_pillars:
            narrative_zh = (
                f"当前市场呈现【结构分化】特征：{'、'.join(loose_pillars)}仍处宽松低压力区，"
                f"但{'、'.join(tight_pillars)}已显现边际收紧信号。"
                f"广义信用与系统性风险尚未爆发，但需密切跟踪准备金水位、隔夜回购利差与财政部 TGA 节奏的传导。"
            )
        elif tight_pillars:
            narrative_zh = (
                f"当前{'、'.join(tight_pillars)}同步承压，市场流动性正明显收紧。"
                f"建议重点盯防 SOFR-IORB、SRF 启用规模、美债市场深度与高收益债利差的共振放大。"
            )
        elif loose_pillars:
            narrative_zh = (
                f"跨维度流动性环境整体友好，{'、'.join(loose_pillars)}维持宽松低压力状态，"
                f"货币市场管道、信用利差与系统性压力指数均未发出紧缩警报。"
            )
        else:
            narrative_zh = (
                "五大流动性维度整体处于历史中性常态区间，货币市场融资、信用利差与美债波动率保持平衡，未见系统性压力迹象。"
            )

    headline_en, narrative_en, key_signals_en, watchpoints_en = build_executive_diagnosis_en(
        composite_score=composite_score,
        regime_en=regime_en,
        pillars=pillars,
        cards=cards,
        srf_recent_active=srf_recent_active,
        srf_5d_text=srf_5d_text,
        srf_display_val=srf_card.display_value if srf_card else None,
    )

    diagnosis = LiquidityExecutiveDiagnosis(
        composite_stress_score=composite_score,
        regime=regime,
        regime_label_zh=regime_zh,
        regime_label_en=regime_en,
        headline_zh=headline_zh,
        headline_en=headline_en,
        narrative_zh=narrative_zh,
        narrative_en=narrative_en,
        key_signals_zh=key_signals[:6],
        key_signals_en=key_signals_en,
        watchpoints_zh=watchpoints[:6],
        watchpoints_en=watchpoints_en,
        core_available_count=core_avail,
        core_total_count=len(core_cards),
        total_available_count=total_avail,
        total_indicator_count=len(cards),
    )

    all_dates = [c.latest_date for c in cards if c.latest_date]
    as_of_date = max(all_dates) if all_dates else None
    status_message = (
        None
        if total_avail > 0
        else "本地数据库暂无宏观流动性观测记录。请点击【同步实时数据】从 FRED、纽约联储、OFR 等官方数据源拉取真实数据。"
    )
    status_message_en = (
        None
        if total_avail > 0
        else "No macro liquidity observations cached in local SQLite yet. Click 'Sync Live Data' to pull official feeds from FRED, NY Fed, OFR, and Fed Board."
    )

    structural = _build_structural_snapshots(derived_map, lookback_days=lookback_days, raw_map=raw_map)

    return LiquidityDashboardResponse(
        as_of_date=as_of_date,
        last_synced_at=last_synced_at,
        status_message=status_message,
        status_message_en=status_message_en,
        diagnosis=diagnosis,
        pillars=pillars,
        indicators=cards,
        structural=structural,
        metadata=LiquidityMetadata(
            sources=[
                "FRED (Federal Reserve Bank of St. Louis)",
                "Federal Reserve Bank of New York (RDE CSV / SRF Repo API / Primary Dealer FR 2004)",
                "Federal Reserve Board (FEDS 2006-28 Svensson Curve)",
                "U.S. Treasury Office of Financial Research (OFR FSI)",
                "ICE BofA MOVE Index (^MOVE)",
            ],
            lookback_days=lookback_days,
        ),
    )
