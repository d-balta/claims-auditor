#!/usr/bin/env bash
# Run the full claims-auditor verification locally: pytest + the auditor on the
# demo pack (GREEN) + a negative control proving a tampered pack is rejected.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT"

export PYTHONPATH="src:tests${PYTHONPATH:+:$PYTHONPATH}"

echo "== pytest =="
python3 -m pytest -q

echo "== auditor on demo pack (expect GREEN, exit 0) =="
python3 -m claims_auditor.cli check \
  --evidence examples/demo-repo/generated/evidence.json \
  --repo examples/demo-repo

echo "== negative control: tampered pack MUST be rejected =="
if python3 -m claims_auditor.cli check \
     --evidence tests/fixtures/tamper/tamper-edited-value.json \
     --repo examples/demo-repo; then
  echo "FAIL: tampered pack was accepted" >&2
  exit 1
fi
echo "OK: tampered pack rejected"
echo "All checks passed."
