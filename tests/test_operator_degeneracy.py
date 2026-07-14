"""Tests for the operator-degeneracy / author-coupled honesty gate."""

from __future__ import annotations

import copy

from claims_auditor import operator_degeneracy

from conftest import TAMPER_DIR, load_fixture


def test_honest_pack_is_green(honest_pack, demo_repo):
    result = operator_degeneracy.run_operator_degeneracy(honest_pack, demo_repo)
    assert result.ok
    # author_share IS surfaced, but as context_only -> allowed.
    assert result.claims_checked == 6


def test_author_coupled_without_context_only_is_red(demo_repo):
    pack = load_fixture(TAMPER_DIR / "tamper-author-coupled.json")
    result = operator_degeneracy.run_operator_degeneracy(pack, demo_repo)
    assert not result.ok
    assert any("author-coupled" in f and "author_share" in f for f in result.fails)


def test_surfacing_drop_here_metric_is_red(honest_pack, demo_repo):
    pack = copy.deepcopy(honest_pack)
    pack["claims"].append(
        {
            "id": "retired",
            "metric_key": "scale.retired_metric",
            "kind": "metric",
            "value": 3,
            "as_of": "2026-07-14",
            "head_sha": "a" * 40,
            "tier": "public",
            "verdict": "DROP-HERE",
            "context_only": False,
            "text": "3 retired things",
        }
    )
    result = operator_degeneracy.run_operator_degeneracy(pack, demo_repo)
    assert not result.ok
    assert any("DROP-HERE" in f for f in result.fails)


def test_surfacing_defer_delivery_metric_is_red(honest_pack, demo_repo):
    pack = copy.deepcopy(honest_pack)
    pack["claims"].append(
        {
            "id": "deploys",
            "metric_key": "delivery.deploy_success_pct",
            "kind": "metric",
            "value": 61.0,
            "unit": "percent",
            "as_of": "2026-07-14",
            "head_sha": "a" * 40,
            "tier": "public",
            "verdict": "DEFER",
            "context_only": False,
            "text": "61.0% deploy success",
        }
    )
    result = operator_degeneracy.run_operator_degeneracy(pack, demo_repo)
    assert not result.ok
    assert any("DEFER delivery" in f for f in result.fails)
