"""In-process OntologyClient.

Implements `nexxr.contracts.ontology.OntologyClient` by querying a workspace's active (or
a named) version directly. The runtime uses this where the knowledge layer is embedded;
the MCP-backed client (`nexxr.mcp`) is the swappable, out-of-process transport.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .runtime import SemanticLayer
from .store import OntologyWorkspace


class InProcessOntologyClient:
    def __init__(self, workspace: OntologyWorkspace) -> None:
        self.ws = workspace

    def _layer(self, version: str | None) -> SemanticLayer:
        resolved = version or self.ws.active_version()
        if not resolved:
            raise KeyError("no active ontology version")
        return SemanticLayer(self.ws.load_version(resolved))

    async def browse_semantics(
        self, query: str, kind: str = "term", limit: int = 6, version: str | None = None
    ) -> dict[str, Any]:
        return self._layer(version).browse(query, kind, limit)

    async def resolve_semantics(
        self, mentions: Sequence[str], context: str = "", version: str | None = None
    ) -> dict[str, Any]:
        return self._layer(version).resolve(list(mentions), context)

    async def active_version(self) -> str:
        return self.ws.active_version()
