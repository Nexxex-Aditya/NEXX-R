# Milestone — scan meaning, real scanner, and the four screens

Branch `feat/scan-workflow` in the main project folder. The work was first built as
`milestone/scan-verdict` in a separate worktree, then rebased onto `takeover/baseline` here.

> **Correction.** The first version of this document overstated two things. It said owner
> approvals were refused without the hardware key — the server refused only an *empty*
> value and accepted any other string. And the scanner check could report PASS when Bandit
> was missing or could not parse a file. Both are fixed on this branch, with three related
> defects; see **6. Truthfulness fixes**.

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
  **unavailable** here (their pinned binaries are not installed; both publish Windows builds,
  so adding them needs a download approval rather than a Linux server); being optional, they
  never block a PASS, and the UI says what is missing.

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
- **Owner console** — private access queue, decisions, audit; **owner authorization enforced
  server-side** (non-owner → 403). Decisions are a single-use challenge and confirmation; with
  no hardware-key verifier configured (this build) the server refuses every decision
  (**HTTP 503**) and the UI shows the decision buttons disabled with that reason.
- **Access status** — a workspace that is not approved sees its access state (pending,
  declined, revoked) and can add a purpose note, instead of the workspace.

## 5. Browser demonstration

Signed in at the live API and captured all three scenarios plus findings/evidence,
comparison, and the owner hardware-key gate. Verified in-browser:

- **Refresh preserves the run** — re-fetching a run returns the same id/verdict/status.
- **JSON export matches the displayed verdict** — `/scan/runs/{id}/export` verdict, coverage
  and finding count equal what the run detail shows.
- **Cross-tenant blocked** — a second account gets **404** on the run and project by direct URL.

## Run it locally

```powershell
# in the project folder, on feat/scan-workflow
python -m pip install -e ".[dev]"                  # includes the pinned bandit==1.9.4
python -m nexxr.cli serve --seed --port 8787      # prints a one-time security key
python -m http.server 8140 --directory web        # serve the UI
# open http://localhost:8140/app/login.html — organization "acme-security", paste the key
```

`python -m nexxr.cli serve --production` still fails closed (no scripted providers / demo
data in a hosted build).

## 6. Truthfulness fixes (this branch)

Each of these was reproduced first, then fixed, then covered by a test that asserts the
honest outcome:

| Defect | Was | Now |
| --- | --- | --- |
| Scanner missing from the runtime | PASS, coverage 1/1 | check `unavailable` → **INSUFFICIENT** |
| Installed scanner ≠ pinned version | ran anyway, labelled "1.9.4" | check `unavailable` → **INSUFFICIENT**; label shows the version that executed |
| File Bandit cannot parse | treated as clean → PASS | listed as a gap → check incomplete → **INSUFFICIENT** (or **FAIL** + partial if a verified failure exists) |
| Owner decision with any non-empty string | accepted (200) | challenge → confirm, single use, bound to workspace/decision/version, 2-min expiry; no verifier configured → **503** |
| Owner decisions enforced nothing | denied workspace kept scanning | only **approved** workspaces reach projects, builds, runs, findings, export; revocation cuts off reads at once |
| A scan froze the API | 50 ms timer fired after 1.24 s | extraction and scanning run in a worker thread |

Also: a prior finding is **could not verify** (never "fixed") when its file was not analysed
on the new build; `bandit==1.9.4` is now a declared dependency; and CI runs ruff, mypy and the
tests on every push and pull request, with a real Postgres service for the gated DB tests.

## Tests

- `python -m pytest -q` → **272 passed, 4 skipped** locally. Scan tests (22) live in
  `tests/scan/`: `test_scan_workflow.py` (verdict cases, isolation, comparison, export,
  archive safety), `test_scan_truthfulness.py` (missing / mismatched scanner, unparseable
  files, comparison gaps), `test_access.py` (requests, owner-only queue, fail-closed
  decisions, confirmed approval, replay, expiry, staleness, denial, revocation) and
  `test_scan_concurrency.py` (a scan does not block other requests). They run through HTTP
  with the **real** Bandit; two test doubles stand in only for the owner's hardware-key
  verifier and for a deliberately slow scanner.
- Skipped locally (4): the Postgres integration tests, which need `NEXXR_TEST_DSN` and a
  running database. CI provides one, so they run there.
- `ruff check .` and `mypy nexxr` clean.

## Still requires live staging verification (owner-gated)

- **Gitleaks + OSV adapters** — the pinned binaries and OSV's offline advisory database
  (currently `unavailable`); needs your approval to download them.
- **Isolated runner** — a managed disposable sandbox (e.g. Modal) with `block_network`,
  digest-verified input and observed network policy. The local runner does **not** isolate;
  scans run in-process.
- **Owner hardware key** — enrolling the owner's WebAuthn credential, a real verifier for
  the confirm step, and the browser ceremony; the challenge/confirm server side is in place
  and fails closed until then. Needs the owner's physical key.
- **Durable state & uploads** — Postgres for projects/builds/runs/access/audit and R2
  quarantine for uploaded archives (all in-memory here, so a restart loses them); async
  dispatch (202 + job leases, cancel). Scans no longer block the API but still return when
  they finish.
- **Real sign-in** — OIDC identity; this build uses the security-key bootstrap.
