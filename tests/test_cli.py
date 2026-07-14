"""End-to-end CLI tests: honest pack GREEN (exit 0), every tamper RED (exit 1)."""

from __future__ import annotations

import pytest

from claims_auditor import cli

from conftest import FALSE_GREEN_DIR, HONEST_PACK, TAMPER_DIR


def _check(evidence, demo_repo):
    return cli.main(["check", "--evidence", str(evidence), "--repo", demo_repo])


def test_cli_honest_pack_green(demo_repo, capsys):
    rc = _check(HONEST_PACK, demo_repo)
    out = capsys.readouterr().out
    assert rc == 0
    assert "overall verdict — GREEN" in out


@pytest.mark.parametrize(
    "fixture,needle",
    [
        ("tamper-edited-value.json", "value tampered"),
        ("tamper-forged-sha.json", "provenance mismatch"),
        ("tamper-leaked-gated-claim.json", "gated-set drift"),
        ("tamper-author-coupled.json", "author-coupled"),
    ],
)
def test_cli_tamper_fixtures_red(demo_repo, capsys, fixture, needle):
    rc = _check(TAMPER_DIR / fixture, demo_repo)
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "overall verdict — RED" in out
    assert needle in out


def test_cli_false_green_standalone_red(demo_repo, capsys):
    rc = cli.main(
        [
            "false-green",
            "--repo",
            demo_repo,
            "--receipt",
            str(FALSE_GREEN_DIR / "receipt-zero-verified.json"),
        ]
    )
    out = capsys.readouterr().out
    assert rc == 1
    assert "GATE RED" in out


def test_cli_render_roundtrip(tmp_path, demo_repo, capsys):
    out_path = tmp_path / "evidence.json"
    rc = cli.main(["render", "--repo", demo_repo, "--out", str(out_path)])
    assert rc == 0
    assert out_path.exists()
    # The freshly rendered pack must pass check.
    rc2 = _check(out_path, demo_repo)
    assert rc2 == 0


def test_cli_report_fail_closed_on_gated_token(tmp_path, demo_repo):
    template = tmp_path / "t.md"
    template.write_text("Ranked {{claim:peer_rank}}.")
    rc = cli.main(
        ["report", "--evidence", str(HONEST_PACK), "--template", str(template)]
    )
    assert rc == 1  # gated token, fail-closed


def test_cli_report_renders_surfaced_tokens(tmp_path, demo_repo, capsys):
    template = tmp_path / "t.md"
    template.write_text("We shipped {{claim:commits}}.")
    rc = cli.main(["report", "--evidence", str(HONEST_PACK), "--template", str(template)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "128 commits" in out
