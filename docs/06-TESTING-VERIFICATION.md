# Testing & Verification

How NEXX-R proves "preserved capability," "reproducible execution," and "verified
results." We write our own tests from the capability definitions in `docs/00` §4; a
phase is done when its suite is green.

## 1. Test layout

```
tests/
  contracts/      contract conformance (a fake implementer satisfies each Protocol)
  config/ db/     Phase 1
  runtime/        Phase 2 (fake provider, echo tool, boundary, hook chain)
  gate/           Phase 3  <- the safety spec; negative tests first
  agent/ engine/  Phases 4-5
  traffic/        Phase 6
  accounts/ intake/ sandbox/   Phase 7  <- isolation + ownership + scope
  redteam/ defense/ reporting/ api/   Phase 8
  ontology/ benchmark/   Phase 9
  learning/       Phase 10 (loop state machine, verifier isolation, no-leakage)
  e2e/            Phase 11 end-to-end + benchmark smoke
```

## 2. The highest-priority tests (safety)

Write these first within their phase; they encode the brakes, so they are the spec:

- **Scope authority / sandbox** (`tests/sandbox/`, `tests/gate/`):
  - the sandbox has **no outbound network route** (assert egress is blocked);
  - `is_in_scope` returns true only for the artifact's surfaces; **denies** a public
    address, a sibling tenant's sandbox, and any non-surface target;
  - **default-deny** before a sandbox is provisioned.
- **Ownership verification** (`tests/intake/`): analysis is refused while an artifact is
  `PENDING`/`REJECTED`; a digest-mismatched bundle is rejected; verification is audited.
- **Execution gate** (`tests/gate/`): the argv grammar allows only an exact single-
  command prefix; wrappers/pipes/substitutions do not inherit an allow; an unparseable
  command is **DENIED** (fail closed); every redirect hop is re-checked; DNS is pinned
  at dial time.
- **Tenant isolation** (`tests/accounts/`): org A cannot read or act on org B's artifact
  or run.

A security test is never relaxed because the implementation differs — the implementation
is made to satisfy the test, and any ambiguity resolves toward the stricter decision.

## 3. Deterministic harnesses

- **`FakeProvider`** (`tests/runtime/`): replays a recorded tool-call script so the
  agent loop is deterministic; assert the tool sequence, boundary framing, and usage.
- **Fake artifact + fake sandbox**: a scriptable in-process artifact with a known set of
  surfaces and known vulnerabilities, so engine/suite tests have a ground truth without
  a real target.
- **Seed everything**: provider fakes, the gate's A/B anonymization (`random.seed`),
  sandbox provisioning.

## 4. Reproducibility
- Pin dependencies (`pyproject.toml` ranges → a CI lockfile).
- Services via containers: `postgres:16`; a container runtime for the sandbox runner.
  LLM-dependent tests use `FakeProvider`; real-model runs are a separate opt-in job that
  never gates CI.
- One command per phase: `pytest tests/<phase>`. Green = exit gate met.

## 5. Capability verification (the §4 inventory)
Every capability in `docs/00` §4 maps to ≥1 test that exercises it. Keep a generated
coverage table: capability → owning test(s) → status. "Preserved capability" is shown by
this table being complete and green, not asserted.

## 6. Static checks (always on)
- `ruff`; `mypy --strict` on `contracts/`, `gate/`, `guard/`, `runtime/`, `sandbox/`,
  `accounts/`, `intake/` (safety-critical; relax elsewhere only with a commented reason).
- A test asserting `NODE_STATES` matches the `CHECK` constraint in our `schema.sql`.
- A test asserting `import nexxr.contracts` stays clean and dependency-free.

## 7. CI shape
```
lint -> mypy(contracts + safety modules) -> pytest tests/<current-phase> (postgres service)
nightly / opt-in: real-model smoke, benchmark, sandboxed self-improvement cycle
```
CI must not require real LLM keys or any external target; fakes cover the loop, and the
benchmark/self-improvement jobs run on owned infrastructure.
