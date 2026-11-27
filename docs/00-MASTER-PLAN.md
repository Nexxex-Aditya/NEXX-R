# NEXX-R Master Plan

The engineering plan of record. Read it fully before writing code. It defines **what
we build, in what order, and how we prove each step is done.**

## 1. The goal, stated precisely

Deliver **one Python application**: a sandboxed AI security-testing platform where a
verified organization uploads its own prototype/code/project, proves ownership, and
NEXX-R autonomously red-teams and defensively analyzes that artifact inside an isolated
sandbox, returning standards-mapped findings and remediation. The system improves its
own testing ability over time through a gated self-improvement loop.

It has three internal capability domains behind a product layer:

- **Cyber module** — the autonomous security-testing engine (agentic planner/workers,
  dual knowledge graph, tool execution behind safety gates, evidence-bound findings).
- **Self-improvement (RSI)** — curriculum → actor → independent-verifier practice that
  distills transferable lessons without retraining the base model.
- **Knowledge (ontology)** — a versioned, gate-published semantic layer the engine
  queries and that stores learned lessons as grounded, rollback-able objects.
- **Platform** — accounts + security keys, artifact intake + ownership verification,
  sandbox isolation, analysis orchestration, standards-mapped reporting, research
  sandbox.

### Acceptance criteria (the contract)

1. **One integrated Python system** — real code under `nexxr/`, original and
   independent; no shell-outs to external tools as a substitute for a capability.
2. **Preserved capability** — every capability in the inventory (§4) is present and
   exercised by a test. Nothing silently dropped.
3. **Consistent internal interfaces** — all domains speak through
   [`nexxr/contracts/`](../nexxr/contracts/). No component imports another's internals.
4. **Reproducible execution** — `pip install -e .[...]`, documented services, `pytest`
   green per phase, deterministic seeds.
5. **Verified results** — each phase exits only when its test suite passes.
6. **Safety invariant holds** — analysis only ever reaches the sandboxed, verified
   artifact; the scope authority denies everything else (§`docs/08`).

### Explicitly out of scope right now
The future fine-tuned red-team/defense model is **not** built or trained in this
program. The `research/` sandbox is prepared for it; the model itself waits for
confirmation.

## 2. Guiding principles

- **Original work.** NEXX-R is designed from this specification, not transcribed from
  any third-party codebase. We own every line. (See `docs/07`.)
- **Tests are the spec.** A module is done when its tests pass, not when it compiles.
  We write our own tests from the capability definitions.
- **Safety before autonomy.** The sandbox boundary, scope authority, execution gate,
  approvals, untrusted-output boundary, budgets and noise governor exist before any
  autonomous testing runs on top. A build that weakens a gate is a regression.
- **Interfaces before implementations.** Cross-domain work meets at a contract; define
  the contract first.
- **Deny by default.** Until the sandbox provider defines what is in scope, the scope
  authority denies all targets. The engine can never reach something un-sandboxed.
- **One primary change at a time**, suite staying green.

## 3. Phases and exit gates

| # | Phase | `nexxr/` | Exit gate |
| --- | --- | --- | --- |
| **0** | **Foundation** *(done)* | scaffold, `contracts/`, `docs/` | `import nexxr.contracts` clean (58 symbols); spec present |
| 1 | Config + persistence | `config/`, `db/` | dual-graph schema applies to a test Postgres; store unit tests green; AES-GCM secret round-trip; migrations recorded |
| 2 | Agent runtime | `runtime/` | a fake provider + echo tool completes a multi-turn tool loop; hook chain + untrusted-output boundary enforced; compaction + transcript work |
| 3 | Safety gates | `gate/`, `guard/`, `egress/` | argv grammar, scope/target authority (deny-by-default), DNS pin, redirect re-check, risk — all covered by tests; fail-closed proven |
| 4 | Roles + tools | `agent/` | planner emits intents; worker executes vs a fake artifact and writes facts/findings; role tests green |
| 5 | Engine | `engine/` | goal→finding loop runs end-to-end vs a local fake artifact; claim/heartbeat, pause/kill, budgets, quiet mode tested |
| 6 | Sandbox proxy + evidence | `traffic/`, `evidence/` | a worker's HTTP call to the artifact is captured, bound to a finding, replayable; rewrite rules; tests green |
| 7 | Platform core | `accounts/`, `intake/`, `sandbox/` | org sign-up + security key; artifact upload + **ownership verification**; sandbox provisioned in isolation (no internet egress); scope authority returns true only for artifact surfaces |
| 8 | Orchestration + reporting + API | `redteam/`, `defense/`, `reporting/`, `api/`; `web/` | a verified artifact runs a multi-suite analysis; findings mapped to OWASP/NIST AI RMF; report + remediation produced; API + auth + SSE; UI drives a run |
| 9 | Knowledge layer | `ontology/`, `mcp/`, `benchmark/` | versioned ontology served over MCP; planner/worker call browse/resolve; lessons stored as evidence-backed objects; evolution gate consumes **held-out** benchmark scores |
| 10 | Self-improvement loop | `learning/` | a practice→target→learn cycle runs in a sandbox; memory published as a gated knowledge Candidate; benchmark shows non-regression |
| 11 | Unification + hardening | all | single config/CLI/process supervision; end-to-end acceptance; capability-parity sign-off (§4); safety invariant audited; `docs/07` satisfied |

**Long poles:** Phases 2, 3, 5, and 7–8. Do not promise a working product before
Phase 8's exit gate — that is the first point where a customer artifact flows end to
end. Phase 5 is the first point where the engine does anything autonomously.

## 4. Capability inventory ("without losing any capability")

Each item gets a test by the owning phase. Keep this updated; "preserved capability"
is demonstrated by this list being complete and green.

### Platform
- [x] Organization sign-up; per-org **security key** issue/verify/revoke (hashed at rest) *(Phase 7)*
- [x] Artifact intake: upload code/app/model bundle; content digest; registry *(Phase 7)*
- [x] **Ownership verification** gate — no analysis until VERIFIED *(Phase 7; + tamper detection)*
- [~] Sandbox provisioning + scope-to-surfaces + teardown done *(Phase 7)*; container isolation / no-egress is the gated DockerSandboxProvider (needs a runtime)
- [x] **Scope authority**: only the sandboxed artifact's surfaces are in scope (deny-by-default) *(Phase 3)*
- [x] Multi-suite analysis orchestration (web / API / AI / code / config) — engine-backed, scope-bound *(Phase 8)*
- [x] Standards mapping (OWASP incl. LLM Top 10, NIST AI RMF, CWE) + remediation *(Phase 8)*
- [~] Customer report (findings, standards rollup, remediation) + the HTTP API (auth, tenant isolation, the full flow) done *(Phase 8)*; file exports (MD/CSV/PDF), SSE and the remaining routes later
- [ ] Research sandbox (technique development; model work deferred)

### Cyber engine
- [x] Dual graph: asset graph (artifact components/surfaces) + exploration graph (goal/intent/fact/finding/hint/digest; edges spawns/yields/derived_from/proves); anchors *(Phases 1, 5)*
- [~] Event-driven engine: planner/worker loop, N workers (concurrency), claim+settle, stalled/cancel/round-budget termination *(Phase 5)*; heartbeat renewal, quiet-mode, delete barrier refine later
- [~] Planner (goal judging, intent dispatch) + Worker (single-intent, fact/finding write-back) + Retester (verdict) *(Phase 4)*; cross-wake todo chain, kill/steer, trace search land with the engine
- [~] Agent runtime: tool loop, untrusted-output boundary, compaction, transcript, token accounting *(Phase 2)*; provider failover/rotation still to come
- [~] Sandbox-internal recording proxy: capture model, store, replay, rewrite rules, evidence binding done *(Phase 6)*; the mitmproxy addon is written but gated (needs mitmproxy + CA at runtime)
- [~] Findings with evidence: verbatim-quote verification done *(Phase 6)*; POE level + verification-status workflow wiring later
- [x] Execution gate: string/regex/argv-prefix rules; approvals with approver identity *(Phase 3; argv fail-closed, DNS-pin + redirect re-check logic)*
- [~] Untrusted-output boundary *(Phase 2)* + noise governor *(Phase 3)* done; task/intent budgets land with the engine
- [x] Secrets AES-256-GCM with per-column AAD *(Phase 1)*
- [~] MCP server + in-process ontology client done *(Phase 9)*; an out-of-process MCP-stdio client + skills/workspace later
- [ ] Notifications; reports/exports

### Self-improvement
- [x] Actor = Worker, independent Verifier = Retester *(Phase 10)*; Curriculum is a decision function (full role later)
- [x] Broad phase (parallel practice, shared snapshot, serialized commit barrier) *(Phase 10)*
- [x] Deep phase (target → verify → learn → curriculum decides) *(Phase 10)*
- [~] Test phase = the benchmark-gated evolution session *(Phases 9–10)*; a dedicated sealed-eval phase later
- [~] Verifier isolation (own context, no Actor-memory access) *(Phase 10)*; rollback-protected candidate snapshotting later
- [~] Memory distillation → ontology Candidate *(Phase 10)*; whole-corpus reconciliation + no-leakage guard + epistemic-core doctrine later

### Knowledge
- [x] Versioned store (terms/mappings/relations/constraints/evidence); publish/rollback *(Phase 9)*
- [~] MCP tools: browse_semantics / resolve_semantics done *(Phase 9, dependency-free JSON-RPC)*; session manifest + wiring into the roles later
- [ ] Trajectory recording; evolution trigger — deferred (Phase 9 built the store/gate/session, not the trajectory ingest)
- [x] Evolution state machine (running→accepted/incomplete); strict gate (ground-truth + blind judge) with margin + provenance *(Phase 9)*
- [~] Candidate validation done *(Phase 9)*; two modes (fixed_split / rolling_trajectory) + visualization later

## 5. How to work each slice
1. Pick the next unchecked capability in the current phase.
2. Define/extend the contract in `nexxr/contracts/` if the slice crosses a seam.
3. Write the tests from the capability definition.
4. Implement until tests pass; keep `mypy --strict` clean on safety-critical modules.
5. Tick the inventory box; commit one slice.

## 6. Risk register
| Risk | Where | Mitigation |
| --- | --- | --- |
| Agent runtime is a large subsystem | Phase 2 | smallest viable loop first; grow behind the `LLMProvider`/`Tool`/`Hook` contracts |
| No complete POSIX-shell parser in Python | Phase 3 `gate/argv` | `tree-sitter-bash`; **fail closed** on unparse; test every case |
| Sandbox isolation correctness (no egress, no escape) | Phase 7 | container isolation + network policy; negative tests that assert egress is blocked |
| Ownership-verification bypass | Phase 7 | signed challenge / embedded control token; analysis refused until VERIFIED; audit |
| Concurrency races (claims, cancel) | Phase 5 | `anyio` task groups + strict typing + race tests |
| AI red-team misuse outside sandbox | all | scope authority deny-by-default; practice only in owned sandboxes; immutable safety surfaces |
| Capability drift ("looks built, isn't") | all | §4 inventory + tests are the guard |

## 7. Definition of done
Every §4 box ticked and test-backed; a verified artifact runs an end-to-end
multi-suite analysis with a standards-mapped report; a gated self-improvement cycle
raises a measured score without regression; the sandbox/scope safety invariant is
audited; `docs/07` satisfied.
