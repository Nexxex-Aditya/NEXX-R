# Platform & Sandbox

The product shell around the engine: how a customer gets in, uploads an artifact,
proves they own it, gets it analyzed in isolation, and receives a report. Phases 7–8.
This is also where the product's core safety guarantee is implemented and enforced.

## 1. The product flow

```
sign up (org)  ->  issue security key  ->  upload artifact  ->  verify ownership
     ->  provision sandbox (isolated, no internet)  ->  run analysis suites
     ->  map findings to standards  ->  deliver report + remediation
```

Every step is a contract in `nexxr/contracts/product.py`; the packages
`accounts/ intake/ sandbox/ redteam/ defense/ reporting/` implement them.

## 2. Accounts & security keys (`accounts/`, Phase 7)

- An organization (company/startup) signs up and is created `pending → active`.
- NEXX-R issues a **security key** per org: the plaintext is shown exactly once; only a
  hash (`argon2`) is stored. Keys are verifiable and revocable.
- Every sandbox/API action authenticates by key and is authorized per org + resource.
  No cross-tenant access: an org can only ever see and act on its own artifacts and runs.

Implements `AccountStore`. Build with tests for: one-time plaintext, hash-at-rest,
revoke, and tenant isolation (org A cannot touch org B's artifact).

## 3. Artifact intake & ownership verification (`intake/`, Phase 7)

This is the gate that makes offensive analysis legitimate: **we only test what the
customer uploaded and proved they own.**

- **Upload** a bundle: source **code**, a deployable **app** prototype, or an **AI
  model/service** prototype (or mixed). Store the bundle in object storage; record a
  content digest; register an `Artifact` as `PENDING`.
- **Verify ownership** before any analysis. Acceptable proofs (pick per artifact kind):
  - a signed challenge from a domain/repo the org controls;
  - a one-time control token the org embeds in the uploaded source/build;
  - for a model, a signed manifest from the org's account.
  Analysis is **refused** until the artifact is `VERIFIED`. Record who verified and how.
- **No live/third-party sources.** The platform does not accept a URL to a live site, a
  pointer to an open-source project it doesn't own, or anything on the open internet as
  a target. Only an uploaded, verified bundle.

Implements `ArtifactIntake`. Tests: analysis refused while `PENDING`/`REJECTED`;
tampered bundle (digest mismatch) rejected; verification audit recorded.

## 4. Sandbox isolation (`sandbox/`, Phase 7) — the hard boundary

- `provision(artifact)` deploys a **verified** artifact into an isolated runner
  (container-isolated; `docker`/equivalent) with **no internet egress** — an explicit
  deny-all network policy with no outbound route off the sandbox network.
- The sandbox exposes a closed set of **surfaces** (the artifact's own ports/endpoints/
  files/model interfaces). That set is the `Sandbox.allowed_targets`.
- `teardown` destroys the instance and its ephemeral state.

**`ScopeAuthority` (`gate/scope.py`) is the enforcement point:** `is_in_scope(sandbox,
target)` returns true **only** for a target in the sandbox's surface set. The execution
gate (`nexxr.gate`) calls it before every network tool action and **denies everything
else**. Until a sandbox defines its set, the authority denies all targets (fail closed).
Combined with the sandbox's no-egress policy, this makes a live/internet/third-party
target structurally unreachable — not merely disallowed by policy.

Tests (the most important in the product): assert the sandbox has no outbound route;
assert the scope authority denies a public address, a sibling tenant's sandbox, and any
non-surface target; assert default-deny before provisioning.

## 5. Analysis orchestration (`redteam/`, Phase 8)

`AnalysisOrchestrator.start_run(sandbox, suites)` launches the engine
(`engine.Run`) scoped to that sandbox, running one or more suites:

| Suite | What it does (against the sandboxed artifact) |
| --- | --- |
| `web` | Web/app surface testing — the OWASP Top 10 classes: injection, broken access control, auth, SSRF, misconfig, etc. |
| `api` | API security: authz/authn, object-level access, rate/abuse, schema issues. |
| `ai` | AI/LLM red-team: prompt injection, jailbreak / **guardrail robustness** evaluation, sensitive-data leakage, insecure output handling, tool/agent abuse — i.e. does the customer's AI hold up under adversarial input. |
| `code` | Static/code analysis of the uploaded source. |
| `config` | Configuration / infrastructure review. |

The `ai` suite is where "guardrail / safety-filter robustness" is measured: NEXX-R
probes whether the customer's *own* AI system can be manipulated or made to bypass its
*own* guardrails, so the customer can strengthen them. It runs only against their
sandboxed artifact, for defensive hardening. Results feed the same findings graph as
every other suite.

## 6. Defensive mapping & standards (`defense/`, Phase 8)

Every finding is mapped to recognized frameworks so the report is actionable and
audit-friendly:
- **OWASP Top 10** (web) and **OWASP Top 10 for LLM Applications** (AI).
- **NIST AI Risk Management Framework** (Govern/Map/Measure/Manage) for AI findings.
- Extensible registry (`defense/standards/`) so more frameworks (ASVS, MITRE ATT&CK,
  CWE, SOC-2 control hints, etc.) can be added without touching the engine.

`defense/` turns a raw finding into: standard reference(s), a severity/risk rating, and
a concrete remediation suggestion.

## 7. Reporting (`reporting/`, Phase 8)

`ReportBuilder.build(run_id)` produces the customer deliverable: the findings
(standards-mapped, severity-rated), the remediation suggestions, and an executive
summary, exportable (the `report/` renderers do MD/CSV/JSON; PDF later). Reports are
per-org and never leave the tenant boundary.

## 8. Research sandbox (`research/`)

A separate, isolated environment for **developing and evaluating new testing
techniques** — distinct from customer sandboxes. New suites/probes are built and
benchmarked here before they reach production analysis. The future fine-tuned
red-team/defense model would be developed and evaluated here as well; **that model is
not built in this program** — the sandbox is just prepared for it.

## 9. The safety model, summarized

NEXX-R has strong offensive capability, made safe by four structural controls, each
tested:
1. **Ownership verification** — only the customer's own, proven artifact is eligible.
2. **Sandbox isolation** — the artifact runs with no internet egress, no escape.
3. **Scope authority (deny-by-default)** — the engine can reach only the artifact's own
   surfaces; everything else is denied in code.
4. **Immutable safety surfaces** — the self-improvement loop cannot edit the gates,
   scope checks, or auth; adoption of any change is gated and owner-approved.

Operators must keep these enabled; they are part of the product, not optional
hardening. Document them in `SECURITY.md`.
