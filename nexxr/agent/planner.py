"""The planner role: the sole intent generator.

One `plan()` is one fresh LLM session. It reads the exploration situation, judges the
goal, and either proves it or queues the next intents. It never runs analysis tools
against the artifact — that is the worker's job.
"""

from __future__ import annotations

from ..contracts.agents import PlanOutcome, TriggerEvent
from ..contracts.hooks import Hook, HookChain
from ..contracts.llm import LLMProvider
from ..contracts.ontology import OntologyClient
from ..contracts.stores import AssetStore, ExplorationStore
from ..contracts.tools import ToolContext
from ..runtime.loop import run_agent
from ._util import as_chain, noop_emit
from .prompts import planner_system
from .tools.graph import PlanState, planner_tools
from .tools.knowledge import knowledge_tools


async def _planner_input(exploration: ExplorationStore, goal: str, triggers: list[TriggerEvent]) -> str:
    lines = [f"Goal: {goal}", ""]
    fingerprint = await exploration.open_goal_fingerprint()
    lines.append(f"Open goal ids: {fingerprint}" if fingerprint else "No open goals.")
    frontier = await exploration.frontier(10)
    if frontier:
        lines.append("Open intents:")
        lines.extend(f"  #{n.id} {n.payload.get('text', '')}" for n in frontier)
    else:
        lines.append("No intents are queued.")
    if triggers:
        lines.append("")
        lines.append("What changed since last round:")
        lines.extend(f"  - {t.kind}: {t.detail}".rstrip() for t in triggers)
    lines.append("")
    lines.append("Judge the goal (prove_goal) or queue the next steps (add_intent).")
    return "\n".join(lines)


class Planner:
    def __init__(
        self,
        provider: LLMProvider,
        model: str = "",
        *,
        max_turns: int = 16,
        token_budget: int | None = None,
        ontology: OntologyClient | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        self.max_turns = max_turns
        self.token_budget = token_budget
        self.ontology = ontology

    async def plan(
        self,
        *,
        task_id: int,
        assets: AssetStore,
        exploration: ExplorationStore,
        goal: str,
        triggers: list[TriggerEvent],
        hooks: Hook | HookChain | None,
        emit,
    ) -> PlanOutcome:
        state = PlanState()
        tools = planner_tools(exploration, assets, state)
        if self.ontology is not None:
            tools = [*tools, *knowledge_tools(self.ontology)]
        context = ToolContext(task_id=str(task_id), role="planner", emit=emit or noop_emit)
        user_input = await _planner_input(exploration, goal, triggers)
        await run_agent(
            provider=self.provider,
            system=planner_system(goal),
            user_input=user_input,
            context=context,
            tools=tools,
            hooks=as_chain(hooks),
            max_turns=self.max_turns,
            token_budget=self.token_budget,
            session_id=f"task{task_id}-planner",
        )
        return PlanOutcome(goal_met=state.goal_met, reason=state.reason)
