"""Drift gate: regenerate-and-diff honesty check for a committed evidence pack.

The scheduled generator regenerates the pack from live metrics, so drift cannot
occur *there*. But the committed ``generated/evidence.json`` that actually ships
is never re-checked on push/PR — a hand-edited number, a leaked gated claim, or
rewritten provenance could land silently. This gate closes that hole.

Algorithm:

1. Read the committed pack's pinned ``source.snapshot_date``. Missing -> RED.
2. The cited snapshot must EXIST in the subject repo. Absent -> RED (fabricated
   provenance).
3. Regenerate *faithfully* at the pinned date via the SAME renderer
   (:func:`ledger.render_pack`) — the single source of truth for generation.
   A renderer crash is a tooling-crash RED (it validated nothing).
4. Compare committed vs faithful:
   - ``source.head_sha`` must equal faithful's -> else RED (provenance mismatch);
   - ``set(gated_out)`` must match -> else RED (a withheld claim leaked / a public
     one dropped);
   - the surfaced claim-id set must match -> else RED;
   - each claim value must match within ``tolerance`` (numeric) / exactly
     (non-numeric) -> else RED;
   - each claim's honesty-bearing fields (``text``, ``metric_key``, ``kind``,
     ``tier``, ``verdict``, ``context_only``) must match faithful exactly -> else
     RED. This is what stops a truthful *value* from carrying a lying *text*, or a
     re-classified claim (e.g. a nulled ``metric_key``) from dodging the other
     gates.
5. A *newer* snapshot than the pinned one is STALENESS, not tampering: WARN by
   default, promotable to RED with ``strict_freshness``.

The GREEN line doubles as the execution receipt (see :mod:`false_green`): the gate
refuses to report GREEN unless it actually produced a non-empty faithful pack.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Optional

from . import ledger


@dataclass
class DriftResult:
    gate: str = "drift-gate"
    ok: bool = False
    warn: bool = False
    fails: list[str] = field(default_factory=list)
    warns: list[str] = field(default_factory=list)
    snapshot_date: Optional[str] = None
    head_sha: Optional[str] = None
    gated_out: list[str] = field(default_factory=list)
    claims_verified: int = 0
    faithful_claims: int = 0
    error_class: Optional[str] = None  # "tooling" | "validator" | None
    first_error: Optional[str] = None

    def summary(self) -> str:
        if self.fails:
            return (
                f"drift-gate: {len(self.fails)} violation(s) — GATE RED "
                f"[{self.error_class or 'validator'}]"
            )
        tail = " (STALE — WARN)" if self.warn else ""
        return (
            f"drift-gate: GREEN — {self.claims_verified} claim(s) verified vs "
            f"{self.snapshot_date} @ {self.head_sha} "
            f"gated_out={self.gated_out}{tail}"
        )


def _claim_index(pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in pack.get("claims", [])}


# Honesty-bearing fields that must match the faithful regeneration exactly. The
# ``value`` alone is not enough: ``text`` is the sentence a human actually reads,
# and ``metric_key`` / ``kind`` / ``tier`` / ``verdict`` / ``context_only`` govern
# whether a claim may be surfaced (and how the other gates classify it). Diffing
# only ``value`` would let a tamperer keep a truthful number while lying in the
# rendered text, or null out a ``metric_key`` to slip an author-coupled metric
# past operator-degeneracy. Each is re-derived by the single-source renderer, so a
# mismatch means the committed pack was not faithfully produced.
_HONESTY_FIELDS = ("text", "metric_key", "kind", "tier", "verdict")


def _norm(field: str, value: Any) -> Any:
    """Normalise a field for comparison (bool-coerce the tri-state context_only)."""
    if field == "context_only":
        return bool(value)
    return value


def run_drift_gate(
    committed: dict[str, Any],
    repo: str,
    tolerance: float = 0.5,
    strict_freshness: bool = False,
) -> DriftResult:
    """Compare a committed pack against a faithful regeneration of its snapshot."""
    result = DriftResult()
    source = committed.get("source", {}) or {}
    pinned = source.get("snapshot_date")
    if not pinned:
        result.fails.append("committed pack has no source.snapshot_date")
        result.error_class = "validator"
        result.first_error = result.fails[0]
        return result
    result.snapshot_date = pinned

    if not os.path.exists(ledger.snapshot_path(repo, pinned)):
        msg = (
            f"committed pack cites snapshot {pinned}, ABSENT from the subject repo "
            f"— fabricated/unverifiable provenance"
        )
        result.fails.append(msg)
        result.error_class = "validator"
        result.first_error = msg
        return result

    include_gated = committed.get("tier_default") == "includes-gated"
    try:
        faithful = ledger.render_pack(repo, date=pinned, include_gated=include_gated)
    except ledger.RenderError as exc:
        # The renderer could not produce ground truth: this gate validated NOTHING.
        # Classify as a tooling-crash RED so false_green can flag a loud failure.
        msg = f"faithful regeneration failed: {exc}"
        result.fails.append(msg)
        result.error_class = "tooling"
        result.first_error = msg
        return result

    result.head_sha = faithful.get("source", {}).get("head_sha")
    result.gated_out = sorted(faithful.get("gated_out", []))
    result.faithful_claims = len(faithful.get("claims", []))

    # A faithful pack with zero claims cannot anchor a GREEN — refuse (false-green guard).
    if result.faithful_claims == 0:
        msg = "faithful regeneration produced ZERO claims — cannot certify GREEN"
        result.fails.append(msg)
        result.error_class = "tooling"
        result.first_error = msg
        return result

    fails: list[str] = []

    # 1. provenance
    if source.get("head_sha") != faithful["source"].get("head_sha"):
        fails.append(
            f"provenance mismatch: committed head_sha {source.get('head_sha')!r} != "
            f"{faithful['source'].get('head_sha')!r} (actual sha of snapshot {pinned})"
        )

    # 2. gated set
    if set(committed.get("gated_out", [])) != set(faithful.get("gated_out", [])):
        fails.append(
            f"gated-set drift: committed gated_out={sorted(committed.get('gated_out', []))} "
            f"!= faithful={sorted(faithful.get('gated_out', []))} "
            f"(a withheld claim may have leaked, or a public one been dropped)"
        )

    # 3. surfaced claim-set + per-claim value
    committed_idx, faithful_idx = _claim_index(committed), _claim_index(faithful)
    if set(committed_idx) != set(faithful_idx):
        fails.append(
            f"surfaced-claim-set drift: committed-only="
            f"{sorted(set(committed_idx) - set(faithful_idx))} "
            f"faithful-only={sorted(set(faithful_idx) - set(committed_idx))}"
        )
    for cid in sorted(set(committed_idx) & set(faithful_idx)):
        cclaim, fclaim = committed_idx[cid], faithful_idx[cid]
        cv = cclaim.get("value")
        fv = fclaim.get("value")
        try:
            if abs(float(cv) - float(fv)) > tolerance:
                fails.append(
                    f"[{cid}] value tampered: committed={cv} faithful={fv} (>|{tolerance}|)"
                )
        except (TypeError, ValueError):
            if cv != fv:
                fails.append(f"[{cid}] value changed: committed={cv!r} faithful={fv!r}")

        # Honesty-bearing fields (the rendered text + the surfacing controls) must
        # match the faithful regeneration exactly — otherwise a truthful number can
        # carry a lying sentence, or a re-classified claim can dodge the other gates.
        for fld in ("context_only", *_HONESTY_FIELDS):
            cval, fideal = _norm(fld, cclaim.get(fld)), _norm(fld, fclaim.get(fld))
            if cval != fideal:
                fails.append(
                    f"[{cid}] {fld} tampered: committed={cclaim.get(fld)!r} "
                    f"faithful={fclaim.get(fld)!r} (does not match faithful regeneration)"
                )

    result.claims_verified = len(set(committed_idx) & set(faithful_idx))

    # 4. staleness (a newer snapshot exists than the pinned one)
    latest = ledger.latest_snapshot_date(repo)
    if latest and latest > pinned:
        stale_msg = f"a newer snapshot exists ({latest}) than the pinned one ({pinned})"
        if strict_freshness:
            fails.append(f"strict-freshness: {stale_msg}")
        else:
            result.warns.append(stale_msg)
            result.warn = True

    if fails:
        result.fails = fails
        result.error_class = "validator"
        result.first_error = fails[0]
        return result

    result.ok = True
    return result
