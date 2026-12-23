# Privacy and security

This is a single-user local tool. Its API has no authentication and includes endpoints that can update configuration, fetch data or dispatch notifications. Keep both servers on loopback. Avoid exposing the API through a public tunnel or shared reverse proxy.

## Local data

| Location | Contents |
|---|---|
| `.env` and `backend/.env` | Personal provider credentials, optional integrations and configuration |
| `config/*.local.json` | Saved preferences, custom ticker lists, sector changes and a webhook if entered in Settings |
| `data/` | SQLite, watchlists, portfolios, annotations, caches, repair journals and browser state |
| `logs/`, `build/`, `dist/` | Diagnostics, local paths, packaged files and possible runtime state |

Keep these locations private. They are ignored by Git. On-disk settings and database files are not encrypted by this application. Prefer the environment variable for a webhook. Changing an unrelated setting will not copy a webhook from the environment into the settings file.

## External connections

Opening the dashboard does not start market downloads by default. A manual refresh, targeted query or explicitly enabled sync contacts the corresponding external data source. Requests may include symbols, dates and configured identifiers. Configure the SEC user agent in your private environment. Optional reports and notifications can send content to external destinations. Leave these integrations disabled unless you have reviewed the content and recipient.

The synthetic demo isolates option quotes. It does not turn the browser into an isolated profile or hide existing watchlists. Use a clean checkout, temporary database and new browser session for public captures. Never publish a used desktop folder or logs. Rebuild from a clean revision to distribute.

## Local MCP and model clients

The [optional stdio adapter](docs/mcp.md) allows a fixed set of research requests to one 127.0.0.1 backend. It has no trading, sync, credential, notification or personal workspace tools. Keep `data/quant-terminal-instance.json` private and use only a trusted local port or discovery path. The random instance ID helps detect a stale file. It does not authenticate a process or secure the unauthenticated FastAPI service. Keep automatic sync disabled when working offline.

A model client can log or transmit tool arguments and results to a cloud service, including ticker selections, cached market observations and bid/ask evidence. Review its data controls and your market data licence first. Never put credentials in MCP settings or prompts. For public examples use only the built-in options demo in a clean profile.

## Report a problem

For a suspected security issue, use **Security → Report a vulnerability** on GitHub if available. If private reporting is unavailable, request a private channel without posting details. Keep personal data, credentials, sensitive logs and reproduction material out of public issues. If a credential has been disclosed, revoke it at the provider before cleanup.


## Apple Silicon builds

Keep `~/Library/Application Support/USQuantTerminal`, its `run/quant-terminal-instance.json`, `~/Library/Logs/USQuantTerminal` and provider caches private. The application creates new state directories with user-only permissions. Backups of the user root can contain credentials. Treat exported HTML, Markdown and CSV as private. Review external destinations before enabling Webhooks. Notification delivery is optional and macOS may suppress the banner after accepting a request.

The Mac web view accepts only the six same-instance pages. Reports and CSV use fixed loopback routes and a user-selected save destination. No generic file or shell bridge is provided. An ad-hoc signature checks integrity but provides no Developer ID assurance. Respect Gatekeeper decisions. Only an authorized maintainer should use the [separate signing and notarization path](docs/macos.md#developer-id). Never commit signing material, an authentication profile, temporary notarization output or a used application directory.

Mac 用户请保护本地配置、数据库、发现文件、日志和导出文件。下载后如被系统拦截，请向维护者索取已公证版本。不要关闭或绕过系统保护。
