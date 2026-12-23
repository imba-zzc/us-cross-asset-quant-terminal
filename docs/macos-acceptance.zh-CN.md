# macOS 桌面客户端本机验收报告

**验收结论**　Apple Silicon arm64 开发版已实际生成，可从 DMG 复制安装。在 macOS 15.7.5 上，推出镜像后通过 LaunchServices 打开复制件，真实 Cocoa/WKWebView 窗口完成了 Demo、NVDA 双翼证据、导出和退出测试。无窗口 30 项、窗口 28 项全部通过。重启时更换端口、替换应用副本并清理缓存后，研究数据目录和用户配置仍可用。

**正式分发检查失败**　应用为 ad-hoc 签名，`codesign` 完整性验证通过。最终应用的 `spctl --assess --type execute --verbose=2` 返回 `rejected`，退出码 3。未使用 Developer ID，未对应用或镜像向 Apple 提交公证，也未装订票据。JSON 顶层 `ok` 表示开发包验收通过。下载后的包可能被 Gatekeeper 拦截，遇到拦截请停止安装并索取可信的签名公证版。没有修改系统保护、钥匙串、隔离属性或签名身份。

## 产物与版本

以下文件位于工作树的 `dist/macos/`，按项目规则忽略，未上传。

| 文件 | 大小 | 核验结果 |
|---|---:|---|
| `USQuantTerminal-v0.2.0-macos-arm64.dmg` | 119,747,272 字节，114.20 MiB | 压缩 UDZO，`hdiutil verify` 通过，含应用与指向 `/Applications` 的拖放链接 |
| `USQuantTerminal.app` | 296,637,837 字节，282.90 MiB | 963 个常规文件的逻辑大小，不重复计算符号链接。主程序为 arm64 |
| `SHA256-macos-arm64.txt` | 105 字节 | 仅摘要和相对文件名，`shasum -a 256 -c` 通过 |
| `verification-macos-arm64.json` | 7,758 字节 | 冻结版分项结果、架构、基础提交、工作树状态、签名状态和镜像摘要 |

最终 DMG 的 SHA-256 为 `66a7072d891559181957b102f364e626c0056fd79cf61f348a2a9252504bcdde`。另用 Python 对镜像计算摘要，与 JSON 一致。后续独立构建请使用该次构建自己的校验文件。

- 2026-12-23 本机验收。分支 `main`，基础提交 `2f931434eed2557d4b96d8871d60d5a6771b3e8d`，上两次提交为 `4aa0be8`、`e766634`。JSON 明示 `working_tree=modified`，单独检出基础提交无法还原本次客户端。
- 先读项目 `AGENTS.md`、贡献与安全指南、双语 README、安装和架构文档。根目录未找到同名任务书，使用随请求提供的 Downloads 副本全文。任务编号 v0.4.0 是规划名。前端、后端、应用 Info.plist 均为 **0.2.0**，Bundle ID 为 `io.github.imba-zzc.USQuantTerminal`。
- 原工作树已有 MCP 适配器、发现协议和相关 API、分析、测试、CI、文档修改，已保留。在既有桌面入口、API 和文档上做了增量整合。未暂存、提交、推送、打标签、触发远程构建或发布。
- 主机为 macOS 15.7.5 (24G624) arm64。最低声明 15.0，依据构建系统大版本及随包原生库部署目标检查。没有在 15.0 或其他小版本逐一运行。未生成 Intel 或 universal2 包。
- 独立环境使用 CPython 3.13.18、Node 22.24.0、npm 10.9.11、Next.js 14.2.35、PyInstaller 6.22.3、pywebview 6.2.1、PyObjC 13.1。原生科学计算和供应商版本见 [Mac 约束文件](../backend/requirements-desktop-macos.txt)。MCP 测试在另一独立 Python 环境运行。

## 实现边界与关键文件

| 入口 | 本次交付 |
|---|---|
| [desktop_app.py](../desktop_app.py)、[desktop/windows.py](../desktop/windows.py)、[app_launcher.pyw](../app_launcher.pyw) | 共用一份 FastAPI、Uvicorn、SQLite 和桌面发现协议。先绑定 127.0.0.1，再把同一 socket 交给 Uvicorn。核对本实例 ID、版本和首页后载入。Windows 保留 WebView2、Mutex、CLR、标题栏、浏览器回退和原构建入口。 |
| [desktop/macos.py](../desktop/macos.py)、[paths.py](../desktop/paths.py)、[preferences.py](../desktop/preferences.py)、[exports.py](../desktop/exports.py) | 主线程 Cocoa、WKWebView、标题栏、应用和编辑菜单、单实例、固定目录及系统保存面板。只允许本实例研究页面和限定的导出参数。WebKit 临时存储，原生偏好消息只接受主页面的语言及主题枚举。没有通用文件或执行桥。 |
| [config.py](../backend/app/config.py)、[本地写入](../backend/app/local_files.py)、[设置 API](../backend/app/api/config.py)、[股票池 API](../backend/app/api/ticker.py)、[main.py](../backend/app/main.py) | Mac 区分只读默认值和可写覆盖。私有文件原子替换，损坏文件保留。单实例锁在配置及数据库导入前取得，退出时关闭发现记录、调度器、数据库池、socket 和锁。 |
| [通知分发](../backend/app/services/notification_service.py)、[原生通知](../backend/app/services/desktop_notifications.py)、[测试接口](../backend/app/api/analytics.py) | 保留 Windows Toast。Mac 使用 UserNotifications，主动测试时才可请求授权。自动通知不弹授权，桌面测试不会连带发送 Webhook。 |
| [前端组件](../frontend/src/components/)、[样式](../frontend/src/app/globals.css) | 复用六个页面，调整语言、主题、⌘K、输入法组合键、平台提示、小窗口滚动及可检验的 Demo 和详情标记。普通浏览器没有 Mac 原生能力标记。 |
| [build_macos.py](../build_macos.py)、[macos.spec](../scripts/macos.spec)、[工作流](../.github/workflows/macos.yml) | 复用原有版本和六份公开配置白名单。隔离静态导出，转换原 ICO 为多尺寸 ICNS，按 arm64 冻结，核验 Mach-O、签名和镜像。正式签名与公证是显式可选路径。原 Windows 构建脚本及工作流未替换。 |
| [安装验证](../scripts/verify_macos.py)、[重启验证](../scripts/macos_restart.py)、[无窗口探测](../desktop/smoke.py)、[窗口探测](../desktop/ui_smoke.py)、[原生控件测试](../scripts/check_macos_controls.py)、[单元测试](../backend/tests/test_macos_desktop.py) | 测试使用临时根和离线数据，失败返回非零。独立检查 GUI、退出、换端口、MCP 重连、私有内容和资源完整性。 |

本次桌面开发没有修改定价、年化、隐含波动率求解、Delta、偏度、百分位并列排名、回测收益、估值历史口径或供应商策略。Demo 明示 `DEMO DATA`，不会补写真实行情库。真实 ThetaData Free 仍标为 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 是本地 BSM 模型估计。保留 N/A 和真实 0 的区别。未请求付费接口或真实账户行情。

## 实测证据

下表的测试次数来自最后一次对应运行。单独复跑的子集不重复计入总数。

| 范围 | 最后结果 | 命令与证据 |
|---|---|---|
| 基线与后端 | **通过** 437 项，0 失败，0 跳过 | 基线 392 项。执行 `(cd backend && python -m pytest -q)`。新文件单独执行 `python -m pytest -q tests/test_macos_desktop.py` 通过 45 项，已含在 437 项中。 |
| 已有 MCP | **通过** 153 项，0 失败，0 跳过 | MCP 测试环境执行 `python -m pytest -q mcp_server/tests`，含 SDK stdio 和 FastAPI 集成。独立验证冻结程序的发现、断开、换端口和重连。 |
| 前端 | **通过** 6 项，0 失败，0 跳过 | 在 `frontend` 执行 `npm ci --no-fund --no-audit`、`npm run test:review`、`npm run build`、`NEXT_OUTPUT_EXPORT=true npm run build`。普通和静态构建各完成 9/9 个静态条目，六个业务页面均在。 |
| 依赖和工作流 | **通过** 本机检查 | `python -m pip check`、MCP 环境 `uv pip check`、`actionlint .github/workflows/macos.yml`、新增 Python 代码 `ruff check --select F,E9` 通过。固定 Actions 引用已核对。远程 job 未运行。 |
| Apple Silicon 构建 | **通过** | `python build_macos.py --arch arm64 --dmg` 完整重建。检查 228 个 Mach-O 文件的架构、链接依赖、最低系统要求和包内符号链接。共六份公开配置，逐份与 Git 的公开版本比对。 |
| 签名和安装 | **通过** 开发包完整性 | `plutil -lint`、`lipo -archs`、`codesign --verify --deep --strict --verbose=2`、`codesign -dv --verbose=4`、`hdiutil verify` 通过。只读挂载后用 ditto 复制到仓库外含中文和空格的临时目录，卸载后运行。运行前后复核签名及 CodeResources 摘要。 |
| 冻结程序 | **通过** 30/30 | 直接执行复制件的 `Contents/MacOS/USQuantTerminal --smoke-test --smoke-test-out …`，另查 18 份静态资源及 MIME、7 种导出。另从确认只读的挂载卷再跑 30/30，卸载成功。 |
| 窗口 | **通过** 28/28 | LaunchServices 以 `open -n -W` 启动复制件的 `--ui-smoke-test`，报告含 `frozen=true`、`gui=passed`、`stage=quit` 和 `cleanup=passed`。通过 AppKit 解码 16 至 1024 像素的图标，NSWorkspace 能取到有效图标，版本元数据为 0.2.0。 |
| 额外 Cocoa 窗口 | **通过** 4/4 | 源码静态导出后执行 `python scripts/check_macos_controls.py`。覆盖启动时红色关闭按钮、合成图表与 ⌘R/⌘Q、中文搜索和 ⌘W、换端口恢复与全屏进出。 |
| 公开文件和隐私 | **通过** | `python scripts/check_public_files.py` 检查索引 279 项。另用相同 `problems` 检查已跟踪及非忽略新增文件 324 项，含本报告。对打包输入、应用、挂载件和复制件执行独立检查。未检出私有配置、运行库数据、日志、发现记录、密钥或私人证书。CA 仅允许 certifi 和 gRPC 的公共信任库。 |
| 工作树 | **通过** | `git diff --check` 无错误，`git status --short` 已复核，`git diff --cached --stat` 无输出。 |
| 正式分发 | **失败** | `spctl --assess --type execute --verbose=2 USQuantTerminal.app` 实际返回 `rejected`，退出码 3。正式签名、公证与票据验证均未运行。 |
| Windows、Linux、GitHub 托管运行 | **未运行** | 本机无相应的运行系统和可用的本地 Linux 容器服务，未推送工作树。Windows 的 25 项原探测集合、报告字段、Toast 分发做了替身回归。没有声称运行 EXE、WebView2 或 Ubuntu job。 |

### 行情、图表和保存

- 冻结程序加载了 PyObjC、WebKit、UserNotifications、ThetaClient 以及 SciPy、NumPy、Pandas、Polars、gRPC、zstandard、certifi、tzdata。验证 ThetaClient 与现有适配器所引用的类一致。既有离线合成响应测试随套件运行，未连接真实供应商。
- 固定 Demo 日期为 2025-04-01，NVDA 到期日为 2025-04-30。合成输入下 Put 25Δ IV 为 0.4620920597，Call 25Δ IV 为 0.3937337030。按后端精度计算 `100 × (Put IV − Call IV)` 得 **6.8358 个波动率点**。分别检查两翼目标 Delta、来源合约的行权价、bid、mid、ask、IV、Delta 及区间，仪表盘与详情一致。窗口按页面实际日期重查 API，逐项比对两翼展开后的四条报价、IV 和偏度显示。以上数字仅用于 Demo 验证。
- 核对空库估值两种模式、三支柱、持仓及历史日期语义。启动同步和调度均关闭，Demo 后已存行情日期仍为 0。两个冻结 smoke 的 Python 外部 socket 连接尝试均为 0。该计数不涵盖整个操作系统或独立 WebKit 进程的流量。
- 真实窗口验证六页直达、站内跳转和返回、React 搜索、组合输入期间忽略 Enter、Esc、双语、明暗、自选股和有尺寸的 NVDA 仪表。另在 980×670 窗口使用独立临时 SQLite 和标为合成测试的样本，核对流动性 12 个核心指标可用、Recharts 曲线宽度、切换「货币市场管道」和刷新。没有向用户数据库写测试数据。
- 对期权、CDS、流动性、估值、持仓实际触发 CSV 链接，另测中文 Markdown 和通过 `window.open` 生成的 HTML。原生 NSSavePanel 的确认由自动化在专属临时路径完成，取消不落盘。检查非空内容、格式和期权 NVDA，拒绝重定向、错误页、超限响应及非法参数。没有代用户选择个人保存路径。
- 原生通知的未询问、允许、拒绝、暂时授权、不可用和提交失败用注入替身验证。桌面测试不触发 Webhook。按任务要求未发送真实通知或更改用户授权。

### 持久化与故障恢复

1. 正常用户根为 `~/Library/Application Support/USQuantTerminal/`，含 `data/options_skew.db`、`config/`、`run/` 与可选的 `.env`。日志和可重建缓存分属 `~/Library/Logs/USQuantTerminal/` 和 `~/Library/Caches/USQuantTerminal/`。环境变量优先于用户 dotenv，其后为本地设置与只读默认值。显式临时根将日志、缓存和锁一并隔离。
2. 使用隔离根启动冻结副本，直接再启一个进程，原实例记录保持不变。保存 NVDA 自选组、行业和测试阈值，退出后占住原端口，清除临时缓存，切换至同版本另一安装副本重启。核对端口和实例均改变，自选组、配置及预置偏好保持。源码窗口另由 UI 写入英文与浅色，再跨进程、跨端口核对页面 DOM。两套不同公开默认值的单测验证未覆盖字段随版本更新，原用户文件字节不变。尚无两个正式发布的 Mac 版本可作真实跨版本迁移。
3. 发现文件位于 `run/quant-terminal-instance.json`。单个 MCP 客户端在两次启动都读到 NVDA Demo，退出后收到 `INSTANCE_EXPIRED`。第二次请求 Demo 刷新后立即退出，检查端口不再监听，发现文件清除，锁可重新取得。最终没有残留测试应用进程或安装镜像挂载。
4. 覆盖无前端、端口冲突、错误健康实例、启动超时、启动中关闭、不可写目录、无效配置和原子替换失败。曾发现 ⌘W 未作用于主窗口，已明确指定 Cocoa 菜单目标，复测通过并重新打包。锁屏测试环境无法保证全局按键焦点，全选改为向本窗口真实 WKWebView 响应者发出 `selectAll:` 并检查中文选区。剪切、复制和粘贴已核对菜单及响应者能力，未读取或替换系统剪贴板。
5. 退出所有写入者后备份整个用户根及任何外置数据库，包括关联 WAL、SHM 和不可再生归档。升级仅替换应用。卸载应用默认保留数据。不自动合并其他平台库，旧版先在副本运行 [升级检查](api.md#upgrading-a-local-database)。

## 最短复验和未运行范围

**Windows 维护者**　工作流合入默认分支后打开 GitHub **Actions → macOS desktop → Run workflow**，选择含客户端的分支。工作流使用 [GitHub 的 macos-15 arm64 运行器](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)、只读仓库权限和固定 SHA。成功后从对应运行的 Artifacts 下载并解压 `USQuantTerminal-v<版本>-macos-arm64`。校对 commit、摘要、`headless.ok`、`window.gui`、`signature` 和 `notarization`。若无图形会话，GUI 单独记为 `not_run`。有会话时渲染失败将阻止上传。PowerShell 校验命令见 [双语操作指南](macos.md#github-actions)。

**Mac 用户**　在产物目录执行 `shasum -a 256 -c SHA256-macos-arm64.txt`，确认来源可信并显示 OK。系统允许时打开 DMG，将应用拖到 Applications，推出映像，从「应用程序」启动。选择「加载演示数据」后查找 NVDA，展开 25Δ Put 和 Call 两翼。无需安装 Python 或 Node。此开发包的 Gatekeeper 结论见报告开头。

**开发者**　从仓库根目录使用 [Mac 开发指南](macos.md#build-and-verify) 中的隔离依赖。完整重验下一条命令为 `python build_macos.py --arch arm64 --dmg`。已有镜像可用指南中的只读挂载脚本直接复验。准备好 `frontend/out` 后可独立执行 `python scripts/check_macos_controls.py`。

**保留事项**

- 没有测试日常个人目录、生产数据、真实供应商、外部浏览器打开真实网址、通知授权弹窗或实际横幅。真实中文输入法选词、系统剪贴板内容往返、同名覆盖确认、人工点击 About、Dock 外观、多显示器及不同 Retina 硬件仍需人工确认。未对每个研究模块分别建立有数据的 GUI 样本。
- 未执行 Windows 的 `python build_desktop.py --no-shortcuts` 和解压后 EXE smoke，未运行原生 Linux 测试或远程 Actions。未做正式 Developer ID、Apple 公证、真实网络下载后的安装验收。正式路径仅验证参数、调用次序以及拒绝时停止，操作须由获授权的维护者发起。
- 后端有 1 条 Starlette TestClient 对 httpx 的弃用提示，npm 提示项目现用 Recharts 2.15.4 已弃用。PyInstaller 提示未找到部分可选数据库驱动、Windows 系统库和 SciPy 私有模块。SQLite、冻结版求解器导入和实际 Demo 路径均已通过。未为消除提示升级既有计算库方法或更换图表库。
- Cocoa 适配依赖固定版本 pywebview 的内部委托和 WebKit 配置。升级该依赖后应复跑签名、窗口、导出和单实例验收。签名和公证操作说明见 [正式分发指南](macos.md#developer-id)。
