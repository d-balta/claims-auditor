"""``claims-auditor`` command-line entrypoint.

Subcommands
-----------
render        (re)generate a subject repo's evidence pack from its snapshot
check         run ALL gates on a committed pack (drift + degeneracy + sanity +
              false-green) — the umbrella honesty gate
drift-gate    only the regenerate-and-diff tamper check
false-green   only the "did the gate actually run?" meta-check
report        fail-closed {{claim:id}} template renderer

Exit code is 0 for GREEN (possibly WARN) and 1 for RED, so the command drops
straight into a CI ``if`` / ``&&`` chain.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Optional

from . import __version__, drift_gate, false_green, ledger, operator_degeneracy

GREEN = "GREEN"
RED = "RED"


def _load_pack(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _print_block(title: str, lines: list[str], prefix: str) -> None:
    for line in lines:
        print(f"{prefix}  {title}: {line}")


# --------------------------------------------------------------------------- #
# render
# --------------------------------------------------------------------------- #


def cmd_render(args: argparse.Namespace) -> int:
    try:
        pack = ledger.render_pack(
            args.repo, date=args.date, include_gated=args.include_gated
        )
    except ledger.RenderError as exc:
        print(f"render: FAIL — {exc}", file=sys.stderr)
        return 2
    out = args.out or ledger.default_pack_path(args.repo)
    import os

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(pack, fh, indent=2)
        fh.write("\n")
    print(
        f"render: wrote {out} — {len(pack['claims'])} claim(s), "
        f"gated_out={pack['gated_out']}, snapshot={pack['source']['snapshot_date']}"
    )
    return 0


# --------------------------------------------------------------------------- #
# check (umbrella)
# --------------------------------------------------------------------------- #


def cmd_check(args: argparse.Namespace) -> int:
    try:
        committed = _load_pack(args.evidence)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"check: FAIL — cannot read evidence pack {args.evidence}: {exc}", file=sys.stderr)
        return 1

    red = False

    # 1. schema
    schema_errors = ledger.validate_schema(committed)
    hard_schema = [e for e in schema_errors if not e.startswith("jsonschema not installed")]
    if hard_schema:
        red = True
        _print_block("schema", hard_schema, RED)
    else:
        for note in schema_errors:  # advisory (jsonschema missing)
            print(f"NOTE  schema: {note}")

    # 2. drift-gate  (writes the execution receipt)
    drift = drift_gate.run_drift_gate(
        committed, args.repo, tolerance=args.tolerance, strict_freshness=args.strict_freshness
    )
    false_green.write_receipt(
        args.repo,
        {
            "gate": drift.gate,
            "snapshot_date": drift.snapshot_date,
            "head_sha": drift.head_sha,
            "claims_verified": drift.claims_verified,
            "faithful_claims": drift.faithful_claims,
            "gated_out": drift.gated_out,
            "exit": 0 if drift.ok else 1,
            "error_class": drift.error_class,
            "first_error": drift.first_error,
        },
    )
    for warn in drift.warns:
        print(f"WARN  drift-gate: {warn}")
    if drift.fails:
        red = True
        _print_block("drift-gate", drift.fails, RED)
    print(drift.summary())

    # 3. operator-degeneracy
    degen = operator_degeneracy.run_operator_degeneracy(committed, args.repo)
    if degen.fails:
        red = True
        _print_block("operator-degeneracy", degen.fails, RED)
    print(degen.summary())

    # 4. check-claims (provenance / drift-vs-live / sanity)
    validation = ledger.validate_pack(committed, args.repo, tolerance=args.tolerance)
    for warn in validation.warns:
        print(f"WARN  check-claims: {warn}")
    if validation.fails:
        red = True
        _print_block("check-claims", validation.fails, RED)
    else:
        print(f"check-claims: GREEN — {len(committed.get('claims', []))} claim(s) sane")

    # 5. false-green meta-check (reads the receipt we just wrote)
    fg = false_green.run_false_green_check(args.repo, pack=committed)
    for warn in fg.warns:
        print(f"WARN  false-green: {warn}")
    if fg.fails:
        red = True
        _print_block("false-green", fg.fails, RED)
    print(fg.summary())

    verdict = RED if red else GREEN
    print(f"\nclaims-auditor: overall verdict — {verdict}")
    return 1 if red else 0


# --------------------------------------------------------------------------- #
# drift-gate (standalone)
# --------------------------------------------------------------------------- #


def cmd_drift_gate(args: argparse.Namespace) -> int:
    committed = _load_pack(args.evidence)
    drift = drift_gate.run_drift_gate(
        committed, args.repo, tolerance=args.tolerance, strict_freshness=args.strict_freshness
    )
    if not args.no_receipt:
        false_green.write_receipt(
            args.repo,
            {
                "gate": drift.gate,
                "snapshot_date": drift.snapshot_date,
                "head_sha": drift.head_sha,
                "claims_verified": drift.claims_verified,
                "faithful_claims": drift.faithful_claims,
                "gated_out": drift.gated_out,
                "exit": 0 if drift.ok else 1,
                "error_class": drift.error_class,
                "first_error": drift.first_error,
            },
        )
    for warn in drift.warns:
        print(f"WARN  {warn}")
    for fail in drift.fails:
        print(f"FAIL  {fail}")
    print(drift.summary())
    return 1 if drift.fails else 0


# --------------------------------------------------------------------------- #
# false-green (standalone)
# --------------------------------------------------------------------------- #


def cmd_false_green(args: argparse.Namespace) -> int:
    pack: Optional[dict[str, Any]] = None
    if args.evidence:
        pack = _load_pack(args.evidence)
    fg = false_green.run_false_green_check(args.repo, pack=pack, receipt_file=args.receipt)
    for warn in fg.warns:
        print(f"WARN  {warn}")
    for fail in fg.fails:
        print(f"FAIL  {fail}")
    print(fg.summary())
    return 1 if fg.fails else 0


# --------------------------------------------------------------------------- #
# report (fail-closed template renderer)
# --------------------------------------------------------------------------- #


def cmd_report(args: argparse.Namespace) -> int:
    pack = _load_pack(args.evidence)
    with open(args.template, encoding="utf-8") as fh:
        template = fh.read()
    try:
        rendered = ledger.render_template(template, pack, include_gated=args.include_gated)
    except ledger.RenderError as exc:
        print(f"report: FAIL — {exc}", file=sys.stderr)
        return 1
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(rendered)
        print(f"report: wrote {args.out}")
    else:
        sys.stdout.write(rendered)
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="claims-auditor",
        description="Generic, fail-closed honesty gate for a repo's public claims.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="regenerate a repo's evidence pack")
    p_render.add_argument("--repo", required=True, help="subject repo directory")
    p_render.add_argument("--date", help="snapshot date (default: latest)")
    p_render.add_argument("--include-gated", action="store_true")
    p_render.add_argument("--out", help="output path (default: <repo>/generated/evidence.json)")
    p_render.set_defaults(func=cmd_render)

    p_check = sub.add_parser("check", help="run all honesty gates on a committed pack")
    p_check.add_argument("--evidence", required=True, help="committed evidence pack to audit")
    p_check.add_argument("--repo", required=True, help="subject repo directory")
    p_check.add_argument("--tolerance", type=float, default=0.5)
    p_check.add_argument("--strict-freshness", action="store_true")
    p_check.set_defaults(func=cmd_check)

    p_drift = sub.add_parser("drift-gate", help="regenerate-and-diff tamper check only")
    p_drift.add_argument("--evidence", required=True)
    p_drift.add_argument("--repo", required=True)
    p_drift.add_argument("--tolerance", type=float, default=0.5)
    p_drift.add_argument("--strict-freshness", action="store_true")
    p_drift.add_argument("--no-receipt", action="store_true", help="do not write a receipt")
    p_drift.set_defaults(func=cmd_drift_gate)

    p_fg = sub.add_parser("false-green", help="assert the last gate actually consumed reality")
    p_fg.add_argument("--repo", required=True)
    p_fg.add_argument("--evidence", help="pack to check receipt freshness against")
    p_fg.add_argument("--receipt", help="explicit receipt path (default: <repo>/generated/...)")
    p_fg.set_defaults(func=cmd_false_green)

    p_report = sub.add_parser("report", help="fail-closed {{claim:id}} template renderer")
    p_report.add_argument("--evidence", required=True)
    p_report.add_argument("--template", required=True)
    p_report.add_argument("--out", help="output path (default: stdout)")
    p_report.add_argument("--include-gated", action="store_true")
    p_report.set_defaults(func=cmd_report)

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
