"""The recursive self-improvement loop.

Two shapes, both driven by injected `LearningLoopHooks`:

  * `run_broad_wave` — parallel practice from one frozen memory snapshot, then a serial
    memory-consolidation barrier (no branch sees another's unpublished learning).
  * `run_deep_loop` — attempt the target, verify, learn (on PASS or FAIL), and let the
    curriculum decide ready / more practice / stop; repeat until ready, stopped, or the
    cycle budget is spent.

Infrastructure failures raise out of the hooks and are never mapped to a verdict. The
loop logic is generic; the hooks bind it to real roles, a sandbox, and the memory store.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..contracts.learning import ActorLearning, LearningLoopHooks, Verdict, Verification

Curriculum = Callable[[Verification, int], str]  # -> "ready" | "practice" | "stop"


def default_curriculum(verification: Verification, cycle: int) -> str:
    """PASS → ready; anything else → keep practising."""
    return "ready" if verification.verdict is Verdict.PASS else "practice"


@dataclass
class LoopResult:
    status: str                       # ready | stopped | budget
    memory: Any
    cycles: int
    final_verdict: Verdict | None = None
    history: list[Verdict] = field(default_factory=list)


@dataclass
class WaveResult:
    memory: Any
    verdicts: list[Verdict]


def _check(obj: Any, kind: type, what: str) -> Any:
    if not isinstance(obj, kind):
        raise TypeError(f"{what} must return {kind.__name__}")
    return obj


async def run_deep_loop(
    hooks: LearningLoopHooks,
    *,
    direction: str,
    memory: Any,
    max_cycles: int = 5,
    curriculum: Curriculum = default_curriculum,
) -> LoopResult:
    history: list[Verdict] = []
    verdict: Verdict | None = None
    cycle = 0
    while cycle < max_cycles:
        cycle += 1
        environment = await hooks.fresh_target_environment(direction, cycle)
        if environment is None:
            raise RuntimeError("fresh_target_environment returned nothing")
        try:
            verifier = await hooks.fresh_target_verifier(environment, direction, cycle)
            actor = await hooks.fresh_target_actor(memory, cycle)
            output = await hooks.actor_work(actor, verifier, environment, direction)
            verification = _check(
                await hooks.verifier_verify(verifier, environment, direction, output),
                Verification, "verifier_verify",
            )
            verdict = verification.verdict
            history.append(verdict)
            hooks.on_event("target_verified", {"cycle": cycle, "verdict": verdict.value})

            if verdict is Verdict.FAIL or (verdict is Verdict.PASS and hooks.learn_on_pass()):
                learning = _check(
                    await hooks.actor_learn(actor, environment, direction, output,
                                            verdict, verification.report, memory),
                    ActorLearning, "actor_learn",
                )
                memory = learning.memory

            decision = curriculum(verification, cycle)
            if decision == "stop":
                return LoopResult("stopped", memory, cycle, verdict, history)
            if decision == "ready" and verdict is Verdict.PASS:
                return LoopResult("ready", memory, cycle, verdict, history)
        finally:
            await hooks.release_environment(environment)
    return LoopResult("budget", memory, cycle, verdict, history)


async def run_broad_wave(
    hooks: LearningLoopHooks,
    *,
    directions: Sequence[str],
    memory: Any,
) -> WaveResult:
    snapshot = memory  # every branch reads the SAME pre-wave snapshot
    verdicts: list[Verdict] = []
    branches: list[tuple[Any, Any, str, Any, Verification]] = []
    environments: list[Any] = []
    try:
        for index, direction in enumerate(directions, 1):
            environment = await hooks.fresh_target_environment(direction, index)
            environments.append(environment)
            verifier = await hooks.fresh_target_verifier(environment, direction, index)
            actor = await hooks.fresh_target_actor(snapshot, index)
            output = await hooks.actor_work(actor, verifier, environment, direction)
            verification = _check(
                await hooks.verifier_verify(verifier, environment, direction, output),
                Verification, "verifier_verify",
            )
            verdicts.append(verification.verdict)
            branches.append((actor, environment, direction, output, verification))

        # consolidation barrier: fold each branch's experience in, serially, in order
        for actor, environment, direction, output, verification in branches:
            learning = _check(
                await hooks.actor_learn(actor, environment, direction, output,
                                        verification.verdict, verification.report, memory),
                ActorLearning, "actor_learn",
            )
            memory = learning.memory
    finally:
        for environment in environments:
            await hooks.release_environment(environment)
    return WaveResult(memory=memory, verdicts=verdicts)
