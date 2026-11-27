# Internal Interfaces

Reference for [`nexxr/contracts/`](../nexxr/contracts/) — the acceptance criterion
"consistent internal interfaces." **Rule: components depend on these Protocols, never
on each other's concrete classes.** When a slice crosses a seam, change the contract
here first, then every implementer, then the tests — in one change.

The contracts are written and import-clean (`import nexxr.contracts`, 58 symbols).
They are intentionally small; grow them only when a real implementer needs it.

## Modules and what implements them

| Contract module | Key types | Domain | Implemented by | Consumed by |
| --- | --- | --- | --- | --- |
| `contracts/llm.py` | `LLMProvider`, `LLMRequest`, `LLMResponse`, `Message`, `ToolSchema`, `Usage` | engine | `runtime/providers/*` | `runtime/loop.py`, roles |
| `contracts/tools.py` | `Tool`, `ToolContext`, `ToolResult` | engine | `agent/tools/*`, `ontology/client.py` | `runtime/loop.py` |
| `contracts/hooks.py` | `Hook`, `HookChain`, `HookEvent`, `HookResult`, `Decision`, `Decider` | safety | `gate/*`, `guard/*` | `runtime/loop.py` |
| `contracts/stores.py` | `AssetStore`, `ExplorationStore`, `FindingRecorder`, `Node`, `NodeKind`, `NODE_STATES` | engine | `db/*` | roles, engine |
| `contracts/agents.py` | `Planner`, `Worker`, `Retester`, `TriggerEvent`, `WriteCounts` | engine | `agent/*` | `engine/*`, `learning/*` |
| `contracts/ontology.py` | `OntologyClient`, `EvolutionAdapter`, `EvaluationGate` | knowledge | `ontology/*`, `benchmark/*` | roles, `learning/*` |
| `contracts/learning.py` | `LearningLoopHooks`, `Memory`, `Verdict`, `Verification`, `ActorLearning` | self-improvement | `learning/*` | `learning/loop.py` |
| `contracts/product.py` | `AccountStore`, `ArtifactIntake`, `SandboxProvider`, `ScopeAuthority`, `AnalysisOrchestrator`, `ReportBuilder` (+ their data types) | platform | `accounts/`, `intake/`, `sandbox/`, `redteam/`, `reporting/` | `api/`, `gate/` |

## The seams (who talks to whom through what)

```
api           ──uses──▶ AccountStore / ArtifactIntake / SandboxProvider / AnalysisOrchestrator
gate          ──uses──▶ ScopeAuthority        (deny any target that isn't the sandboxed artifact)
runtime.loop  ──uses──▶ LLMProvider / Tool / Hook(HookChain)
roles         ──use───▶ AssetStore / ExplorationStore / FindingRecorder / OntologyClient
engine        ──uses──▶ Planner / Worker / Retester
redteam       ──uses──▶ AnalysisOrchestrator ──runs──▶ engine (scoped to one Sandbox)
reporting     ──uses──▶ ReportBuilder
learning.loop ──uses──▶ LearningLoopHooks ──bind──▶ Worker(as Actor), Retester(as Verifier)
learning.loop ──uses──▶ EvolutionAdapter + EvaluationGate
benchmark     ──impl──▶ EvolutionAdapter      (held-out scores feed the gate)
```

Every arrow is a Protocol. That is why the domains stay decoupled: the learning loop
knows it has "a `Worker`"; the gate knows it has "a `ScopeAuthority`"; `redteam` knows
it has "an `AnalysisOrchestrator`" — never a concrete class.

## Conventions
- **Async at the seams** (runtime, stores, tools, hooks, roles, platform services); one
  event loop. Sync adapters (ontology/benchmark subprocess work) are awaited via
  `anyio.to_thread` at the boundary.
- **Dataclasses for data, Protocols for behaviour.** No shared base classes.
- **Enums over strings** for closed sets (`Decision`, `NodeKind`, `Verdict`,
  `ArtifactKind`, `Suite`, `VerificationStatus`). `Node.state` is the one validated
  string (`NODE_STATES` mirrors the SQL `CHECK`).
- **Errors typed per layer** (`ProviderError.retryable`; add `GateDenied`,
  `NotVerified`, `OutOfScope`, `BudgetExhausted` as you build).
- **Fail closed.** Any gate/authority that can't decide returns DENY / out-of-scope.

## Extending a contract
1. Add/alter the type in `nexxr/contracts/<module>.py`; re-export in `__init__.py`.
2. Update every implementer (the "Implemented by" column).
3. Update the tests exercising the seam.
4. Keep `import nexxr.contracts` clean and `mypy --strict` green on the contract package
   (no runtime deps, so this is cheap and must always hold).
