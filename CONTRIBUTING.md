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

## Upgrade dependencies

Use CPython 3.13. Install `uv` in a development environment (locks generated with 0.14.0). Edit the direct constraints in `backend/requirements*.txt` and `mcp_server/pyproject.toml` together where they overlap. From the root run `python scripts/lock_dependencies.py`. It runs `uv pip compile --upgrade` for the universal backend and MCP test sets and for Windows x64 and macOS arm64 desktop builds constrained by the backend pins. Review the four lock diffs and test installation in clean environments. Each desktop lock already includes the backend.

```sh
python -m pip install -r backend/requirements.lock -r mcp_server/requirements.lock
python -m pip install --no-deps -e "./mcp_server[test]"
python -m pip check
ruff check backend
(cd backend && python -m pytest -q)
python -m pytest -q mcp_server/tests
(cd frontend && npm ci && npm run lint && npm run test:review && npx tsc --noEmit && npm run build && NEXT_OUTPUT_EXPORT=true npm run build)
```

For JavaScript upgrades update the package and lock together using npm. Keep the ESLint Next configuration aligned with the installed Next.js version. Commit all changed inputs and lock files together.
