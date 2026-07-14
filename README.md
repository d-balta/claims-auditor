<!-- Prose docs licensed CC BY 4.0; code licensed Apache-2.0. See LICENSE + docs/LICENSE-docs. -->

# claims-auditor

A generic, fail-closed **honesty gate for the claims a repository makes about
itself**. It ties every public figure — "N commits", "X% coverage", "K decision
records" — back to a dated, sha-pinned measurement and fails the build when the
committed artefact does not faithfully match that measurement, surfaces a
degenerate metric as health, or cannot prove it actually ran.

> **Honest scope.** This is an n=1, from-scratch reference implementation, seeded
> on **2026-07-14**. It is a *method*, not a track record. The bundled demo
> dataset is entirely **synthetic** (an invented toy repo, `widget-tally`); every
> figure in it is made up and unrelated to any real project. No multi-week history
> is implied or claimed.

## Why

Public quantitative claims drift, get hand-edited, leak private comparisons, or
present artefacts as achievements (e.g. "the lead author wrote 96% of commits" is
true in a single-operator repo but says nothing good). Linters check your *code*;
nothing checks *the claims your project publishes about itself*. claims-auditor
closes that gap with four small mechanisms. See
[ADR-000](docs/adr/ADR-000-why-this-exists.md) and
[ADR-001](docs/adr/ADR-001-gate-mechanisms.md).

## The four mechanisms

| Module | Mechanism | What it catches |
|---|---|---|
| `drift_gate.py` | **regenerate-and-diff** | a hand-edited value, a forged/rewritten provenance sha, a leaked gated claim, a fabricated snapshot reference |
| `false_green.py` | **false-green detector** | an inert gate that exited 0 without comparing anything (*pipeline-green ≠ guard-executed*) |
| `operator_degeneracy.py` | **author-coupled / degeneracy check** | a `single_operator` or `DROP-HERE` or `DEFER`-delivery metric surfaced as health |
| `ledger.py` | **claims ledger + fail-closed render** | naked hand-typed numbers, unverifiable claims, a template that references a missing or gated claim |

Every figure is *substituted* from the snapshot — nothing is hand-typed — and the
tool is fail-closed throughout: an unverifiable claim, a missing snapshot, an
unresolved template token, or a gate that verified zero claims is a **FAILURE**,
never a silent pass.

## Install

```bash
pip install -e ".[dev]"    # from a clone
# or, once published:
# pip install claims-auditor
```

Runtime dependency: `jsonschema` (required, installed automatically — so schema
validation is a real fail-closed gate by default; the code also degrades gracefully
to an advisory note if it is ever missing, so the other honesty gates still run).
Python 3.10+.

## Use

```bash
# Audit a committed evidence pack against its subject repo (the headline command):
claims-auditor check --evidence path/to/generated/evidence.json --repo path/to/repo

# Regenerate a pack from the latest snapshot (stable content; only the
# generated_at timestamp changes between runs):
claims-auditor render --repo path/to/repo

# Individual gates:
claims-auditor drift-gate  --evidence <pack> --repo <repo> [--tolerance 0.5] [--strict-freshness]
claims-auditor false-green --repo <repo> --evidence <pack>

# Fail-closed publication renderer ({{claim:id}} tokens):
claims-auditor report --evidence <pack> --template report.md.tmpl --out report.md
```

`check` runs all four gates and exits `0` for GREEN (possibly with a staleness
WARN) or `1` for RED, so it drops straight into a CI `&&` chain.

## The tamper demo

The synthetic demo pack passes GREEN. Five hand-authored tamper fixtures each
turn a gate RED (see `tests/fixtures/tamper/`):

```bash
# honest pack -> GREEN, exit 0
claims-auditor check --evidence examples/demo-repo/generated/evidence.json \
                     --repo examples/demo-repo

# (1) edited value (128 -> 512): drift-gate RED
claims-auditor check --evidence tests/fixtures/tamper/tamper-edited-value.json \
                     --repo examples/demo-repo   # exit 1

# (2) forged head_sha: drift-gate RED (provenance mismatch)
claims-auditor check --evidence tests/fixtures/tamper/tamper-forged-sha.json \
                     --repo examples/demo-repo   # exit 1

# (3) leaked gated claim (peer_rank moved into claims): drift-gate RED
claims-auditor check --evidence tests/fixtures/tamper/tamper-leaked-gated-claim.json \
                     --repo examples/demo-repo   # exit 1

# (4) author-coupled metric surfaced as health: operator-degeneracy RED
claims-auditor check --evidence tests/fixtures/tamper/tamper-author-coupled.json \
                     --repo examples/demo-repo   # exit 1

# (5) value left truthful but the rendered text rewritten: drift-gate RED
claims-auditor check --evidence tests/fixtures/tamper/tamper-edited-text.json \
                     --repo examples/demo-repo   # exit 1
```

## Data shapes

Four artefacts per subject repo (snapshot, catalog, claims-map, evidence pack).
Documented in [SCHEMA.md](SCHEMA.md); the formal contract for the evidence pack is
[`schema/claims-ledger.schema.json`](schema/claims-ledger.schema.json).

## Tests

```bash
pytest -q            # or: bash tests/run-tests.sh
```

The suite covers rendering + fail-closed behaviour, all four gates, the five
tamper fixtures + the false-green case, and an OPSEC structural test asserting the
tree contains no platform-derived strings. CI runs
the same suite on Python 3.10–3.12 plus a negative control proving a tampered pack
is rejected.

## License

Code (everything under `src/`, `tests/`, `schema/`, `examples/`, CI): **Apache-2.0**
([LICENSE](LICENSE)). Prose documentation (`docs/`, this README, `SCHEMA.md`,
`CHANGELOG.md`, the ADRs): **CC BY 4.0** ([docs/LICENSE-docs](docs/LICENSE-docs)).
