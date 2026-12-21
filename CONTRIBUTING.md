# Contributing

Use a clean checkout with [the development dependencies](docs/installation.md). The demo can exercise the options radar without a provider account. For offline tests, the suite creates a temporary configuration root and isolated SQLite databases.

## Before opening a pull request

1. Keep changes focused. Describe the behavior, affected screens and how to reproduce it.
2. Add or update an offline regression test for changed behavior. Use explicitly labeled synthetic fixtures in tests. Do not submit vendor responses or personal exports.
3. Run the applicable checks below. Include the results in the pull request.
4. Review `git diff --cached` locally and run `python scripts/check_public_files.py` from the root after staging. This checks the index, including staged versions of edited files. It is a safeguard, not a complete secret detector.

With your Python environment activated, run each group from the project root.

```sh
cd backend
python -m pytest
```

```sh
cd frontend
npm ci
npm run build
```

For UI changes, check the English and Chinese views, the dark and light themes and the no-data state. Only share screenshots from a fresh demo session. The [Windows workflow](.github/workflows/windows.yml) is manually triggered.

## Quantitative changes

Read [the engineering rules](AGENTS.md) and [methodology](docs/methodology.md) first. Keep vendor details in adapters and model inputs in normalized observations. Document formula, units, thresholds and boundary cases. Include tests for sign, units, zero versus missing, rejected quotes and look-ahead bias where applicable. Keep configured baselines distinguishable from historical ranks.

Never include credentials, webhook URLs, user profiles, broker records or licensed datasets. Read [SECURITY.md](SECURITY.md) for reporting instructions.
