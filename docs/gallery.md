# US Cross-Asset Market Monitor · 美股跨资产数据看板图集

[English](../README.md) · [简体中文](../README.zh-CN.md) · [v0.2.0](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/tag/v0.2.0) · [Setup / 安装](installation.md)

The dashboard brings five markets together in **Overview**. Check dates, movers, calendar events and coverage before opening a detail view. **Cross-Asset → Extended Tools** contains backtests and portfolio risk. The **Strategy Sandbox** is collapsed in each Options detail drawer.

「数据总览」汇总五大市场数据，可先核对观测日、异动、日历和覆盖情况，再进入明细。回测和组合风控在「跨资产对比 → 扩展工具」中。策略损益沙盒位于期权详情抽屉，默认折叠。

All 12 screenshots use synthetic inputs. Only the options views are populated by **Load Demo Mock Universe**. The other panels were captured in an isolated test session with an empty starting database. Their demo banners replace the navigation bar for this gallery. Feed names identify the intended inputs. No market history, accounts or personal positions were used.

这 12 张截图均使用合成数据。点击「加载演示数据」可以体验期权模块。其他面板在隔离测试环境中从空数据库启动，截图顶部以演示标识代替导航栏。图中的数据源名称指明模块设计用途，数值不代表实际行情或个人持仓。使用自己的数据时，缺失值显示为 **N/A**。

[Options / 期权](#options) · [Credit / 信用](#credit) · [Liquidity / 流动性](#liquidity) · [Valuation / 估值](#valuation) · [Positioning / 仓位](#positioning) · [Cross-Asset / 跨资产对比](#cross-asset)

## Options

### Skew radar · 偏度雷达

Scan the 60 symbols by 25Δ put skew. Switch languages without losing the current view.

按 25Δ 看跌偏度查看 60 个标的，切换语言后保留当前视图。

![Skew radar in English with synthetic option quotes](assets/radar.png)

![中文偏度雷达，使用内置演示报价](assets/radar-zh.png)

### IV rank · 隐含波动率排名

Select **IV Rank Radar** to compare local IV estimates against each symbol’s reference range. A baseline is used when rolling history is insufficient.

切换至「IV 分位雷达」，比较各标的本地估算 IV 在参考区间中的位置。历史不足时使用基准区间。

![IV rank gauges using the built-in demo](assets/iv-rank.png)

### IV × skew · 二维矩阵

Filter to **Mag 7** and select a point to open the contract details.

筛选「科技七巨头」，对照偏度排名与 IV 排名。点击散点可查看合约明细。

![Synthetic option ranks in the two-dimensional matrix](assets/matrix.png)

### Quote audit · 报价审计

Open **NVDA** and expand both sides of the 25Δ selection. The displayed skew is the interpolated put IV minus the interpolated call IV.

在 NVDA 详情中展开看跌与看涨两侧的报价，核对插值所用的行权价、买卖价和本地估算的 Delta。两侧 IV 相减得到偏度。

![Demo quotes bracketing the 25-delta put and call](assets/audit.png)

### Strategy sandbox · 策略损益沙盒

Compare a bear put spread at expiry and after seven days. The grid varies the underlying price and volatility independently.

以熊市看跌价差为例，比较到期日和持有七天后的模型损益。矩阵按标的价格和波动率两个维度展开。

![Bear put spread model payoff and scenario grid with synthetic inputs](assets/sandbox.png)

## Credit

### Five-year CDS spreads · 五年期信用利差

Compare a single issuer with the investment-grade credit index on the same timeline. The vertical scale is in basis points.

在同一时间轴上比较发行人与投资级信用指数的五年期 CDS 利差，纵轴单位为基点。

![Issuer and credit index spread series from offline tests](assets/credit.png)

## Liquidity

### Funding conditions · 融资环境

Read the composite stress gauge alongside its five components. The two lists show which indicators pull in opposite directions.

将综合压力表与五个分项对照，查看哪些指标指向收紧，哪些指标指向宽松。

![Liquidity gauge with tightening and easing indicators from offline tests](assets/liquidity.png)

## Valuation

### Index multiples · 指数估值

Compare earnings, sales, book value and cash-flow measures across the Nasdaq 100, S&P 500 and Dow Jones Industrial Average.

横向比较纳斯达克 100、标普 500 和道琼斯工业平均指数的盈利、销售、净资产及现金流估值指标。

![Three index valuation cards populated by offline tests](assets/valuation.png)

## Positioning

### Trend exposure and fund reports · 趋势敞口与基金仓位

The left dial shows modeled CTA exposure. The second dial shows a leveraged-fund positioning percentile. Asset classes missing from the test inputs remain **N/A**.

左表展示 CTA 模型敞口，右表展示杠杆基金仓位百分位。测试未覆盖的资产类别保留 **N/A**。

![Modeled trend exposure and positioning percentiles from offline tests](assets/positioning.png)

<a id="quant-lab"></a>

## Cross-Asset

### Three-pillar overview · 三支柱联动总览

Compare liquidity stress, options fear breadth and credit spreads. The lower charts show correlations at different time offsets.

对照流动性压力、期权恐慌广度和信用利差，查看不同领先或滞后期下的相关性。

![Three-pillar overview and lead-lag correlations with synthetic histories](assets/synthesis.png)

### Equity and credit · 股票波动率与信用利差

Select **Equity vs. credit · Options × CDS**, then an issuer. Compare the issuer’s five-year credit spread with its 25Δ put IV using separate axes.

在「股债数据对比」中选择发行人，对照同一标的五年期信用利差和 25Δ 看跌期权隐含波动率，两个指标分别使用左右纵轴。

![Equity and credit comparison on a synthetic test history](assets/research.png)

[Calculation methods / 计算方法](methodology.md) · [Offline tests / 离线测试](../backend/tests) · [Privacy / 隐私说明](../SECURITY.md)
