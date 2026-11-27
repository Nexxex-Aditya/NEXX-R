"""Engine-bound self-improvement: Worker=Actor, Retester=Verifier, memory=candidate."""

from __future__ import annotations

from nexxr.agent import Retester, Worker
from nexxr.benchmark import ScoredBenchmarkAdapter
from nexxr.contracts.learning import LearningLoopHooks, Verdict
from nexxr.contracts.product import Artifact, ArtifactKind, VerificationStatus
from nexxr.learning import EngineLearningHooks, run_deep_loop
from nexxr.ontology import EvolutionSession
from nexxr.ontology.models import Term
from nexxr.ontology.store import OntologyWorkspace, SemanticStore
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response
from nexxr.sandbox import LocalSandboxProvider


def _lab_artifact() -> Artifact:
    return Artifact(id="lab_1", org_id="owner", kind=ArtifactKind.APP, digest="d",
                    verification=VerificationStatus.VERIFIED, metadata={"surfaces": ["lab:8080"]})


def _worker() -> Worker:
    return Worker(FakeProvider([
        tool_response("add_finding", {"summary": "XSS in lab /login", "severity": "high", "vuln_class": "xss"}),
        text_response("done"),
    ]))


def _retester(findings) -> Retester:
    return Retester(FakeProvider([
        tool_response("record_verdict", {"verdict": "reproduced"}),
        text_response("confirmed"),
    ]), findings)


def _hooks(workspace=None) -> EngineLearningHooks:
    return EngineLearningHooks(
        lab_provider=LocalSandboxProvider(), lab_artifact=_lab_artifact(),
        worker_factory=_worker, retester_factory=_retester, workspace=workspace,
    )


def test_hooks_satisfy_protocol() -> None:
    assert isinstance(_hooks(), LearningLoopHooks)


async def test_deep_cycle_passes_and_learns() -> None:
    hooks = _hooks()  # no workspace -> memory is a simple counter
    result = await run_deep_loop(hooks, direction="assess lab /login", memory=0, max_cycles=3)
    assert result.status == "ready"
    assert result.final_verdict is Verdict.PASS
    assert result.memory == 1                      # learned once on the pass
    assert ("target_verified", {"cycle": 1, "verdict": "pass"}) in hooks.events


async def test_cycle_distils_candidate_then_benchmark_gate_publishes(tmp_path) -> None:
    ws = OntologyWorkspace(tmp_path)
    base = SemanticStore(version="ontology_v0")
    base.terms["seed"] = Term(id="seed", name="seed concept")
    ws.save_version(base)
    ws.set_active("ontology_v0")

    hooks = _hooks(workspace=ws)
    result = await run_deep_loop(hooks, direction="assess lab /login", memory="ontology_v0", max_cycles=2)
    assert result.status == "ready"

    candidate = result.memory  # a candidate_<hex> version produced by distillation
    assert candidate in ws.list_versions()
    cand_store = ws.load_version(candidate)
    assert any(t.kind == "lesson" for t in cand_store.terms.values())  # the finding became a lesson

    # the candidate is adopted only through the benchmark-gated session (not self-approved)
    def score(version: str, case: str) -> float:
        good = {"ontology_v0": 10, candidate: 18}.get(version, 0)
        return 1.0 if int(case) < good else 0.0

    gate_input = ScoredBenchmarkAdapter(score, cases=[str(i) for i in range(20)]).gate_input("ontology_v0", candidate)
    session = EvolutionSession(ws, parent="ontology_v0")
    session.begin_round(candidate)
    session.record_evaluation(gate_input)
    published = session.accept()

    assert published == "ontology_v1"
    assert ws.active_version() == "ontology_v1"
    # the published version carries the distilled lesson forward
    assert any(t.kind == "lesson" for t in ws.load_active().terms.values())
