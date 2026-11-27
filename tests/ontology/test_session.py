"""Evolution session: state machine + publication gate (provenance, protocol, decision)."""

from __future__ import annotations

import pytest

from nexxr.ontology.models import Term
from nexxr.ontology.session import EvolutionError, EvolutionSession
from nexxr.ontology.store import OntologyWorkspace, SemanticStore


def _ws(tmp_path) -> OntologyWorkspace:
    ws = OntologyWorkspace(tmp_path)
    parent = SemanticStore(version="ontology_v0")
    parent.terms["t"] = Term(id="t", name="login")
    ws.save_version(parent)
    ws.set_active("ontology_v0")
    candidate = SemanticStore(version="cand")
    candidate.terms["t"] = Term(id="t", name="login (clarified)")
    ws.save_version(candidate)
    return ws


def _binary(successes, n):
    return [1.0] * successes + [0.0] * (n - successes)


def _good_gate_input() -> dict:
    return {"protocol": "ground_truth", "provenance": "nexxr.benchmark",
            "unacceptable_regressions": False,
            "parent_scores": _binary(12, 20), "candidate_scores": _binary(18, 20)}


def test_accept_publishes_and_activates(tmp_path) -> None:
    ws = _ws(tmp_path)
    session = EvolutionSession(ws, parent="ontology_v0")
    session.begin_round("cand")
    session.record_evaluation(_good_gate_input())
    target = session.accept()
    assert target == "ontology_v1"
    assert ws.active_version() == "ontology_v1"
    assert session.run.status == "accepted"


def test_accept_requires_recorded_evaluation(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0")
    session.begin_round("cand")
    with pytest.raises(EvolutionError):
        session.accept()  # no gate_input recorded


def test_accept_rejects_non_benchmark_provenance(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0")
    session.begin_round("cand")
    gi = _good_gate_input() | {"provenance": "the-agent-itself"}
    session.record_evaluation(gi)
    with pytest.raises(EvolutionError):
        session.accept()  # self-reported scores are refused


def test_accept_rejects_noisy_win(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0")
    session.begin_round("cand")
    gi = _good_gate_input() | {"parent_scores": _binary(10, 20), "candidate_scores": _binary(11, 20)}
    session.record_evaluation(gi)
    with pytest.raises(EvolutionError):
        session.accept()  # gate decision is reject (noise)


def test_accept_requires_regressions_ruled_out(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0")
    session.begin_round("cand")
    gi = _good_gate_input() | {"unacceptable_regressions": None}
    session.record_evaluation(gi)
    with pytest.raises(EvolutionError):
        session.accept()


def test_reject_keeps_running(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0")
    session.begin_round("cand")
    session.reject("not better")
    assert session.must_continue() is True
    assert session.run.rejects == 1


def test_incomplete_requires_legit_reason(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0")
    with pytest.raises(EvolutionError):
        session.mark_incomplete("i_just_gave_up")
    session.mark_incomplete("budget_exhausted")
    assert session.run.status == "incomplete"
    assert session.must_continue() is False


def test_protocol_mismatch_rejected(tmp_path) -> None:
    session = EvolutionSession(_ws(tmp_path), parent="ontology_v0", acceptance_protocol="llm_judge")
    session.begin_round("cand")
    session.record_evaluation(_good_gate_input())  # ground_truth != frozen llm_judge
    with pytest.raises(EvolutionError):
        session.accept()
