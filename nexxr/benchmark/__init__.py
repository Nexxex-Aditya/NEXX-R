"""Held-out evaluation harness feeding the evolution gate. See docs/04-KNOWLEDGE-LAYER.md."""

from __future__ import annotations

from .adapter import PROVENANCE, ScoredBenchmarkAdapter

__all__ = ["ScoredBenchmarkAdapter", "PROVENANCE"]
