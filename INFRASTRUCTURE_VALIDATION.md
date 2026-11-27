# NEXX-R — Infrastructure Validation

Independent validation of the runtime infrastructure the platform depends on: the
HTTP API, the database layer, the LLM provider adapters, and the sandbox. Records what
was exercised for real, what was validated offline, and what remains gated on a running
service. No paid API was called.

Date: 2026-11-27 · branch `takeover/baseline` · host: Windows 11, Python 3.12.0.

## Summary

| Area | Status | How it was validated |
| --- | --- | --- |
| HTTP API (product flow) | ✔️ verified | `nexxr selfcheck` drives sign-up → upload → verify → sandbox → run → report in-process; returns `run=done findings=1 report_ok=True` |
| HTTP API (dashboard reads) | ✔️ verified | new tenant-scoped endpoints curl'd on a live `uvicorn` server; 401 without a key |
| Frontend ↔ backend | ✔️ verified | browser sign-in validates the key via `/me`; Overview, Environment, Reports render live data from the API |
| LLM provider path | ✔️ offline | translate layer + OpenAI adapter request/response validated against an injected fake client (`tests/runtime/test_providers.py`, 5 tests) — no network, no keys |
| LLM provider (live/paid) | ⛔ needs approval | requires the user's API key; paid calls are **not** made without explicit approval |
| PostgreSQL stores | 🟨 prepared | `psycopg[binary]` + `psycopg_pool` installed; stores import against real psycopg; schema + migration machinery present; the gated integration test is ready to run and **blocked only on a running Docker engine** |
| Sandbox isolation | 🟨 partial | `LocalSandboxProvider` exercised by every run; `DockerSandboxProvider` (real container, no-egress network) is gated on the Docker engine |

## 1. HTTP API

`nexxr serve` assembles the full system (accounts, intake, sandbox, orchestrator, report
builder) behind FastAPI and runs it on `uvicorn`. Validated on a live server at
`http://127.0.0.1:8787`:

- **Product flow** (pre-existing): `POST /orgs`, `POST /orgs/{id}/keys`, `POST /artifacts`,
  `POST /artifacts/{id}/verify`, `POST /artifacts/{id}/sandbox`, `POST /runs`,
  `GET /runs/{id}`, `GET /runs/{id}/report`.
- **Dashboard reads** (added in this pass, tenant-scoped): `GET /me`, `GET /artifacts`,
  `GET /sandboxes`, `GET /runs`, `GET /overview`. Each returns only the authenticated
  org's own data; an unauthenticated request is refused with `401`.
- **CORS**: a permissive policy for the local research build so the browser workspace
  (served from a different local origin) can call the API. The security key travels in an
  `Authorization`/`X-Security-Key` header, not a cookie, so no credential is exposed by the
  policy.
- **Seeding**: `nexxr serve --seed` drives the real API with a demo org (four artifacts,
  each verified, sandboxed and run) and prints the org's security key to sign in with.

Observed `GET /overview` against the seeded server:
`{"artifacts":4,"sandboxes_active":4,"runs_total":4,"runs_done":4,"findings_total":4,"by_severity":{"high":4}}`.

## 2. Frontend ↔ backend integration

`web/app/api.js` is the workspace API client (base URL + stored key + typed helpers). The
pages call it on load and **fall back to their built-in sample data** when the backend is
unreachable or no key is stored, so the UI is always presentable; a connection pill shows
`live data` vs `sample data`.

Verified in-browser (desktop, 1440):
- **Sign-in** posts the key, validates it with `GET /me`, stores it, and enters the workspace.
- **Overview** renders live tile counts, findings-by-severity and the recent-runs table.
- **Environment** renders the live sandbox pool (ids, surfaces, status, no-egress) from
  `GET /sandboxes`; resource meters are shown only where metrics exist (not fabricated).
- **Reports** renders the live report list from `GET /runs` and the selected report
  (findings, OWASP/CWE mapping, remediation) from `GET /runs/{id}/report`.
- Agent Observatory and Ontology Studio are labelled **representative** — no backing
  endpoint yet.

## 3. LLM providers

- **Fake provider**: exercised by the runtime loop suite — the engine drives a provider
  through multi-turn tool use, boundary checks and budget caps.
- **Translate layer** (`_translate.py`): canonical message/tool blocks → Anthropic and
  OpenAI wire formats, validated by unit tests.
- **OpenAI adapter**: request build (`_to_openai_messages`, `openai_tools`) and response
  parse (`_from_openai`) exercised against an **injected fake client** — the real adapter
  code runs with no network and no key. Tool-use/tool-result turn mapping is covered too.
- **Live / paid calls**: the `openai` SDK is present, `anthropic` is not; a live call needs
  the user's paid key. **Not performed** — it requires explicit approval and the user's
  credential.

## 4. PostgreSQL (prepared; blocked on the Docker engine)

Everything needed to run the gated integration test for real is in place:

- `psycopg[binary]` 3.3.9 and `psycopg_pool` 3.3.3 are installed.
- `nexxr.db.postgres` (`Database`, `PgAssetStore`, `PgExplorationStore`,
  `PgFindingRecorder`) imports cleanly against real psycopg.
- `nexxr/db/schema.sql` and the migration machinery (`discover_migrations`,
  `compute_pending`, `run_migrations`, `check_no_drift`) are present.
- `tests/db/test_postgres_integration.py` now progresses past `importorskip` and skips
  only because `NEXXR_TEST_DSN` is unset (4 tests: migrations idempotent; asset
  insert/dedup/list; intent claim/settle + prove-goal; finding dedup/list).

**Blocker.** Docker Desktop is installed (29.7.2) and its processes are running, but the
`docker-desktop` WSL engine stays **Stopped** and the engine named pipe is absent, so
`docker info` hangs — the engine was not started (it typically needs the Docker Desktop
window brought up / terms accepted / Start). To finish this validation, start the Docker
engine, then run:

```powershell
docker run -d --name nexxr-pg -e POSTGRES_USER=nexxr -e POSTGRES_PASSWORD=nexxr -e POSTGRES_DB=nexxr_test -p 5432:5432 postgres:16
$env:NEXXR_TEST_DSN = "postgresql://nexxr:nexxr@127.0.0.1:5432/nexxr_test"
python -m pytest tests/db/test_postgres_integration.py -q
```

## 5. Sandbox isolation

- `LocalSandboxProvider` (in-process; isolation modelled by the scope set) is exercised by
  every seeded run and by the suite.
- `DockerSandboxProvider` gives real container isolation on a no-egress network
  (`read_only`, `mem_limit`, `pids_limit`). It is gated on the Docker engine — see §4.

## Reproduction

```powershell
python -m pip install "psycopg[binary]" psycopg_pool   # database driver
python -m nexxr.cli selfcheck                            # in-process end-to-end flow
python -m nexxr.cli serve --seed --port 8787             # live API with demo data (prints a key)
python -m pytest -q                                      # 250 pass / 4 skip (Postgres gated)
```
