# 美股跨资产数据看板修复与验证报告

本文记录第一轮五项修复的验证结果，基线为 `v0.1.0` 所在的 `a6edf40`，修复提交为 `ce3f3b0`。下文的测试数量、工作区状态和打包记录均对应当时的验证环境。本文数值均为离线回归样本或随项目提供的 Mock 示例，不能当作历史市场报价。

**v0.2.0 后续修复**　组合估值排除可能混合看涨和看跌报价的 ATM 展示点。IV Rank 按估值日从原始本地 ATM IV 重建，补录和更正后无需手动重算。详见[计算方法](methodology.md)、[报价与顺序回归测试](../backend/tests/test_quant_review_regressions.py)和[历史重放测试](../backend/tests/test_iv_rank_replay.py)。

**升级提示**　首次启动新版前，先关闭其他写入进程，按下文执行备份迁移。旧版指数估值和 CDS 聚合结果将被隔离。缺少原始披露或交易记录时，对应页面会显示 N/A。期权快照仍可用于历史广度。

## 一、五项修复及数值对照

### 1. 财报披露时点和指数估值

原版将报告期末当作历史索引，并提前选择同一期间的最新修订。TTM、股本筛查和当前 ETF 权重校准均可能改变过去的估值。

现在按公开可用时间回放，默认 `point_in_time`。财报保留期间起止、申报日期、可用日期、可得的精确时间、申报编号、表单、来源、版本和衍生项组成。10-K、10-Q、20-F、40-F、修订表和后续可比期重述均按事件进入账本。使用最新已知期间内截至收盘的最后版本。较早期间的迟报仅更新依赖它的结果。缺少有效披露依据的记录排除并计数。

- 有时区时间戳按美东交易所收盘截断，考虑提前收盘。收盘后和非交易日披露顺延。只有申报日期时一律从下一美股交易日生效。参见 [SEC 数据接口](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)与[交易所日历](https://www.nyse.com/markets/hours-calendars)。
- TTM 优先使用已公布全年值，或当年累计加上一全年再减上年同期累计。缺少匹配项时仅允许四个相邻季度求和。各项须同币种，组合等到最后一项可用才生效。OCF 和 CapEx 需同一报告期末，未报 CapEx 时 FCF 缺失。
- 股本依披露日期生效，异常值与此前接受的各期中位数比较。同一申报有不同量级时优先采用与既有量级吻合的其他股本字段。不同披露日且不同报告期的两次独立申报可确认新的股本量级，但仅有两期中期加权平均股数不足以确认，从确认日才生效。重复标签和重报同一期数据无法触发切换。已拆分调整的价格先还原名义价格，股本只按相应时段的拆分对齐。历史市值不套用当前 ETF 权重或猜测的 ADR 倍数。汇率使用期末当日或此前 45 日内的记录。周线取已完成交易周的实际最后交易日。
- `restated` 以期末回放最新已知财务版本，股本仍遵守披露规则。通过不同存储口径、页面、导出和元数据区分，禁止用于严格回测。成分股审计为最新时点口径。**两种口径都固定当前成分股，存在幸存者偏差。**

十家公司各自市值 100 亿美元。2024 年末利润 5 亿，2025-02-01 披露。2025-03-31 的 TTM 利润 10 亿，04-30 披露，05-01 起生效。

| 估值日 | 原版 PE | 修复后时点 PE | 事后重述 PE |
|---|---:|---:|---:|
| 2025-03-28 | 20 | 20 | 20 |
| 2025-04-04 | 10 | 20 | 10 |
| 2025-04-25 | 10 | 20 | 10 |
| 2025-05-02 | 10 | 10 | 10 |

另一组测试将上一年度同期累计延迟到 05-06 披露，TTM 10 亿到 05-07 才可用。06-10 修订年报后，13 亿从 06-11 才可用。追加未来记录没有改变更早结果。

### 2. CDS 符号和跨资产样本

原版用双向插值选取 unsigned UFRO 的符号。部分相关性又将分别缺失的数组按长度截断。现在仅保留 `causal` 模式。选择当日合格 5Y 直接成交中位数，否则向前找最近 14 个自然日内的直接成交。混合后的每日利差不回流为直接锚。只有一个可行解时可直接采用。双解时须有有效锚且有唯一更近的候选，否则方向未知。保留正负候选、成交标识、选择原因、锚日期、距离、置信度与警告。没有启用发行人先验。

ORCL 样本采用 100 bp 票息、1% 无符号 upfront、2030-06-20 到期、4% 利率和 40% 回收率。03-21 直接利差 110 bp，距离 04-01 为 11 天。

| 04-01 估计 | 原版 | 修复后 |
|---|---:|---:|
| 只加入 03-21 和 04-01 | 122.94 bp | 122.94 bp |
| 再加入 04-02 的 80 bp | 79.04 bp | 122.94 bp |
| 缺有效锚且正负均可行 | 可能使用未来锚 | N/A，保留两个候选 |

严格研究仅使用有效且非低置信度的同日观测。Put 与 ATM 分别配对，保留计算精度，领先滞后按完整交易日历偏移。稀疏样本各有 11 对，Put 相关系数 −1，ATM 为 +1。展示用延续值单独标记并过期，未参与统计。历史截点可传 `as_of_date`，期权止于上一个交易日。Merton 历史残差使用截至该日的配对样本。

### 3. 三支柱判断

原版把缺失比较表达式的 False 解释为无压力。单独提供流动性压力 0，原版返回 `risk_on_abundant`。新版返回 `insufficient_data`，有效支柱为 1/3。

流动性需要至少两个可评分维度组成的综合压力，期权需要历史高偏度和高 IV 广度，信用需要科技发行人 CDS 中位数及 CDX IG。SPY、VRP、HY 和 MOVE 只作参考。任何可靠且新鲜的越线指标保留预警。只有全部必要指标有效、覆盖充分且正常才可判宽松。指标可为承压、正常、缺失、过期或样本不足。综合覆盖为三支柱覆盖率的等权平均。可信度反映输入质量，不代表收益概率。

| 流动性 | 期权 | 信用 | 已验证结果 |
|---|---|---|---|
| 正常 | 正常 | 正常 | 三支柱共振宽松 |
| 正常 | 缺失 | 缺失 | 数据不足 |
| 缺失 | 正常 | 缺失 | 数据不足 |
| 正常 | 正常 | 缺失 | 部分数据可用 |
| 承压 | 缺失 | 缺失 | 流动性承压，期权和信用未知 |
| 承压 | 正常 | 正常 | 流动性先行预警 |
| 承压 | 承压 | 承压 | 系统性压力 |
| 缺失 | 缺失 | 缺失 | 等待数据同步 |

API 和界面返回各指标日期、数值、告警阈值、覆盖率、年龄及有效期。灰色表示缺失，黄色表示不足或过期，红色表示压力，绿色表示已验证正常。导出和 AI 输入复用同一判断。非有限宏观值在映射和评分前剔除。

### 4. 市场与板块恐慌广度

旧版将个股截面位置用作市场压力。现在保留个股截面平均秩、52 周极差排名和相应策略。市场与板块单独计算每个标的的历史经验百分位，公式为 `100 × (较小样本数 + 0.5 × 相等样本数) / 历史有效数`。窗口只取估值日之前的有效交易日，历史不足排除。静态基准不参与。另算极差排名、样本 Z、稳健 Z 和期限倒挂，各指标有独立分母。零离散度时 Z 不可用。相邻两日配对不足时，板块切换数为 N/A。

60 个标的各有 120 个先前交易日。B 在 A 当天原始偏度上统一增加 10 个波动率点，历史窗口不变。

| 统计量 | A | B |
|---|---:|---:|
| 原始偏度中位数，波动率点 | 2.95 | 12.95 |
| 截面排名达到 80 的标的 | 12 | 12 |
| 原版按截面评分的高偏度广度 | 20% | 20% |
| 修复后历史高偏度广度 | 0% | 100% |
| 修复后合格标的 | 60 | 60 |

这是用于区分统计口径的未饱和样本。切换个股评分不改变市场、板块广度和三支柱判断。更改股票池会改变历史统计的覆盖范围。

### 5. 期权曲面和组合估值

旧版把近 30 天 ATM IV 套到所有合约。新版按以下优先级处理。

1. 标的、估值日、到期日、行权价和方向全部匹配。核验双边报价、最小中间价、相对价差和无套利边界。使用未舍入中间价及由本合约反解或复核的本地 IV。
2. 同期限按 `ln(K/F)` 分段线性插值。去重并优先采用价外侧，检查局部价差、单调性和凸性。
3. 共同对数远期虚实度下，按期限插值 `IV² × T`，拒绝目标处总方差倒挂和越界外推。
4. 证据不足时仅非严格模式允许低置信度 ATM 代理。严格模式返回 N/A。过期、无标的价格或日期不符时不推算到期结算额。

NVDA Mock 估值日 2025-04-01，到期日 2025-04-30。下表金额为每股美元。首两份合约相差半美分，回归断言另逐项验证估值精确等于 `(bid + ask) / 2`。

| 合约 | 原 ATM 估值 | 题设显示 Mid | Bid / Ask | 新估值 | 本地 IV |
|---|---:|---:|---|---:|---:|
| 165 Put | 3.0512 | 3.63 | 3.54 / 3.73 | 3.635 | 46.31% |
| 170 Put | 4.6060 | 5.04 | 4.92 / 5.17 | 5.045 | 45.02% |
| 190 Call | 4.3653 | 3.95 | 3.85 / 4.05 | 3.950 | 40.27% |
| 195 Call | 3.1063 | 2.57 | 2.51 / 2.63 | 2.570 | 39.18% |

Delta、Gamma、Vega、Theta、持仓市值、浮动损益和 Beta 加权敞口使用同一组价格与模型输入。30 日 Delta-Normal VaR 使用相应波动率和对齐收益相关性。对冲规模使用合格基准 Put 报价。缺少必要估值时，依赖该项的合计、风险或对冲结果为空。股票自身的 Gamma、Vega 与 Theta 可确认为零。免费模式始终为 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Greeks 为本地模型估计。

## 二、新增配置和默认值

集中定义在 [config.py](../backend/app/config.py) 和 [.env.example](../.env.example)。保留个人配置。覆盖率参数为 0 到 1 的比例，广度的告警阈值采用 0 到 100 的百分数。

| 变量 | 默认值及含义 |
|---|---|
| `VALUATION_SHARE_MAX_FACTOR`、`VALUATION_SHARE_CONFIRM_FACTOR` | 12 倍为异常筛查界限，独立后续披露须在候选股本的 2 倍范围内 |
| `CDS_ANCHOR_MAX_AGE_DAYS` | 14 个自然日 |
| `OPTIONS_MAX_SESSIONS`、`CREDIT_MAX_SESSIONS`、`LIQUIDITY_MAX_SESSIONS` | 分别为 2 个股票交易日、5 个债券营业日、5 个股票交易日 |
| `PILLAR_CREDIT_MIN_COVERAGE`、`PILLAR_LIQUIDITY_MIN_COVERAGE` | 0.25、0.60 |
| `PILLAR_HIGH_COVERAGE` | 0.80，达到此覆盖率且必要输入全部有效时可信度为高 |
| `PILLAR_LIQUIDITY_HIGH` | 综合压力 50 |
| `PILLAR_SKEW_HIGH`、`PILLAR_IV_HIGH` | 高偏度广度 30%、高 IV 广度 35% |
| `PILLAR_CDS_HIGH`、`PILLAR_IG_HIGH` | 科技 CDS 100 bp、CDX IG 70 bp |
| `BREADTH_WINDOW_DAYS`、`BREADTH_MIN_HISTORY`、`BREADTH_MIN_COVERAGE` | 365 个自然日、60 个历史有效交易日、0.50 |
| `BREADTH_SKEW_HIGH`、`BREADTH_SKEW_LOW` | 历史偏度百分位 80、25 |
| `BREADTH_IV_HIGH`、`BREADTH_IV_LOW` | 历史 IV 百分位 80、20 |
| `BREADTH_Z_HIGH` | 2，适用于普通和稳健 Z |
| `PORTFOLIO_STRICT` | false，兼容已有持仓。界面或 API 可单次开启严格估值 |
| `SURFACE_MIN_STRIKES` | 同期限至少 3 个不同行权价 |
| `SURFACE_REPRICE_TOLERANCE`、`SURFACE_SLOPE_TOLERANCE` | IV 复核定价误差 0.00001 美元、局部斜率容差 0.000001 |

另沿用原有 CDS 展示延续上限 7 个自然日，宏观日、周、月频观测有效期默认 7、14、45 个自然日。阈值是研究参数，未在真实样本上拟合或验证预测能力。

## 三、数据库升级和历史重算

本次只迁移了临时数据库。以下命令从仓库的 `backend` 目录运行。先确认 `APP_ROOT_DIR` 和 `DATABASE_URL` 指向同一目标工作区。停止桌面端和其他写入进程。迁移工具可额外传 `--db` 指定 SQLite 文件，这个参数不会改变其他脚本使用的数据库。

```powershell
python -m app.scripts.upgrade_integrity --dry-run
python -m app.scripts.upgrade_integrity --apply
```

第一步只读盘点。第二步在旧版升级前使用 SQLite 备份 API，生成同目录时间戳 `.bak` 并校验完整性。旧表保留。启动时也可执行增量建表、加列，但启动路径不自动备份。已升级库的大规模重算前另存独立备份。如需恢复，将备份复制到独立路径并切换连接检查，避免覆盖现库。

- `index_valuation_series_v2`、`index_constituent_snapshots_v2` 和 `cds_spread_records_v2` 隔离旧版聚合值。数据健康接口列出方法版本、被隔离行数、旧数据质量及缺链快照数量。
- `research_inputs_v2` 压缩保存最近一次指数批次的标准化输入和检查点。信用表保存按发行人和日期划分的成交、利率和方向判断。期权表新增可空 `chains_v2`，复用已获取的合格报价、远期、利率、持有成本、局部 IV 和 Delta。标的、日期、来源由父行提供。没有新增付费请求。
- 财报输入归档仍用 `filings-v2`，股本过滤修复后的方法标识为 `filings-v2.1`、`cds-v2`、`historical_midrank_v2`、`surface-v2`。SEC 与价格缓存换用新键，旧修复日志不能让新任务跳过未修复的数据。广度、个股排名、三支柱和组合风险按原始快照重新投影。

### 已有新版输入，可离线回放

```powershell
python -m app.scripts.rebuild_integrity --dry-run
python -m app.scripts.rebuild_integrity --apply --resume
```

按指数归档批次和发行人分别记录完成状态。输入或相关配置签名变化会触发重算。不带 `--resume` 可强制重放。在已有锚点历史回填后，会重放受影响的后续有效期内成交。断点恢复以已保存的输入为限。只归档最近一次指数批次，不能恢复曾经下载过的所有供应商版本。

### 是否需要重新下载

| 现有资料 | 建议 |
|---|---|
| 仅有旧版指数倍数、旧版已去重财务缓存 | 重新同步 SEC 披露、价格、拆分及汇率。旧倍数无法推出披露版本 |
| 仅有旧版 CDS 日利差 | 从 DTCC 原始文件重新计算，优先复用合格缓存，缺文件再下载。窗口开头应多取锚点有效期 |
| 保存了有效期权原始偏度、ATM IV 和交易日 | 广度和排名可直接重算。历史不足时补足所需交易日 |
| 缺特定合约报价或曲面 | 先检查现有合格报价。需要更高覆盖时仅补缺失曲面，不能补齐的严格估值保持 N/A |
| 完整新版归档 | 优先离线回放，通常无需重新下载 |

以下为有缺口时的操作示例。估值和 CDS 两条回填命令会写库并可能联网。期权先预览再决定是否执行。`379` 日覆盖 365 日加 14 日锚点预热。按实际研究范围调整。

```powershell
python -m app.scripts.backfill_valuation --years 10 --no-force-prices
python -m app.scripts.backfill_cds --days 379 --force
python -m app.scripts.repair_options --surfaces-only
python -m app.scripts.repair_options --surfaces-only --apply --resume
```

期权修复支持按标的、日期窗口续跑。如果缺整日快照，需去掉 `--surfaces-only`。缺失成交原档、披露时间或报价时，不会通过更改版本标签补造历史。更多接口与恢复步骤见 [API 文档](api.md#upgrading-a-local-database)。

## 四、回归测试与实际执行结果

五组缺陷都先添加复现用例，再修改实现并运行专项测试。最后使用原始提交副本和修改后的独立工作区复核。Windows 环境使用 Python 3.13.5、pytest 9.0.3 和 Next.js 14.2.35。

| 检查 | 结果 |
|---|---|
| 原始提交副本 `python -m pytest -q` | 181 通过 |
| 修复后 `python -m pytest -q` | **244 通过，净增 63 项**。无失败、无跳过。两次均有 1 条 Starlette TestClient 使用 httpx 的弃用警告 |
| `npm run build` | 编译和类型检查通过，静态页面 9/9 |
| `$env:NEXT_OUTPUT_EXPORT="true"` 后 `npm run build` | 桌面静态导出通过，9/9 |
| FastAPI 与 TypeScript 联调 | 用测试数据库生成实际 HTTP 响应，将 JSON 对象直接赋给前端接口并执行 `tsc --noEmit --strict`。10 份通过，含估值两种口径、成分股、信用仪表盘和历史、跨资产、三支柱、广度、严格组合、数据健康 |
| SQLite | 空库建库通过。在原始模型生成的 14 张表上依次执行只读预览、升级和再次升级，得到 18 张表，版本 1 → 2 → 2。预览前后哈希相同，备份存在，`integrity_check` 返回 `ok`。另测旧值隔离、私人表保留、重启、离线重算和续跑 |
| Windows 打包 | 先静态导出，再运行 `python build_desktop.py --skip-frontend --no-shortcuts`。便携目录 `dist/USQuantTerminal` 生成成功，保留目录内的依赖文件 |
| 启动与 Mock | `USQuantTerminal.exe --smoke-test` 的 25 项接口及资源检查通过，包括 Mock 仪表盘、严格组合和两种估值。另以独立临时目录、Mock 模式和关闭自动同步的配置启动原生窗口，服务健康，WebView2 子进程存在，窗口有响应，正常退出码 0 |
| 工作区 | `git diff --check` 通过。没有提交、推送、发布、改凭据或操作个人数据库 |

### 新增测试覆盖

- [财报](../backend/tests/test_pit_valuation.py) 覆盖十家公司、未来追加、修订、迟报、缺失日期、早收盘、非交易日、TTM 混合公开日、四季度、股本、跨期量级恢复、同一申报的量级冲突、中期加权股数限制、汇率和非有限财务值。
- [信用](../backend/tests/test_causal_cds.py) 覆盖 ORCL 原题、输入顺序、无锚、过期锚、迟到回填、低可信排除、独立同步样本、微小 IV 变化及历史截点不变。
- [三支柱](../backend/tests/test_pillar_integrity.py) 覆盖主要状态组合、不同步、过期、零值与非有限输入、低覆盖率独立告警、交易日缺口、HTML、Markdown 和本地 AI 摘要。
- [广度](../backend/tests/test_risk_breadth.py) 覆盖 60 × 120 历史样本、整体冲击、并列、零离散、异常值、动态股票池、新股、板块缺失、样本充足时板块切换数的 JSON 序列化，以及未来追加对个股排名、历史百分位、市场广度和宏观判断的不变性。
- [曲面](../backend/tests/test_surface_marks.py) 覆盖 NVDA 四个合约、原始双边中间价、Greeks、持仓损益、平坦和非对称微笑、跨期限方差、零及负利率、极端行权价、重复报价、过期、套利、严格代理、存储及接口。沿用 [组合完整性测试](../backend/tests/test_portfolio_coverage.py) 验证缺失估值与零敞口的区别。
- [跨模块升级与回放](../backend/tests/test_integrity_upgrade.py) 验证新旧库兼容、备份、恢复、隔离、两种口径、重启后投影一致性，以及用归档重建被清空的估值和信用结果。

原有测试中，`test_valuation.py` 给合成财报补上明确披露日期，并将银行示例的零 CapEx 写成明确观测，保留加权口径断言。`test_score_projection.py` 曾要求五个历史样本的广度随评分变化，改为断言 N/A 并逐项核对不足的三只标的。`test_eod_coverage.py` 同时放入有版本和无版本的修复记录，验证旧日志不会误跳过。`test_partial_refresh.py` 增强 Mock 隔离、标的错日与未来利率检查。

## 五、验证边界和模型风险

- 本次没有使用个人凭据执行联网全市场抓取，也没有将示例写入市场库。供应商历史留存、真实数据覆盖、请求耗时、全量存储体积及付费权限均未实测。未调用付费接口。未向外部模型或通知服务发送报告，仅验证本地摘要、提示输入和导出路径。
- 可用性和未来追加不变性针对相同输入版本、参数、交易日历和股票池。当前成分、行业分类、ADR 或多股类股本、价格复权、汇率及第三方事后修订可能与历史当时不同。无法确认的股本单位有质量标记。不能将结果视为无幸存者偏差的官方指数历史。
- DTCC 使用公开日文件作为日粒度可用依据，过滤已知延后披露记录。历史文件可能缺失精确传播时间或不同版本。方向反推依赖利率、回收率和固定风险强度等假设。宏观数据按库内观测日及频率处理，缺乏完整的首次发布版本。领先滞后只描述样本关系。
- 曲面限于已获取的合格期限和行权价。局部静态和日历检查不能保证曲面全局无套利。美式期权使用欧式 BSM 近似，中间价未计交易冲击。线性 VaR 忽略大幅变动、Gamma、波动率重定价和跳跃。对冲规模及冲击情景仅供研究。
- Windows 已验证原生启动、内置 API 和静态资源。未逐页人工检查所有交互、不同屏幕缩放和双语视觉细节，未在其他 Windows 版本或真实持仓上验证。未生成公开发行版。

## 六、实际文件清单

共 72 个文件，包含本报告。文件名链接指向仓库内相应文件。构建产物和临时数据库未纳入源码清单。

### 仓库根目录

- 修改 [.env.example](../.env.example)
- 修改 [CHANGELOG.md](../CHANGELOG.md)
- 修改 [README.md](../README.md)
- 修改 [README.zh-CN.md](../README.zh-CN.md)
- 修改 [desktop_app.py](../desktop_app.py)

### `backend/app`

- 修改 [config.py](../backend/app/config.py)

### `backend/app/analytics`

- 新增 [breadth.py](../backend/app/analytics/breadth.py)
- 新增 [filings.py](../backend/app/analytics/filings.py)
- 修改 [index_valuation.py](../backend/app/analytics/index_valuation.py)
- 修改 [liquidity_metrics.py](../backend/app/analytics/liquidity_metrics.py)
- 修改 [market_calendar.py](../backend/app/analytics/market_calendar.py)
- 修改 [option_selection.py](../backend/app/analytics/option_selection.py)
- 新增 [pillars.py](../backend/app/analytics/pillars.py)
- 修改 [portfolio.py](../backend/app/analytics/portfolio.py)
- 修改 [scoring.py](../backend/app/analytics/scoring.py)
- 新增 [volatility_surface.py](../backend/app/analytics/volatility_surface.py)

### `backend/app/api`

- 修改 [analytics.py](../backend/app/api/analytics.py)
- 修改 [valuation.py](../backend/app/api/valuation.py)
- 修改 [workspace.py](../backend/app/api/workspace.py)

### `backend/app/db`

- 修改 [cds_repository.py](../backend/app/db/cds_repository.py)
- 修改 [database.py](../backend/app/db/database.py)
- 修改 [models.py](../backend/app/db/models.py)
- 修改 [repository.py](../backend/app/db/repository.py)
- 修改 [valuation_repository.py](../backend/app/db/valuation_repository.py)

### `backend/app/models`

- 修改 [cds.py](../backend/app/models/cds.py)
- 修改 [dashboard.py](../backend/app/models/dashboard.py)
- 修改 [valuation.py](../backend/app/models/valuation.py)

### `backend/app/providers`

- 修改 [dtcc_cds.py](../backend/app/providers/dtcc_cds.py)
- 修改 [index_valuation.py](../backend/app/providers/index_valuation.py)

### `backend/app/scripts`

- 新增 [rebuild_integrity.py](../backend/app/scripts/rebuild_integrity.py)
- 修改 [repair_options.py](../backend/app/scripts/repair_options.py)
- 新增 [upgrade_integrity.py](../backend/app/scripts/upgrade_integrity.py)

### `backend/app/services`

- 修改 [analytics_service.py](../backend/app/services/analytics_service.py)
- 修改 [cds_service.py](../backend/app/services/cds_service.py)
- 修改 [dashboard_service.py](../backend/app/services/dashboard_service.py)
- 修改 [notification_service.py](../backend/app/services/notification_service.py)
- 修改 [option_repair.py](../backend/app/services/option_repair.py)
- 修改 [refresh_service.py](../backend/app/services/refresh_service.py)
- 修改 [valuation_service.py](../backend/app/services/valuation_service.py)
- 修改 [workspace_service.py](../backend/app/services/workspace_service.py)

### `backend/tests`

- 新增 [test_causal_cds.py](../backend/tests/test_causal_cds.py)
- 修改 [test_eod_coverage.py](../backend/tests/test_eod_coverage.py)
- 新增 [test_integrity_upgrade.py](../backend/tests/test_integrity_upgrade.py)
- 修改 [test_partial_refresh.py](../backend/tests/test_partial_refresh.py)
- 新增 [test_pillar_integrity.py](../backend/tests/test_pillar_integrity.py)
- 新增 [test_pit_valuation.py](../backend/tests/test_pit_valuation.py)
- 新增 [test_risk_breadth.py](../backend/tests/test_risk_breadth.py)
- 修改 [test_score_projection.py](../backend/tests/test_score_projection.py)
- 新增 [test_surface_marks.py](../backend/tests/test_surface_marks.py)
- 修改 [test_valuation.py](../backend/tests/test_valuation.py)

### `docs`

- 修改 [api.md](../docs/api.md)
- 修改 [architecture.md](../docs/architecture.md)
- 修改 [methodology.md](../docs/methodology.md)
- 新增 [repair-report.zh-CN.md](../docs/repair-report.zh-CN.md)

### `frontend/src/app/valuation`

- 修改 [page.tsx](../frontend/src/app/valuation/page.tsx)

### `frontend/src/components`

- 修改 [MethodologyModal.tsx](../frontend/src/components/MethodologyModal.tsx)
- 修改 [SettingsModal.tsx](../frontend/src/components/SettingsModal.tsx)

### `frontend/src/components/analytics`

- 修改 [BreadthPanel.tsx](../frontend/src/components/analytics/BreadthPanel.tsx)
- 修改 [CrossAssetPanel.tsx](../frontend/src/components/analytics/CrossAssetPanel.tsx)
- 修改 [DataHealthPanel.tsx](../frontend/src/components/analytics/DataHealthPanel.tsx)
- 修改 [PortfolioRiskPanel.tsx](../frontend/src/components/analytics/PortfolioRiskPanel.tsx)
- 修改 [TriPillarPanel.tsx](../frontend/src/components/analytics/TriPillarPanel.tsx)

### `frontend/src/components/cds`

- 修改 [CdsAuditDrawer.tsx](../frontend/src/components/cds/CdsAuditDrawer.tsx)
- 修改 [CdsMethodologyModal.tsx](../frontend/src/components/cds/CdsMethodologyModal.tsx)

### `frontend/src/components/valuation`

- 修改 [ConstituentAuditTable.tsx](../frontend/src/components/valuation/ConstituentAuditTable.tsx)
- 修改 [ValuationHeader.tsx](../frontend/src/components/valuation/ValuationHeader.tsx)
- 修改 [ValuationMethodologyModal.tsx](../frontend/src/components/valuation/ValuationMethodologyModal.tsx)

### `frontend/src/lib`

- 修改 [valuationApi.ts](../frontend/src/lib/valuationApi.ts)
- 修改 [workspaceApi.ts](../frontend/src/lib/workspaceApi.ts)

### `frontend/src/types`

- 修改 [analytics.ts](../frontend/src/types/analytics.ts)
- 修改 [cds.ts](../frontend/src/types/cds.ts)
- 修改 [valuation.ts](../frontend/src/types/valuation.ts)
