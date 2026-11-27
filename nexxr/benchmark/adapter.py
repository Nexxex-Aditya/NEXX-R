"""Held-out benchmark adapter: the trustworthy source of evolution scores.

Scores a semantic version on a fixed case set and emits a ``gate_input`` stamped with
`PROVENANCE`, so the evolution session can prove the scores came from the benchmark and
not from the evolving agent itself. In production this drives the real analysis
benchmark; the contract is the same: a scoring function over held-out cases.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

PROVENANCE = "nexxr.benchmark"

ScoreCase = Callable[[str, str], float]  # (version, case_id) -> score in [0, 1]


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


class ScoredBenchmarkAdapter:
    def __init__(self, score_case: ScoreCase, cases: Sequence[str]) -> None:
        self._score = score_case
        self._cases = list(cases)

    def evaluate(self, subject: str, cases: Sequence[str] | None = None, output_hint: str | None = None) -> dict[str, Any]:
        case_ids = list(cases) if cases else self._cases
        scores = [float(self._score(subject, c)) for c in case_ids]
        return {
            "metrics": {"mean": _mean(scores), "n": len(scores)},
            "cases": case_ids,
            "scores": scores,
            "provenance": PROVENANCE,
        }

    def gate_input(self, parent: str, candidate: str, cases: Sequence[str] | None = None,
                   *, protocol: str = "ground_truth") -> dict[str, Any]:
        """Produce the paired, provenanced evaluation the evolution gate verifies."""
        case_ids = list(cases) if cases else self._cases
        parent_scores = [float(self._score(parent, c)) for c in case_ids]
        candidate_scores = [float(self._score(candidate, c)) for c in case_ids]
        unacceptable = _mean(candidate_scores) + 1e-9 < _mean(parent_scores)
        return {
            "protocol": protocol,
            "provenance": PROVENANCE,
            "unacceptable_regressions": bool(unacceptable),
            "case_ids": case_ids,
            "parent_scores": parent_scores,
            "candidate_scores": candidate_scores,
        }
