# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — 2026-07-14

Initial public release. Seeded honestly on 2026-07-14 as an n=1, from-scratch
reference implementation — not a multi-week organic history.

### Added
- Four honesty mechanisms as importable modules under `src/claims_auditor/`:
  - `ledger.py` — claims-ledger schema, faithful rendering, fail-closed validation,
    and the `{{claim:id}}` fail-closed template renderer.
  - `drift_gate.py` — regenerate-and-diff tamper detection with numeric tolerance
    and staleness handling (WARN / `--strict-freshness` RED).
  - `false_green.py` — execution-receipt writer and the "did the gate actually run
    against reality?" meta-check.
  - `operator_degeneracy.py` — author-coupled / degenerate-metric check.
- `claims-auditor` command-line entrypoint with `render`, `check`, `drift-gate`,
  `false-green`, and `report` subcommands.
- JSON schema for the claims-ledger evidence pack at
  `schema/claims-ledger.schema.json` (bundled with the package).
- A fully synthetic demo dataset under `examples/demo-repo/` (invented toy repo
  "widget-tally") that passes GREEN.
- A pytest suite including five tamper fixtures — four drift-gate tampers (edited
  value, forged sha, leaked gated claim, edited text with a truthful value) and an
  operator-degeneracy tamper (author-coupled metric surfaced as health) — plus a
  false-green fixture, each asserting the gate returns RED, plus the honest pack
  asserting GREEN.
- An OPSEC structural test asserting the tree contains no platform-derived strings.
- GitHub Actions CI running the test suite and the auditor on the demo pack,
  including a negative check that a tampered pack is rejected.

[0.1.0]: https://github.com/d-balta/claims-auditor/releases/tag/v0.1.0
