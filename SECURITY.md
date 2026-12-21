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

## Report a problem

For a suspected security issue, use **Security → Report a vulnerability** on GitHub if available. If private reporting is unavailable, request a private channel without posting details. Keep personal data, credentials, sensitive logs and reproduction material out of public issues. If a credential has been disclosed, revoke it at the provider before cleanup.
