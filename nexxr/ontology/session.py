"""EvolutionSession: the lifecycle state machine for one evolution run.

Rules::

    running -- reject ----------------> running (next candidate)
    running -- accept ----------------> accepted (validate -> gate -> publish)
    running -- budget/external block -> incomplete (no publish)

A candidate is published only when it (a) loads (validation gate), (b) carries a
benchmark-provenanced evaluation that rules out unacceptable regressions, whose protocol
matches the run's frozen protocol, and (c) passes that protocol's decision. This is where
the "live proposes, benchmark adopts" rule and the self-scoring fix are enforced.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .evaluation import EvaluationGate
from .store import OntologyWorkspace

RUNNING = "running"
ACCEPTED = "accepted"
INCOMPLETE = "incomplete"

INCOMPLETE_REASONS = frozenset({
    "budget_exhausted", "user_interrupted", "missing_data", "missing_permissions",
    "unreliable_evaluation", "external_block",
})


class EvolutionError(RuntimeError):
    pass


@dataclass
class EvolutionRun:
    parent: str
    acceptance_protocol: str = "ground_truth"
    max_rounds: int = 8
    status: str = RUNNING
    round: int = 0
    current_candidate: str = ""
    rejects: int = 0
    accepted_version: str = ""
    end_reason: str = ""
    gate: dict[str, Any] | None = None
    gate_input: dict[str, Any] | None = field(default=None)


class EvolutionSession:
    def __init__(
        self,
        workspace: OntologyWorkspace,
        *,
        parent: str,
        acceptance_protocol: str = "ground_truth",
        max_rounds: int = 8,
        min_delta: float = 0.0,
        benchmark_provenance: str = "nexxr.benchmark",
    ) -> None:
        self.ws = workspace
        self.min_delta = min_delta
        self.provenance = benchmark_provenance
        self.run = EvolutionRun(parent=parent, acceptance_protocol=acceptance_protocol, max_rounds=max_rounds)

    def _require_running(self) -> None:
        if self.run.status != RUNNING:
            raise EvolutionError(f"run is {self.run.status}, not running")

    def must_continue(self) -> bool:
        return self.run.status == RUNNING

    def begin_round(self, candidate_version: str) -> int:
        self._require_running()
        if not candidate_version:
            raise EvolutionError("begin_round needs a candidate version")
        self.run.round += 1
        self.run.current_candidate = candidate_version
        self.run.gate_input = None
        return self.run.round

    def record_evaluation(self, gate_input: dict[str, Any]) -> None:
        self._require_running()
        if not self.run.current_candidate:
            raise EvolutionError("begin_round before recording an evaluation")
        self.run.gate_input = dict(gate_input)

    def reject(self, notes: str = "") -> None:
        """Reject the current candidate; the run stays running for the next round."""
        self._require_running()
        self.run.rejects += 1
        self.run.current_candidate = ""
        self.run.gate_input = None

    def mark_incomplete(self, reason: str) -> None:
        self._require_running()
        if reason not in INCOMPLETE_REASONS:
            raise EvolutionError(f"{reason!r} is not a legitimate incomplete reason")
        self.run.status = INCOMPLETE
        self.run.end_reason = reason

    def accept(self, new_version: str | None = None) -> str:
        self._require_running()
        candidate = self.run.current_candidate
        if not candidate:
            raise EvolutionError("no candidate under evaluation")
        # validation gate: the candidate must load.
        try:
            self.ws.load_version(candidate)
        except KeyError as exc:
            raise EvolutionError(f"candidate validation failed: {exc}") from exc
        gate = self._publication_gate()
        if not gate["accept"]:
            raise EvolutionError("candidate did not pass the evaluation gate")
        target = self.ws.publish(candidate, new_version)
        self.run.status = ACCEPTED
        self.run.accepted_version = target
        self.run.gate = gate
        return target

    def _publication_gate(self) -> dict[str, Any]:
        gi = self.run.gate_input
        if not isinstance(gi, dict):
            raise EvolutionError("record a candidate evaluation (gate_input) before publication")
        if gi.get("provenance") != self.provenance:
            raise EvolutionError("gate scores did not come from the held-out benchmark")
        if gi.get("unacceptable_regressions") is not False:
            raise EvolutionError("evaluation must explicitly rule out unacceptable regressions")
        protocol = gi.get("protocol")
        if protocol != self.run.acceptance_protocol:
            raise EvolutionError("gate protocol differs from the frozen acceptance protocol")
        if protocol == "ground_truth":
            parent = gi.get("parent_scores") or []
            candidate = gi.get("candidate_scores") or []
            if not parent or len(parent) != len(candidate):
                raise EvolutionError("gate needs equal-length paired scores")
            if any((isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v))
                   for v in [*parent, *candidate]):
                raise EvolutionError("gate scores must be finite numbers")
            return EvaluationGate.decide_gt(parent, candidate, min_delta=self.min_delta)
        if protocol == "llm_judge":
            verdicts = gi.get("verdicts") or []
            if not verdicts:
                raise EvolutionError("gate needs non-empty judge verdicts")
            return EvaluationGate.decide_judge(verdicts)
        raise EvolutionError(f"unknown evaluation protocol {protocol!r}")
