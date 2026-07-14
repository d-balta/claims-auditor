"""OPSEC structural gate: the tree must contain ZERO platform-derived strings.

This repo is a from-scratch, pattern-level reimplementation. It must never leak
the originating platform's product/tenant/host/handle names or its real evidence
figures.

The denylist is stored ONLY as **salted SHA-256 hashes** of the forbidden tokens —
never as plaintext or reconstructable fragments. This has two consequences the
earlier fragment-concatenation approach lacked:

  1. This test file contains no recoverable forbidden literal (whole or fragmented),
     so it can scan *itself* like any other file — there is no self-exclusion.
  2. The scan compares hashes of sliding-window substrings against the denylist, so
     a leak is detected without the forbidden literal ever appearing here or in the
     failure message (only a file path + a hash prefix is reported).

To add a token, compute ``sha256(SALT + token.lower().encode())`` OFFLINE (outside
this repo) and paste the hex digest below — do not commit the plaintext.
"""

from __future__ import annotations

import hashlib
import pathlib
from typing import Optional

ROOT = pathlib.Path(__file__).resolve().parent.parent

# A fixed, in-file salt is fine: the goal is that no forbidden literal appears in
# the tree, not to resist an offline brute force of a public denylist.
SALT = b"claims-auditor-opsec-v1::"

# Distinct lengths of every forbidden token (name/host/handle + figure). The scanner
# only needs to hash windows of these widths.
_WINDOW_LENGTHS = (4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 16, 17, 20, 23)

# Salted SHA-256 of each forbidden lowercased token. Plaintext lives nowhere in the
# repo. Covers: product/service/tenant/host/handle names, the private gitlab host,
# the two private IPs, the collaborator org + publication venue, and the real
# evidence-pack multiplier/percentage figures (the multiplier is denied only in its
# suffixed 'x'/'×' form, not as a bare 3-digit number, to avoid matching incidental
# digits/shas).
_FORBIDDEN_HASHES = frozenset(
    {
        "1218b826b9ba574ae66167e6eb0c90e26a5d026756ac90a787cf24a9abb62ae9",
        "8f197851791e3d0c5ff4551c11971e4c490ae8211912e85947d8d2f86ea5c2e8",
        "7d4b3a6eb7ebedc61f32e8502357d3e4c59fbb6c926a97065e407767f42b75d0",
        "e0bc3a8be00af4fb738c1607759fb4deeb9549581d1c427ae07675f706eb66ce",
        "3691275bfda5461a2d5cc737b840385a83d63349d857caecb02038ae03686e61",
        "35adc898f9aa457510ce2a811841305b78c8bad85c056e401703c735aec3c411",
        "549c64091b5b4e6e18bdf6fa4eb25e036243904c60b412bb84295d03502bf49f",
        "0addd2e0c49350e5486fb7cf266c9e3a31725532f8d54a5c059f8a604ab0261a",
        "278e644aecd09d91577c70c78561807186026db3d5e3de49d9b7d8a32db696b8",
        "8727a3b5684678523174ce13f6416c5aca9d7fd9a8c0a568cae6aaa7019ce902",
        "3a9455552830480d7654486ebef354d30dc5a8f9be8baa83230d071e2a8bcfdd",
        "d14e6c565e439b908419cf7e21d5620467e0b47d4f4fb9f48902b62c87597616",
        "2bc376ae168be12a08bb82249c00375c9b21f2b38c30403943ee7106e13a44f1",
        "8da66c9b303df3652d740cd57b9b8e4671a35c75777bbf034e4aac354e59dd71",
        "ceaac3647afeb761d686cd124194a2f040f68c113fcf8ce3660950a8515fc5e9",
        "cd237c9b899e8cbdb7f1417de1cc577e3e76478b74682f93cf90073141f79cc9",
        "ea7455c9f974e71ef423fbebae22f6b422a88c3527bb47faa8f6d63f1f4943e8",
        "393e7104148a92fc0cd4fc33e55d1c1c8f350733f0bf618ab10183e9437e1070",
        "2b32bfe70df0396d80ae9d8060c2d633cebeb1218c2180da3321c82778bbef2a",
        "0abce41757dfd4148ec9129dcf12084f280ece95480a25807d752f95767c6712",
        "884fce077900b99976cbc2bf228663f73d5fa78c487a5edcbd4890a923f56d01",
        "58cf29a6c22b3f6807f182d518b3b82b235a9e28fde4b4f402935b34979e3dec",
        "a8448224b29d58c2677937b68815e791f004e133b51117706d47e24f8a38f0ff",
        "105a7e73c08069fa8730972bc1a44772d739e9abbcdaf9a59711bfcd1a2a2089",
        "ebf1f89d6550ae93f06de53d73edae856b7de27c758c945281dccb2f87d2bf66",
    }
)

TEXT_SUFFIXES = {
    ".py", ".json", ".md", ".yml", ".yaml", ".toml", ".txt", ".cfg", ".sh", ".ini", "",
}
SKIP_DIRS = {
    ".git", "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build", ".egg-info",
    ".venv", "venv", ".tox", ".eggs", "node_modules", "site-packages",
}


def _tok_hash(token: str) -> str:
    return hashlib.sha256(SALT + token.encode("utf-8")).hexdigest()


def _scan_text(text: str, hashes: frozenset[str] | set[str], lengths) -> Optional[str]:
    """Return the hash-prefix of the first forbidden window found, else None.

    Never returns the offending substring itself — only its hash prefix — so a
    forbidden literal never surfaces in test output or CI logs.
    """
    low = text.lower()
    n = len(low)
    for length in lengths:
        if length > n:
            continue
        for i in range(n - length + 1):
            digest = _tok_hash(low[i : i + length])
            if digest in hashes:
                return digest[:12]
    return None


def _iter_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS or part.endswith(".egg-info") for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        yield path


def test_no_forbidden_platform_strings_in_tree():
    """No forbidden name/host/handle/figure anywhere in the published tree."""
    hits = []
    for path in _iter_files():
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        prefix = _scan_text(text, _FORBIDDEN_HASHES, _WINDOW_LENGTHS)
        if prefix is not None:
            hits.append(f"{path.relative_to(ROOT)}: forbidden token (hash {prefix}…)")
    assert not hits, "OPSEC leak (forbidden platform-derived token):\n" + "\n".join(hits)


def test_scanner_is_not_a_silent_noop():
    """Positive control: the sliding-window scanner actually detects a planted token.

    Uses a non-sensitive synthetic sentinel (not a forbidden literal) so this test
    proves the mechanism works without weakening the OPSEC property of the file.
    """
    sentinel = "widget-tally-opsec-sentinel"
    planted = frozenset({_tok_hash(sentinel)})
    lengths = (len(sentinel),)
    assert _scan_text(f"prefix {sentinel} suffix", planted, lengths) is not None
    assert _scan_text("nothing forbidden here", planted, lengths) is None
    # And the real denylist is non-empty and self-consistent in width.
    assert _FORBIDDEN_HASHES, "forbidden-hash denylist must not be empty"
    assert all(len(h) == 64 for h in _FORBIDDEN_HASHES)
