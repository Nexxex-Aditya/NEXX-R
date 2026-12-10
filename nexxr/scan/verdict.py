"""Release verdict and coverage — computed server-side, never in the UI.

Rules (spec §08):
  * Any verified mandatory FAIL  -> FAIL  (even if other required checks are missing).
  * PASS requires every mandatory check to complete and pass.
  * Otherwise (a required check errored, was skipped, or is missing) -> INSUFFICIENT.
A run with zero findings because a required scanner failed is INSUFFICIENT, not a pass.
"""

from __future__ import annotations

from collections.abc import Sequence

from .model import CaseOutcome, CheckCase, Verdict


def compute_verdict(cases: Sequence[CheckCase]) -> str:
    mandatory = [c for c in cases if c.mandatory]
    if not mandatory:
        return Verdict.INSUFFICIENT.value
    if any(c.outcome == CaseOutcome.FAIL.value for c in mandatory):
        return Verdict.FAIL.value
    if all(c.outcome == CaseOutcome.PASS.value for c in mandatory):
        return Verdict.PASS.value
    return Verdict.INSUFFICIENT.value


def coverage(cases: Sequence[CheckCase]) -> tuple[int, int]:
    """(required checks that completed, total required checks)."""
    mandatory = [c for c in cases if c.mandatory]
    done = sum(1 for c in mandatory if c.completed)
    return done, len(mandatory)
