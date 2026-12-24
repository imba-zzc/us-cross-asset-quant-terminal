<div align="center">

# 美股跨资产数据看板 v0.2.0

**汇总并监控美股跨资产市场数据，逐项核对观测日期、来源与覆盖率。**

[English](README.md) · [界面图集](docs/gallery.md) · [版本说明](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/tag/v0.2.0) · [安装与配置](docs/installation.md) · [计算方法](docs/methodology.md) · [系统架构](docs/architecture.md) · [接口与维护](docs/api.md)

</div>

在一页查看美元流动性、期权波动率、5Y CDS 信用利差、指数估值与 CTA/CFTC 仓位。看板在本地运行，支持浏览器、Windows 和 Apple Silicon Mac 桌面端，可切换中英文与深浅色主题。

**[Apple Silicon macOS 客户端](docs/macos.md)** · 可在本机或 GitHub Actions 手动构建 arm64 安装镜像。测试包仅有本地 ad-hoc 签名，未经 Apple 公证。

![使用合成演示报价的美股期权偏度雷达，IV 和 Delta 由本地模型估算](docs/assets/radar-zh.png)

**[下载 Windows x64 便携版](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/download/v0.2.0/USQuantTerminal-v0.2.0-windows-x64.zip)** · [SHA-256 校验值](https://github.com/imba-zzc/us-cross-asset-quant-terminal/releases/download/v0.2.0/SHA256.txt) · [使用说明](docs/installation.md#windows-desktop)

完整解压后运行 `USQuantTerminal.exe`，点击「加载演示数据」即可查看期权雷达，无需密钥。便携版未签名，桌面窗口依赖 Edge WebView2。

**[Codex 等客户端接入本地只读 MCP](docs/mcp.md)** · 独立安装后可用 10 个研究工具，无密钥复核 NVDA 报价。桌面自动发现需要包含此改动的源码构建，上方 v0.2.0 下载包未包含此功能。

## 数据总览与跨资产对比

首页 `/` 的「跨资产数据总览」通过[只读接口](docs/api.md#data-overview)汇总本地快照。先看五大市场摘要，再对照参考基准核查今日异动与极值。左栏的 14 项核心指标分别标注观测日，右栏展示未来 14 天宏观与财报日历，以及五个模块的最新日期、覆盖率和过期状态。[查看数据质量如何影响市场状态](docs/methodology.md#five-domain-market-status)。

「跨资产对比」`/analytics` 默认打开三支柱联动总览，可切换股债对比、板块广度、同业波动率、相关性与离散度。「日历与数据运维」提供日历、数据健康与汇总简报。展开右侧「扩展工具」可进入历史区间统计与回测（`?tab=backtest`）或持仓记录与风控测算（`?tab=portfolio`）。策略损益沙盒仍在期权标的详情抽屉内，默认折叠。

期权工作区位于 `/options`。用 `/options?view=matrix` 打开矩阵，`/options?inspect=NVDA` 查看审计抽屉，`/options?demo=1` 进入内存演示。旧的个股书签仍可用。演示行情不参与首页汇总。首次使用可查看 `/analytics?tab=health` 的同步指南，也可按 Ctrl+K 或 ⌘K 跳转。已发布的旧版安装包仍使用原首页。

| 模块 | 关注内容 | 主要输入 |
|---|---|---|
| 期权雷达 `/options` | 哪些标的的看跌端相对看涨端更贵？ | 通过质量检查的收盘买卖报价和国债收益率 |
| 信用监控 `/cds` | 股票波动率与信用利差是否背离？ | DTCC 信用交易、发行人曲线和 CDX 基准 |
| 美元流动性 `/liquidity` | 融资压力首先出现在哪里？ | FRED、美联储、纽约联储等来源的 28 个指标 |
| 指数估值 `/valuation` | 哪些公司影响指数估值？ | SEC 财报、ETF 持仓代理和价格 |
| 仓位监控 `/positioning` | 趋势模型与公开披露的仓位有什么差异？ | 期货价格、CFTC 报告和基金持仓 |
| 跨资产对比 `/analytics` | 流动性、期权波动率与信用利差如何变化？ | 历史观测、板块与同业对比、日历和覆盖信息 |

## 界面一览

期权截图使用内置演示模式。其余面板来自隔离的离线测试，均为合成示例，不包含实际行情、账户或个人仓位。点击图片可放大。

| 流动性压力 | 信用利差与基准 |
|:---:|:---:|
| [![流动性压力](docs/assets/liquidity.png)](docs/assets/liquidity.png) | [![信用利差与基准](docs/assets/credit.png)](docs/assets/credit.png) |

| 三大指数估值 | 期货仓位 |
|:---:|:---:|
| [![三大指数估值](docs/assets/valuation.png)](docs/assets/valuation.png) | [![期货仓位](docs/assets/positioning.png)](docs/assets/positioning.png) |

| IV 排名 | 跨资产综合分析 |
|:---:|:---:|
| [![IV 排名](docs/assets/iv-rank.png)](docs/assets/iv-rank.png) | [![跨资产综合分析](docs/assets/synthesis.png)](docs/assets/synthesis.png) |

[查看全部 12 张截图，包括策略沙盒、股债对照与报价审计 →](docs/gallery.md)

## 体验免密钥演示

准备好 Python 3.13 和 Node.js 22。在项目根目录打开 PowerShell，先启动后端。macOS 和 Linux 用户可参阅[其他系统的安装步骤](docs/installation.md#development-setup)。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

在项目根目录打开第二个终端，启动前端。

```sh
cd frontend
npm ci
npm run dev
```

访问 [数据总览](http://127.0.0.1:3000/)，点击 **体验期权内存 Demo**，或[直接进入演示](http://127.0.0.1:3000/options?demo=1)。演示无需配置 `.env`。默认关闭启动时的自动联网更新，其他模块需要各自的数据源。

## 复核一次偏度计算

1. 切换到「二维矩阵」，筛选「科技七巨头」，观察 IV 与偏度排名在两个轴上的位置。
2. 打开 NVDA 详情，在「25 Delta 两翼合约筛选与插值明细」里，展开看跌与看涨两侧的原始报价。
3. 将 25Δ 看跌 IV 减去 25Δ 看涨 IV。以下演示中，46.2% − 39.4% 得到 **6.8 个波动率点**。每侧都能核对插值用的两个行权价、买卖报价、IV 和 Delta。

![NVDA 模拟合约报价与 25Δ 插值过程](docs/assets/audit.png)

策略沙盒按每条合约的有效买卖中间价入场。日历价差需要近远月同一行权价，自定义情景单独标明用户假设。现货交易日断档会重启 HV 与 VRP 窗口。尾部概率按归一化曲面在指定收益率处计算。ETF 等权相关性代理保留有效负值，无法匹配输入时显示 N/A。[计算方法](docs/methodology.md#strategy-sandbox-and-explicit-scenarios) · [接口字段与错误码](docs/api.md#strategy-and-volatility-responses)

历史不足时的「基准排名」使用预设区间。有足够历史后，「滚动排名」使用该标的过去一年的实际区间。「截面百分位」比较同一天的不同标的。[查看公式与并列排名处理](docs/methodology.md)。

IV Rank 按标的使用从 D 往前 365 个自然日至 D 的有效本地 ATM IV，两端都计入，同日只计最终版本一次。默认满 60 条使用滚动区间，样本不足且没有有效基准时显示 N/A。补录和更正会在查询时更新受影响的历史评分、状态与信号。SQLite 只保存每个交易日的最终版本，无法还原当时实际收到数据的时间。

旧快照的 ATM 图形点可能混合看涨和看跌报价，仅用于展示。组合先查对应到期日的合约链，缺链时仅使用能确认方向和来源的单合约报价。缺直接报价时只在可信节点范围内插值，严格模式下仍无法估值则显示 N/A。非严格模式可在输入合格时使用低置信度的本地 BSM ATM 代理。这两项期权修复无需新增迁移、重新下载或手动重算。

<details>
<summary>展开查看演示数据的 IV × 偏度矩阵</summary>

![科技七巨头的 IV 与偏度矩阵，使用模拟报价](docs/assets/matrix.png)

</details>

## 数据覆盖与策略损益

- SRF 每个观测日优先取纽约联储数据，缺失时取同日 FRED RPONTSYD，零值有效。两类回测先按截止日限制宏观原始数据。数据库保留同日最新修订，无法还原每个版本的发布时间。
- CFTC 四大股指汇总要求 ES、NQ、RTY、YM 的报告模式、日期一致。缺项显示覆盖数和缺失品种，合计留空，环比不跨缺口。单品种按最新周选定统计单位，先取 52 或 156 周窗口，再筛有效样本。优先净持仓占比，无法恢复最新占比时整段改用净合约数。接口提供 `stat_unit`、`samples_1y`、`samples_3y`。
- 重复报价优先取合格且相对价差最小的记录。研究计算保留归一化中点的原有精度，策略入场取未舍入的买卖中点。严格日历价差要求两个到期日各有可核验的同行权价看涨和看跌配对，真实零持有成本有效。无依据时接口返回 422，并清空旧估值。
- 损益图按实际价格比例排列。相同到期日按行权价分段求根，跨期组合在最近到期日保留存续腿的 BSM 时间价值，并自适应求根。连续零损益区间显示两个边界。最高与最低损益只适用于图示范围，不能据此推断理论最大亏损。
- 流动性与仓位在读取时重算。旧期权链可在内存中重新选价和核验平价，不改写数据库。旧 ATM、25Δ、偏斜、IV90 和成交量标量需要用原始报价显式重算，缺原始报价时需重新获取 EOD 链。曲面修复保留有效近月锚点。详见[接口和缓存说明](docs/api.md#cache-handling-for-existing-snapshots)及[计算细节](docs/methodology.md#payoff-range-and-numerical-limits)。

## 使用边界

- 实际期权报价标注 **THETADATA FREE EOD · 1-DAY DELAYED**。IV 和 Delta 由本地 Black–Scholes–Merton 模型估算，持有收益率通过看涨看跌平价推导。欧式模型对美式提前行权作了近似。
- 缺失或不合格的数据保留为 **N/A**，有效的零值单独保留。历史回测从信号后的下一个交易日收盘价入场，未扣除手续费、滑点及借券成本。用当前成分股重建指数历史可能产生幸存者偏差。
- [配置自己的数据源](docs/installation.md#data-configuration)时，请把凭据放在本机。仅在本机访问 API。分享截图、日志和压缩包前先阅读[隐私说明](SECURITY.md)。

[Windows 打包](docs/installation.md#windows-desktop) · [贡献指南与离线测试](CONTRIBUTING.md) · [MIT 许可证](LICENSE)

项目代码采用 MIT 许可证。行情和第三方数据分别受各自的数据使用条款约束，仓库不附带个人账户和行情历史。

## v0.2.0 研究口径更新与升级说明

使用 v0.1.0 数据库前请阅读[升级操作](docs/api.md#upgrading-a-local-database)和[中文修复报告](docs/repair-report.zh-CN.md)。旧估值和信用聚合表保留并隔离，严格历史结果需要从披露记录和成交重算。已有期权原始快照可以直接用于历史广度，完整合约报价不足时再按需修复。

股本量级异常后，只有更晚报告期的独立申报确认才切换量级，并从确认时点生效。指数估值默认按披露时点重建，事后重述另列。两种口径均固定当前成分股，存在幸存者偏差。CDS 方向只使用当日和未过期的历史锚点。三支柱都有效且正常才能判为宽松。市场和板块恐慌广度使用各标的自身历史，与个股评分切换独立。组合优先采用合约中间价，其次为同期限微笑和跨期限总方差插值。严格模式禁用低置信度 ATM 代理。

## 市场数据配置

[ThetaData 日终字段定义](https://thetadata.net/docs/operations_python/interest_rate_history_eod.html)以百分数报告 SOFR。`THETADATA_SOFR_UNIT=percent` 为默认值（0.03 转为 0.0003），仅明确以小数提供时设为 `decimal`。国债主源不可用时取估值日及以前最新报告，换算后按小数闭区间 `RISK_FREE_RATE_MIN=-0.01` 至 `RISK_FREE_RATE_MAX=0.25` 校验，越界记为缺失。仅 `RATE_FALLBACK_ENABLED=true` 时可标注静态回退，研究计算仍排除该值。DTCC 固定票息按小数读取并保留 SNAC 保护。

平价缺失或隐含持有成本极端时，远期、持有成本、离散度、IV 和 Delta 均为 N/A。单样本离散度也为 N/A。参见[可选修复](docs/api.md#upgrading-a-local-database)。

### 可选恒定期限

`CONSTANT_MATURITY_ENABLED=true` 开启 ATM 和两侧 25Δ 本地 BSM IV 的总方差插值，默认关闭。`CONSTANT_MATURITY_TARGET_DTE` 默认沿用 `TARGET_DTE`（30），前后端共用 `MIN_DTE` 至 `MAX_DTE`（21–45）。缺端不回退，混合历史停算 IV Rank 和 Skew Rank。参见[方法](docs/methodology.md#optional-constant-maturity-at-fixed-delta)与[升级](docs/api.md#constant-maturity-upgrade)。

60 个标的、每分钟 25 次请求，每个标的按现货、到期日列表、两条近端链估算，冷刷新约 240 次、9.6 分钟。加上 90D 链约 300 次、12 分钟。相比单近端链多约 60 次、2.4 分钟。精确命中或到期日重叠时复用链，日历、利率、缓存、重试和网络延迟另计。

5 年期国债查询抛错时，依赖该利率的 CDS 估值为 N/A。参见[异常诊断](docs/api.md#failure-diagnostics)。

## 可复现安装

Python 3.13 使用 `python -m pip install -r backend/requirements.lock`，前端在 frontend 下运行 `npm ci`。升级时先改直接依赖约束，用已安装的 uv 运行 `python scripts/lock_dependencies.py` 重建四份锁文件，检查差异，执行 Ruff、ESLint 和[完整验证](CONTRIBUTING.md#upgrade-dependencies)。

在 backend 目录运行 `python -m app.scripts.diagnose_american_bias --steps 512` 可复现[美式提前行权偏差诊断](docs/methodology.md#known-limitations--american-early-exercise)。仅使用合成参数，不改变生产定价。
