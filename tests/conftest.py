"""Shared pytest fixtures for the claims-auditor suite."""

from __future__ import annotations

import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEMO_REPO = ROOT / "examples" / "demo-repo"
HONEST_PACK = DEMO_REPO / "generated" / "evidence.json"
TAMPER_DIR = ROOT / "tests" / "fixtures" / "tamper"
FALSE_GREEN_DIR = ROOT / "tests" / "fixtures" / "false-green"
SCHEMA_REPO = ROOT / "schema" / "claims-ledger.schema.json"


@pytest.fixture
def demo_repo() -> str:
    return str(DEMO_REPO)


@pytest.fixture
def honest_pack() -> dict:
    with open(HONEST_PACK, encoding="utf-8") as fh:
        return json.load(fh)


@pytest.fixture
def tamper_dir() -> pathlib.Path:
    return TAMPER_DIR


def load_fixture(path: pathlib.Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
