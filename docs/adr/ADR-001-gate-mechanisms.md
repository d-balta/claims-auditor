<!-- Licensed CC BY 4.0 (see docs/LICENSE-docs). -->

# ADR-001 — The four gate mechanisms

- **Status:** Accepted
- **Date:** 2026-07-14
- **Deciders:** d-balta (single operator)
- **Supersedes / relates to:** ADR-000

## Context

ADR-000 committed to a fail-closed honesty gate. This ADR records *how* the gate
is built — the four independent mechanisms and why each exists. They are separate
modules so a failure in one is legible on its own and so each can be reused
independently.

## Decision

Ship four mechanisms, in `src/claims_auditor/`:

### (a) Drift gate — regenerate-and-diff (`drift_gate.py`)

The committed evidence pack pins a `source.snapshot_date`. The gate:
1. requires that snapshot to EXIST in the subject repo (absent ⇒ fabricated
   provenance ⇒ RED);
2. **regenerates the pack faithfully** at that date using the *same* renderer
   (`ledger.render_pack`) — one source of truth for generation;
3. compares committed vs faithful on four axes — `head_sha`, the `gated_out` set,
   the surfaced claim-id set, and each claim value (numeric within `--tolerance`,
   default 0.5; non-numeric exact) — any mismatch ⇒ RED;
4. treats a *newer* snapshot as **staleness** (WARN by default, RED under
   `--strict-freshness`), because staleness self-heals via a scheduled regen and
   is not tampering.

Chosen over signing because it proves *faithfulness to a measurement*, not just
authorship.

### (b) False-green detector (`false_green.py`)

Encodes the rule **pipeline-green ≠ guard-executed**. Every gate writes a
machine-readable execution receipt (`generated/gate-receipt.json`). The detector
asserts reality was consumed: the receipt is fresh and matches the pack;
`claims_verified >= 1` (a gate that verified *zero* claims is a FAILURE, mirroring
the "0-collected is a failure, not a pass" rule); the named snapshot exists and is
non-empty; the faithful regeneration was non-empty; and a *tooling-crash* red
(the gate imported/opened nothing and validated nothing) is classified distinctly
from a *validator-diagnostic* red (a real assertion fired). Without this, an inert
gate could exit 0 having checked nothing.

### (c) Operator-degeneracy / author-coupled check (`operator_degeneracy.py`)

The metrics catalog assigns each metric an applicability verdict: `KEEP`, `DEFER`
(a delivery-dimension metric under the false-green shadow — never surface as
health), `DROP-HERE` (retired/degenerate — never surface), or `CONTEXT` with
`condition: single_operator` (author-coupled — surface only as disclosed context).
The gate turns RED when a surfaced claim exposes a `DROP-HERE` metric, a `DEFER`
delivery metric as health, or a `single_operator` metric without
`context_only: true`.

### (d) Claims ledger + fail-closed rendering (`ledger.py`)

Every figure is substituted from the snapshot via a `{value}` framing string — no
naked hand-typed numbers. A claim binding a `metric_key` absent from the snapshot
is *unverifiable* and rendering **refuses**. Non-public claims are withheld into
`gated_out` and surfaced only with `--include-gated`. The publication-side template
renderer substitutes `{{claim:id}}` tokens and **refuses on any unresolved or gated
token** rather than emitting a blank or a placeholder. Pack validation additionally
enforces provenance completeness, stale-sha detection, and numeric sanity
(no negatives; percents ≤ 100 unless `bounded_pct: false`).

## Consequences

- Each mechanism is independently testable; the demo suite exercises all four,
  including five tamper fixtures (four drift-gate tampers — edited value, forged
  sha, leaked gated claim, edited text with a truthful value — and an
  operator-degeneracy tamper), and a false-green fixture.
- The umbrella `claims-auditor check` runs all four and writes the receipt that the
  false-green detector then consumes — the tool dogfoods its own honesty proof.
- `jsonschema` is a required runtime dependency (installed automatically with the
  package), so schema validation is a real fail-closed gate by default. The code
  additionally degrades gracefully as defense-in-depth: if `jsonschema` is ever
  missing, schema validation drops to an advisory note rather than crashing the
  other honesty gates.

## Status notes

Accepted and implemented in v0.1.0 (2026-07-14). Future work (not yet decided):
signing the receipt, and a `--format sarif` output for code-scanning surfaces.
