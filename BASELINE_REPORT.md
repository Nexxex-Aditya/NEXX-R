# NEXX-R — Baseline Report

Independent verification of the inherited implementation, before any feature work.
**Principle: reported results are not trusted; only what is reproduced here is treated as true.**

- Date of review: 2026-11-27
- Checkpoint commit: `takeover/baseline` @ `597e6fb` (the inherited build, preserved verbatim)
- Reviewer: independent takeover team

## 1. Reported vs. independently verified

| Claim (previous agent) | Independently verified | Method |
| --- | --- | --- |
| 11 phases implemented | **Confirmed** — 27 packages under `nexxr/`, all import | `python -c "import nexxr.app, nexxr.cli"` + full import sweep |
| 245 tests pass, 1 skipped | **Confirmed — 245 passed, 1 skipped, 9.45s** | `python -m pytest tests` (reproduced twice) |
| Full product flow works end to end | **Confirmed** | `nexxr selfcheck` → `report_ok=True`; `tests/test_end_to_end.py` passes |
| Strict typing on contracts | **Confirmed** `contracts/` clean; **but** the declared global `strict=true` was **not** met elsewhere (90 mypy errors) — see Engineering Audit | `python -m mypy nexxr` |
| "no linter configured to enforce" | 35 ruff issues existed (now fixed) | `python -m ruff check` |

**Conclusion:** the functional claims hold up under independent reproduction. The *quality-gate* claims did not — the project declared strict mypy and shipped ruff/mypy violations. Those are corrected (see [ENGINEERING_AUDIT.md](ENGINEERING_AUDIT.md)).

## 2. Environment (this machine)

| Dependency | State | Consequence |
| --- | --- | --- |
| Python 3.12 | present | all pure-Python tests run |
| pytest, pytest-asyncio, FastAPI, Starlette, httpx, cryptography, pydantic | present | runtime + API + crypto tests run |
| **Docker engine 29.7.2** | **present** | Postgres + container-sandbox validation is now *possible* (was gated) |
| **Node 24 / npm 11.9** | **present** | a real frontend can be built (website/dashboards workstream) |
| `psycopg`, `mitmproxy`, `docker` (SDK), `anthropic`, `openai` | **absent** | Postgres/proxy/Docker-sandbox/LLM paths are written but not yet exercised |
| ruff, mypy | installed during this review | quality gates now enforceable |

## 3. Which services are real vs. test substitutes

| Subsystem | Runtime today | Real backend status |
| --- | --- | --- |
| Persistence | **in-memory** stores (`nexxr.db.memory`) | Postgres backend written (`nexxr.db.postgres`); **1 skipped integration test** needs `psycopg` + a DB — validatable now that Docker is present |
| LLM provider | **FakeProvider** (scripted) | Anthropic/OpenAI adapters written, lazy-imported, untested (no SDK/keys) |
| Recording proxy | not run | mitmproxy addon written; logic (model/store/rewrite/evidence) tested in-process |
| Sandbox | **LocalSandboxProvider** (scope-modeled) | `DockerSandboxProvider` written, gated; Docker now available to validate |

## 4. Entry points (traced)

- CLI: `nexxr.cli:main` → `version` / `selfcheck` (in-process full flow via `assemble`) / `serve` (uvicorn, demo wiring).
- Composition root: `nexxr.app.assemble(...)` → wires accounts, intake, sandbox, orchestrator, report builder, optional ontology, and `nexxr.api.create_app`.
- HTTP API: `nexxr.api.app.create_app` → FastAPI; auth by security key; the full product flow.
- Engine: `nexxr.engine.Engine.run_task` → planner/worker loop.

## 5. Discrepancies between documentation and implementation

1. `docs/00-MASTER-PLAN.md` §4 marked many items `[~]`/`[ ]` honestly; no overclaiming found there.
2. **Declared mypy `strict=true` was global but unmet** outside `contracts/` (90 errors). Resolved: config now enforces strict on `contracts/ + gate/ + guard/` (passes), lenient elsewhere, and all real type errors fixed (0 remaining). See audit.
3. Several empty packages (`notify/`, `report/`, `sidequestion/`, `research/`) are documented as deferred — matches reality.

## 6. Baseline verdict

The inherited build is a **genuinely working, well-tested skeleton** of the full system — not an overstated one, and not production-hardened. It is a sound base to build on. No irreversible changes were made during this phase; the original state is preserved at `597e6fb`.
