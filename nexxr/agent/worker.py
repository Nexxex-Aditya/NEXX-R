"""The worker role: execute ONE intent against the sandboxed artifact.

Claims nothing itself (the engine claims the intent and passes it in). Runs analysis
tools behind the gate, records facts and findings, and stops. Returns what it wrote so
the engine can account for it.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..contracts.agents import WriteCounts
from ..contracts.hooks import Hook, HookChain
from ..contracts.llm import LLMProvider
from ..contracts.ontology import OntologyClient
from ..contracts.stores import AssetStore, ExplorationStore, FindingRecorder, Node
from ..contracts.tools import Tool, ToolContext
from ..runtime.loop import run_agent
from ._util import as_chain, noop_emit
from .prompts import worker_system
from .tools.graph import WorkCounts, worker_tools
from .tools.knowledge import knowledge_tools


class Worker:
    def __init__(
        self,
        provider: LLMProvider,
        model: str = "",
        *,
        max_turns: int = 24,
        token_budget: int | None = None,
        extra_tools: Sequence[Tool] = (),
        ontology: OntologyClient | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.max_turns = max_turns
        self.token_budget = token_budget
        self.extra_tools = list(extra_tools)
        self.ontology = ontology

    async def execute(
        self,
        *,
        name: str,
        task_id: int,
        assets: AssetStore,
        exploration: ExplorationStore,
        findings: FindingRecorder,
        intent: Node,
        hooks: Hook | HookChain | None,
        emit,
    ) -> WriteCounts:
        counts = WorkCounts()
        tools = [*worker_tools(exploration, assets, findings, counts), *self.extra_tools]
        if self.ontology is not None:
            tools = [*tools, *knowledge_tools(self.ontology)]
        context = ToolContext(
            task_id=str(task_id), role=name, intent_id=intent.id, emit=emit or noop_emit
        )
        intent_text = intent.payload.get("text", "")
        user_input = (
            f"Intent #{intent.id}: {intent_text}\n\n"
            "Investigate this against the sandboxed artifact. Record facts you observe and "
            "report any finding with evidence. Stop when the intent is handled."
        )
        await run_agent(
            provider=self.provider,
            system=worker_system(intent_text),
            user_input=user_input,
            context=context,
            tools=tools,
            hooks=as_chain(hooks),
            max_turns=self.max_turns,
            token_budget=self.token_budget,
            session_id=f"task{task_id}-{name}-intent{intent.id}",
        )
        return WriteCounts(facts=counts.facts, findings=counts.findings, assets=counts.assets)
