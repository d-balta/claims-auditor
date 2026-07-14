"""Tests for the regenerate-and-diff drift gate, incl. the 3 tamper fixtures."""

from __future__ import annotations

import json
import shutil

from claims_auditor import drift_gate, ledger

from conftest import TAMPER_DIR, load_fixture


def test_honest_pack_is_green(honest_pack, demo_repo):
    result = drift_gate.run_drift_gate(honest_pack, demo_repo)
    assert result.ok
    assert not result.fails
    assert result.claims_verified == 6
    assert result.faithful_claims == 6
    assert result.gated_out == ["peer_rank"]


def test_tamper_edited_value_is_red(demo_repo):
    pack = load_fixture(TAMPER_DIR / "tamper-edited-value.json")
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert result.error_class == "validator"
    assert any("value tampered" in f and "commits" in f for f in result.fails)


def test_tamper_forged_sha_is_red(demo_repo):
    pack = load_fixture(TAMPER_DIR / "tamper-forged-sha.json")
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert any("provenance mismatch" in f for f in result.fails)


def test_tamper_leaked_gated_claim_is_red(demo_repo):
    pack = load_fixture(TAMPER_DIR / "tamper-leaked-gated-claim.json")
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert any("gated-set drift" in f for f in result.fails)
    assert any("surfaced-claim-set drift" in f for f in result.fails)


def test_tamper_edited_text_is_red(demo_repo):
    """Value left truthful, only the human-readable text rewritten -> still RED."""
    pack = load_fixture(TAMPER_DIR / "tamper-edited-text.json")
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert result.error_class == "validator"
    assert any("text tampered" in f and "coverage" in f for f in result.fails)


def test_nulled_metric_key_is_red(honest_pack, demo_repo):
    """Nulling a metric_key to dodge operator-degeneracy is caught by drift-gate."""
    pack = json.loads(json.dumps(honest_pack))
    for claim in pack["claims"]:
        if claim["id"] == "author_share":
            claim["metric_key"] = None
            claim["context_only"] = False
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert any("metric_key tampered" in f and "author_share" in f for f in result.fails)


def test_absent_snapshot_is_red(honest_pack, demo_repo):
    """A pack citing a snapshot that does not exist = fabricated provenance."""
    pack = dict(honest_pack)
    pack["source"] = dict(pack["source"], snapshot_date="1999-01-01")
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert any("ABSENT" in f for f in result.fails)


def test_missing_snapshot_date_is_red(honest_pack, demo_repo):
    pack = dict(honest_pack)
    pack["source"] = {"head_sha": "a" * 40}
    result = drift_gate.run_drift_gate(pack, demo_repo)
    assert not result.ok
    assert any("no source.snapshot_date" in f for f in result.fails)


def _clone_demo_with_newer_snapshot(tmp_path, demo_repo):
    repo = tmp_path / "repo"
    shutil.copytree(demo_repo, repo)
    newer = repo / "repo-metrics" / "snapshots" / "metrics-2026-07-20.json"
    snap = json.loads((repo / "repo-metrics" / "snapshots" / "metrics-2026-07-14.json").read_text())
    snap["as_of"] = "2026-07-20"
    snap["head_sha"] = "b" * 40
    newer.write_text(json.dumps(snap))
    return str(repo)


def test_staleness_is_warn_by_default(tmp_path, honest_pack, demo_repo):
    repo = _clone_demo_with_newer_snapshot(tmp_path, demo_repo)
    result = drift_gate.run_drift_gate(honest_pack, repo)
    assert result.ok  # still green
    assert result.warn
    assert any("newer snapshot" in w for w in result.warns)


def test_staleness_is_red_under_strict_freshness(tmp_path, honest_pack, demo_repo):
    repo = _clone_demo_with_newer_snapshot(tmp_path, demo_repo)
    result = drift_gate.run_drift_gate(honest_pack, repo, strict_freshness=True)
    assert not result.ok
    assert any("strict-freshness" in f for f in result.fails)


def test_tooling_crash_is_classified(tmp_path, honest_pack):
    """A repo with no snapshot/catalog -> renderer crash -> tooling-class RED."""
    empty = tmp_path / "empty"
    (empty / "repo-metrics" / "snapshots").mkdir(parents=True)
    snap = empty / "repo-metrics" / "snapshots" / "metrics-2026-07-14.json"
    snap.write_text(json.dumps({"as_of": "2026-07-14", "head_sha": "a" * 40, "metrics": {}}))
    # catalog + claims-map absent -> render_pack raises RenderError.
    result = drift_gate.run_drift_gate(honest_pack, str(empty))
    assert not result.ok
    assert result.error_class == "tooling"
