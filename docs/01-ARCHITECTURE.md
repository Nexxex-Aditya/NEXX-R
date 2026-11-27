# NEXX-R Architecture

How the platform and the three capability domains form one system. Read after
`00-MASTER-PLAN.md`.

## 1. The whole picture

```mermaid
flowchart TB
  subgraph PLATFORM["PLATFORM layer"]
    ACC["accounts: org sign-up + security key"]
    INT["intake: upload + OWNERSHIP VERIFICATION"]
    SBX["sandbox: isolated artifact, no internet egress"]
    ORCH["redteam: analysis orchestration"]
    DEF["defense: OWASP / NIST AI RMF mapping"]
    REP["reporting: findings + remediation"]
    ACC --> INT --> SBX --> ORCH
    ORCH --> DEF --> REP
  end

  subgraph ENGINE["CYBER module — the engine"]
    PL["planner"] --> WK["workers"] --> RT["runtime: LLM loop + hooks + boundary"]
    RT --> GATE["gate: argv / SCOPE AUTHORITY / pin / redirect"]
    GATE --> PROXY["recording proxy (sandbox-internal)"]
    PROXY --> DB["dual graph + findings (Postgres)"]
  end

  subgraph KNOW["KNOWLEDGE — ontology"]
    ONT["versioned semantic layer"] --> MCPQ["browse / resolve (MCP)"]
    ONT --> GATEV["evolution gate"]
  end

  subgraph LEARN["SELF-IMPROVEMENT — RSI"]
    CUR["curriculum"] --> ACT["actor = seeded worker"] --> VER["verifier = retester"]
    VER --> MEM["memory = knowledge Candidate"]
  end

  ORCH --> ENGINE
  GATE -. "every network target checked" .-> SBX
  WK -- "query semantics per step" --> MCPQ
  DB -- "closed runs -> trajectories + candidate lessons" --> LEARN
  LEARN -- "distilled memory -> Candidate" --> GATEV
  BENCH["benchmark: held-out scores"] --> GATEV
  GATEV -- "Accept -> publish next version" --> ONT
  ONT -- "active version feeds the engine" --> MCPQ
```

**The product flow (left):** an org signs up and gets a security key → uploads an
artifact and proves ownership → the artifact is provisioned into an isolated sandbox →
the orchestrator runs analysis suites → findings are mapped to standards → a report
with remediation goes back to the customer.

**The engine (center)** does the analysis, and **every network action it takes is
checked by the scope authority against the sandbox** — only the artifact's own surfaces
are reachable.

**The recursive loop (right):** closed analysis runs become trajectories and candidate
lessons → the self-improvement loop practices in sandboxes and distills memory → memory
is proposed as a knowledge Candidate → the evolution gate accepts it only if the
held-out benchmark improves → the new knowledge version feeds back into the engine. The
base model's weights never change; the system's knowledge does.

## 2. The safety invariant is structural

The product's offensive capability is safe because of *where* it can point, enforced in
code, not policy:

- **Ownership-verified, sandboxed artifact only.** `intake` refuses analysis until an
  artifact is `VERIFIED`; `sandbox` provisions it with no internet egress; the
  `ScopeAuthority` returns in-scope **only** for that artifact's own surfaces.
- **The execution gate consults the scope authority before every network tool call**
  and denies anything else — live sites, third-party systems, the open internet are
  unreachable by construction, and the default authority denies everything (fail
  closed) until a sandbox defines its allowed set.
- **Practice is sandboxed too.** The self-improvement loop may only practice against
  owned sandboxes, never a live target.

## 3. Why these four parts compose well

- The **knowledge layer's** versioned, rollback-able store replaces a flat lesson
  table — lessons become grounded, evidence-linked, gate-published objects.
- The **self-improvement loop's** independent Verifier is the engine's **Retester**,
  and its practice loop is what makes the engine measurably better over time.
- The engine's **benchmark feeds the knowledge gate**, so a knowledge version is
  adopted on held-out evidence, not the evolving agent's self-report.
- The **platform** turns all of it into a bounded, authorized product: a customer only
  ever gets analysis of their own uploaded artifact.

## 4. Process & deployment topology

| Process | Contents | Notes |
| --- | --- | --- |
| `nexxr-api` | API, engine, runtime, roles, gates, platform services | async; one event loop |
| `nexxr-proxy` | sandbox-internal recording proxy (`traffic/`) | per-sandbox capture |
| `postgres` | dual graph + platform + findings | the core datastore |
| `sandbox-runner` | container-isolated artifact instances (`sandbox/`) | no internet egress |
| `evo-semantic` (MCP) | knowledge server (`ontology/`) | reached via `mcp/`; swappable |

The UI is served as static files by `nexxr-api`. An optional `exec-shim` (tiny native
helper) performs sandbox/privilege operations Python can't do safely in-process.

## 5. Data stores and ownership

| Store | Tech | Owner |
| --- | --- | --- |
| Orgs, keys, artifacts, runs, dual graph, findings, gate rules, lesson refs | Postgres | `db`, `accounts`, `intake` |
| Uploaded artifact bundles; evidence/traffic archives | object storage (S3) + Postgres | `intake`, `traffic` |
| Knowledge versions, trajectories, evolution runs | filesystem workspace | `ontology` |
| Learning memory | knowledge Candidate (preferred) or files | `learning` |
| Secrets (keys, creds, captured auth) | Postgres, AES-256-GCM sealed | `db` |

Design decision: the learning loop's "memory" is written as a knowledge Candidate, so
it inherits versioning, the validation gate, and rollback — one store, both capabilities.

## 6. Control flow of one analysis run (end to end)
1. API authenticates the org by security key; checks the target artifact is `VERIFIED`.
2. `sandbox.provision(artifact)` → an isolated instance; its surface set defines scope.
3. `redteam` starts a run; the engine's `engine.Run` starts a planner loop + N workers.
4. Planner wakes, reads the graph, **queries the knowledge layer**, judges goals,
   dispatches intents.
5. A worker claims an intent, runs tools. Every tool call: `HookChain.evaluate`
   (gate: argv + **scope authority vs the sandbox**) → if allowed, execute through the
   sandbox-internal proxy → result framed by the untrusted-output boundary → back to
   the model.
6. Workers write facts/findings bound to captured evidence; the planner loops until the
   goals are proven.
7. `defense` maps findings to standards; `reporting` builds the customer report.
8. The run's trajectory + candidate lessons feed the self-improvement loop — never
   auto-adopted.

## 7. Interface seam
Every cross-domain arrow in §1 is a Protocol in `nexxr/contracts/` (`ScopeAuthority`,
`SandboxProvider`, `ArtifactIntake`, `AccountStore`, `AnalysisOrchestrator`,
`ReportBuilder`, `OntologyClient`, `EvaluationGate`, `LearningLoopHooks`, `Worker`,
`Retester`, `FindingRecorder`). No domain imports another's concrete module. See
`docs/05`.
