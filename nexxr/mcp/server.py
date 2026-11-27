"""Dependency-free JSON-RPC MCP server for the semantic layer.

Serves `browse_semantics` and `resolve_semantics` over newline-delimited JSON-RPC, with
no third-party MCP SDK required. `dispatch` is pure and unit-tested; `serve_stdio` is the
runtime loop (gated — it reads real stdin). The out-of-process client the runtime uses in
deployment speaks to this over a pipe.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from ..ontology.runtime import SemanticLayer

METHOD_NOT_FOUND = -32601
INTERNAL_ERROR = -32603
PARSE_ERROR = -32700

TOOLS = [
    {"name": "browse_semantics", "description": "Discover semantic concepts relevant to a query.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"},
                     "kind": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["query"]}},
    {"name": "resolve_semantics", "description": "Resolve named concepts to grounded mappings.",
     "inputSchema": {"type": "object", "properties": {"mentions": {"type": "array", "items": {"type": "string"}},
                     "context": {"type": "string"}}, "required": ["mentions"]}},
]


class SemanticMCPServer:
    def __init__(self, layer: SemanticLayer) -> None:
        self.layer = layer

    def dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if method == "initialize":
            return {"protocolVersion": params.get("protocolVersion", "2025-06-18"),
                    "capabilities": {"tools": {}}, "serverInfo": {"name": "nexxr-semantic", "version": "1.0.0"}}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments", {}) or {}
            if name == "browse_semantics":
                result = self.layer.browse(args.get("query", ""), args.get("kind", "term"), args.get("limit", 6))
            elif name == "resolve_semantics":
                result = self.layer.resolve(list(args.get("mentions", [])), args.get("context", ""))
            else:
                raise ValueError(f"unknown tool {name}")
            return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}
        raise LookupError(f"method not found: {method}")

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        msg_id = message.get("id")
        try:
            result = self.dispatch(message.get("method", ""), message.get("params", {}) or {})
        except LookupError as exc:
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": METHOD_NOT_FOUND, "message": str(exc)}}
        except Exception as exc:  # noqa: BLE001
            return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": INTERNAL_ERROR, "message": str(exc)}}
        if msg_id is None:
            return None  # notification: no response
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def serve_stdio(self) -> None:  # pragma: no cover - reads real stdin
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": PARSE_ERROR, "message": "parse error"}}) + "\n")
                sys.stdout.flush()
                continue
            response = self.handle_message(message)
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()
