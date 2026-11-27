# NEXX-R — Spec remediation status

Response to `NEXX-R-Claude-build-spec.txt` (hosted-prototype build contract, 27 Nov 2026).
This checkout is `takeover/baseline` — a demo/development build, not the hosted product.

This pass implements **spec §10 "PR 1 — make the hosted build truthful"** plus the one
real security bug introduced during the earlier API wiring. It does **not** build the
hosted product (identity/WebAuthn admission, managed sandbox, R2, real scanners, model
broker, durable Postgres); those are PRs 2–6 and require owner-controlled infrastructure
and credentials. Nothing below was faked: each "fixed" item was exercised and the evidence
is named.

Legend: ✅ fixed this pass · ◑ partially addressed · ⏭ deferred (owner-gated / later PR).

## P0

| # | Spec item | Status | What changed / why deferred |
| --- | --- | --- | --- |
| 1 | Scripted scanner served as real | ◑ | `nexxr serve` now prints a DEMO-MODE banner ("scripted providers, synthetic findings… NOT a real scan"); `nexxr serve --production` **fails closed** (exit 1) listing the unconfigured integrations; demo seeding is `--seed`-only. Real analyzers (Semgrep/Gitleaks/OSV, §07) are owner-gated. |
| 2 | Unprotected credential issuance | ◑ | `POST /orgs` and `POST /orgs/{id}/keys` are now gated behind `demo=True` and are **not registered** in a production app (`create_app(demo=…)`). The real OIDC sign-in + sole-owner admission (§05) is owner-gated. |
| 3 | Circular ownership proof | ◑ | UI no longer asserts "ownership verified" (now "source archive"). The challenge-in-response remains the demo mechanism; independent provenance binding (§06) is owner-gated. |
| 4 | Isolation/identity of analyzed bytes | ◑ | `/sandboxes` reports the provider's **actual** capability (`LocalSandboxProvider.enforces_egress = False`, `isolation = "process (local runner)"`); the UI shows "not enforced (local runner)" and a banner. Managed disposable runner + digest-verified input channel + policy records (§06) are owner-gated. |
| 5 | False completion (stalled/max_rounds → "done") | ⏭ | Not changed this pass. Correct run-state accounting belongs with the durable job/outbox model (§08, PR 4); a half-fix to status semantics would risk new misreporting. Tracked. |
| 6 | Evidence & presentation integrity | ◑ | Report now renders the finding's **actual status** (default **"pending"**, not "confirmed"); posture no longer prints "clean" for medium/low-only (uses "needs work"/"review"/"no findings"); "ownership verified" removed. A single server-side verdict function and an evidence-required rule (§08) are deferred. |
| 7 | **Browser trust boundary (DOM-XSS)** | ✅ | **Fixed and verified.** All untrusted API data (finding summaries, user-submitted surface names, ids, remediation, standards) is HTML-escaped via `NEXXR.esc` at every `innerHTML` site; severities are whitelisted before use in a class. Acceptance test: a seeded finding summary containing `<img src=x onerror="window.__xss=1">` rendered as **inert text** — `0` injected `<img>` nodes and `window.__xss` undefined (checked in-browser). |
| 8 | Fragile persistence & uploads | ⏭ | In-memory ownership maps and pre-validation file write remain. Durable tenant store + ZIP quarantine/validation + quotas (§06/§08) are PR 2/4, owner-gated (needs Postgres/R2). |

## P1 (selected)

| Spec item | Status | What changed / why deferred |
| --- | --- | --- |
| Operator interface partly illustrative | ◑ | Sign-in now **requires real auth** (`/me`) and no longer silently opens a sample workspace on error — it shows an explicit "backend not reachable" message. The non-functional **PDF** control was removed; **JSON** is now a real client-side download. Sample data is labelled by a live/sample pill. Remaining: marketing `#`/placeholder links, full empty-states, and the demo-origin split (§04) are deferred. |
| Overstated validation | ◑ | `INFRASTRUCTURE_VALIDATION.md` and this file separate exercised vs mocked vs gated. Unwired package stubs (`notify`, `report`, `research`, `sidequestion`) remain and are not claimed as working. |
| Bearer key in `localStorage` | ⏭ | Still `localStorage` (XSS now closed reduces exposure). The target is HttpOnly/SameSite cookies via the gateway (§05) — owner-gated (needs the gateway). |
| No concrete suite coverage | ⏭ | Suite names still become goal text. A signed adapter registry (§07) is PR 3. |
| Learning correctness | ⏭ | Promotion is not on the `serve` path; the held-out/provenance model (§07) is deferred. |
| Classification & **provenance/license** | ⏭ / ⚠ | OWASP-LLM ids are unversioned and a `CWE 0` placeholder exists — a mapping review is deferred. **Provenance:** the spec states `pyproject.toml` declares a proprietary independent implementation while the owner describes a Go→Python translation of ARTEX (AGPLv3). I did **not** alter the license metadata or make a legal determination. This needs the owner's provenance inventory and qualified counsel before any distribution. |

## What was verified (commands / checks)

- `python -m pytest -q` → **250 passed, 4 skipped**; `ruff` + `mypy` clean.
- `python -m nexxr.cli serve --production` → **refused, exit 1** (lists unconfigured integrations).
- `python -m nexxr.cli selfcheck` → `run=done findings=1 report_ok=True`.
- In-browser (live API, seeded): XSS canary rendered inert (0 nodes, no execution); finding
  status shows "pending"; Environment shows "not enforced (local runner)"; sign-in validates
  against `/me`; JSON export downloads the report.

## Not done (owner-gated — PRs 2–6)

Real OIDC sign-in + hardware-key sole-owner admission; durable Postgres tenant model +
migrations + audit; managed/isolated sandbox runner (Modal) with digest-verified input and
observed network policy; R2 quarantine + presigned uploads; pinned real scanners
(Semgrep/Gitleaks/OSV) in a trusted image; the owner's inference broker with structured,
grounded output; durable dispatch/cancellation/leases; the two-workspace product-advantage
pilot. These need the owner's accounts, credentials and deployment approval.
