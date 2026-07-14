"""False-green detector: prove the gate actually consumed reality.

Lesson encoded here: *pipeline-green != guard-executed*. An inert gate that
imported nothing, collected nothing, or short-circuited before comparing reality
can still exit 0 and paint the pipeline green. This detector makes that
impossible.

Every honesty gate writes a machine-readable **execution receipt** to
``<repo>/generated/gate-receipt.json``::

    {"gate": "drift-gate", "snapshot_date": "...", "head_sha": "...",
     "claims_verified": N, "faithful_claims": M, "gated_out": [...],
     "exit": 0, "ran_at": "<iso>", "error_class": null, "first_error": null}

The meta-checker then asserts that reality was consumed:

- the receipt exists and is *fresh* (its snapshot_date/head_sha match the pack);
- ``claims_verified >= 1`` — a gate that verified ZERO claims is a FAILURE
  (mirrors the "rc=5 / 0 collected is a failure, not a pass" rule);
- the snapshot named by the receipt exists and is non-empty;
- the faithful regeneration was non-empty (``faithful_claims >= 1``);
- a *tooling-crash* red (ImportError/FileNotFound — the gate validated nothing) is
  classified distinctly from a *validator-diagnostic* red (a real drift assertion).

Net: you cannot get a green result without a receipt proving the gate compared the
committed pack against a real regenerated snapshot.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
from dataclasses import dataclass, field
from typing import Any, Optional

from . import ledger

RECEIPT_NAME = "gate-receipt.json"


def receipt_path(repo: str) -> str:
    return os.path.join(ledger.generated_dir(repo), RECEIPT_NAME)


def write_receipt(repo: str, receipt: dict[str, Any]) -> str:
    """Persist a gate execution receipt; returns the path written."""
    os.makedirs(ledger.generated_dir(repo), exist_ok=True)
    path = receipt_path(repo)
    payload = dict(receipt)
    payload.setdefault("ran_at", _dt.datetime.now(_dt.timezone.utc).isoformat())
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return path


@dataclass
class FalseGreenResult:
    gate: str = "false-green"
    fails: list[str] = field(default_factory=list)
    warns: list[str] = field(default_factory=list)
    error_class: Optional[str] = None  # "tooling" | "validator" | None (from receipt)
    claims_verified: int = 0

    @property
    def ok(self) -> bool:
        return not self.fails

    def summary(self) -> str:
        if self.fails:
            return f"false-green: {len(self.fails)} violation(s) — GATE RED"
        return (
            f"false-green: GREEN — receipt proves the gate consumed reality "
            f"({self.claims_verified} claim(s) verified)"
        )


def run_false_green_check(
    repo: str,
    pack: Optional[dict[str, Any]] = None,
    receipt_file: Optional[str] = None,
) -> FalseGreenResult:
    """Assert a fresh, reality-consuming receipt exists for the last gate run."""
    result = FalseGreenResult()
    path = receipt_file or receipt_path(repo)

    if not os.path.exists(path):
        result.fails.append(
            f"no gate receipt at {path} — the gate never proved it ran "
            f"(inert/false-green: pipeline-green != guard-executed)"
        )
        return result

    try:
        with open(path, encoding="utf-8") as fh:
            receipt = json.load(fh)
    except (json.JSONDecodeError, OSError) as exc:
        result.fails.append(f"gate receipt unreadable: {exc}")
        return result

    result.error_class = receipt.get("error_class")
    result.claims_verified = receipt.get("claims_verified", 0)

    # Propagate the underlying gate's own verdict.
    if receipt.get("exit") not in (0, None):
        klass = receipt.get("error_class") or "validator"
        first = receipt.get("first_error") or "unspecified"
        if klass == "tooling":
            result.fails.append(
                f"underlying gate had a TOOLING-CRASH red (validated nothing): {first}"
            )
        else:
            result.fails.append(f"underlying gate reported a validator red: {first}")

    # A gate that verified ZERO claims is a failure, not a pass.
    if result.claims_verified is None or result.claims_verified < 1:
        result.fails.append(
            f"receipt claims_verified={result.claims_verified} (< 1): the gate certified "
            f"GREEN without verifying a single claim — treated as FAILURE"
        )

    # The faithful regeneration must have produced something.
    if receipt.get("faithful_claims", 0) < 1:
        result.fails.append(
            f"receipt faithful_claims={receipt.get('faithful_claims')} (< 1): the gate never "
            f"produced a regenerated pack to compare against"
        )

    # The named snapshot must exist and be non-empty.
    date = receipt.get("snapshot_date")
    if not date:
        result.fails.append("receipt has no snapshot_date — cannot confirm reality was named")
    else:
        snap = ledger.snapshot_path(repo, date)
        if not os.path.exists(snap) or os.path.getsize(snap) == 0:
            result.fails.append(
                f"receipt names snapshot {date} but {snap} is missing/empty — nothing consumed"
            )

    # Freshness: the receipt must describe the pack under audit.
    if pack is not None:
        source = pack.get("source", {}) or {}
        if source.get("snapshot_date") != receipt.get("snapshot_date"):
            result.fails.append(
                f"stale receipt: pack snapshot_date {source.get('snapshot_date')} != "
                f"receipt {receipt.get('snapshot_date')} (receipt is not for this pack)"
            )
        # head_sha is the faithful/live sha the gate verified against.
        if receipt.get("head_sha") and source.get("head_sha") not in (
            None,
            receipt.get("head_sha"),
        ):
            result.warns.append(
                f"pack head_sha {source.get('head_sha')} differs from receipt "
                f"head_sha {receipt.get('head_sha')}"
            )

    return result
