"""Indicator-specific Chinese readings, separated from dashboard assembly."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..models.liquidity import LiquidityAuditComponent, LiquidityRawPoint

Interpretation = Tuple[str, str, List[LiquidityAuditComponent]]


@dataclass
class Reading:
    latest: LiquidityRawPoint
    status: str
    display_val: str
    change_1m: Optional[float]
    all_points: Sequence[LiquidityRawPoint]
    derived_map: Dict[str, List[LiquidityRawPoint]]
    v: float
    meta: Dict[str, Any]
    pct_str: str
    trend_phrase: str
    status_zh: str
    components: List[LiquidityAuditComponent]

    def sofr_iorb(self) -> Interpretation:
        sofr = self.meta.get("sofr_pct")
        iorb = self.meta.get("iorb_pct")
        if sofr is not None:
            self.components.append(LiquidityAuditComponent(label="SOFR 隔夜担保利率", value_text=f"{sofr:.2f}%", date=self.latest.obs_date))
        if iorb is not None:
            self.components.append(LiquidityAuditComponent(label="IORB 准备金利率", value_text=f"{iorb:.2f}%", date=self.meta.get("iorb_date")))
        headline = f"隔夜回购利差 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"SOFR（{sofr:.2f}%）显著低于 IORB（{iorb:.2f}%），利差 {self.display_val}（{self.pct_str}{self.trend_phrase}），说明银行间回购市场资金充裕、国债抵押融资无明显拥堵。"
        elif self.status == "normal":
            detail = f"SOFR（{sofr:.2f}%）与 IORB（{iorb:.2f}%）基本贴合，利差 {self.display_val}（{self.pct_str}{self.trend_phrase}），货币市场供需总体平衡。"
        elif self.status == "caution":
            detail = f"SOFR（{sofr:.2f}%）已高于 IORB（{iorb:.2f}%），利差达 {self.display_val}（{self.pct_str}{self.trend_phrase}），表明隔夜回购融资需求偏旺或国债抵押品供给偏多，资金面存在边际摩擦，建议联动观察 SRF 使用量。"
        else:
            detail = f"SOFR（{sofr:.2f}%）大幅突破 IORB（{iorb:.2f}%），利差高达 {self.display_val}（{self.pct_str}{self.trend_phrase}），回购市场出现显著融资紧张信号，需高度警惕短期流动性挤压。"
        return headline, detail, self.components

    def effr_iorb(self) -> Interpretation:
        effr = self.meta.get("effr_pct")
        iorb = self.meta.get("iorb_pct")
        if effr is not None:
            self.components.append(LiquidityAuditComponent(label="EFFR 联邦基金利率", value_text=f"{effr:.2f}%", date=self.latest.obs_date))
        if iorb is not None:
            self.components.append(LiquidityAuditComponent(label="IORB 准备金利率", value_text=f"{iorb:.2f}%", date=self.meta.get("iorb_date")))
        headline = f"联邦基金利差 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"EFFR（{effr:.2f}%）稳居 IORB（{iorb:.2f}%）下方 {abs(self.v):.1f} bps（{self.pct_str}{self.trend_phrase}），表明 FHLB 与银行间准备金套利空间充裕，银行体系不缺准备金。"
        elif self.status == "normal":
            detail = f"EFFR（{effr:.2f}%）低于 IORB（{iorb:.2f}%）{abs(self.v):.1f} bps（{self.pct_str}{self.trend_phrase}），银行间准备金供需总体均衡，但较极度宽松期的 -7~-10 bps 已有所收窄。"
        elif self.status == "caution":
            detail = f"EFFR（{effr:.2f}%）已逼近甚至贴平 IORB（{iorb:.2f}%），利差 {self.display_val}（{self.pct_str}{self.trend_phrase}），显示银行获取准备金的边际成本抬升，是准备金由“充裕”向“适度偏紧”过渡的关键微观信号。"
        else:
            detail = f"EFFR（{effr:.2f}%）已向上突破 IORB（{iorb:.2f}%）至 {self.display_val}（{self.pct_str}{self.trend_phrase}），银行体系准备金稀缺警报拉响，美联储需密切应对资金利率失控风险。"
        return headline, detail, self.components

    def rde(self) -> Interpretation:
        p16 = self.meta.get("p16")
        p84 = self.meta.get("p84")
        p025 = self.meta.get("p025")
        p975 = self.meta.get("p975")
        if p16 is not None and p84 is not None:
            self.components.append(LiquidityAuditComponent(label="68% 置信区间 (16th–84th)", value_text=f"[{p16:.2f}, {p84:.2f}]"))
        if p025 is not None and p975 is not None:
            self.components.append(LiquidityAuditComponent(label="95% 置信区间 (2.5th–97.5th)", value_text=f"[{p025:.2f}, {p975:.2f}]"))
        ci68_neg = (p84 is not None and p84 < 0)
        ci95_neg = (p975 is not None and p975 < 0)
        sig_note = (
            "95% 置信区间整体位于零下方、统计高度显著"
            if ci95_neg
            else ("68% 置信区间整体位于零下方、呈现统计负斜率" if ci68_neg else "置信区间横跨零轴、尚未呈现极端陡峭")
        )
        headline = f"准备金需求斜率 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"纽约联储最新 RDE 中位数为 {self.display_val}（{sig_note}），处于需求曲线平坦区，说明每变动 1% 准备金几乎不引发资金利率波动，准备金高度充裕。"
        elif self.status == "normal":
            detail = f"最新 RDE 为 {self.display_val}（{sig_note}{self.trend_phrase}），意味着准备金每减少 1%，EFFR-IORB 预计上行约 {abs(self.v):.2f} bps，正处于由“充裕”向“适度”过渡的温和斜率区。"
        elif self.status == "caution":
            detail = f"最新 RDE 已下探至 {self.display_val}（{sig_note}{self.trend_phrase}），准备金每下降 1% 将推升资金利差约 {abs(self.v):.2f} bps，表明银行体系已脱离完全充裕平坦区，继续缩表或发债抽水的利率敏感度显著增强。"
        else:
            detail = f"最新 RDE 深陷 {self.display_val}（{sig_note}{self.trend_phrase}），准备金需求曲线极度陡峭，意味着银行准备金已步入稀缺警示带，小幅资金流失就可能触发隔夜利率跳升。"
        return headline, detail, self.components

    def srf_usage(self) -> Interpretation:
        # Compute 5D cumulative and 30D active days
        recent_5 = [p.value for p in self.all_points[-5:] if p.value is not None]
        sum_5d = sum(recent_5)
        recent_30 = [p.value for p in self.all_points[-22:] if p.value is not None]
        active_30d = sum(1 for x in recent_30 if x >= 0.01)
        max_30d = max(recent_30) if recent_30 else 0.0
        self.components.append(LiquidityAuditComponent(label="近5个交易日累计启用", value_text=f"${sum_5d:.2f}B"))
        self.components.append(LiquidityAuditComponent(label="近1月单日峰值", value_text=f"${max_30d:.2f}B", note=f"近22交易日共有 {active_30d} 日触发启用"))
        if self.meta.get("award_rate_pct") is not None:
            self.components.append(LiquidityAuditComponent(label="SRF 最低投标/中标利率", value_text=f"{self.meta['award_rate_pct']:.2f}%"))
        if self.meta.get("operation_count") is not None:
            self.components.append(LiquidityAuditComponent(label="当日操作场次", value_text=f"{self.meta['operation_count']} 场 (AM/PM)"))

        headline = f"当日启用 {self.display_val} · 近5日累计 ${sum_5d:.2f}B"
        if self.v <= 0.005 and sum_5d < 0.5:
            detail = f"最新交易日（{self.latest.obs_date}）SRF 使用量为 $0.00B，近 5 日累计 ${sum_5d:.2f}B（近 1 月触发 {active_30d} 日），私募回购利率位于美联储上限下方，货币市场安全阀保持静默。"
        elif self.v <= 1.0:
            recent_warn = f"但需留意近 5 日累计使用达 ${sum_5d:.2f}B（近 1 月峰值 ${max_30d:.2f}B、共 {active_30d} 日触发），说明资金面在结算日/月末存在阶段性紧平衡。" if sum_5d >= 0.5 else f"仅属零星试探性或局部结算日使用，近 1 月峰值 ${max_30d:.2f}B。"
            detail = f"最新交易日 SRF 获配 {self.display_val}，当日规模温和；{recent_warn}"
        elif self.v <= 10.0:
            detail = f"当日 SRF 启用达 {self.display_val}（近 5 日累计 ${sum_5d:.2f}B、近 1 月峰值 ${max_30d:.2f}B），表明部分一级交易商在市场中难以低于上限利率拆入隔夜资金，回购管道出现明显边际紧张。"
        else:
            detail = f"当日 SRF 大额启用 {self.display_val}（近 5 日累计 ${sum_5d:.2f}B），美联储常备回购安全阀正在高强度向市场投放隔夜现金，标志货币市场出现实质性流动性缺口。"
        return headline, detail, self.components

    def bank_reserves(self) -> Interpretation:
        self.components.append(LiquidityAuditComponent(label="准备金周均规模 (原始)", value_text=f"${self.meta.get('millions_usd', self.v * 1e6):,.0f}M", date=self.latest.obs_date))
        self.components.append(LiquidityAuditComponent(label="市场经验 LCLoR 参考带", value_text="$2.75T ~ $3.00T", note="约占美国名义 GDP 10%~11%"))
        headline = f"准备金余额 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"美国银行体系准备金余额为 {self.display_val}（{self.pct_str}{self.trend_phrase}），明显高于市场估算的 $2.75T–$3.00T 最低舒适区间，银行流动性缓冲充沛。"
        elif self.status == "normal":
            detail = f"准备金余额为 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于“适度充裕”区间，但若财政部发债推高 TGA 或继续缩表，需警惕其下探 $3.0T 关口。"
        elif self.status == "caution":
            detail = f"准备金余额回落至 {self.display_val}（{self.pct_str}{self.trend_phrase}），已落入 $2.75T–$3.00T 的敏感观察带（逼近 LCLoR），此时银行对日内支付与季末流动性更为谨慎，SOFR 与 RDE 的敏感度将显著上升。"
        else:
            detail = f"准备金余额降至 {self.display_val}（{self.pct_str}{self.trend_phrase}），已跌破 $2.75T 警戒线，银行体系面临准备金稀缺与货币市场剧烈波动的高风险。"
        return headline, detail, self.components

    def fed_net_liquidity(self) -> Interpretation:
        walcl_t = self.meta.get("walcl_t")
        tga_b = self.meta.get("tga_b")
        rrp_b = self.meta.get("rrp_b")
        if walcl_t is not None:
            self.components.append(LiquidityAuditComponent(label="美联储总资产 (WALCL)", value_text=f"${walcl_t:.2f}T", date=self.latest.obs_date))
        if tga_b is not None:
            self.components.append(LiquidityAuditComponent(label="− 财政部账户 (TGA)", value_text=f"-${tga_b:,.0f}B", date=self.latest.obs_date))
        if rrp_b is not None:
            self.components.append(LiquidityAuditComponent(label="− 隔夜逆回购 (ON RRP)", value_text=f"-${rrp_b:,.1f}B", date=self.meta.get("rrp_date")))
        rrp_note = "ON RRP 蓄水池已基本耗尽，后续 TGA 与缩表变动将 1:1 传导至银行准备金。" if (rrp_b is not None and rrp_b < 30.0) else f"ON RRP 尚存 ${rrp_b:,.1f}B 作为缓冲垫。" if rrp_b is not None else ""
        headline = f"净流动性 {self.display_val} · {self.status_zh}"
        detail = f"美联储净流动性为 {self.display_val}（总资产 ${walcl_t:.2f}T − TGA ${tga_b:,.0f}B − ON RRP ${rrp_b:,.1f}B，{self.pct_str}{self.trend_phrase}），当前处于【{self.status_zh}】区间。{rrp_note}"
        return headline, detail, self.components

    def hy_oas(self) -> Interpretation:
        pct_val = self.meta.get("pct", self.v / 100.0)
        self.components.append(LiquidityAuditComponent(label="HY OAS (百分比口径)", value_text=f"{pct_val:.2f}%", date=self.latest.obs_date))
        ig_list = self.derived_map.get("ig_oas", [])
        if ig_list and ig_list[-1].value is not None:
            hy_ig = self.v - ig_list[-1].value
            self.components.append(LiquidityAuditComponent(label="HY − IG 信用评级利差", value_text=f"{hy_ig:.0f} bps", date=ig_list[-1].obs_date))
        headline = f"高收益债利差 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"ICE BofA 高收益债 OAS 仅 {self.display_val}（{pct_val:.2f}%，{self.pct_str}{self.trend_phrase}），信用市场风险溢价紧致，企业债券融资渠道极为顺畅，未定价显著违约或紧缩压力。"
        elif self.status == "normal":
            detail = f"高收益债 OAS 为 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于历史常态水平，企业信用融资环境整体可控。"
        elif self.status == "caution":
            detail = f"高收益债 OAS 走阔至 {self.display_val}（{self.pct_str}{self.trend_phrase}），显示风险偏好降温、高杠杆企业再融资溢价上升，需防范信用紧缩向权益市场传导。"
        else:
            detail = f"高收益债 OAS 飙升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），信用市场已进入显著压力/去杠杆状态，弱资质企业融资通道受阻。"
        return headline, detail, self.components

    def cp_tbill_spread(self) -> Interpretation:
        cp_pct = self.meta.get("cp_3m_pct")
        tb_pct = self.meta.get("tbill_3m_pct")
        if cp_pct is not None:
            self.components.append(LiquidityAuditComponent(label="3M AA 金融商票 (DCPF3M)", value_text=f"{cp_pct:.2f}%", date=self.latest.obs_date))
        if tb_pct is not None:
            self.components.append(LiquidityAuditComponent(label="3M 国库券利率 (DTB3)", value_text=f"{tb_pct:.2f}%", date=self.latest.obs_date))
        headline = f"商票−国库券利差 {self.display_val} · {self.status_zh}"
        if self.v < 0:
            detail = f"3M AA 金融商业票据利率（{cp_pct:.2f}%）小幅低于 3M 国库券（{tb_pct:.2f}%），利差 {self.display_val}（{self.pct_str}{self.trend_phrase}），说明短期国库券供给充沛而金融商票信用溢价极低，货币基金批发融资渠道完全无压。"
        elif self.status in ("loose", "normal"):
            detail = f"3M 金融商票（{cp_pct:.2f}%）相对 3M 国库券（{tb_pct:.2f}%）利差为 {self.display_val}（{self.pct_str}{self.trend_phrase}），金融机构短期无担保融资成本温和，货币市场运作平稳。"
        elif self.status == "caution":
            detail = f"CP−T-Bill 利差走阔至 {self.display_val}（{self.pct_str}{self.trend_phrase}），表明机构发行短期商业票据的融资溢价抬升，货币基金风险偏好趋于谨慎。"
        else:
            detail = f"CP−T-Bill 利差跃升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），短期批发融资市场承压明显，资金明显向纯国库券避险迁移。"
        return headline, detail, self.components

    def treasury_market_depth(self) -> Interpretation:
        for tenor in ("02", "05", "10", "20", "30"):
            rv = self.meta.get(f"r{tenor}_bps")
            if rv is not None:
                self.components.append(LiquidityAuditComponent(label=f"{int(tenor)}Y 曲线偏离 (CMT−Svensson)", value_text=f"{rv:+.1f} bps", date=self.latest.obs_date))
        # Append latest Primary Dealer Treasury microstructure for unified depth view
        fails_list = self.derived_map.get("treasury_fails", [])
        vol_list = self.derived_map.get("dealer_treasury_turnover", [])
        fails_note = ""
        if fails_list and fails_list[-1].value is not None:
            fv = fails_list[-1].value
            self.components.append(LiquidityAuditComponent(label="联动：一级交易商美债结算失败", value_text=f"${fv:.1f}B", date=fails_list[-1].obs_date))
            fails_note = f"同期纽约联储一级交易商美债结算失败量为 ${fv:.1f}B"
        if vol_list and vol_list[-1].value is not None:
            vv = vol_list[-1].value
            np_b = (vol_list[-1].meta or {}).get("net_position_b")
            self.components.append(LiquidityAuditComponent(label="联动：一级交易商美债日均成交", value_text=f"${vv:,.0f}B", date=vol_list[-1].obs_date))
            if np_b is not None:
                self.components.append(LiquidityAuditComponent(label="联动：一级交易商美债净持仓", value_text=f"${np_b:,.0f}B", date=vol_list[-1].obs_date))
                fails_note += f"，交易商净美债库存达 ${np_b:,.0f}B。" if fails_note else f"交易商净美债库存达 ${np_b:,.0f}B。"
        elif fails_note:
            fails_note += "。"

        headline = f"曲线拟合噪声 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"美债 2Y–30Y 相对美联储 Svensson 平滑曲线的拟合误差 RMSE 为 {self.display_val}（{self.pct_str}{self.trend_phrase}），各期限定价贴合度高，反映美债二级市场深度充足、套利资金顺畅。{fails_note}"
        elif self.status == "normal":
            detail = f"美债曲线拟合噪声为 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于近年常态区间，美债市场深度总体维持正常但仍有一定结构性摩擦。{fails_note}"
        elif self.status == "caution":
            detail = f"美债曲线拟合噪声攀升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），说明不同期限国债定价离散度扩大、市场深度趋浅，做市商库存承载能力受到考验。{fails_note}"
        else:
            detail = f"美债曲线拟合噪声高达 {self.display_val}（{self.pct_str}{self.trend_phrase}），跨期限套利明显受阻、美债市场深度显著恶化，需严密防范利率剧烈波动引发的流动性螺旋。{fails_note}"
        return headline, detail, self.components

    def move_index(self) -> Interpretation:
        if self.meta.get("high") is not None and self.meta.get("low") is not None:
            self.components.append(LiquidityAuditComponent(label="当日高低区间", value_text=f"{self.meta['low']:.1f} – {self.meta['high']:.1f}", date=self.latest.obs_date))
        vix_list = self.derived_map.get("vix", [])
        if vix_list and vix_list[-1].value is not None:
            ratio = self.v / max(vix_list[-1].value, 0.1)
            self.components.append(LiquidityAuditComponent(label="MOVE / VIX 债股波动比", value_text=f"{ratio:.2f}x", note="> 5.5x 常反映债市压力高于股市"))
        headline = f"美债隐含波动率 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"ICE BofA MOVE 指数为 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于平静低波区，国债抵押品估值稳定，有利于做市商维持较厚盘口深度与较低回购 Haircut。"
        elif self.status == "normal":
            detail = f"MOVE 指数读数 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于常态利率波动区间，债市对政策与通胀数据定价有序，尚未触发抵押品体系显著收紧。"
        elif self.status == "caution":
            detail = f"MOVE 指数升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），美债利率波动明显抬升，往往会迫使做市商缩减报价深度并提高杠杆融资保证金要求。"
        else:
            detail = f"MOVE 指数飙升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），债市陷入高度动荡状态，抵押品波动剧烈放大，是全球跨资产去杠杆的重要触发因子。"
        return headline, detail, self.components

    def ofr_fsi(self) -> Interpretation:
        factor_labels = [
            ("credit", "信用 (Credit)"),
            ("equity_valuation", "股市估值 (Equity)"),
            ("safe_assets", "避险资产 (Safe Assets)"),
            ("funding", "融资管道 (Funding)"),
            ("volatility", "市场波动 (Volatility)"),
        ]
        drivers: List[Tuple[str, float]] = []
        for k, lbl in factor_labels:
            fv = self.meta.get(k)
            if fv is not None:
                self.components.append(LiquidityAuditComponent(label=lbl, value_text=f"{fv:+.3f}σ", date=self.latest.obs_date))
                drivers.append((lbl, float(fv)))
        if self.meta.get("united_states") is not None:
            self.components.append(LiquidityAuditComponent(label="美国分项 (US)", value_text=f"{self.meta['united_states']:+.3f}σ"))
        top_driver = max(drivers, key=lambda x: x[1]) if drivers else None
        driver_note = f"五大分项中相对压力最大的是【{top_driver[0]} ({top_driver[1]:+.2f}σ)】。" if top_driver else ""
        headline = f"全球金融压力 {self.display_val} · {self.status_zh}"
        if self.status == "loose":
            detail = f"美国财政部 OFR FSI 读数为 {self.display_val}（0 为历史均值，{self.pct_str}{self.trend_phrase}），处于明显低于均值的低压力/宽松环境。{driver_note}"
        elif self.status == "normal":
            detail = f"OFR FSI 为 {self.display_val}（{self.pct_str}{self.trend_phrase}），系统性金融压力接近历史均值，未出现全面失衡。{driver_note}"
        elif self.status == "caution":
            detail = f"OFR FSI 升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），跨市场金融压力已高于历史均值并开始升温。{driver_note}"
        else:
            detail = f"OFR FSI 飙升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），全球金融体系处于高危系统性压力区间。{driver_note}"
        return headline, detail, self.components

    def nfci(self) -> Interpretation:
        anfci = self.meta.get("anfci")
        if anfci is not None:
            self.components.append(LiquidityAuditComponent(label="ANFCI 经济周期调整值", value_text=f"{anfci:+.3f}σ", date=self.latest.obs_date))
        headline = f"全美金融状况 {self.display_val} · {self.status_zh}"
        anfci_note = f"周期调整后的 ANFCI 为 {anfci:+.3f}σ，" if anfci is not None else ""
        if self.status == "loose":
            detail = f"芝加哥联储 NFCI 为 {self.display_val}（{self.pct_str}{self.trend_phrase}），{anfci_note}显著低于 0 轴，表明美国广义金融条件（含股、债、信用与影子银行）整体偏宽松。"
        elif self.status == "normal":
            detail = f"NFCI 读数为 {self.display_val}（{self.pct_str}{self.trend_phrase}），{anfci_note}位于历史长期均值略偏宽的温和区间。"
        elif self.status == "caution":
            detail = f"NFCI 已翻正至 {self.display_val}（{self.pct_str}{self.trend_phrase}），{anfci_note}表明美国广义金融状况紧于历史平均水平，融资环境呈现边际收紧。"
        else:
            detail = f"NFCI 攀升至 {self.display_val}（{self.pct_str}{self.trend_phrase}），{anfci_note}美国金融体系进入明显紧缩与压力状态。"
        return headline, detail, self.components

    def sofr_effr(self) -> Interpretation:
        if self.meta.get("sofr_pct") is not None:
            self.components.append(LiquidityAuditComponent(label="SOFR", value_text=f"{self.meta['sofr_pct']:.2f}%", date=self.latest.obs_date))
        if self.meta.get("effr_pct") is not None:
            self.components.append(LiquidityAuditComponent(label="EFFR", value_text=f"{self.meta['effr_pct']:.2f}%", date=self.latest.obs_date))
        headline = f"担保−无担保利差 {self.display_val} · {self.status_zh}"
        detail = f"SOFR 相对 EFFR 利差为 {self.display_val}（{self.pct_str}{self.trend_phrase}）。" + (
            "回购利率高于无担保联邦基金利率，提示国债抵押品供给偏多或交易商回购资产负债表偏紧。"
            if self.v > 2.0
            else "担保回购与无担保拆借定价协调，抵押融资管道畅通。"
        )
        return headline, detail, self.components

    def fed_total_assets(self) -> Interpretation:
        headline = f"美联储总资产 {self.display_val}"
        detail = f"美联储资产负债表总规模为 {self.display_val}（{self.pct_str}{self.trend_phrase}）。" + (
            "近 1 月资产端仍在收缩（延续 QT 路径），需结合 TGA 与 ON RRP 观察净流动性影响。"
            if (self.change_1m is not None and self.change_1m < -0.01)
            else ("近 1 月资产规模小幅回升，边际释放基础流动性。" if (self.change_1m is not None and self.change_1m > 0.01) else "近 1 月资产端基本走平，缩表影响趋于温和。")
        )
        return headline, detail, self.components

    def tga_balance(self) -> Interpretation:
        headline = f"财政部现金账户 {self.display_val} · {self.status_zh}"
        detail = f"财政部一般账户（TGA）余额为 {self.display_val}（{self.pct_str}{self.trend_phrase}）。" + (
            "当前 TGA 处于高位锁仓区间，对银行体系准备金形成显著抽水效应；后续财政支出释放将边际改善流动性。"
            if self.status in ("caution", "stress")
            else "TGA 余额处于温和可控区间，对市场准备金的阶段性挤压有限。"
        )
        return headline, detail, self.components

    def on_rrp(self) -> Interpretation:
        headline = f"隔夜逆回购 {self.display_val} · {self.status_zh}"
        detail = f"美联储 ON RRP 余额为 {self.display_val}（{self.pct_str}{self.trend_phrase}）。" + (
            "过剩流动性蓄水池已基本见底，意味着此后财政部发债补库或缩表几乎没有缓冲垫，将直接扣减银行准备金。"
            if self.v < 30.0
            else "逆回购账户仍保留一定规模多余现金，可缓冲部分短端流动性吸收。"
        )
        return headline, detail, self.components

    def ig_oas(self) -> Interpretation:
        self.components.append(LiquidityAuditComponent(label="IG OAS (百分比口径)", value_text=f"{self.meta.get('pct', self.v / 100.0):.2f}%", date=self.latest.obs_date))
        headline = f"投资级信用利差 {self.display_val} · {self.status_zh}"
        detail = f"ICE BofA 投资级企业债 OAS 为 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于【{self.status_zh}】区间，反映高等级企业债市场流动性与信用定价{'极其稳健' if self.status in ('loose', 'normal') else '面临走阔压力'}。"
        return headline, detail, self.components

    def treasury_fails(self) -> Interpretation:
        headline = f"美债周结算失败 {self.display_val} · {self.status_zh}"
        detail = f"一级交易商美债交割失败量为 {self.display_val}（{self.pct_str}{self.trend_phrase}）。" + (
            "结算失败量偏高，说明部分国债抵押品出现稀缺或清算摩擦，从微观层面印证美债市场深度偏薄。"
            if self.status in ("caution", "stress")
            else "国债现券与回购交割整体顺畅，未现严重抵押品逼空。"
        )
        return headline, detail, self.components

    def dealer_treasury_turnover(self) -> Interpretation:
        np_b = self.meta.get("net_position_b")
        if np_b is not None:
            self.components.append(LiquidityAuditComponent(label="一级交易商美债净持仓", value_text=f"${np_b:,.1f}B", date=self.latest.obs_date, note="高净库存意味着做市商资产负债表拥挤"))
        headline = f"美债日均成交 {self.display_val}" + (f" · 净库存 ${np_b:,.0f}B" if np_b is not None else "")
        pos_phrase = (
            f"同时一级交易商净美债持仓高达 ${np_b:,.0f}B，资产负债表承压较重，可能制约极端行情下的做市挂单深度。"
            if (np_b is not None and np_b >= 380.0)
            else (f"同期交易商净美债库存为 ${np_b:,.0f}B，资产负债表承载处于可控范围。" if np_b is not None else "")
        )
        detail = f"纽约联储 FR 2004 统计的一级交易商美债日均成交额为 {self.display_val}（{self.pct_str}{self.trend_phrase}），二级市场换手活跃。{pos_phrase}"
        return headline, detail, self.components

    def stlfsi4(self) -> Interpretation:
        headline = f"圣路易斯压力指数 {self.display_val} · {self.status_zh}"
        detail = f"STLFSI4 读数为 {self.display_val}（0 为历史基准，{self.pct_str}{self.trend_phrase}），与 OFR FSI / NFCI 交叉印证当前系统性压力处于【{self.status_zh}】状态。"
        return headline, detail, self.components

    def vix(self) -> Interpretation:
        headline = f"标普隐含波动率 {self.display_val} · {self.status_zh}"
        detail = f"CBOE VIX 收报 {self.display_val}（{self.pct_str}{self.trend_phrase}），股票市场隐含波动处于【{self.status_zh}】区间，反映权益端风险偏好{'总体平稳' if self.status in ('loose', 'normal') else '趋于谨慎避险'}。"
        return headline, detail, self.components

    def curve_10y2y(self) -> Interpretation:
        bps_val = self.meta.get("bps", self.v * 100.0)
        self.components.append(LiquidityAuditComponent(label="利差 (基点)", value_text=f"{bps_val:+.0f} bps", date=self.latest.obs_date))
        headline = f"10Y−2Y 期限利差 {self.display_val} ({'正斜率' if self.v >= 0 else '倒挂'})"
        detail = f"美债 10Y−2Y 利差为 {self.display_val}（{bps_val:+.0f} bps，{self.pct_str}{self.trend_phrase}）。" + (
            "收益率曲线维持正斜率，有助于银行信贷中介净息差恢复。"
            if self.v >= 0
            else "收益率曲线处于倒挂状态，对银行借短贷长的信用派生意愿构成压制。"
        )
        return headline, detail, self.components

    def sofr_dispersion(self) -> Interpretation:
        p1 = self.meta.get("p1_pct")
        p99 = self.meta.get("p99_pct")
        vol_b = self.meta.get("volume_b")
        if p1 is not None and p99 is not None:
            self.components.append(LiquidityAuditComponent(label="SOFR 1% / 99% 分位", value_text=f"{p1:.2f}% / {p99:.2f}%", date=self.latest.obs_date))
        if vol_b is not None:
            self.components.append(LiquidityAuditComponent(label="SOFR 隔夜成交规模", value_text=f"${vol_b:,.0f}B", date=self.latest.obs_date))
        headline = f"SOFR 尾部离散度 {self.display_val} · {self.status_zh}"
        detail = f"隔夜回购第 99 与第 1 分位利率差为 {self.display_val}（{self.pct_str}{self.trend_phrase}）。" + (
            "回购尾部出现明显分层，边缘机构隔夜融资成本抬升，需警惕结算日挤兑。"
            if self.status in ("caution", "stress")
            else "回购成交分布高度紧致，隔夜资金分配顺畅。"
        )
        return headline, detail, self.components

    def curve_3m10y(self) -> Interpretation:
        bps_val = self.meta.get("bps", self.v * 100.0)
        d10 = self.meta.get("dgs10_pct")
        tb3 = self.meta.get("dtb3_pct")
        if d10 is not None and tb3 is not None:
            self.components.append(LiquidityAuditComponent(label="10Y / 3M 收益率", value_text=f"{d10:.2f}% / {tb3:.2f}%", date=self.latest.obs_date))
        headline = f"10Y−3M 利差 {self.display_val} ({'正斜率' if self.v >= 0 else '倒挂'})"
        detail = f"美债 10Y−3M 利差读数为 {self.display_val}（{bps_val:+.0f} bps，{self.pct_str}{self.trend_phrase}）。" + (
            "短端政策约束已有所缓和，曲线重归正斜率。"
            if self.v >= 0
            else "10Y−3M 仍处倒挂区间，提示短端利率相对长期增长预期仍具限制性。"
        )
        return headline, detail, self.components

    def curve_2s5s10s(self) -> Interpretation:
        d2, d5, d10 = self.meta.get("dgs2"), self.meta.get("dgs5"), self.meta.get("dgs10")
        if d2 is not None and d5 is not None and d10 is not None:
            self.components.append(LiquidityAuditComponent(label="2Y / 5Y / 10Y", value_text=f"{d2:.2f}% / {d5:.2f}% / {d10:.2f}%", date=self.latest.obs_date))
        headline = f"2s5s10s 蝶式利差 {self.display_val}"
        detail = f"美债 2s5s10s 蝶式曲线为 {self.display_val}（{self.pct_str}{self.trend_phrase}），反映 5Y 中段相对 2Y/10Y 两翼处于{'偏高/承压' if self.v > 0 else '偏低/受追捧'}位置。"
        return headline, detail, self.components

    def real_yield_10y(self) -> Interpretation:
        headline = f"10Y 实际利率 {self.display_val} · {self.status_zh}"
        detail = f"10年期 TIPS 实际收益率报 {self.display_val}（{self.pct_str}{self.trend_phrase}），处于【{self.status_zh}】区间。" + (
            "高实际折现率对美股长久期成长股与黄金估值形成边际压制。"
            if self.status in ("caution", "stress")
            else "实际融资成本温和，对权益估值与风险偏好较为友好。"
        )
        return headline, detail, self.components

    def breakeven_10y(self) -> Interpretation:
        headline = f"10Y 盈亏平衡通胀 {self.display_val}"
        detail = f"市场隐含未来 10 年年均通胀预期为 {self.display_val}（{self.pct_str}{self.trend_phrase}），整体{'锚定稳健' if 1.9 <= self.v <= 2.55 else ('高于联储舒适区' if self.v > 2.55 else '偏低/反映增长担忧')}。"
        return headline, detail, self.components

    def usd_broad(self) -> Interpretation:
        headline = f"广义美元指数 {self.display_val}"
        detail = f"美联储广义贸易加权美元指数报 {self.display_val}（{self.pct_str}{self.trend_phrase}），用于衡量离岸美元融资松紧与跨国企业盈利汇兑环境。"
        return headline, detail, self.components


READINGS = {
    "sofr_iorb": Reading.sofr_iorb,
    "effr_iorb": Reading.effr_iorb,
    "rde": Reading.rde,
    "srf_usage": Reading.srf_usage,
    "bank_reserves": Reading.bank_reserves,
    "fed_net_liquidity": Reading.fed_net_liquidity,
    "hy_oas": Reading.hy_oas,
    "cp_tbill_spread": Reading.cp_tbill_spread,
    "treasury_market_depth": Reading.treasury_market_depth,
    "move_index": Reading.move_index,
    "ofr_fsi": Reading.ofr_fsi,
    "nfci": Reading.nfci,
    "sofr_effr": Reading.sofr_effr,
    "fed_total_assets": Reading.fed_total_assets,
    "tga_balance": Reading.tga_balance,
    "on_rrp": Reading.on_rrp,
    "ig_oas": Reading.ig_oas,
    "treasury_fails": Reading.treasury_fails,
    "dealer_treasury_turnover": Reading.dealer_treasury_turnover,
    "stlfsi4": Reading.stlfsi4,
    "vix": Reading.vix,
    "curve_10y2y": Reading.curve_10y2y,
    "sofr_dispersion": Reading.sofr_dispersion,
    "curve_3m10y": Reading.curve_3m10y,
    "curve_2s5s10s": Reading.curve_2s5s10s,
    "real_yield_10y": Reading.real_yield_10y,
    "breakeven_10y": Reading.breakeven_10y,
    "usd_broad": Reading.usd_broad,
}
