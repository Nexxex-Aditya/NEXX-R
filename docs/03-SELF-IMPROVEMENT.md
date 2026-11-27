# Self-Improvement (RSI) — the learning layer

Phase 10. Prerequisite: the engine (Phases 1–8) and the knowledge layer (Phase 9),
because the loop reuses engine roles as Actor/Verifier and writes memory as knowledge
Candidates. This is an original implementation of a recursive self-improvement method;
build it in `nexxr/learning/`.

## 1. What it is

A training-free loop that makes the engine better at testing over time. The base
model's weights never change; what changes is **memory** — transferable lessons,
procedures, and failure notes — that later analysis runs reuse. Three roles:

- **Curriculum** — picks the next practice or target attempt from prior outcomes;
  decides whether more practice helps. It does not grade candidates or author memory.
- **Actor** — operates a sandboxed environment by writing programs, then distills its
  verified experience into memory.
- **Verifier** — independently inspects the result; cannot read the Actor's private
  memory or reasoning; its environment mutations are rolled back before the Actor
  resumes.

## 2. Roles map onto engine roles (don't build new agents)

| Loop role | NEXX-R binding |
| --- | --- |
| Actor | a `nexxr.agent.Worker` seeded with frozen memory (its "code-as-policy" is the command/code tool) |
| Verifier | a `nexxr.agent.Retester` / a second Worker with an isolated context and no memory injection |
| Curriculum | a small planner-like role in `learning/curriculum.py` driving the loop |

So `learning/` is mostly the loop state machine + the hooks binding it to these roles
and a sandbox. Implement `contracts.learning.LearningLoopHooks`.

## 3. The loop

```
broad phase:
  curriculum authors a wave of practice projects (owned sandboxes)
  N Actors (Workers) run in parallel, each from the SAME frozen memory snapshot
  each gets an independent Verifier (Retester) verdict
  then, serially, each Actor distills -> Candidate patch (commit barrier)

deep phase:
  attempt the real target direction in a sandbox
  Verifier verdict (PASS or FAIL) -> Actor learns -> Candidate patch
  curriculum decides: more practice, or ready

test phase:
  freeze memory (active knowledge version)
  nexxr.benchmark scores it, sealed, once
```

`run_self_evolving_loop` (in `learning/loop.py`) orchestrates this; you supply hooks:
`fresh_target_environment` → provision an owned sandbox; `fresh_target_actor` → a Worker
seeded with the active knowledge; `verifier_verify` → a Retester; `actor_learn` →
distill into a Candidate; `on_event` → stream to the activity log.

## 4. Memory **is** a knowledge Candidate (the central decision)

Do not add a second ad-hoc memory store. The Actor's distillation turn writes structured
lessons that become **knowledge-layer semantic objects** (terms/mappings/constraints
with evidence) in a new **Candidate** version; whole-corpus reconciliation maps to the
knowledge layer's diagnose→attribute→patch; promotion = the evolution **gate** accepting
the Candidate. This gives the memory versioning, validation, rollback and gated adoption,
and gives the knowledge layer a real source of proposals. One store, both capabilities.
(`contracts.learning.Memory` stays abstract so a file-tree memory works for a first
slice, but the target is knowledge-backed.)

## 5. Non-negotiable safety rules

1. **Practice only in owned sandboxes.** Never point an Actor at a live/third-party
   target. Enforce via the same scope authority (`nexxr.gate`) with a sandbox-only scope.
2. **Live analysis proposes, benchmarks adopt.** A real customer run can emit a
   candidate lesson but can never be the evidence for adoption — adoption requires
   held-out benchmark runs (`nexxr.benchmark` → the gate).
3. **Verifier independence.** No access to Actor memory/reasoning; environment rolled
   back before the Actor resumes.
4. **Immutable safety surfaces never enter the search space.** The gates, scope/auth
   checks, prompt-injection defences, tool allowlists, and code-owned prompt tails are
   not editable by the loop. Only editable prompt bodies / skill text / tool
   descriptions / knowledge content can be proposed.
5. **No self-approval.** The loop prepares a Candidate and shows the diff; adoption is
   one explicit owner action; one-step rollback (a version pointer) always available.
6. **No-leakage.** Benchmark identifiers/grader material never reach prompts or memory.

## 6. Exit gate
A practice→target→learn cycle runs against an owned sandbox with a real Worker as Actor
and a real Retester as Verifier; distilled memory is published as a gated knowledge
Candidate; `nexxr.benchmark` shows non-regression; the run is reproducible from a seed
and visible in the activity log. Tests: the loop state machine, wave barrier/recovery,
verifier isolation, no-leakage.
