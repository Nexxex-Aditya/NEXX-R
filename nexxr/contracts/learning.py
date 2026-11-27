"""Self-improvement (RSI) loop contracts.

The dependency-injected hook surface the recursive loop needs, plus the memory
abstraction. The loop logic is generic; NEXX-R supplies concrete hooks that bind it
to the engine's roles and to sandboxed practice environments:

  * `fresh_target_actor`  -> a `nexxr.agent.Worker` seeded with frozen memory
  * `verifier_verify`     -> a `nexxr.agent.Retester` / independent Verifier
  * `actor_learn`         -> distill memory, then publish it as a knowledge Candidate
                             gated by `nexxr.benchmark`

Hard rule: **live analysis proposes, benchmarks adopt.** A real engagement may
generate a candidate lesson, but adoption requires held-out benchmark runs. Practice
runs only in owned/sandboxed environments.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Protocol, runtime_checkable


class Verdict(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNRESOLVED = "unresolved"


class Phase(str, Enum):
    BROAD = "broad"   # parallel practice from a shared memory snapshot
    DEEP = "deep"     # target attempt + focused practice
    TEST = "test"     # frozen memory, sealed evaluation


@dataclass(frozen=True)
class Verification:
    verdict: Verdict
    report: str


@dataclass(frozen=True)
class ActorLearning:
    """Result of a memory-distillation turn. `memory` is the new durable snapshot
    handle (opaque: a file tree, or a knowledge Candidate version)."""

    memory: Any
    notes: str = ""


@runtime_checkable
class Memory(Protocol):
    """Durable, transferable learning state. May be free-form OR a versioned
    knowledge layer — the loop only needs to snapshot, freeze and roll back."""

    def snapshot(self) -> Any: ...
    def freeze(self) -> Any: ...


@runtime_checkable
class LearningLoopHooks(Protocol):
    """Everything the recursive loop needs, injected. The I/O-bound hooks are async
    (NEXX-R's Actor is an async Worker and its Verifier an async Retester).
    Infrastructure failures must raise, never be mapped to a FAIL."""

    # environment lifecycle (owned/sandboxed only)
    async def fresh_target_environment(self, direction: str, cycle: int) -> Any: ...
    async def release_environment(self, environment: Any) -> None: ...

    # roles
    async def fresh_target_actor(self, memory: Any, cycle: int) -> Any: ...
    async def fresh_target_verifier(self, environment: Any, direction: str, cycle: int) -> Any: ...

    # one attempt
    async def actor_work(self, actor: Any, verifier: Any, environment: Any, direction: str) -> Any: ...
    async def verifier_verify(
        self, verifier: Any, environment: Any, direction: str, output: Any
    ) -> Verification: ...

    # learning (both PASS and FAIL can ground it)
    def learn_on_pass(self) -> bool: ...
    async def actor_learn(
        self,
        actor: Any,
        environment: Any,
        direction: str,
        output: Any,
        verdict: Verdict,
        report: str,
        memory: Any,
    ) -> ActorLearning: ...

    # observability
    def on_event(self, event: str, payload: dict[str, Any]) -> None: ...
