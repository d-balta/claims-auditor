"""Tests for ledger rendering, fail-closed behaviour, and schema validity."""

from __future__ import annotations

import json

import pytest

from claims_auditor import ledger

from conftest import SCHEMA_REPO


def test_render_produces_public_pack(demo_repo):
    pack = ledger.render_pack(demo_repo)
    ids = {c["id"] for c in pack["claims"]}
    # peer_rank is public_safe:false -> withheld into gated_out, not surfaced.
    assert "peer_rank" not in ids
    assert pack["gated_out"] == ["peer_rank"]
    assert pack["tier_default"] == "public"
    # Every figure is substituted from the snapshot, never hand-typed.
    commits = next(c for c in pack["claims"] if c["id"] == "commits")
    assert commits["value"] == 128
    assert commits["text"] == "128 commits"


def test_include_gated_surfaces_gated_claim(demo_repo):
    pack = ledger.render_pack(demo_repo, include_gated=True)
    ids = {c["id"] for c in pack["claims"]}
    assert "peer_rank" in ids
    assert pack["gated_out"] == []
    assert pack["tier_default"] == "includes-gated"


def test_render_fail_closed_on_unverifiable_metric(tmp_path):
    """A claim binding a metric_key absent from the snapshot must refuse to render."""
    repo = tmp_path / "repo"
    (repo / "repo-metrics" / "snapshots").mkdir(parents=True)
    (repo / "repo-metrics" / "catalog").mkdir(parents=True)
    (repo / "repo-metrics" / "snapshots" / "metrics-2026-07-14.json").write_text(
        json.dumps(
            {
                "as_of": "2026-07-14",
                "head_sha": "a" * 40,
                "metrics": {"scale": {"commits": 10}},
            }
        )
    )
    (repo / "repo-metrics" / "catalog" / "metrics-catalog.json").write_text(
        json.dumps({"metrics": []})
    )
    (repo / "claims-map.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "id": "ghost",
                        "metric_key": "quality.coverage_pct",
                        "framing": "{value}% coverage",
                        "public_safe": True,
                    }
                ]
            }
        )
    )
    with pytest.raises(ledger.UnverifiableClaimError):
        ledger.render_pack(str(repo))


def test_template_renderer_substitutes_surfaced_tokens(honest_pack):
    out = ledger.render_template("We have {{claim:commits}} and {{claim:coverage}}.", honest_pack)
    assert "128 commits" in out
    assert "84.2% line coverage" in out


def test_template_renderer_fail_closed_on_gated_token(honest_pack):
    with pytest.raises(ledger.RenderError):
        ledger.render_template("Ranked {{claim:peer_rank}}.", honest_pack)


def test_template_renderer_fail_closed_on_unknown_token(honest_pack):
    with pytest.raises(ledger.RenderError):
        ledger.render_template("Mystery {{claim:does_not_exist}}.", honest_pack)


def test_template_renderer_include_gated_allows_gated_token(demo_repo):
    pack = ledger.render_pack(demo_repo, include_gated=True)
    out = ledger.render_template("Ranked {{claim:peer_rank}}.", pack, include_gated=True)
    assert "above field median" in out


def test_honest_pack_validates_against_schema(honest_pack):
    errors = ledger.validate_schema(honest_pack)
    hard = [e for e in errors if not e.startswith("jsonschema not installed")]
    assert hard == [], hard


def test_bundled_schema_matches_published(honest_pack):
    """The package-bundled schema must be byte-identical to the published one."""
    with open(ledger.schema_path(), encoding="utf-8") as fh:
        bundled = fh.read()
    with open(SCHEMA_REPO, encoding="utf-8") as fh:
        published = fh.read()
    assert bundled == published
