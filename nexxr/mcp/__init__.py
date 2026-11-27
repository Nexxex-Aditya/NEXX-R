"""MCP client/server for the semantic layer. A dependency-free JSON-RPC server plus the
transport the runtime uses to reach the knowledge layer. See docs/04-KNOWLEDGE-LAYER.md.
"""

from __future__ import annotations

from .server import SemanticMCPServer

__all__ = ["SemanticMCPServer"]
