"""Red-team orchestration: run analysis suites against the sandboxed artifact.
See docs/08-PLATFORM-AND-SANDBOX.md."""

from __future__ import annotations

from .orchestrator import EngineAnalysisOrchestrator

__all__ = ["EngineAnalysisOrchestrator"]
