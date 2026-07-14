"""Operator-degeneracy / author-coupled honesty check.

Some metrics are *degenerate* in a small or single-operator project: their value
is an artefact of one author dominating the history, not a signal of health. The
canonical example is ``contributors.top1_share_pct`` — "the lead author authored
96% of commits" is true but meaningless as a quality claim while a single operator
is doing all the work.

The metrics catalog encodes this with per-metric applicability verdicts:

    KEEP        surface freely
    DEFER       a delivery-dimension metric under the "false-green shadow" — never
                surface as health
    DROP-HERE   retired / degenerate — never surface at all
    CONTEXT     author-coupled (condition: single_operator) — surface only as
                disclosed context (``context_only: true``), never as a headline

This gate scans the *surfaced* claims of a committed pack and turns RED when a
degenerate metric is surfaced as health.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import ledger


@dataclass
class DegeneracyResult:
    gate: str = "operator-degeneracy"
    fails: list[str] = field(default_factory=list)
    warns: list[str] = field(default_factory=list)
    claims_checked: int = 0

    @property
    def ok(self) -> bool:
        return not self.fails

    def summary(self) -> str:
        if self.fails:
            return f"operator-degeneracy: {len(self.fails)} violation(s) — GATE RED"
        return f"operator-degeneracy: GREEN — {self.claims_checked} surfaced claim(s) clean"


def run_operator_degeneracy(pack: dict[str, Any], repo: str) -> DegeneracyResult:
    """Flag surfaced claims that expose a degenerate/author-coupled metric as health."""
    result = DegeneracyResult()
    catalog = ledger.load_catalog(repo)

    for claim in pack.get("claims", []):
        result.claims_checked += 1
        cid = claim.get("id")
        metric_key = claim.get("metric_key")
        if not metric_key:
            continue
        meta = catalog.get(metric_key, {})
        verdict = meta.get("verdict") or claim.get("verdict")
        dimension = meta.get("dimension")
        condition = meta.get("condition")
        context_only = bool(claim.get("context_only"))

        if verdict == "DROP-HERE":
            result.fails.append(
                f"[{cid}] surfaces a DROP-HERE metric ({metric_key}) — retired/degenerate, "
                f"forbidden as a claim"
            )
        if verdict == "DEFER" and dimension == "delivery":
            result.fails.append(
                f"[{cid}] surfaces a DEFER delivery metric ({metric_key}) as health under the "
                f"false-green shadow — forbidden"
            )
        if condition == "single_operator" and not context_only:
            result.fails.append(
                f"[{cid}] surfaces an author-coupled metric ({metric_key}, "
                f"condition=single_operator) as health while operator-degeneracy is active "
                f"— set context_only:true or drop the claim"
            )

    return result
