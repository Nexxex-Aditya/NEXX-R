"""Knowledge-layer contracts.

Two surfaces:
  * `OntologyClient` — what the *runtime* uses at query time: `browse_semantics` and
    `resolve_semantics`. Roles reach these through the MCP client (`nexxr.mcp`) so
    the knowledge layer is swappable and auditable.
  * `EvolutionAdapter` + `EvaluationGate` — what the *evolution* run uses: evaluate
    one version and decide Parent vs Candidate. The held-out benchmark
    (`nexxr.benchmark`) implements the adapter so the gate consumes independent
    scores rather than the evolving agent's own report.

This is also how learned lessons are stored: a lesson becomes a grounded, versioned,
evidence-linked semantic object, not a flat text row.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class OntologyClient(Protocol):
    """Query-time semantic access. Bounded by design: no full-catalog dump."""

    async def browse_semantics(
        self, query: str, kind: str = "term", limit: int = 6, version: str | None = None
    ) -> dict[str, Any]:
        """Discover concepts relevant to the current step."""
        ...

    async def resolve_semantics(
        self, mentions: Sequence[str], context: str = "", version: str | None = None
    ) -> dict[str, Any]:
        """Resolve named concepts to grounded mappings + linked objects."""
        ...

    async def active_version(self) -> str: ...


@runtime_checkable
class EvolutionAdapter(Protocol):
    """Evaluate one knowledge version and return a comparable result. The result MUST
    carry a `gate_input` the gate can verify (paired scores + case ids, or judge
    verdicts) and a provenance stamp proving it came from the held-out benchmark."""

    def evaluate(
        self, subject: str, cases: Sequence[str] | None = None, output_hint: str | None = None
    ) -> dict[str, Any]:
        ...


@runtime_checkable
class EvaluationGate(Protocol):
    """Decide whether a Candidate beats its Parent. Two protocols, both strict:
      * ground_truth — candidate mean must beat the parent beyond the confidence
        margin, with paired unique case ids and finite scores;
      * llm_judge    — candidate wins strictly more non-tie tasks AND zero critical
        errors, judged blind (A/B anonymized).
    A gate whose scores did not come from `nexxr.benchmark` is rejected."""

    def decide_gt(self, parent_scores: list[float], candidate_scores: list[float]) -> dict[str, Any]: ...
    def decide_judge(self, verdicts: list[dict[str, Any]]) -> dict[str, Any]: ...
