# 美股跨资产数据看板 · US Cross-Asset Market Monitor for macOS

[安装](#安装和首次使用) · [English](#install-and-run) · [GitHub Actions](#github-actions) · [开发与验收](#build-and-verify) · [Mac MCP](#mac-mcp) · [签名](#developer-id) · [中文验收报告](macos-acceptance.zh-CN.md)

## 安装和首次使用

首页汇总美元流动性、期权波动率、5Y CDS、指数估值与 CTA/CFTC 仓位，可查看各数据源的日期、覆盖率和过期状态。「跨资产对比」提供数据对照、日历与简报。回测和组合风控位于右侧「扩展工具」，策略损益沙盒在期权标的详情中默认折叠。应用文件名和用户目录沿用 `USQuantTerminal`。

支持目标为原生 Apple Silicon arm64。当前构建将最低系统声明为 macOS 15.0，已在 macOS 15.7.5 实测。构建时检查 Mach-O 架构、部署目标和链接依赖。未逐一验证其他系统小版本、Intel 或 Rosetta。源码版本由前后端共同决定，开发任务编号不作为发布版本。

**默认构建仅供测试，未使用 Developer ID 签名，未公证。** 本机生成的副本可启动，下载后的副本可能被 Gatekeeper 拒绝。遇到系统拦截请停止安装，向维护者索取已签名、公证且来源可信的版本。请保留系统安全设置。

1. 从可信构建取得同一批次的 DMG、`SHA256-macos-arm64.txt` 和 `verification-macos-arm64.json`，放在同一文件夹。在该目录执行 `shasum -a 256 -c SHA256-macos-arm64.txt`，确认显示 `OK`。摘要只能核对文件内容，仍需核实来源。
2. 双击 DMG，将 `USQuantTerminal.app` 拖至 `Applications`，推出磁盘映像。打开「应用程序」中的客户端。正常使用无需安装 Python、Node、Homebrew、浏览器或额外运行库。
3. 在「数据总览」点击「体验期权内存 Demo」，或进入「期权波动率」切换「演示」开关，无需凭据。确认出现 **DEMO DATA**，打开 NVDA，在 25 Delta 两翼明细中分别展开来源报价。Demo 在内存中计算，不写入历史行情。数据总览及其他模块首次无数据时显示空状态或 N/A，真实的零值会保留。
4. 使用 ⌘K 搜索、Esc 收起、⌘R 刷新。应用菜单可打开数据或日志文件夹。「编辑」提供剪切、复制、粘贴与全选。「显示」菜单或绿色按钮控制全屏。红色按钮、⌘W 和 ⌘Q 都会关闭单窗口和本机引擎。连续打开同一用户根仅激活已有实例。
5. 点击各页 CSV 或每日数据简报的 Markdown、HTML 链接，选择保存位置。取消不会写入文件，重名时按系统提示确认。HTML 报告保存后可用浏览器打开并打印为 PDF。外部资料链接交给默认浏览器。
6. 在「数据与设置」中点击「测试桌面通知」时才申请系统授权。拒绝后请到「系统设置 → 通知」管理权限。系统接受请求后，专注模式仍可能隐藏横幅。Webhook 单独配置和测试。

## 用户数据、备份和升级

在 Finder 按 ⇧⌘G 输入下表路径。自备凭据放在用户根的 `.env`，变量名参见 [配置说明](installation.md#data-configuration)。进程环境优先于 `.env`，随后是已保存的本地覆盖和随应用发布的默认值。修改 `.env` 后重启。自动启动同步和每日调度默认关闭。手动刷新或主动启用同步才会按原有规则访问数据源。真实期权保留 **THETADATA FREE EOD · 1-DAY DELAYED**，IV 与 Delta 为本地 BSM 模型估计。

| 位置 | 内容及保留规则 |
|---|---|
| `~/Library/Application Support/USQuantTerminal/` | 用户根。完整备份此目录，保护其中的凭据。 |
| `data/options_skew.db` | SQLite、自选分组、研究数据。保留关联 WAL、SHM、归档及修复记录。 |
| `config/` | `thresholds.local.json`、`tickers.local.json`、`ticker_metadata.local.json` 和 `desktop.local.json`。股票池是本地列表，行业和阈值只覆盖已修改项。 |
| `run/` | 私有实例锁与 MCP 发现文件，无需迁移。残留锁文件不代表进程还在运行。 |
| `~/Library/Logs/USQuantTerminal/` | UTF-8 日志，每个文件 2 MiB，最多保留 3 份轮转副本。 |
| `~/Library/Caches/USQuantTerminal/` | 可再获取的供应商缓存。单独备份自定义的数据库或缓存路径。 |

先退出应用，停止其他数据库写入者，备份整个用户根和任何外置数据库，确认备份可用后再替换应用。更新只替换 `.app`。恢复前先备份现状，退出所有写入者，再恢复同一批次的文件，避免把不同年份或版本的 WAL/SHM 混在一起。不会自动合并 Windows、Web 和 Mac 数据。旧版库先在副本上执行 [升级检查](api.md#upgrading-a-local-database)，例如在 `backend` 目录运行 `python -m app.scripts.upgrade_integrity --db "$DB_COPY" --dry-run`。确认备份后按维护文档选择是否对副本应用升级。

卸载时把应用移到废纸篓即可保留历史。只有确认不再需要数据且已备份时，才单独移除上表目录。应用内更改语言或主题会原子写入用户配置。新窗口从配置恢复，即使端口改变也一样。没有配置时继承当前 WebKit 存储中的合法偏好，否则使用页面默认值。写入失败时提示用户，旧文件保留。自选股从 SQLite 恢复，股票池和自选分组互相独立。

## Install and run

**Overview** brings together US liquidity, options volatility, 5Y CDS, valuations and CTA/CFTC positions. Check dates and coverage there. **Cross-Asset** contains comparisons, the calendar and data health. Expand **Extended Tools** for backtests and portfolio risk. Expand **Strategy Sandbox** inside an Options symbol’s detail drawer. The app filename and data directories retain `USQuantTerminal`.

This build targets native arm64 on Apple Silicon. The declared minimum is macOS 15.0. Local validation used macOS 15.7.5. Intel, universal2 and other OS versions remain unverified. Developer builds use an ad-hoc signature without Developer ID or notarization. A downloaded copy can be blocked by Gatekeeper. If blocked, request a trusted notarized build and leave the system protections in place.

1. Verify the build source. In the extracted artifact folder run `shasum -a 256 -c SHA256-macos-arm64.txt`. Open the verified DMG, drag the app to Applications, eject the image and launch from Applications. The app contains its own Python runtime and static frontend.
2. Select **EN → Overview → Try in-memory options demo**. Check **DEMO DATA**, open **NVDA** and expand **View Bracketing Quotes** on both wings. Other modules require their own data. **THETADATA FREE EOD · 1-DAY DELAYED** applies to observed option quotes. IV and Delta are local BSM estimates. Keep automatic updates disabled for offline use.
3. ⌘K searches, Esc dismisses, ⌘R refreshes. Use the native Edit and View menus. Closing the window, ⌘W and ⌘Q exit the engine. Save CSV, Markdown and HTML through the system panel. Open saved HTML in a browser to print. Use **Test desktop notification** to request access. Manage denials in System Settings → Notifications. Webhooks are independent.
4. Use the application menu to open Data or Logs. Use Finder → Go to Folder to open `~/Library/Application Support/USQuantTerminal/`. Place a private `.env` here. Process variables override dotenv values, then saved overrides, then bundled defaults. Settings and sectors live in `config/`. The desktop saves theme and language there across port changes. SQLite in `data/` stores watchlists and research history. WebKit storage is ephemeral.
5. Stop all writers and back up the entire user root and any custom database before upgrading. Include SQLite sidecars and archives. Replace only the app. Restore a coherent backup while the app is closed. Check [legacy upgrades](api.md#upgrading-a-local-database) on a copy first. Removing the app leaves history intact. Remove the user root separately only after backing it up. Logs and rebuildable caches are under `~/Library/Logs/USQuantTerminal/` and `~/Library/Caches/USQuantTerminal/`.

## GitHub Actions

也可在推送到 `main` 的最后一条提交消息中显式加入 `[build desktop]`。这样同一个提交会构建 macOS 和 Windows 测试包，普通推送跳过这两项打包任务。推送无法触发 Windows Release。

To build both desktop test packages from the same revision, include `[build desktop]` in the head commit message pushed to `main`. Other pushes skip both packaging jobs. Publishing a Windows Release requires a separate manual run with the publish option selected.

工作流合入默认分支后，即使只有 Windows 电脑也可在 GitHub 选择 **Actions → macOS desktop → Run workflow**，选择含这些改动的分支再运行。成功后在该次运行的 **Artifacts** 下载版本化的 `USQuantTerminal-v<version>-macos-arm64` 并完整解压。核对报告中的 commit、版本、`headless.ok`、`window.gui`、`signature` 和 `notarization`。无可用图形会话时 GUI 独立标为 `not_run`，需要在有登录会话的 Mac 复测。真机运行失败会阻止上传。工作流不会创建 Release。

Once the [workflow](../.github/workflows/macos.yml) is on the default branch, pick **Actions → macOS desktop → Run workflow**, choose the branch and run. Download and extract the versioned artifact. GitHub lists [macos-15 as an arm64 runner](https://docs.github.com/en/actions/reference/runners/github-hosted-runners). Check the commit and results in the JSON report. A missing GUI session is reported separately. An available GUI must pass. The job needs no signing secrets and uploads only the DMG, SHA-256 file and sanitized report. The workflow does not publish a release. On Windows, run the following in the extracted folder.

~~~powershell
$expected = ((Get-Content -LiteralPath SHA256-macos-arm64.txt -Raw) -split '\s+')[0]
$file = Get-Item -Path .\USQuantTerminal-v*-macos-arm64.dmg
if ((Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash -ne $expected) { throw 'Checksum mismatch' }
~~~

## Build and verify

开发需原生 CPython 3.13、Node 22、npm 和 Xcode Command Line Tools。先确认终端未通过 Rosetta 运行。使用干净 Git 工作树，保留本地配置在用户目录。下列命令从仓库根目录执行。普通构建会在专用 staging 中执行一次静态导出，源码调试需另行导出到 `frontend/out`。

Use native CPython 3.13, Node 22, npm and Xcode Command Line Tools. Start at the repository root with an arm64 shell. Build inputs include the checked-in manifests, icon, license and six public defaults. The build exports once in a separate staging directory without reading local Next dotenv files. The macOS dependency constraints are in [requirements-desktop-macos.txt](../backend/requirements-desktop-macos.txt).

~~~sh
uname -m
python3.13 -m venv .venv-mac
source .venv-mac/bin/activate
python -m pip install -r backend/requirements-desktop-macos.txt
python -m pip check
npm ci --prefix frontend --no-fund --no-audit
python scripts/check_public_files.py
(cd backend && python -m pytest -q)
npm run test:review --prefix frontend
python build_macos.py --arch arm64 --dmg
(cd dist/macos && shasum -a 256 -c SHA256-macos-arm64.txt)
~~~

源码调试与安装后复测可使用以下命令。Smoke 自动创建临时根，会忽略继承的账户、数据库、同步和通知设置。正常调试可显式指定 `APP_ROOT_DIR` 隔离用户目录。可用 `FRONTEND_DIST_DIR` 指向受信任的静态导出。切勿将其指向第三方内容。额外的 `check_macos_controls.py` 仅在登录后的图形会话运行。它会短暂打开窗口并切换全屏，在独立的临时数据库内使用标明为合成测试的流动性数据。

For source debugging, export locally first. `APP_ROOT_DIR` redirects the entire user state including logs, discovery and caches. An explicit `DATABASE_URL` or provider cache override still wins. The smoke switches always use new private scratch space, independently of those overrides. Use a trusted local export only. The additional Cocoa controls test requires an active desktop session. It opens temporary windows and toggles full screen and uses a temporary database with synthetic liquidity fixtures.

~~~sh
NEXT_OUTPUT_EXPORT=true npm run build --prefix frontend
python scripts/check_macos_controls.py
TEST_ROOT="$(mktemp -d)"
APP_ROOT_DIR="$TEST_ROOT" AUTO_SYNC_ENABLED=false AUTO_SYNC_ON_OPEN=false python desktop_app.py --debug
APP="$PWD/dist/macos/USQuantTerminal.app"
EXE="$APP/Contents/MacOS/USQuantTerminal"
codesign --verify --deep --strict --verbose=2 "$APP"
plutil -lint "$APP/Contents/Info.plist"
lipo -archs "$EXE"
hdiutil verify dist/macos/*.dmg
"$EXE" --smoke-test --smoke-test-out "$TEST_ROOT/headless.json"
"$EXE" --ui-smoke-test --smoke-test-out "$TEST_ROOT/window.json"
~~~

`build_macos.py --dmg` 自动只读挂载、检查、复制到仓库外中文空格路径、卸载、运行冻结版并复验签名。需要单独复查同一份开发镜像时，可运行以下命令。它会在图形会话中打开并关闭临时窗口。

The installer verifier tests the detached copy, including launch through LaunchServices when a graphical session is available. To verify an existing development image again, use the same source revision and run the following.

~~~sh
python - <<'PY'
import build_macos as b
from scripts.verify_macos import verify
dmg = b.DEST / f"USQuantTerminal-v{b.version()}-macos-arm64.dmg"
b.command("hdiutil", "verify", dmg, timeout=300)
print(verify(b.DEST / "USQuantTerminal.app", dmg, b.version(), False))
PY
~~~

**排障 · Troubleshooting** — 若启动失败，先检查磁盘空间、用户目录权限和日志。备份损坏的 `*.local.json` 后移到其他目录，再检查默认配置。不要直接删除 SQLite。启动端口会从 18420–18430 或系统分配端口中选择，无需结束其他程序。If the frontend is missing, repeat the static export for source mode or reinstall a clean bundle. For a broken override, preserve a backup and move only that file aside. For database errors stop all writers and inspect a copy. The app only listens on loopback.

## Mac MCP

MCP 独立安装，不在应用包中。先打开桌面客户端，再按 [MCP 说明](mcp.md)安装适配器并配置 stdio 客户端。取消 `UQT_MCP_PORT`，只配置发现文件。使用解析后的绝对路径，不在 TOML 中直接写 `~`。自定义用户根时相应替换。

Open the desktop app first. Install the adapter separately. Set only the discovery variable in the client environment, using a physical absolute path. The file disappears on quit. Retry after the app restarts, even if its port changed.

~~~sh
python3.13 -m venv mcp_server/.venv
mcp_server/.venv/bin/python -m pip install ./mcp_server
DISCOVERY="$HOME/Library/Application Support/USQuantTerminal/run/quant-terminal-instance.json"
codex mcp add quant_terminal --env "UQT_MCP_DISCOVERY_FILE=$DISCOVERY" -- "$PWD/mcp_server/.venv/bin/python" -m quant_terminal_mcp
~~~

## Developer ID

仅限获得授权的维护者。正式流程会向 Apple 提交应用归档和镜像。请预先通过受信任的本地工具在钥匙串中配置 Developer ID Application 身份和 notarytool 配置描述文件。变量只填写身份名与描述文件名，禁止写入私钥、账户密码或仓库 secrets。以下命令只有显式调用时才执行。失败会停止，不会降级为开发版。

Only authorized maintainers should run this path. It submits binaries to Apple. Configure the signing identity and a notarytool Keychain profile locally before opting in. Use names only, never embed passwords or keys. No additional entitlements are requested. [PyInstaller signs nested binaries](https://pyinstaller.org/en/stable/feature-notes.html) with Hardened Runtime and timestamp before signing the app. The build checks the signature, sends a link-preserving app ZIP to [Apple's notary service](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution), requires Accepted, staples and validates the app, then signs, notarizes and staples the DMG. It assesses both containers with Gatekeeper and calculates the final checksum after stapling. A failure aborts the build.

~~~sh
UQT_DEVELOPER_ID='Developer ID Application: <ORGANIZATION> (<TEAM_ID>)' \
UQT_NOTARY_PROFILE='<LOCAL_KEYCHAIN_PROFILE>' \
python build_macos.py --arch arm64 --dmg --official
~~~

[pywebview API](https://pywebview.flowrl.com/api/) · [Apple notification authorization](https://developer.apple.com/documentation/usernotifications/asking-permission-to-use-notifications) · [Mac distribution](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution)
