"""The evolution gate: decide whether a Candidate beats its Parent.

Two protocols, both strict:

  * **ground_truth** — accept only when the candidate mean beats the parent AND, for
    binary (pass/fail) scores, the candidate's Wilson 95% lower bound clears the parent
    mean. This rejects a candidate that merely ties or wins by noise — the gap a plain
    ``mean > mean`` comparison leaves open.
  * **llm_judge** — accept only when the candidate wins strictly more non-tie tasks and
    records zero critical errors, judged blind (answers A/B-anonymized).

The provenance check (scores must come from the held-out benchmark) is enforced by the
evolution session before publication, so the gate here is a pure decision.
"""

from __future__ import annotations

import math
import random
from typing import Any


def _mean(values: list[float]) -> float:
    if not values:
        raise ValueError("empty score list")
    return sum(values) / len(values)


def wilson_bounds(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if n == 0:
        return (0.0, 1.0)
    phat = successes / n
    denom = 1 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    half = (z * math.sqrt(phat * (1 - phat) / n + z * z / (4 * n * n))) / denom
    return (max(0.0, center - half), min(1.0, center + half))


class EvaluationGate:
    @staticmethod
    def decide_gt(parent_scores: list[float], candidate_scores: list[float], *, min_delta: float = 0.0) -> dict[str, Any]:
        if not parent_scores or not candidate_scores:
            raise ValueError("parent and candidate scores must be non-empty")
        pm, cm = _mean(parent_scores), _mean(candidate_scores)
        delta = cm - pm
        result: dict[str, Any] = {
            "parent_score": pm, "candidate_score": cm, "delta": delta, "protocol": "ground_truth",
        }
        binary = all(v in (0, 0.0, 1, 1.0) for v in [*parent_scores, *candidate_scores])
        if binary:
            low, _high = wilson_bounds(int(sum(candidate_scores)), len(candidate_scores))
            result["candidate_wilson_low"] = low
            result["accept"] = bool(cm > pm and low > pm and delta >= min_delta)
        else:
            result["accept"] = bool(cm > pm and delta >= max(min_delta, 1e-9))
        return result

    @staticmethod
    def decide_judge(verdicts: list[dict[str, Any]]) -> dict[str, Any]:
        w_c = w_p = ties = errors = 0
        for verdict in verdicts:
            winner = verdict.get("winner")
            if winner == "candidate":
                w_c += 1
            elif winner == "parent":
                w_p += 1
            else:
                ties += 1
            if verdict.get("critical_error"):
                errors += 1
        return {
            "accept": bool(errors == 0 and w_c > w_p),
            "candidate_wins": w_c, "parent_wins": w_p, "ties": ties,
            "candidate_critical_errors": errors, "protocol": "llm_judge",
        }

    # ---- blind A/B helpers (so a judge never sees which side is which) -------
    @staticmethod
    def anonymize(parent_answer: Any, candidate_answer: Any, swap: bool | None = None) -> dict[str, Any]:
        candidate_first = random.random() < 0.5 if swap is None else bool(swap)
        if candidate_first:
            return {"A": candidate_answer, "B": parent_answer, "A_is": "candidate", "B_is": "parent"}
        return {"A": parent_answer, "B": candidate_answer, "A_is": "parent", "B_is": "candidate"}

    @staticmethod
    def decode(judgment: dict[str, Any], mapping: dict[str, str]) -> dict[str, Any]:
        winner = judgment.get("winner")
        decoded = mapping.get(f"{winner}_is", "tie") if winner in ("A", "B") else "tie"
        raw = judgment.get("critical_error")
        if raw in ("A", "B"):
            critical = mapping.get(f"{raw}_is") == "candidate"
        else:
            critical = bool(raw)
        return {"winner": decoded, "critical_error": critical, "reason": judgment.get("reason", "")}
