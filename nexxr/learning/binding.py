"""Bind the self-improvement loop to real NEXX-R pieces.

`EngineLearningHooks` implements `LearningLoopHooks` using the engine's own roles — the
**Actor is a Worker**, the **Verifier is a Retester** — practising against **owned lab
sandboxes** only, and distilling confirmed findings into an **ontology Candidate** that
becomes the new memory. The Candidate is adopted only later, through the benchmark-gated
evolution session (Phase 9) — live practice proposes, the benchmark adopts.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from itertools import count
from typing import Any

from ..contracts.learning import ActorLearning, Verdict, Verification
from ..contracts.product import Artifact, Sandbox
from ..contracts.stores import AssetStore, ExplorationStore, FindingRecorder, Node
from ..db.memory import InMemoryAssetStore, InMemoryExplorationStore, InMemoryFindingRecorder
from ..gate.scope import SandboxScopeAuthority
from ..guard import build_guard
from ..ontology.models import FAMILIES, Term
from ..ontology.store import OntologyWorkspace, SemanticStore

_VERDICT = {"reproduced": Verdict.PASS, "fixed": Verdict.FAIL, "inconclusive": Verdict.UNRESOLVED}


@dataclass
class LabEnv:
    sandbox: Sandbox
    exploration: ExplorationStore
    assets: AssetStore
    findings: FindingRecorder
    intent: Node


class EngineLearningHooks:
    def __init__(
        self,
        *,
        lab_provider: Any,
        lab_artifact: Artifact,
        worker_factory: Callable[[], Any],
        retester_factory: Callable[[FindingRecorder], Any],
        workspace: OntologyWorkspace | None = None,
        learn_on_pass: bool = True,
        events: list | None = None,
    ) -> None:
        self._lab_provider = lab_provider
        self._lab_artifact = lab_artifact
        self._worker_factory = worker_factory
        self._retester_factory = retester_factory
        self._workspace = workspace
        self._learn_on_pass = learn_on_pass
        self.events = events if events is not None else []
        self._task_ids = count(1)

    async def fresh_target_environment(self, direction: str, cycle: int) -> LabEnv:
        sandbox = await self._lab_provider.provision(self._lab_artifact)  # owned lab only
        exploration = InMemoryExplorationStore()
        intent_id = await exploration.add_intent({"text": direction}, 0, [], "curriculum")
        intent = await exploration.node_detail(intent_id)
        assert intent is not None  # just created on the line above
        return LabEnv(sandbox, exploration, InMemoryAssetStore(), InMemoryFindingRecorder(), intent)

    async def release_environment(self, environment: LabEnv) -> None:
        await self._lab_provider.teardown(environment.sandbox.id)

    async def fresh_target_actor(self, memory: Any, cycle: int) -> Any:
        return self._worker_factory()

    async def fresh_target_verifier(self, environment: LabEnv, direction: str, cycle: int) -> Any:
        return self._retester_factory(environment.findings)

    async def actor_work(self, actor: Any, verifier: Any, environment: LabEnv, direction: str) -> Any:
        guard = build_guard(authority=SandboxScopeAuthority(), sandbox=environment.sandbox)
        return await actor.execute(
            name="actor", task_id=next(self._task_ids), assets=environment.assets,
            exploration=environment.exploration, findings=environment.findings,
            intent=environment.intent, hooks=guard, emit=lambda _r: None,
        )

    async def verifier_verify(self, verifier: Any, environment: LabEnv, direction: str, output: Any) -> Verification:
        findings = await environment.findings.list_findings()
        if not findings:
            return Verification(Verdict.FAIL, "no finding was produced to verify")
        verdict_str = await verifier.retest(finding_id=findings[0].id, conditions={})
        return Verification(_VERDICT.get(verdict_str, Verdict.UNRESOLVED), f"retest verdict: {verdict_str}")

    def learn_on_pass(self) -> bool:
        return self._learn_on_pass

    async def actor_learn(self, actor, environment, direction, output, verdict, report, memory) -> ActorLearning:
        if self._workspace is None:
            return ActorLearning(memory=(memory or 0) + 1, notes="noted (no ontology workspace)")
        candidate = await self._distill(environment, memory)
        return ActorLearning(memory=candidate, notes="distilled confirmed findings into a candidate")

    def on_event(self, event: str, payload: dict[str, Any]) -> None:
        self.events.append((event, payload))

    # --- memory = an ontology Candidate -------------------------------------
    async def _distill(self, environment: LabEnv, memory: Any) -> str:
        # Invariant: only reached from actor_learn when a workspace is configured.
        assert self._workspace is not None, "_distill requires an ontology workspace"
        parent = memory if isinstance(memory, str) and memory else self._workspace.active_version()
        base = self._workspace.load_version(parent) if parent else SemanticStore(version="base")
        candidate = SemanticStore(version=f"candidate_{secrets.token_hex(6)}")
        for name in FAMILIES:
            candidate.family(name).update(base.family(name))
        for finding in await environment.findings.list_findings():
            term_id = f"lesson_{finding.id}_{secrets.token_hex(3)}"
            candidate.terms[term_id] = Term(
                id=term_id, name=finding.summary, kind="lesson",
                definition=f"Confirmed {finding.vuln_class or 'issue'}: {finding.summary}",
            )
        self._workspace.save_version(candidate)
        return candidate.version
