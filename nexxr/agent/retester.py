"""The retester role: re-run a finding to confirm it still reproduces.

Also serves as the self-improvement loop's independent Verifier for security tasks.
Returns a verdict string: 'reproduced' | 'fixed' | 'inconclusive'.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..contracts.llm import LLMProvider
from ..contracts.stores import FindingRecorder
from ..contracts.tools import Tool, ToolContext, ToolResult
from ..runtime.loop import run_agent
from ._util import noop_emit
from .prompts import retester_system
from .tools.base import FunctionTool, err, object_schema, ok

_VERDICTS = {"reproduced", "fixed", "inconclusive"}


class Retester:
    def __init__(
        self,
        provider: LLMProvider,
        findings: FindingRecorder,
        model: str = "",
        *,
        max_turns: int = 12,
        extra_tools: Sequence[Tool] = (),
    ) -> None:
        self.provider = provider
        self.findings = findings
        self.model = model
        self.max_turns = max_turns
        self.extra_tools = list(extra_tools)

    async def retest(self, *, finding_id: int, conditions: dict) -> str:
        state = {"verdict": "inconclusive"}

        async def record_verdict(ctx: ToolContext, args: dict) -> ToolResult:
            verdict = str(args.get("verdict", "")).strip().lower()
            if verdict not in _VERDICTS:
                return err("verdict must be reproduced|fixed|inconclusive")
            state["verdict"] = verdict
            return ok(f"verdict recorded: {verdict}")

        tools = [
            FunctionTool("record_verdict", "Record the retest verdict.",
                         object_schema(["verdict"], verdict={"type": "string", "enum": sorted(_VERDICTS)}),
                         record_verdict),
            *self.extra_tools,
        ]

        summary = ""
        for finding in await self.findings.list_findings():
            if finding.id == finding_id:
                summary = finding.summary
                break

        context = ToolContext(task_id=f"retest-{finding_id}", role="retester", emit=noop_emit)
        extra = f"\nConditions: {conditions}" if conditions else ""
        await run_agent(
            provider=self.provider,
            system=retester_system(),
            user_input=f"Re-test finding #{finding_id}: {summary}{extra}",
            context=context,
            tools=tools,
            max_turns=self.max_turns,
            session_id=f"retest-{finding_id}",
        )
        return state["verdict"]
