"""claims-auditor: a generic, fail-closed honesty gate for a repo's public claims.

Four mechanisms, each importable as a module:

- :mod:`claims_auditor.ledger`              schema + faithful render + fail-closed validate
- :mod:`claims_auditor.drift_gate`          regenerate-and-diff tamper detector
- :mod:`claims_auditor.false_green`         "did the gate actually run?" meta-check
- :mod:`claims_auditor.operator_degeneracy` author-coupled / degenerate-metric check

The console entrypoint is ``claims-auditor`` (:func:`claims_auditor.cli.main`).
"""

from __future__ import annotations

__version__ = "0.1.0"

from . import drift_gate, false_green, ledger, operator_degeneracy  # noqa: E402,F401

__all__ = [
    "__version__",
    "ledger",
    "drift_gate",
    "false_green",
    "operator_degeneracy",
]
