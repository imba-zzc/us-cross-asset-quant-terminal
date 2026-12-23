# 本地只读 MCP 验收记录

## 1. 实现与最快演示

P0 和 P1 合计 10 个工具均已实现，在 macOS arm64 上完成独立安装、FastAPI 契约验证和两个真实 stdio 入口的离线验收。开发基线为 `2f931434eed2557d4b96d8871d60d5a6771b3e8d`。v0.3.0 是任务规划名，应用版本仍为 0.2.0。

在项目根目录使用已安装测试依赖的 Python 3.13 运行 `python mcp_server/smoke.py`。脚本会自动建立临时回环服务、复核三条演示、关闭服务和子进程。新环境按[安装与离线验证](mcp.md#offline-verification)准备。使用 Codex 时，按[接入说明](mcp.md)安装后端和独立适配器，第一问可以用“仅使用 Demo 复核 NVDA 在 2025-04-01 的 25Δ 看跌偏度，列出两翼原始报价和本地 IV，再计算严格模式的 put_spread”。

## 2. 改动与工具覆盖

- [适配器](../mcp_server/src/quant_terminal_mcp/)通过官方 SDK 注册工具。`inputs.py` 负责严格输入和回测分支，`client.py`、`discovery.py` 和 `errors.py` 管理访问范围、来源冲突和错误脱敏，领域模块与 `schemas.py` 负责按字段组装结果。
- [桌面入口](../desktop_app.py)与[健康接口](../backend/app/api/health.py)核对实例。[策略路由](../backend/app/api/ticker.py)补充实际来源。[分析服务](../backend/app/services/analytics_service.py)区分评估日与期权截止日，增加 CDS 有效实体计数。研究请求避开日历和修复状态。[持仓引擎](../backend/app/analytics/positioning_engine.py)提供已有 CTA 分位窗口的有限样本数。定价、评分、收益及交易日方法不变。
- [自动化测试](../mcp_server/tests/)覆盖输入边界、记录请求的 HTTP transport、真实路由和隔离数据库、真实子进程。下列每项均有正常、缺失、错误及真实 stdio 调用。路径相对 `/api`，每次调用先探测 `GET /health`。

| 工具 | 映射 | 实测重点 | 结果 |
|---|---|---|---|
| `get_data_health` | GET `/analytics/data-health` | 空库、指定代码、真实缓存与全局 Mock 分离、内部字段过滤 | 通过 |
| `screen_options` | GET `/dashboard` | 负值和零、缺值、并列排序、限量、60 标的响应 | 通过 |
| `get_ticker_analysis` | GET `/ticker/{symbol}` | 指定日 Demo 与直接 API 的两翼逐项一致、缺证据、失效尾部概率 | 通过 |
| `compare_tickers` | GET `/analytics/compare` | 去重、不同日、缺代码、百分数和波动率点 | 通过 |
| `get_cross_asset_divergence` | GET `/analytics/cross-asset` | 拒绝 ORCL 误回退、股票与指数映射、精确配对 | 通过 |
| `get_macro_regime` | GET `/analytics/tri-pillar` | 周一、耶稣受难日后评估、过期与缺支柱、未来数据隔离 | 通过 |
| `run_signal_backtest` | GET `/analytics/backtest/custom` 和 `/analytics/backtest` | 双分支、下一交易日入场、缺价、零收益、未平仓、资不抵债 | 通过 |
| `get_index_valuation` | GET `/valuation/dashboard` | 指数匹配、六项统计、PIT 和重述分离 | 通过 |
| `get_positioning` | GET `/positioning/dashboard` | CTA 与两种 CFTC 模式、统计单位、同周缺 NQ | 通过 |
| `evaluate_option_strategy` | POST `/ticker/{symbol}/strategy/evaluate` | 六模板严格报价、网格边界、无共同执行价、缺 carry、404 和 422 | 通过 |

## 3. 实测证据

Python 3.13.18，官方 `mcp` 和 `mcp-types` 均为 2.4.1。后端环境没有安装 MCP。另在不含终端应用和 ThetaData 包的环境执行 `python -m pip install ./mcp_server`，成功发现 10 个工具。

以下命令从仓库根目录执行。`B` 和 `M` 分别代表纯后端与独立契约测试环境的 Python 绝对路径。安装与测试分开进行。

~~~sh
"$B" -m pip install -r backend/requirements.txt
(cd backend && "$B" -m pytest -q)
"$M" -m pip install -r backend/requirements.txt
"$M" -m pip install -e "./mcp_server[test]"
"$M" -m pip check
"$M" -m pytest -q mcp_server/tests
"$M" mcp_server/smoke.py
ruff check mcp_server backend/tests/test_desktop_discovery.py
git diff --check
"$B" scripts/check_public_files.py
git status --short
~~~

| 检查 | 通过 | 失败 | 跳过 |
|---|---:|---:|---:|
| 完整后端回归，含嵌入式服务启动和清理 | 392 | 0 | 0 |
| MCP 完整套件，含 FastAPI 和 stdio | 153 | 0 | 0 |
| 单独重跑 stdio 脚本，已包含在上一行 | 2 | 0 | 0 |

后端出现 1 条 Starlette 弃用警告，涉及其测试客户端对 `httpx` 的兼容支持。两个环境的 `pip check` 均通过。工作树与临时索引的空白检查、Ruff、原索引与临时索引的公开文件扫描均通过。临时索引基于 HEAD 并包含全部工作树改动，未暂存用户文件。

`python -m quant_terminal_mcp` 使用自动协商的 2026-07-28 协议，`quant-terminal-mcp` 使用兼容握手的 2025-11-25 协议。每次均发现 10 个工具，验证 Schema 和只读注解。服务离线时能列工具，错误输入被拒绝，启动后相同进程恢复，停服后不返回旧数据。两次各解析 19 条 stdout 消息，EOF 退出码均为 0。

**A · DEMO DATA，NVDA，2025-04-01**。下表来自内存合成快照。行权价和报价单位为美元，IV 为本地 BSM 小数。保留后端研究中点的原有精度。

| 方向 | 行权价 | Bid | Ask | Mid | IV | Delta |
|---|---:|---:|---:|---:|---:|---:|
| Put | 170 | 4.92 | 5.17 | 5.04 | 0.449909 | −0.319786 |
| Put | 165 | 3.54 | 3.73 | 3.63 | 0.462819 | −0.245834 |
| Call | 195 | 2.51 | 2.63 | 2.57 | 0.391790 | 0.235081 |
| Call | 190 | 3.85 | 4.05 | 3.95 | 0.402710 | 0.318904 |

年化利率 0.0379，合成远期 178.956796，平价推导 carry 约 0.00008985。两翼都在 Delta 空间插值，目标和有效 Delta 分别为 −0.25 与 +0.25。用未舍入值计算，`100 × (0.4620920597 − 0.3937337030) ≈ 6.8358` 个波动率点。严格看跌价差按独立合约完整买卖中点计算，净支出 546.00 美元，仅供演示。

**B · 隔离合成历史**。2025-05-20 的 IV Rank ≥ 70 筛出 MSFT 和 ORCL。美东 2025-05-21 评估时，MSFT 有当天信用观察，ORCL 缺 CDS，信用状况不可判断。20 个交易日的标的价格回测各有 3 个完成样本，均值均为 18.9%。数据为测试输入，不代表市场表现。未计交易成本、滑点及借券费，未做历史 CDS 联合条件回测。

**C · 隔离合成历史**。期权、信用、估值、CTA、CFTC 分别为 2025-05-20、05-21、05-12、05-20、06-17。流动性缺失，不能判断全面宽松。最新仅期货报告缺 NQ，受影响组别合计和依赖变化量为 null。

## 4. 只读、来源和隐私

适配器限定单一回环地址和工具请求映射。仅严格策略计算用 POST，不发送自定义腿或价格。测试监测 SQL、配置内容、刷新、日历、通知和调度，并在响应内注入敏感标记检查脱敏。观察模式使用 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 属于本地估计。仅 02、03、10 允许明确请求 Demo。缺失值保留 null。

桌面健康就绪后原子写入 `data/quant-terminal-instance.json`，逐次核实随机实例标识，退出只清理自己的记录。端口与文件配置互斥。实例标识只能避免误连。客户端可能把报价和研究参数发往云端，请先核对许可。详见[隐私说明](../SECURITY.md)。

## 5. 验证边界

本地已验证 macOS arm64 的 Python 路径、带空格和中文的工作目录、真实嵌入式 Uvicorn 启停和换端口。Linux、Windows 的 [CI 矩阵](../.github/workflows/ci.yml)已配置，尚未在远端执行。Windows GUI、WebView2、PyInstaller 打包与真实 Codex 账户未实测。旧桌面版缺发现记录时可指定实际端口，缺策略来源证明时需使用新源码。没有连接行情供应商、读取私人历史、变更全局 MCP 配置、推送或发布。未改动前端。
