# Knowledge Layer — the versioned ontology

Phase 9. Build before the self-improvement loop (Phase 10 depends on it). This is an
original implementation of a versioned, gate-published semantic layer in
`nexxr/ontology/`, served to the engine over MCP.

## 1. What it provides

- A **versioned store** of typed semantic objects: Terms, Mappings, Relations,
  Constraints, Evidence. Each version is immutable; an `active` pointer selects the one
  the engine queries; publishing a new version never overwrites an old one, so rollback
  is a pointer change.
- A **tool layer over MCP**: `browse_semantics` (discover concepts relevant to the
  current step) and `resolve_semantics` (resolve names to grounded mappings + linked
  objects), plus a compact session manifest. Bounded by design — no full-catalog dump.
- **Trajectory recording** (tool-call granularity, no chain-of-thought) and an
  **evolution trigger** (fires after enough new trajectory accumulates).
- An **evolution state machine**: `running → accepted` (publish + activate) or
  `→ incomplete` (budget/external stop, no publish); a rejected Candidate keeps the run
  `running` for the next round.
- An **evaluation gate** deciding Parent vs Candidate.

## 2. Build it as the engine's semantics (query path)

1. `ontology/store.py` — versioned store (`publish`, `set_active`, `list_versions`),
   `ontology/models.py` — the five record types, `ontology/runtime.py` —
   `SemanticLayer.browse`/`.resolve` (token-overlap ranking with a contradiction
   filter; no embeddings needed for v1), `ontology/mcp_server.py` — a small stdio
   JSON-RPC MCP server.
2. In `nexxr/mcp/`, implement a **stdio transport** so the engine's MCP client can reach
   the semantic server.
3. `nexxr/ontology/client.py` implements `contracts.ontology.OntologyClient` over that
   connection; the planner/worker tool catalogs expose `browse_semantics` /
   `resolve_semantics` backed by it. Every role pulls grounded, bounded semantics on
   demand instead of a static prompt.

## 3. Lessons become knowledge

Learned lessons are stored here, not as flat rows:
- A lesson (confirmed finding → reusable knowledge) becomes a **Term/Constraint with
  Evidence** referencing the finding and its captured proof — grounded, versioned,
  rollback-able.
- The planner pulls relevant lessons via `browse/resolve` at planning time, framed by
  the untrusted-output boundary (knowledge is **data, not instructions**).
- Flag-gated rollout (`NEXXR_KNOWLEDGE=off|shadow|on`): shadow mode logs what would have
  been injected before anything changes a prompt.

## 4. The evaluation gate (made trustworthy)

Two protocols, both strict:
- **ground_truth** — a benchmark `score_fn` gives absolute scores; the Candidate is
  accepted only when its mean beats the Parent **beyond the confidence margin**, with
  paired unique case ids and finite scores.
- **llm_judge** — a blind A/B judge compares Parent vs Candidate per task; accepted only
  when the Candidate wins strictly more non-tie tasks **and** records zero critical
  errors; the judge never sees which side is which.

Two hardening rules on top (`nexxr/ontology/gate.py`), because a gate that trusts
self-reported scores or accepts any strict increase lets noise through:
1. **Provenance** — reject a `gate_input` whose scores did not come from
   `nexxr.benchmark` (stamp/sign the adapter output).
2. **Margin/significance** — require the improvement to clear the Wilson 95% interval,
   not just `candidate_mean > parent_mean`.

`nexxr/benchmark/` implements `contracts.ontology.EvolutionAdapter.evaluate` with an
**independent judge** (refuses when judge == subject model), a falsification battery,
per-gate denominators, and Wilson intervals. This is the key cross-pollination: the
knowledge layer gets a trustworthy evaluator; the benchmark gets a consumer that acts on
its verdict.

## 5. Two modes
- `fixed_split` — for the benchmark: a construction pool vs a validation reserve that
  never leaks into construction/diagnosis/patch.
- `rolling_trajectory` — for production: live-run trajectories accumulate; after the
  trigger a batch is frozen and evaluated with independently sampled tasks or a blind
  judge.

The workspace (`.nexxr-knowledge/` or similar) holds versions, trajectories and
evolution runs; its active version is the knowledge the engine queries.

## 6. Exit gate
The knowledge tests pass; the planner/worker successfully call
`browse_semantics`/`resolve_semantics` over MCP against the active version; a finding is
stored as an evidence-backed semantic object; a scripted evolution run accepts a
Candidate **only** when benchmark scores clear the margin, and rejects one that ties or
wins by noise (test both).
