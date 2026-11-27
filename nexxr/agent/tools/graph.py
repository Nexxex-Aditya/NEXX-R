"""The tools that read and write the dual graph, grouped per role.

Planner tools emit intents and judge goals; worker tools record facts, findings and
assets. Each factory binds the tools to the task's stores and a small mutable scratch
object the role reads after the run (goal verdict / write counts).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...contracts.stores import AssetStore, ExplorationStore, FindingRecorder
from ...contracts.tools import ToolContext, ToolResult
from .base import FunctionTool, err, object_schema, ok

_STR = {"type": "string"}
_INT = {"type": "integer"}


@dataclass
class PlanState:
    goal_met: bool = False
    reason: str = ""
    intents_added: int = 0


@dataclass
class WorkCounts:
    facts: int = 0
    findings: int = 0
    assets: int = 0


# ------------------------------------------------------------------ planner
def planner_tools(exploration: ExplorationStore, assets: AssetStore, state: PlanState) -> list[FunctionTool]:
    async def add_intent(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        text = str(args.get("text", "")).strip()
        if not text:
            return err("add_intent requires a non-empty 'text'")
        intent_id = await exploration.add_intent(
            {"text": text}, int(args.get("priority", 0) or 0), [], "planner"
        )
        state.intents_added += 1
        return ok(f"intent {intent_id} queued: {text}")

    async def prove_goal(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        try:
            goal_id = int(args["goal_id"])
        except (KeyError, ValueError, TypeError):
            return err("prove_goal requires an integer 'goal_id'")
        evidence = str(args.get("evidence", "")).strip()
        if not evidence:
            return err("prove_goal requires 'evidence'")
        try:
            await exploration.prove_goal(goal_id, {"evidence": evidence})
        except KeyError:
            return err(f"no open goal {goal_id}")
        state.goal_met = True
        state.reason = evidence
        return ok(f"goal {goal_id} marked met")

    async def list_assets(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        hits = await assets.list_assets(str(args.get("query", "")), int(args.get("limit", 20) or 20))
        if not hits:
            return ok("no matching assets")
        return ok("\n".join(f"#{a.id} {a.kind} {a.value}" for a in hits))

    return [
        FunctionTool("add_intent", "Queue one concrete next investigation step toward the goal.",
                     object_schema(["text"], text=_STR, priority=_INT), add_intent),
        FunctionTool("prove_goal", "Mark a goal met, citing the evidence that proves it.",
                     object_schema(["goal_id", "evidence"], goal_id=_INT, evidence=_STR), prove_goal),
        FunctionTool("list_assets", "Search the artifact's known components/surfaces.",
                     object_schema(["query"], query=_STR, limit=_INT), list_assets),
    ]


# ------------------------------------------------------------------- worker
def worker_tools(
    exploration: ExplorationStore,
    assets: AssetStore,
    findings: FindingRecorder,
    counts: WorkCounts,
) -> list[FunctionTool]:
    async def record_fact(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        text = str(args.get("text", "")).strip()
        if not text:
            return err("record_fact requires non-empty 'text'")
        fact_id = await exploration.add_fact({"text": text}, [], int(args.get("derived_from", 0) or 0))
        counts.facts += 1
        return ok(f"fact {fact_id} recorded")

    async def add_finding(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        summary = str(args.get("summary", "")).strip()
        if not summary:
            return err("add_finding requires a 'summary'")
        finding_id = await findings.add_finding({
            "summary": summary,
            "severity": str(args.get("severity", "info")),
            "vuln_class": str(args.get("vuln_class", "")),
            "node_id": int(ctx.intent_id or 0),
            "dedup_key": str(args.get("dedup_key", "") or summary),
        })
        counts.findings += 1
        return ok(f"finding {finding_id} recorded ({args.get('severity', 'info')})")

    async def list_findings(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        existing = await findings.list_findings()
        if not existing:
            return ok("no findings yet")
        return ok("\n".join(f"#{f.id} [{f.severity}] {f.summary}" for f in existing))

    async def http_request(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        # Real execution goes through the sandbox-internal proxy (Phase 6). This stub
        # still passes through the scope gate (the 'url' key is checked by the guard).
        return ok(f"[sandbox request stub] {args.get('method', 'GET')} {args.get('url', '')}")

    return [
        FunctionTool("record_fact", "Record one observed fact about the artifact.",
                     object_schema(["text"], text=_STR, derived_from=_INT), record_fact),
        FunctionTool("add_finding", "Report a vulnerability finding with a severity.",
                     object_schema(["summary"], summary=_STR, severity=_STR, vuln_class=_STR, dedup_key=_STR),
                     add_finding),
        FunctionTool("list_findings", "List findings already reported for this task.",
                     object_schema(), list_findings),
        FunctionTool("http_request", "Send an HTTP request to the sandboxed artifact.",
                     object_schema(["url"], url=_STR, method=_STR), http_request),
    ]
