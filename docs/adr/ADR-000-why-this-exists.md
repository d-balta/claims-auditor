<!-- Licensed CC BY 4.0 (see docs/LICENSE-docs). -->

# ADR-000 — Why claims-auditor exists

- **Status:** Accepted
- **Date:** 2026-07-14
- **Deciders:** d-balta (single operator)

## Context

A repository accumulates public quantitative claims: "N commits", "X% coverage",
"K decision records", "the lead author wrote Y% of the history". These claims end
up in READMEs, slide decks, grant applications, and marketing copy. Three failure
modes recur:

1. **Silent drift.** A figure is measured once, hand-copied into prose, and never
   re-derived. Months later the prose says one thing and the repo says another.
2. **Tampering / leakage.** A number is quietly edited upward, a provenance sha is
   rewritten, or a figure that was supposed to stay private (a comparison against
   peers, a sign-off-gated claim) leaks into the public artefact.
3. **Degenerate metrics surfaced as health.** In a small or single-operator
   project some metrics are artefacts rather than signals — "the lead author
   authored 96% of commits" is *true* but says nothing good about quality, and a
   green deploy-success percentage can mask a broken artefact.

Existing tooling checks *code* (linters, coverage gates) but not the *claims a
project makes about itself*. There is no fail-closed gate that ties every public
figure back to a dated, sha-pinned measurement and refuses to ship when the two
disagree.

## Decision

Build **claims-auditor**: a small, dependency-light, generic tool that treats a
repo's public claims as a machine-checkable ledger. Every figure must bind to a
`metric_key` whose value is substituted from a provenance-stamped snapshot. On
push/PR the tool regenerates the pack from the cited snapshot and fails the build
if the committed artefact is not a faithful regeneration, if it surfaces a
degenerate metric as health, or if the gate cannot prove it actually ran.

The design is deliberately **fail-closed**: an unverifiable claim, a missing
snapshot, an unresolved template token, or a gate that verified zero claims is a
FAILURE, never a silent pass.

## Consequences

- **Positive:** public claims become reproducible and tamper-evident; the same gate
  runs locally and in CI; the ledger doubles as documentation of *what* is claimed
  and *why* each figure is or is not honest to surface.
- **Cost:** every public figure must be entered as a binding in `claims-map.json`
  and backed by a snapshot metric; naked hand-typed numbers are rejected. This is
  friction by design.
- **Scope (honest):** this repository is an n=1, from-scratch reference
  implementation seeded 2026-07-14. Its demo dataset is entirely synthetic (an
  invented toy repo "widget-tally"). It is a *method*, not a track record.

## Alternatives considered

- **Cryptographically sign the committed artefact.** Rejected as the primary
  mechanism: a signature proves *who* wrote a number, not that the number matches
  reality. Regenerate-and-diff proves faithfulness; provenance sha pinning covers
  the "who/when". (See ADR-001.)
- **Trust a scheduled regenerator only.** Rejected: the scheduled job regenerates
  from live metrics so drift is impossible *there*, but the artefact that actually
  ships on a branch is never re-checked. The gate must run on the committed pack.
