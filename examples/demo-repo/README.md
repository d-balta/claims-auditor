<!-- Licensed CC BY 4.0 (see ../../docs/LICENSE-docs). -->

# Demo subject repo — `widget-tally` (SYNTHETIC)

This directory is a **fully synthetic** toy subject repo used to exercise
claims-auditor end to end. "widget-tally" is invented; every figure here
(commits 128, modules 7, coverage 84.2%, 19 test files, 5 decision records,
deploy-success 61.0%, lead-author share 96.4%) is made up and is deliberately
unrelated to any real project.

## Layout

```
repo-metrics/snapshots/metrics-2026-07-14.json   the measured snapshot (invented)
repo-metrics/catalog/metrics-catalog.json        per-metric applicability verdicts
claims-map.json                                  claim -> metric bindings
generated/evidence.json                          the honest, committed evidence pack
```

## Try it

```bash
# regenerate the pack from the snapshot: its gate-relevant content matches the
# committed pack; only the generated_at timestamp differs between runs
claims-auditor render --repo examples/demo-repo

# audit the committed pack — prints GREEN, exit 0
claims-auditor check --evidence examples/demo-repo/generated/evidence.json \
                     --repo examples/demo-repo
```

The five tamper fixtures that turn this pack RED live one level up, in
`../../tests/fixtures/tamper/`.
