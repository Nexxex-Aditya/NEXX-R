"""Roles can query the knowledge layer via browse/resolve tools (Phase 11)."""

from __future__ import annotations

from nexxr.agent import Planner
from nexxr.agent.tools.knowledge import knowledge_tools
from nexxr.contracts.tools import ToolContext
from nexxr.db.memory import InMemoryAssetStore, InMemoryExplorationStore
from nexxr.ontology import InProcessOntologyClient, OntologyWorkspace, SemanticStore, Term
from nexxr.runtime.providers.fake import FakeProvider, text_response, tool_response


def _client(tmp_path) -> InProcessOntologyClient:
    ws = OntologyWorkspace(tmp_path)
    store = SemanticStore(version="ontology_v0")
    store.terms["login"] = Term(id="login", name="login endpoint", kind="endpoint",
                                definition="authenticates a session; must rate-limit")
    ws.save_version(store)
    ws.set_active("ontology_v0")
    return InProcessOntologyClient(ws)


async def test_browse_tool_returns_concept(tmp_path) -> None:
    (browse, _resolve) = knowledge_tools(_client(tmp_path))
    result = await browse.run(ToolContext(task_id="t", role="planner"), {"query": "login"})
    assert "login endpoint" in str(result.content)


async def test_resolve_tool_grounds_mention(tmp_path) -> None:
    (_browse, resolve) = knowledge_tools(_client(tmp_path))
    result = await resolve.run(ToolContext(task_id="t", role="planner"), {"mentions": ["login"]})
    assert '"resolved": true' in str(result.content)


async def test_planner_can_consult_the_ontology(tmp_path) -> None:
    exploration = InMemoryExplorationStore()
    exploration.seed_goal("prove /login is safe")
    planner = Planner(
        FakeProvider([
            tool_response("browse_semantics", {"query": "login"}),   # consult knowledge
            tool_response("prove_goal", {"goal_id": 1, "evidence": "knowledge said rate-limit is enforced"}),
            text_response("done"),
        ]),
        ontology=_client(tmp_path),
    )
    outcome = await planner.plan(
        task_id=1, assets=InMemoryAssetStore(), exploration=exploration,
        goal="prove /login is safe", triggers=[], hooks=None, emit=lambda _r: None,
    )
    assert outcome.goal_met is True
    # the ontology's grounded concept reached the model on the next turn
    blob = str([m.content for m in planner.provider.requests[1].messages])
    assert "login endpoint" in blob
