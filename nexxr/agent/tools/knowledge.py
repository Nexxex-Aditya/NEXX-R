"""Knowledge-layer tools for the roles.

Gives the planner/worker `browse_semantics` and `resolve_semantics`, backed by an
`OntologyClient`. This is how learned, versioned knowledge re-enters the loop: a role
pulls relevant grounded concepts on demand instead of being handed a static prompt. The
result is framed by the runtime's untrusted-output boundary like any other tool output.
"""

from __future__ import annotations

import json
from typing import Any

from ...contracts.ontology import OntologyClient
from ...contracts.tools import ToolContext, ToolResult
from .base import FunctionTool, object_schema, ok

_STR = {"type": "string"}
_INT = {"type": "integer"}


def knowledge_tools(ontology: OntologyClient) -> list[FunctionTool]:
    async def browse(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        result = await ontology.browse_semantics(
            str(args.get("query", "")), str(args.get("kind", "term")), int(args.get("limit", 6) or 6)
        )
        return ok(json.dumps(result, ensure_ascii=False))

    async def resolve(ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
        result = await ontology.resolve_semantics(
            list(args.get("mentions", [])), str(args.get("context", ""))
        )
        return ok(json.dumps(result, ensure_ascii=False))

    return [
        FunctionTool("browse_semantics", "Discover known, grounded concepts relevant to the current step.",
                     object_schema(["query"], query=_STR, kind=_STR, limit=_INT), browse),
        FunctionTool("resolve_semantics", "Resolve named concepts to their grounded mappings and evidence.",
                     object_schema(["mentions"], mentions={"type": "array", "items": _STR}, context=_STR), resolve),
    ]
