"""Tests for the false-green detector (pipeline-green != guard-executed)."""

from __future__ import annotations

import shutil

from claims_auditor import drift_gate, false_green

from conftest import FALSE_GREEN_DIR


def _write_real_receipt(repo, pack):
    result = drift_gate.run_drift_gate(pack, repo)
    false_green.write_receipt(
        repo,
        {
            "gate": result.gate,
            "snapshot_date": result.snapshot_date,
            "head_sha": result.head_sha,
            "claims_verified": result.claims_verified,
            "faithful_claims": result.faithful_claims,
            "gated_out": result.gated_out,
            "exit": 0 if result.ok else 1,
            "error_class": result.error_class,
            "first_error": result.first_error,
        },
    )


def test_real_receipt_is_green(tmp_path, honest_pack, demo_repo):
    repo = tmp_path / "repo"
    shutil.copytree(demo_repo, repo)
    _write_real_receipt(str(repo), honest_pack)
    result = false_green.run_false_green_check(str(repo), pack=honest_pack)
    assert result.ok
    assert result.claims_verified == 6


def test_zero_verified_receipt_is_red(demo_repo):
    result = false_green.run_false_green_check(
        demo_repo, receipt_file=str(FALSE_GREEN_DIR / "receipt-zero-verified.json")
    )
    assert not result.ok
    assert any("claims_verified=0" in f for f in result.fails)
    assert any("faithful_claims=0" in f for f in result.fails)


def test_missing_receipt_is_red(tmp_path):
    repo = tmp_path / "no-receipt"
    (repo / "generated").mkdir(parents=True)
    result = false_green.run_false_green_check(str(repo))
    assert not result.ok
    assert any("no gate receipt" in f for f in result.fails)


def test_tooling_crash_receipt_is_red_and_classified(tmp_path, demo_repo):
    repo = tmp_path / "repo"
    shutil.copytree(demo_repo, repo)
    false_green.write_receipt(
        str(repo),
        {
            "gate": "drift-gate",
            "snapshot_date": "2026-07-14",
            "head_sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            "claims_verified": 0,
            "faithful_claims": 0,
            "gated_out": [],
            "exit": 1,
            "error_class": "tooling",
            "first_error": "faithful regeneration failed: required file not found",
        },
    )
    result = false_green.run_false_green_check(str(repo))
    assert not result.ok
    assert result.error_class == "tooling"
    assert any("TOOLING-CRASH" in f for f in result.fails)


def test_stale_receipt_is_red(tmp_path, honest_pack, demo_repo):
    """A receipt whose snapshot_date does not match the pack under audit is stale."""
    repo = tmp_path / "repo"
    shutil.copytree(demo_repo, repo)
    false_green.write_receipt(
        str(repo),
        {
            "gate": "drift-gate",
            "snapshot_date": "2026-01-01",
            "head_sha": "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
            "claims_verified": 6,
            "faithful_claims": 6,
            "gated_out": ["peer_rank"],
            "exit": 0,
        },
    )
    result = false_green.run_false_green_check(str(repo), pack=honest_pack)
    assert not result.ok
    assert any("stale receipt" in f for f in result.fails)
