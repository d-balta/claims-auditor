<!-- Licensed CC BY 4.0 (see docs/LICENSE-docs). -->

# Data shapes

A *subject repo* under audit carries four artefacts. Three are hand-authored
inputs; the fourth is generated and committed.

```
<repo>/repo-metrics/snapshots/metrics-YYYY-MM-DD.json   # input: measured facts
<repo>/repo-metrics/catalog/metrics-catalog.json        # input: applicability
<repo>/claims-map.json                                  # input: claim bindings
<repo>/generated/evidence.json                          # generated: the ledger
```

## 1. Snapshot — `metrics-YYYY-MM-DD.json`

A dated, sha-pinned set of measured facts. Metric values are nested; a claim
addresses them with a dotted key (`quality.coverage_pct`).

```json
{
  "as_of": "2026-07-14",
  "head_sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
  "metrics": {
    "scale": { "commits": 128, "modules": 7 },
    "quality": { "coverage_pct": 84.2, "test_files": 19 }
  }
}
```

## 2. Catalog — `metrics-catalog.json`

Per-metric applicability. The verdict decides whether a metric may be surfaced.

| verdict | meaning |
|---|---|
| `KEEP` | honest to surface freely |
| `DEFER` | a delivery-dimension metric under the false-green shadow — never surface as health |
| `DROP-HERE` | retired / degenerate — never surface at all |
| `CONTEXT` + `condition: single_operator` | author-coupled — surface only as disclosed context (`context_only: true`) |

```json
{ "metrics": [
  { "key": "scale.commits", "dimension": "scale",
    "applicability": { "verdict": "KEEP" } },
  { "key": "contributors.top1_share_pct", "dimension": "contributors",
    "applicability": { "verdict": "CONTEXT", "condition": "single_operator" } }
] }
```

## 3. Claims-map — `claims-map.json`

Bindings from a public claim id to a metric key, with framing and gating flags.
`{value}` in `framing` is substituted from the snapshot; `public_safe: false`
claims are withheld into `gated_out`.

```json
{ "claims": [
  { "id": "commits", "metric_key": "scale.commits", "unit": "count",
    "framing": "{value} commits", "public_safe": true },
  { "id": "author_share", "metric_key": "contributors.top1_share_pct",
    "framing": "lead author authored {value}% of commits",
    "public_safe": true, "context_only": true },
  { "id": "peer_rank", "kind": "comparison", "framing": "above field median",
    "public_safe": false, "gate": "external_sign_off" }
] }
```

## 4. Evidence pack — `generated/evidence.json`

The committed ledger. Never hand-edited — it is produced by `claims-auditor render`
and validated by `claims-auditor check`. Formal contract:
[`schema/claims-ledger.schema.json`](schema/claims-ledger.schema.json).

```json
{ "generated_at": "…",
  "source": { "snapshot_date": "2026-07-14", "head_sha": "a1b2…" },
  "tier_default": "public",
  "gated_out": ["peer_rank"],
  "claims": [
    { "id": "commits", "metric_key": "scale.commits", "kind": "metric",
      "value": 128, "unit": "count", "as_of": "2026-07-14", "head_sha": "a1b2…",
      "tier": "public", "verdict": "KEEP", "caveat": null,
      "context_only": false, "text": "128 commits" }
  ] }
```
