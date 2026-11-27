"""Artifact intake: upload a prototype/code/model, verify ownership and integrity,
register it for analysis. See docs/08-PLATFORM-AND-SANDBOX.md."""

from __future__ import annotations

from .store import InMemoryArtifactIntake

__all__ = ["InMemoryArtifactIntake"]
