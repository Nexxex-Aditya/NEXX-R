# Cyber Module — the autonomous security-testing engine

The engine that analyzes a sandboxed artifact. This is the largest subsystem; build it
in the phase order of `00-MASTER-PLAN.md`. It is original Python designed from the
capability definitions below, not a translation of any existing codebase.

## 1. Design stance

- **Async, one event loop.** The engine runs a planner and N workers concurrently via
  `anyio` task groups. Blocking work (subprocess tools, sockets) is async or offloaded
  to threads so one worker can't stall the loop. Design this in from the start.
- **Cancellation with a cause.** A task-scoped cancel scope carries *why* it stopped
  (pause / kill / shutdown / goal-met) so the activity trace records it.
- **Typed everywhere; `Protocol`s at the seams.** Implement the `nexxr.contracts`
  interfaces; depend on them, not on concrete classes.
- **Fail closed.** Any gate or authority that can't decide denies.

## 2. The dual knowledge graph (`db/`, Phase 1)

Two graphs in Postgres, linked by anchors:

- **Asset graph** — what the artifact *is*: a containment tree of its components and
  surfaces (service → endpoint, module → function, model → interface). The store
  computes parentage and dedup keys; roles only submit raw observations.
- **Exploration graph** — what was *tried*: nodes `goal / intent / fact / finding /
  hint / digest` connected by `spawns / yields / derived_from / proves`. A per-kind
  state machine (see `NODE_STATES` in `contracts/stores.py`) is enforced by a SQL
  `CHECK`; a test asserts the two never drift.
- **Anchors** tie findings/intents to the asset surfaces that justify them, which also
  powers coverage.

Build: design our own `schema.sql` (our column names, our migrations table recording
name + SHA-256), async `psycopg` stores implementing `AssetStore` / `ExplorationStore`
/ `FindingRecorder`, and AES-256-GCM secret sealing with per-column AAD
(`table.column`) so a ciphertext can't be moved between columns.

## 3. Agent runtime (`runtime/`, Phase 2)

A generic LLM agent loop. Minimum surface, each mapped to a contract:
- `runtime/providers/` — `LLMProvider` for Anthropic, OpenAI-compatible, and local
  (Ollama/vLLM via base_url). Streaming + non-streaming + usage accounting.
- `runtime/loop.py` — the turn loop: build request → provider call → parse tool calls →
  for each, `HookChain.evaluate` then run the `Tool` → frame results in the
  untrusted-output boundary → repeat until end-turn / max-turns / budget.
- `runtime/boundary.py` — the untrusted-output boundary: wrap tool output (and any
  model/target-derived text) in nonce-tagged markers so the model treats it as data,
  with a neutraliser that rewrites the marker stem if it appears inside the data.
  Default on.
- `runtime/compaction.py` — fold old turns into a summary when the window fills.
- `runtime/transcript.py` — persist the raw conversation per role/session.
- `runtime/permission.py`, `runtime/skills.py`, `runtime/pool.py` (provider pool +
  rotation/failover), `runtime/records.py` (raw wire capture for an audit view).

Exit test: a `FakeProvider` scripted to call an `echo` tool completes a 2-call loop; a
DENY hook blocks a call; boundary markers wrap tool results; usage is accounted.

## 4. Safety gates (`gate/`, `guard/`, `egress/`, Phase 3)

The brakes. Build with negative tests first.
- `gate/argv.py` — parse ONE command and derive its argv prefix with `tree-sitter-bash`.
  An allow matches only a single simple command whose parsed prefix equals the pattern;
  pipes, lists, redirections, assignments, subshells, background jobs, wrappers
  (`env`, `sudo`, `xargs`, `find -exec`, `sh -c`) and substitutions do not inherit an
  allow; deny/ask rules inspect every simple command inside wrappers/pipelines. **If it
  can't parse, DENY.**
- `gate/scope.py` — implements `ScopeAuthority`: in-scope only for the sandboxed
  artifact's surfaces; **deny-by-default** until a sandbox defines its allowed set.
- `gate/dial.py` — re-resolve DNS at connect time and connect only to the compared
  addresses; re-check every redirect hop. Implement as a custom `httpx` transport /
  socket connector.
- `gate/risk.py`, rule storage, approvals (record the approver: human/rule/model/system).
- `guard/` — assemble the `HookChain` (audit + rules + scope authority) per role.
- `egress/` — noise governor: per-host token bucket, jitter, in-flight cap, 429/503
  backoff, short GET cache.

## 5. Roles + analysis tools (`agent/`, Phase 4)
- `agent/planner.py` (`Planner`): one `plan()` = one fresh session; situational input
  from triggers + graph overview; cross-wake todo chain; a knowledge block from the
  ontology query. Tools: `add_intent`, `prove_goal`, `kill_work`, `steer_work`,
  `list_assets`, `browse_semantics`, …
- `agent/worker.py` (`Worker`): claims one intent, runs analysis tools behind the gate
  against the sandboxed artifact, writes facts/findings, searches peer traces.
- `agent/retester.py` (`Retester`), `goals.py`, `triage.py`.
- `agent/tools/` — each analysis tool implements `Tool`: command execution, HTTP
  probing, code/static analysis, AI/LLM probes, scanners — all sandbox-scoped.

## 6. Engine (`engine/`, Phase 5)
Port our orchestration design: `planner_loop` (wakes on notify/heartbeat, debounced),
`worker_loop` (`claim_next` → `run_intent`), claim token + heartbeat renewal,
pause/kill via cancel cause, quiet mode (skip redundant rounds), delete barrier,
budgets (task/intent tokens+turns with forced wrap-up). This is the trickiest
concurrency; build it on `anyio` with race tests.

## 7. Sandbox proxy + evidence (`traffic/`, `evidence/`, Phase 6)
A recording proxy **inside** the sandbox (built on `mitmproxy`): generated CA, capture
+ trace, replay, rewrite rules, body archive (object storage), snapshots encrypted at
rest. `evidence/` binds request/response snapshots to findings; a finding is
`verified` only when bound evidence + verbatim quotes support it.

## 8. Supporting (`notify/`, `report/`, `sidequestion/`, `mcp/`, Phase 8+)
Notifications (with masking + SSRF guards), finding renderers (MD/CSV/JSON) feeding the
reporting layer, operator Q&A (suspend an intent to ask a human), MCP client (HTTP/SSE
+ stdio) to reach the knowledge server.

## 9. The native edge
Sandbox isolation and privilege operations (drop privileges, no-new-privs before exec,
network isolation) can't be done safely in-process in Python. Keep a tiny `exec-shim`
(C or small native helper) that performs pre-exec hardening and launches tools inside
the sandbox. Document it (`docs/07`, README): NEXX-R is pure Python except this
syscall-edge shim.
