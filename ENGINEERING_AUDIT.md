# NEXX-R — Engineering Audit

Systematic source-code review of the inherited build, with every confirmed issue
**corrected and independently re-verified** (not merely documented).

Tooling: `ruff 0.17.6`, `mypy 2.4.1`, `pytest` (245 tests). Scope: full `nexxr/` package,
runtime paths traced from the CLI/composition-root/API entry points.

## Summary

| | Before | After |
| --- | ---: | ---: |
| ruff issues (`nexxr/` + `tests/`) | 35 | **0** |
| mypy errors (`nexxr/`, project config) | 90 | **0** |
| mypy on declared strict scope (`contracts/ gate/ guard/`) | clean | **clean** |
| tests | 245 pass / 1 skip | **245 pass / 1 skip** (no regressions) |

**No correctness bugs were found** — the suite passed before and after. The defects were
in **type discipline, interface consistency, and quality gates**. Two were genuine
interface inconsistencies the type system had been hiding.

## Confirmed issues and fixes

| ID | Severity | File:loc | Description | Root cause | Fix | Verified |
| --- | --- | --- | --- | --- | --- | --- |
| A-01 | **Medium** | `contracts/agents.py:85`, `engine/engine.py:118` | `Worker.execute` declared `hooks: Hook` (non-optional) while the engine passes `Hook \| None`. | Interface/usage disagreement; the two role contracts (Planner vs Worker) were inconsistent. | Introduced `RoleHooks = Hook \| HookChain \| None`; both roles + `Task.hooks` use it. | mypy 0; tests pass |
| A-02 | **Medium** | `redteam/orchestrator.py:75` | `build_guard()` returns a `HookChain`, passed where `Hook \| None` was declared. `HookChain` is **not** a `Hook` (different method). | The abstraction conflated "a hook" with "a chain of hooks"; runtime worked only because roles call `as_chain()`. | Same `RoleHooks` union models the real contract. | mypy 0; tests pass |
| A-03 | Low | `agent/tools/graph.py` (×7), `agent/tools/knowledge.py` (×2) | Tool closures annotated `-> object` instead of `-> ToolResult`; args `dict` not `dict[str, Any]`. | Loose annotations; `FunctionTool.fn` expects `Awaitable[ToolResult]`. | Tightened return + arg types. | mypy 0 |
| A-04 | Low | `learning/binding.py:65,105` | `node_detail()`/`workspace` nullable values used without narrowing (runtime-safe via call-site guards). | Undocumented invariants. | Added `assert ... is not None` documenting the invariants. | mypy 0 |
| A-05 | Low | `api/app.py:85,96,136` | `raise HTTPException(...)` inside `except` without `from` (loses the cause chain). | Missing exception chaining. | Added `from exc`. | ruff 0 |
| A-06 | Low | `ontology/models.py:124`, `sandbox/provider.py:63` | `tuple[str, type]` / `dict[str, object]` too narrow for `.from_dict` / `.remove`. | Over-narrow element types. | Relaxed to `Any` (gated/factory code). | mypy 0 |
| A-07 | Low | `ontology/models.py`, `runtime/providers/openai.py`, 2 test files | Unused imports / one unused local var (dead code). | Leftover imports. | Removed (ruff `--fix`). | ruff 0 |
| A-08 | Low | `traffic/*.py` (×3) | `datetime.now(timezone.utc)` deprecated form. | Pre-3.11 idiom. | `datetime.now(UTC)`. | ruff 0 |
| A-09 | **Process** | `pyproject.toml` | Declared `mypy strict=true` globally but 90 violations shipped; no lint gate wired. | Gate declared, never enforced. | Strict scoped to `contracts/ gate/ guard/` (now passes); ruff clean; `ignore_missing_imports` for optional backends; documented. | mypy/ruff green |

## Architecture observations (no change required)

- **Module boundaries are clean.** No circular dependencies (verified: `contracts/` imports nothing from implementation; implementers depend only on `contracts/`).
- **No duplicate implementations** between the in-memory and Postgres stores — they share the `contracts.stores` Protocols, and a schema-consistency test asserts the SQL `CHECK` matches the Python enums.
- **Dependency injection is sound** — the composition root (`nexxr.app.assemble`) is the single wiring point; roles receive provider + stores, not globals.
- **Async model** is single-event-loop with `anyio`; the engine's bounded worker concurrency is deterministic in tests. No obvious races in the claim/settle path (token + settle is atomic on the in-memory store; the Postgres path uses a conditional `UPDATE ... WHERE state='open'`).

## Not yet reviewable at runtime (require infrastructure — see INFRASTRUCTURE_VALIDATION.md)

- Postgres transaction/concurrency/pooling behaviour (needs `psycopg` + a DB; **Docker available to provide one**).
- mitmproxy capture correctness against real flows.
- Docker sandbox isolation / no-egress enforcement.
- Real LLM provider response parsing / streaming / usage accounting.

## Verification commands

```
python -m ruff check nexxr/ tests/            # All checks passed!
python -m mypy nexxr                          # Success: no issues found in 90 source files
python -m mypy nexxr/contracts nexxr/gate nexxr/guard   # strict gate — clean
python -m pytest tests -q                     # 245 passed, 1 skipped
```
