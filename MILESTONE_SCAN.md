# Milestone — scan meaning, real scanner, and the four screens

Branch `milestone/scan-verdict`, cut from `takeover/baseline` at `036660c` in a separate
worktree. The original `NEXX-R` folder is untouched (still on `takeover/baseline`, clean).

This milestone makes the API the source of truth for a scan's **meaning** (status,
coverage, release verdict), wires one **real** scanner end to end with evidence, adds
build-to-build comparison, and builds the four workspace screens around it. No-credential
work only; owner-gated pieces are flagged below.

## 1. Scan meaning — API is the source of truth

- New subsystem `nexxr/scan/`: `model`, `adapters`, `archive`, `verdict`, `compare`,
  `runner`, `store`. The UI never decides a verdict; it renders what the API computes.
- **Verdict** (`verdict.py`, spec §08): any verified mandatory **FAIL** → FAIL (even with
  other checks missing); **PASS** only if every required check completed and passed;
  otherwise **INSUFFICIENT**. A release gate fails only on **high/critical** findings; lower
  findings are recorded and shown but do not fail a build.
- **Coverage** is explicit: "N of M required checks completed". A required check that
  times out / does not finish is `error` → the run is `partial` → INSUFFICIENT. Zero
  findings because a required scanner failed is **not** a pass.

Verified through the API + UI (three cases the milestone asked for):

| Scenario | Build | Verdict | Coverage | Findings |
| --- | --- | --- | --- | --- |
| Verified failure | defective (`subprocess … shell=True`) | **FAIL** | 1 of 1 | 3 (incl. HIGH B602) |
| Fully completed pass | repaired | **PASS** | 1 of 1 | 2 low advisories (none gating) |
| Required check did not finish | defective, tight timeout | **INSUFFICIENT** | **0 of 1** | 0 |

The FAIL and INSUFFICIENT runs are the **same build** — one completed, one was interrupted —
so the verdict reflects coverage, not just the finding count.

## 2. One real workflow, end to end

Create project → upload a private ZIP → scan → evidence-backed findings → compare builds.

- **Real scanner**: `BanditAdapter` runs Bandit `1.9.4` (pinned) over the extracted source,
  with no account and metrics off. Findings carry **build digest, rule id, file, line,
  observed evidence (the offending source), and a suggested repair**.
- **Safe intake** (`archive.py`, §06): rejects path traversal, symlinks, nested archives,
  duplicate/case-colliding names, and over-limit files; guards zip-slip on extraction; the
  build digest is the SHA-256 of the uploaded bytes.
- **Comparison** (`compare.py`): matches a finding across builds by rule + file + normalized
  evidence (not line number), marking each **fixed / still present / could-not-verify / new**.
- The `secrets` (Gitleaks) and `dependencies` (OSV) checks are declared but report
  **unavailable** here (they need pinned Linux images); being optional, they never block a PASS,
  and the UI shows exactly what staging they need.

## 3 & 4. Four screens, developer-tool design

`web/app/`: `projects.html`, `run.html`, `findings.html`, `owner.html` (+ `scan.css`,
`scan.js`). Restrained neutral surfaces; **red = verified failure, amber = incomplete
coverage, green = completed pass, each always with a text label**; monospace for paths and
build ids; the findings table and evidence panel lead (no charts). Keyboard-usable and
responsive (single column under 900px).

- **Projects** — latest build, verdict, coverage, last scan; Upload is the primary action;
  real empty state for a new account (`new-service` shows it).
- **Run detail** — which build was scanned, the verdict banner, the coverage ("0 of 1
  required checks completed, INCOMPLETE COVERAGE"), and a checks table (which ran, which
  failed to execute, and why).
- **Findings + comparison** — filterable findings table with a detail panel (source
  location + evidence + repair), and a build comparison with fixed/present/new/could-not-verify.
- **Owner console** — private access queue, approvals, audit; **owner authorization enforced
  server-side** (non-owner → 403); approvals require the owner's hardware key — the server
  refuses without it (**HTTP 428**) and the UI flags the gesture.

## 5. Browser demonstration

Signed in at the live API and captured all three scenarios plus findings/evidence,
comparison, and the owner hardware-key gate. Verified in-browser:

- **Refresh preserves the run** — re-fetching a run returns the same id/verdict/status.
- **JSON export matches the displayed verdict** — `/scan/runs/{id}/export` verdict, coverage
  and finding count equal what the run detail shows.
- **Cross-tenant blocked** — a second account gets **404** on the run and project by direct URL.

## Run it locally

```powershell
# in the milestone checkout
python -m pip install "bandit==1.9.4"
python -m nexxr.cli serve --seed --port 8787      # prints a one-time security key
python -m http.server 8140 --directory web        # serve the UI
# open http://localhost:8140/app/login.html — organization "acme-security", paste the key
```

`python -m nexxr.cli serve --production` still fails closed (no scripted providers / demo
data in a hosted build).

## Tests

- `python -m pytest -q` → **258 passed, 4 skipped**. New: `tests/scan/test_scan_workflow.py`
  (8 tests) — the three verdict cases, tenant isolation by direct URL, build comparison
  (fixed), owner authz + the hardware-key 428, export-matches-verdict, unsafe-archive
  rejection — all through HTTP with the **real** Bandit scanner (no mocks).
- Skipped (4): the Postgres integration tests (gated on `NEXXR_TEST_DSN` + a running
  container — see `INFRASTRUCTURE_VALIDATION.md`).
- `ruff` and `mypy` clean.

## Still requires live staging verification (owner-gated)

- **Gitleaks + OSV adapters** — pinned Linux scanner images and the offline advisory DB
  (currently `unavailable`).
- **Isolated runner** — a managed disposable sandbox (e.g. Modal) with `block_network`,
  digest-verified input and observed network policy. The local runner does **not** isolate;
  scans run in-process.
- **Owner hardware key** — the WebAuthn enrollment and gesture need the owner's physical
  device; the server gate (428) and the nonce/decision binding are the remaining server work.
- **Durable state & uploads** — Postgres for projects/builds/runs/audit and R2 quarantine
  for uploaded archives (both in-memory here); async dispatch (202 + job leases) — runs are
  synchronous in this build.
- **Real sign-in** — OIDC identity; this build uses the security-key bootstrap.
