"""Evolution gate: GT with Wilson margin + blind judge (Phase 9)."""

from __future__ import annotations

import pytest

from nexxr.ontology.evaluation import EvaluationGate, wilson_bounds


def _binary(successes: int, n: int) -> list[float]:
    return [1.0] * successes + [0.0] * (n - successes)


def test_wilson_bounds_narrow_for_large_n() -> None:
    low, high = wilson_bounds(18, 20)
    assert 0 < low < 0.9 < high <= 1.0


def test_clear_win_is_accepted() -> None:
    result = EvaluationGate.decide_gt(_binary(12, 20), _binary(18, 20))  # 0.60 -> 0.90
    assert result["accept"] is True
    assert result["candidate_wilson_low"] > result["parent_score"]


def test_tie_is_rejected() -> None:
    assert EvaluationGate.decide_gt(_binary(10, 20), _binary(10, 20))["accept"] is False


def test_noisy_win_is_rejected() -> None:
    # 0.50 -> 0.55 over 20: candidate's Wilson lower bound does not clear the parent mean
    result = EvaluationGate.decide_gt(_binary(10, 20), _binary(11, 20))
    assert result["accept"] is False


def test_min_delta_enforced() -> None:
    # a real win, but below a required margin
    assert EvaluationGate.decide_gt(_binary(10, 20), _binary(18, 20), min_delta=0.5)["accept"] is False


def test_empty_scores_rejected() -> None:
    with pytest.raises(ValueError):
        EvaluationGate.decide_gt([], [1.0])


def test_judge_accepts_more_wins_zero_errors() -> None:
    verdicts = [{"winner": "candidate", "critical_error": False},
                {"winner": "candidate", "critical_error": False},
                {"winner": "parent", "critical_error": False}]
    assert EvaluationGate.decide_judge(verdicts)["accept"] is True


def test_judge_rejects_on_critical_error() -> None:
    verdicts = [{"winner": "candidate", "critical_error": True},
                {"winner": "candidate", "critical_error": False}]
    assert EvaluationGate.decide_judge(verdicts)["accept"] is False


def test_judge_rejects_when_not_more_wins() -> None:
    verdicts = [{"winner": "candidate"}, {"winner": "parent"}]  # tie in wins
    assert EvaluationGate.decide_judge(verdicts)["accept"] is False


def test_anonymize_and_decode_round_trip() -> None:
    mapping = EvaluationGate.anonymize("parent-ans", "cand-ans", swap=True)
    assert mapping["A_is"] == "candidate"
    decoded = EvaluationGate.decode({"winner": "A", "critical_error": "A"}, mapping)
    assert decoded["winner"] == "candidate"
    assert decoded["critical_error"] is True
