# US Quant Terminal 双平台构建与 MCP 验收报告

2026-12-23 · 应用版本 0.2.0 · [main 上的验收提交 576af60](https://github.com/imba-zzc/us-cross-asset-quant-terminal/commit/576af60d95bcc1ba92e279d77e876b1ce4e575b2)

**结论**　同一提交的常规 CI、macOS desktop、Windows desktop 全部成功。已从两次运行下载产物，分别核验 GitHub 外层归档与实际安装文件的 SHA-256。Windows 的发布任务为 `skipped`。未创建 Release 或新标签。原有 v0.2.0 标签仍指向早期版本，使用下表本次构建产物。

**分发限制**　这是开发测试包。macOS 应用采用 ad-hoc 签名，未经 Developer ID 签名或 Apple 公证。本机对本次 GitHub DMG 中应用执行 Gatekeeper 评估，得到 `rejected`，退出码 3。代码签名完整性通过，正式分发评估未通过。如系统拦截，请保留安全设置并使用将来的可信签名公证版本。Windows 交付为未签名的 x64 便携包，依赖系统 WebView2。

## 下载与使用

| 平台 | GitHub Actions 产物 | 解压后的安装文件 | 内层文件大小 |
|---|---|---|---:|
| Apple Silicon arm64 | [下载 Mac 归档](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265497/artifacts/17653428768) | `USQuantTerminal-v0.2.0-macos-arm64.dmg` | 120,114,935 字节 |
| Windows x64 | [下载 Windows 归档](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265475/artifacts/17654148858) | `USQuantTerminal-v0.2.0-windows-x64.zip` | 140,148,186 字节 |

GitHub 下载需登录有仓库读取权限的账户。GitHub 显示两份归档均计划于 2027-03-23 10:47:52 UTC 到期，届时可保留本地副本或重新构建。下载的外层 ZIP 解压一次后，才是下列摘要对应的文件。

| 内层文件 | SHA-256 |
|---|---|
| macOS DMG | `bb52c2bf8988e2fda73b919c4fd5c13887d859757a0710205d67fc2b6508e274` |
| Windows ZIP | `c4723c367045a58278e41e128e778f83d4dff637c69e264f1b4fbbe192c19a86` |

- Mac 文件夹中执行 `shasum -a 256 -c SHA256-macos-arm64.txt`。系统允许时打开镜像，拖入「应用程序」，推出镜像后启动。详见[安装、备份、升级和 MCP 指南](https://github.com/imba-zzc/us-cross-asset-quant-terminal/blob/576af60d95bcc1ba92e279d77e876b1ce4e575b2/docs/macos.md)。Mac 归档内的 `verification-macos-arm64.json` 记录了具体检查和构建环境。
- Windows 使用 PowerShell 执行 `Get-FileHash .\USQuantTerminal-v0.2.0-windows-x64.zip -Algorithm SHA256`，对照 归档内的 `SHA256.txt`。完整解开内层 ZIP，进入 USQuantTerminal 文件夹运行 USQuantTerminal.exe。更新现有便携目录前先退出并备份数据和本地配置。
- 无账户可选择「加载演示数据」，检查 DEMO DATA，打开 NVDA，展开两翼报价。真实行情保留 THETADATA FREE EOD · 1-DAY DELAYED 标记，IV 和 Delta 是本地模型估计。MCP 适配器[单独安装](https://github.com/imba-zzc/us-cross-asset-quant-terminal/blob/576af60d95bcc1ba92e279d77e876b1ce4e575b2/docs/mcp.md)。

## 提交及故障修复

| 提交 | 内容 | 结果 |
|---|---|---|
| [b057615](https://github.com/imba-zzc/us-cross-asset-quant-terminal/commit/b05761529882cfcfd4d6b968ef6f96cf79c04836) | 只读 MCP 的 10 个工具、接口证据、实例发现、跨平台测试及文档 | 独立快照本地后端 392 项、MCP 153 项通过。[首轮 CI](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51295738884) 中 Windows MCP 有 2 项失败，其余任务通过。 |
| [78e828a](https://github.com/imba-zzc/us-cross-asset-quant-terminal/commit/78e828ac208529136786772536f900d4e819baac) | 从当前 Python 的 scripts 目录定位 Windows 控制台入口。把尚未建立连接的超时归入 BACKEND_UNAVAILABLE，保留读取超时 TIMEOUT，并新增回归测试。 | [修复后的 CI](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313212874) 全部通过。两种 stdio 入口均保留。 |
| [576af60](https://github.com/imba-zzc/us-cross-asset-quant-terminal/commit/576af60d95bcc1ba92e279d77e876b1ce4e575b2) | Apple Silicon 桌面、持久化、构建与安装验证、双语文档、双平台触发方式 | [完整 CI](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265518)、[Mac 构建](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265497)、[Windows 构建](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265475) 全部通过。 |

保留手动运行入口。推送至 main 时，只有末条提交消息带 `[build desktop]` 才会执行两个桌面打包任务。本次采用这一方式使两个安装包精确对应同一提交。Windows 发布另需从 main 手动发起并主动勾选 publish。Mac 工作流没有发布步骤。

## 构建提交 576af60 的实测证据

| 环境和任务 | 结果 |
|---|---|
| [Ubuntu 后端](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265518/job/158517641823) | 437 项通过，1 条 Starlette 测试客户端弃用提示。公开文件检查 324 项通过。 |
| [Ubuntu 前端](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265518/job/158517642362) | Next.js 普通构建及静态导出均成功，分别生成 9/9 个静态条目。 |
| [Ubuntu MCP](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265518/job/158517642271) 和 [Windows MCP](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265518/job/158517642265) | 各通过 154 项 MCP 测试及另行运行的 1 项桌面发现测试。 |
| [macOS 15.8.3 arm64](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265497/job/158517641570) | Python 3.13.17、Node 22.24.0，后端 437 项和前端 6 项通过。核验 233 个原生文件，DMG 挂载及复制通过。 |
| Mac 冻结副本和窗口 | 30 项无窗口探测、18 份静态资源、7 项导出、28 项 WKWebView 检查通过。LaunchServices 实际打开复制件，完成 Demo 与 NVDA 证据交互。单实例、换端口、持久化、MCP 重连及请求刷新后退出均通过。两类 smoke 的 Python 外部连接尝试均为 0。 |
| [Windows x64](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265475/job/158517641678) | 后端 436 项通过，1 项平台限定跳过，1 条弃用提示。跳过项为仅 POSIX 可用的 flock 锁测试。解压后实际启动 EXE，无窗口探测通过 WebView 依赖及 25 项本地页面和 API 检查。[Release 任务](https://github.com/imba-zzc/us-cross-asset-quant-terminal/actions/runs/51313265475/job/158520958254) 已跳过。 |

上述测试在各自环境独立运行，不累计重复项。首轮 Windows 的历史失败保留在 GitHub，后续修复和最终提交都已通过。未实测 Windows 原生窗口手动交互、真实行情账户、真实通知投递或正式签名公证。持久化验证使用隔离目录和同版本安装副本，未在个人库上做迁移。前期[本机 Mac 报告](https://github.com/imba-zzc/us-cross-asset-quant-terminal/blob/576af60d95bcc1ba92e279d77e876b1ce4e575b2/docs/macos-acceptance.zh-CN.md)记录的是另一次本地构建，摘要与本次云端包不同。

## 下载后独立复核

- 两个 GitHub 归档的元数据均指向 `576af60d95bcc1ba92e279d77e876b1ce4e575b2`。远端代码树与每次已验证的本地 Git 索引逐一匹配，最终工作树干净。Mac JSON 内的 commit 及 `working_tree=clean` 均已核对。
- macOS 外层归档共 120,123,271 字节，SHA-256 为 `3e518edc380216ce1cec6867c7cbab11f419eb51160818db16fa39f3c39c3331`。本机执行 `hdiutil verify`、只读挂载、`codesign --verify --deep --strict`、包资源、原生架构及依赖检查通过，已卸载。Gatekeeper 结果见开头。
- Windows 外层归档共 139,731,262 字节，SHA-256 为 `f1eeda5a303f00f34eb9f5afc5a7c80691eab5fb0d5fb09a1a84d79759309260`。本地验证内层 ZIP 的 1,138 个条目、CRC、路径、私有文件名和主程序 PE x64 架构通过。EXE 运行结果来自 Windows 托管运行器。
