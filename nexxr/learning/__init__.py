"""Recursive self-improvement: the broad/deep practice loop and its binding to the
engine's roles (Actor=Worker, Verifier=Retester) and the ontology memory.
See docs/03-SELF-IMPROVEMENT.md.
"""

from __future__ import annotations

from .binding import EngineLearningHooks, LabEnv
from .loop import LoopResult, WaveResult, default_curriculum, run_broad_wave, run_deep_loop

__all__ = [
    "run_deep_loop", "run_broad_wave", "LoopResult", "WaveResult", "default_curriculum",
    "EngineLearningHooks", "LabEnv",
]
