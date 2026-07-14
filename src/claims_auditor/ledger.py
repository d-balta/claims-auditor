"""Claims ledger: schema, faithful rendering, and fail-closed validation.

A *subject repo* under audit is expected to carry four artefacts:

    <repo>/repo-metrics/snapshots/metrics-YYYY-MM-DD.json   (measured facts)
    <repo>/repo-metrics/catalog/metrics-catalog.json        (per-metric applicability)
    <repo>/claims-map.json                                  (claim -> metric bindings)
    <repo>/generated/evidence.json                          (the committed pack)

The *ledger* is the committed pack: every public figure is a *claim* bound to a
``metric_key`` whose value is substituted from a provenance-stamped snapshot. No
figure is ever hand-typed. This module is the single source of truth for turning
snapshot + catalog + claims-map into a pack (``render_pack``), for validating a
pack fail-closed (``validate_pack``), and for the fail-closed template renderer
(``render_template``).

Design invariant: rendering is *honesty-agnostic* (it binds and tiers), while the
gate modules (drift_gate, operator_degeneracy, false_green) enforce honesty. This
separation is what lets a hand-tampered pack be caught by the gates even though it
was never produced by the renderer.
"""

from __future__ import annotations

import datetime as _dt
import glob
import json
import os
import re
import string
from dataclasses import dataclass, field
from typing import Any, Optional

# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #


class LedgerError(Exception):
    """Base class for ledger problems (config missing, malformed, etc.)."""


class RenderError(LedgerError):
    """Rendering could not proceed (missing snapshot/catalog/claims-map)."""


class UnverifiableClaimError(RenderError):
    """A claim binds a metric_key that is absent from the snapshot.

    This is the fail-closed heart of the ledger: an unverifiable figure is never
    substituted with a placeholder — rendering refuses.
    """


# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

SNAPSHOT_RE = re.compile(r"^metrics-(\d{4}-\d{2}-\d{2})\.json$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
VALID_VERDICTS = {"KEEP", "DEFER", "DROP-HERE", "CONTEXT", None}
VALID_TIER_DEFAULTS = {"public", "includes-gated"}
_TOKEN_RE = re.compile(r"\{\{\s*claim:([a-zA-Z0-9_.-]+)\s*\}\}")


# --------------------------------------------------------------------------- #
# Path helpers
# --------------------------------------------------------------------------- #


def snapshots_dir(repo: str) -> str:
    return os.path.join(repo, "repo-metrics", "snapshots")


def catalog_path(repo: str) -> str:
    return os.path.join(repo, "repo-metrics", "catalog", "metrics-catalog.json")


def claims_map_path(repo: str) -> str:
    return os.path.join(repo, "claims-map.json")


def snapshot_path(repo: str, date: str) -> str:
    return os.path.join(snapshots_dir(repo), f"metrics-{date}.json")


def generated_dir(repo: str) -> str:
    return os.path.join(repo, "generated")


def default_pack_path(repo: str) -> str:
    return os.path.join(generated_dir(repo), "evidence.json")


def load_json(path: str) -> Any:
    if not os.path.exists(path):
        raise RenderError(f"required file not found: {path}")
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive
        raise LedgerError(f"malformed JSON in {path}: {exc}") from exc


# --------------------------------------------------------------------------- #
# Snapshot discovery
# --------------------------------------------------------------------------- #


def list_snapshot_dates(repo: str) -> list[str]:
    dates = []
    for path in glob.glob(os.path.join(snapshots_dir(repo), "metrics-*.json")):
        match = SNAPSHOT_RE.match(os.path.basename(path))
        if match:
            dates.append(match.group(1))
    return sorted(dates)


def latest_snapshot_date(repo: str) -> Optional[str]:
    dates = list_snapshot_dates(repo)
    return dates[-1] if dates else None


def nested_get(data: Any, dotted: str) -> Any:
    """Resolve a dotted key like 'quality.coverage_pct' inside a nested dict."""
    cur = data
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


# --------------------------------------------------------------------------- #
# Catalog
# --------------------------------------------------------------------------- #


def load_catalog(repo: str) -> dict[str, dict[str, Any]]:
    """Return ``metric_key -> {dimension, verdict, condition, caveat}``."""
    catalog = load_json(catalog_path(repo))
    index: dict[str, dict[str, Any]] = {}
    for metric in catalog.get("metrics", []):
        applicability = metric.get("applicability", {}) or {}
        index[metric["key"]] = {
            "dimension": metric.get("dimension"),
            "verdict": applicability.get("verdict"),
            "condition": applicability.get("condition"),
            "caveat": applicability.get("rationale"),
            "bounded_pct": metric.get("bounded_pct", True),
        }
    return index


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #


def _format_framing(framing: str, value: Any) -> str:
    """Substitute ``{value}`` in a framing string, fail-closed on any unknown token."""
    fields = {name for _, name, _, _ in string.Formatter().parse(framing) if name}
    unknown = fields - {"value"}
    if unknown:
        raise RenderError(
            f"framing {framing!r} references unknown token(s) {sorted(unknown)} "
            f"(only {{value}} is substitutable)"
        )
    if "value" in fields and value is None:
        raise UnverifiableClaimError(
            f"framing {framing!r} needs a value but none was resolved"
        )
    return framing.format(value=value) if "value" in fields else framing


@dataclass
class RenderResult:
    pack: dict[str, Any]
    snapshot_date: str
    head_sha: str


def render_pack(
    repo: str,
    date: Optional[str] = None,
    include_gated: bool = False,
) -> dict[str, Any]:
    """Bind claims-map to a snapshot and emit a provenance-stamped evidence pack.

    Fail-closed: a claim binding a metric_key absent from the snapshot raises
    :class:`UnverifiableClaimError`; a ``public_safe: false`` claim is withheld
    into ``gated_out`` unless ``include_gated`` is set.
    """
    if date is None:
        date = latest_snapshot_date(repo)
        if date is None:
            raise RenderError(f"no snapshots under {snapshots_dir(repo)}")

    snapshot = load_json(snapshot_path(repo, date))
    head_sha = snapshot.get("head_sha")
    if not head_sha or not SHA_RE.match(str(head_sha)):
        raise RenderError(f"snapshot {date} has a missing/invalid head_sha: {head_sha!r}")

    catalog = load_catalog(repo)
    claims_map = load_json(claims_map_path(repo))

    tier_default = "includes-gated" if include_gated else "public"
    claims: list[dict[str, Any]] = []
    gated_out: list[str] = []

    for spec in claims_map.get("claims", []):
        cid = spec["id"]
        metric_key = spec.get("metric_key")
        public_safe = spec.get("public_safe", True)

        # Withhold non-public claims unless explicitly including gated ones.
        if not public_safe and not include_gated:
            gated_out.append(cid)
            continue

        if metric_key:
            value = nested_get(snapshot.get("metrics", {}), metric_key)
            if value is None:
                raise UnverifiableClaimError(
                    f"claim '{cid}' binds metric_key '{metric_key}' which is absent "
                    f"from snapshot {date} — unverifiable, refusing to render"
                )
            kind = "metric"
        else:
            value = spec.get("value")  # e.g. comparison/label claims
            kind = spec.get("kind", "comparison")

        meta = catalog.get(metric_key, {}) if metric_key else {}
        text = _format_framing(spec.get("framing", "{value}"), value)

        claims.append(
            {
                "id": cid,
                "metric_key": metric_key,
                "kind": kind,
                "value": value,
                "unit": spec.get("unit"),
                "as_of": date,
                "head_sha": head_sha,
                "tier": "includes-gated" if (not public_safe) else "public",
                "verdict": meta.get("verdict"),
                "caveat": meta.get("caveat") or spec.get("caveat"),
                "context_only": bool(spec.get("context_only", False)),
                "bounded_pct": meta.get("bounded_pct", spec.get("bounded_pct", True)),
                "gate": spec.get("gate"),
                "text": text,
            }
        )

    return {
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "source": {"snapshot_date": date, "head_sha": head_sha},
        "tier_default": tier_default,
        "gated_out": sorted(gated_out),
        "claims": claims,
    }


# --------------------------------------------------------------------------- #
# Pack validation (provenance / sanity / drift-vs-live) — "check-claims"
# --------------------------------------------------------------------------- #


@dataclass
class ValidationResult:
    fails: list[str] = field(default_factory=list)
    warns: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.fails


def validate_pack(pack: dict[str, Any], repo: str, tolerance: float = 0.5) -> ValidationResult:
    """Fail-closed structural + drift + sanity checks on a committed pack.

    Enforces: pack pinned to the live snapshot's head_sha (stale -> FAIL);
    per-claim provenance completeness; unverifiable metric keys; numeric sanity
    (no negatives, percents bounded <=100 unless ``bounded_pct: false``); and
    drift of each numeric claim versus the live snapshot beyond ``tolerance``.
    """
    result = ValidationResult()
    source = pack.get("source", {}) or {}
    date = source.get("snapshot_date")
    if not date:
        result.fails.append("pack has no source.snapshot_date")
        return result

    try:
        snapshot = load_json(snapshot_path(repo, date))
    except RenderError:
        result.fails.append(
            f"pack cites snapshot {date} which is ABSENT from the subject repo "
            f"— fabricated/unverifiable provenance"
        )
        return result

    live_sha = snapshot.get("head_sha")
    if source.get("head_sha") != live_sha:
        result.fails.append(
            f"stale/forged provenance: pack head_sha {source.get('head_sha')} "
            f"!= live snapshot head_sha {live_sha}"
        )

    for claim in pack.get("claims", []):
        cid = claim.get("id")
        if not claim.get("as_of") or not claim.get("head_sha"):
            result.fails.append(f"[{cid}] missing provenance (as_of/head_sha)")

        metric_key = claim.get("metric_key")
        if claim.get("kind") == "metric" and metric_key:
            live = nested_get(snapshot.get("metrics", {}), metric_key)
            if live is None:
                result.fails.append(
                    f"[{cid}] unverifiable: metric_key '{metric_key}' absent from snapshot"
                )
                continue
            try:
                live_v, pack_v = float(live), float(claim.get("value"))
            except (TypeError, ValueError):
                result.warns.append(f"[{cid}] non-numeric value, drift not checked")
                continue
            if abs(live_v - pack_v) > tolerance:
                result.fails.append(
                    f"[{cid}] drift: pack={pack_v} live={live_v} (>|{tolerance}|)"
                )
            if pack_v < 0:
                result.fails.append(f"[{cid}] negative value: {pack_v}")
            if (
                claim.get("unit") == "percent"
                and claim.get("bounded_pct", True)
                and pack_v > 100.0
            ):
                result.fails.append(f"[{cid}] share-percent exceeds 100: {pack_v}")

    return result


# --------------------------------------------------------------------------- #
# Fail-closed template rendering
# --------------------------------------------------------------------------- #


def render_template(text: str, pack: dict[str, Any], include_gated: bool = False) -> str:
    """Substitute ``{{claim:id}}`` tokens from a pack, refusing on unresolved/gated.

    This is the publication-side fail-closed renderer: a template that references
    a claim id which is not surfaced in the pack (e.g. a gated claim) raises rather
    than emitting a blank or a placeholder.
    """
    surfaced = {c["id"]: c for c in pack.get("claims", [])}
    gated = set(pack.get("gated_out", []))
    missing: list[str] = []
    leaked: list[str] = []

    def _sub(match: "re.Match[str]") -> str:
        cid = match.group(1)
        if cid in surfaced:
            return str(surfaced[cid].get("text"))
        if cid in gated and not include_gated:
            leaked.append(cid)
            return match.group(0)
        missing.append(cid)
        return match.group(0)

    rendered = _TOKEN_RE.sub(_sub, text)
    problems = []
    if missing:
        problems.append(f"unresolved claim token(s): {sorted(set(missing))}")
    if leaked:
        problems.append(
            f"gated claim token(s) referenced without --include-gated: {sorted(set(leaked))}"
        )
    if problems:
        raise RenderError("fail-closed template render refused: " + "; ".join(problems))
    return rendered


# --------------------------------------------------------------------------- #
# JSON-schema validation (soft dependency on jsonschema)
# --------------------------------------------------------------------------- #


def schema_path() -> str:
    """Path to the bundled claims-ledger JSON schema."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "claims-ledger.schema.json")


def validate_schema(pack: dict[str, Any]) -> list[str]:
    """Validate a pack against the JSON schema. Returns a list of error strings.

    ``jsonschema`` is a soft dependency: if it is not importable this returns a
    single advisory note rather than crashing, so the honesty gates still run.
    """
    try:
        import jsonschema  # type: ignore
    except ImportError:
        return ["jsonschema not installed; schema validation skipped (advisory)"]
    schema = load_json(schema_path())
    validator = jsonschema.Draft202012Validator(schema)
    return [
        f"schema: {'/'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
        for err in sorted(validator.iter_errors(pack), key=lambda e: list(e.path))
    ]
