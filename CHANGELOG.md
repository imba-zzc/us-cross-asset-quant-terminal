# Changelog

## Unreleased

- Correct a persistent share-unit rejection after early filing anomalies. The `filings-v2.1` calculation can replay the same `filings-v2` archive. Existing previews require a fresh valuation replay.

- Replay filings by disclosure time. Isolate restated accounting and disclose constant-constituent bias.
- Use expiring past-only CDS anchors, retain unresolved candidates and report exact paired samples.
- Require complete, fresh evidence for risk-on in the macro clock, reports and AI inputs.
- Use prior empirical distributions for market and sector breadth independently of ticker scores.
- Price options from contract mids, smiles or total variance, with strict mode and explicit proxy risk.
- Add versioned SQLite inputs, aggregate isolation, backup, dry-run migration and offline replay. See [upgrade steps](docs/api.md#upgrading-a-local-database).

## v0.1.0

Initial public source distribution of the US Cross-Asset Quant Terminal.

- Versioned Windows portable build, executable metadata and matching web and API versions.
- Bilingual gallery of the research workspaces with labeled, isolated demo and test inputs.
- Six local workspaces for options, credit, liquidity, valuation, positioning and research.
- In-memory synthetic option demo with explicit source labels, local BSM estimates and traceable strike selection.
- English and Chinese walkthroughs, an architecture map, API examples and quantitative methodology.
- Separate user settings, a public configuration allowlist for desktop packaging and pre-commit checks for private files.
- Opt-in synchronization on opening the app. Use `AUTO_SYNC_ON_OPEN=true` in your private configuration to enable it.
- Offline test suite, Next.js build checks and a manually triggered Windows packaging workflow.
