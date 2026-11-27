"""Broad/deep self-improvement loop driven by fake hooks (Phase 10)."""

from __future__ import annotations

from nexxr.contracts.learning import ActorLearning, LearningLoopHooks, Verdict, Verification
from nexxr.learning.loop import run_broad_wave, run_deep_loop


class FakeHooks:
    """Scriptable hooks: a verdict per verify call, a memory counter per learn."""

    def __init__(self, verdicts, *, learn_on_pass=True):
        self._verdicts = list(verdicts)
        self._i = 0
        self.events = []
        self.released = 0
        self.learns = 0
        self.actor_snapshots = []
        self._lop = learn_on_pass

    async def fresh_target_environment(self, direction, cycle):
        return {"direction": direction, "cycle": cycle}

    async def release_environment(self, environment):
        self.released += 1

    async def fresh_target_actor(self, memory, cycle):
        self.actor_snapshots.append(memory)
        return ("actor", cycle)

    async def fresh_target_verifier(self, environment, direction, cycle):
        return ("verifier", cycle)

    async def actor_work(self, actor, verifier, environment, direction):
        return {"did": direction}

    async def verifier_verify(self, verifier, environment, direction, output):
        verdict = self._verdicts[min(self._i, len(self._verdicts) - 1)]
        self._i += 1
        return Verification(verdict=verdict, report=f"report-{verdict.value}")

    def learn_on_pass(self):
        return self._lop

    async def actor_learn(self, actor, environment, direction, output, verdict, report, memory):
        self.learns += 1
        return ActorLearning(memory=(memory or 0) + 1, notes="learned")

    def on_event(self, event, payload):
        self.events.append((event, payload))


def test_hooks_satisfy_protocol() -> None:
    assert isinstance(FakeHooks([]), LearningLoopHooks)


async def test_deep_loop_ready_on_first_pass() -> None:
    hooks = FakeHooks([Verdict.PASS])
    result = await run_deep_loop(hooks, direction="assess /login", memory=0, max_cycles=5)
    assert result.status == "ready"
    assert result.cycles == 1
    assert result.final_verdict is Verdict.PASS
    assert hooks.learns == 1          # learn_on_pass default True
    assert hooks.released == 1


async def test_deep_loop_fail_then_pass() -> None:
    hooks = FakeHooks([Verdict.FAIL, Verdict.PASS])
    result = await run_deep_loop(hooks, direction="d", memory=0, max_cycles=5)
    assert result.status == "ready"
    assert result.cycles == 2
    assert result.history == [Verdict.FAIL, Verdict.PASS]
    assert hooks.learns == 2          # learned on the FAIL and on the PASS
    assert result.memory == 2


async def test_deep_loop_budget_exhausted_when_never_passing() -> None:
    hooks = FakeHooks([Verdict.FAIL])
    result = await run_deep_loop(hooks, direction="d", memory=0, max_cycles=3)
    assert result.status == "budget"
    assert result.cycles == 3
    assert all(v is Verdict.FAIL for v in result.history)


async def test_no_learn_on_pass_when_disabled() -> None:
    hooks = FakeHooks([Verdict.PASS], learn_on_pass=False)
    result = await run_deep_loop(hooks, direction="d", memory=0, max_cycles=2)
    assert result.status == "ready"
    assert hooks.learns == 0


async def test_curriculum_can_stop() -> None:
    hooks = FakeHooks([Verdict.FAIL])
    result = await run_deep_loop(hooks, direction="d", memory=0, max_cycles=5,
                                 curriculum=lambda v, c: "stop")
    assert result.status == "stopped"
    assert result.cycles == 1


async def test_broad_wave_consolidates_from_one_snapshot() -> None:
    hooks = FakeHooks([Verdict.PASS, Verdict.FAIL, Verdict.PASS])
    result = await run_broad_wave(hooks, directions=["a", "b", "c"], memory=0)
    assert len(result.verdicts) == 3
    assert hooks.learns == 3
    assert hooks.released == 3
    # every branch read the SAME pre-wave snapshot (0), not each other's learning
    assert hooks.actor_snapshots == [0, 0, 0]
    assert result.memory == 3  # three consolidations folded in after the barrier
