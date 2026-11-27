# NEXX-R

**A sandboxed AI security-testing platform.** A verified organization uploads *its
own* prototype, code, or project into an isolated sandbox, proves it owns it, and
NEXX-R runs autonomous **red-team** and **defensive** analysis against that artifact —
then returns findings, risk ratings mapped to recognized standards, and concrete
remediation. Nothing live, nothing third-party, nothing on the open internet is ever
touched.

NEXX-R is one original Python system. It is built from scratch and is proprietary; it
does not embed third-party copyleft code.

## The hard rule that defines the product

> **NEXX-R only analyzes a customer's own uploaded, ownership-verified artifact,
> inside the sandbox. It never targets live tools, apps, websites, the open internet,
> or anyone else's systems.** This is enforced by a scope gate that allows only the
> sandboxed artifact's own addresses and denies everything else by construction.

This is what makes the platform's offensive capabilities authorized and safe: every
test runs against something the customer owns and consented to test, in isolation, for
the purpose of hardening it.

## What's inside

NEXX-R has three internal capability domains behind one platform:

| Domain | What it does |
| --- | --- |
| **Cyber module** | The autonomous security-testing engine: an agentic planner decomposes a goal, workers execute real analysis tools against the sandboxed artifact behind scope/approval/budget gates, and every finding is bound to the evidence that proves it, over a dual knowledge graph (what the artifact *is* vs. what was *tried*). |
| **Self-improvement (RSI)** | A curriculum → actor → independent-verifier loop that practices in owned sandboxes and distills transferable lessons — so the system gets better at testing over time without retraining the base model. |
| **Knowledge (ontology)** | A versioned, typed semantic layer the engine queries at each step, changed only when a gated evaluation proves a reproducible improvement. Learned lessons become grounded, rollback-able knowledge. |

On top sits the **platform layer**: organization accounts + security keys, artifact
intake and ownership verification, sandbox provisioning and isolation, red-team
orchestration, standards-mapped reporting, and a separate research sandbox for
developing new techniques.

> **Status: all 11 phases implemented and integrated — 245 tests green.** The full
> product runs end to end: sign up → upload → verify ownership → scoped sandbox →
> engine analysis (with the planner consulting the knowledge layer) → standards-mapped
> report, plus a closed self-improvement loop that distils findings into
> benchmark-gated ontology versions. Run `nexxr selfcheck` to exercise the whole flow
> in-process (no keys, no services).
>
> **What is still gated or deferred** (tracked in [`docs/00-MASTER-PLAN.md`](docs/00-MASTER-PLAN.md) §4):
> real backends are written but not run here — **Postgres** stores, **mitmproxy** proxy,
> **Docker** sandbox isolation, and **real LLM providers** (the suite drives everything
> with fakes + in-memory stores). Deferred features include suite-specific analysis
> tooling, trajectory-triggered evolution, report file-exports/SSE, notifications, and
> the research sandbox. Nothing here is production-hardened yet.

> **The fine-tuned model is out of scope for now.** The plan references a future
> red-team/defense model, but per current direction we build the whole platform and
> **do not** train or ship that model yet.

## Read this first

Start at **[docs/00-MASTER-PLAN.md](docs/00-MASTER-PLAN.md)**.

| Doc | What it gives you |
| --- | --- |
| [00-MASTER-PLAN.md](docs/00-MASTER-PLAN.md) | Phases, exit gates, capability inventory, how we verify |
| [01-ARCHITECTURE.md](docs/01-ARCHITECTURE.md) | The unified system and how the domains connect |
| [02-CYBER-MODULE.md](docs/02-CYBER-MODULE.md) | The autonomous security-testing engine: capability spec + Python design |
| [03-SELF-IMPROVEMENT.md](docs/03-SELF-IMPROVEMENT.md) | The recursive self-improvement loop |
| [04-KNOWLEDGE-LAYER.md](docs/04-KNOWLEDGE-LAYER.md) | The versioned ontology and its evolution gate |
| [05-INTERNAL-INTERFACES.md](docs/05-INTERNAL-INTERFACES.md) | The contracts in [`nexxr/contracts/`](nexxr/contracts/) |
| [06-TESTING-VERIFICATION.md](docs/06-TESTING-VERIFICATION.md) | How we prove capability and reproducibility |
| [07-LICENSING.md](docs/07-LICENSING.md) | Proprietary posture and provenance hygiene |
| [08-PLATFORM-AND-SANDBOX.md](docs/08-PLATFORM-AND-SANDBOX.md) | Accounts, intake/verification, sandbox isolation, reporting, standards |

## Package layout

```
nexxr/
  contracts/   the internal interfaces every component implements (the integration seam)
  # --- platform layer ---
  accounts/    organizations, sign-up, security keys, authorization
  intake/      artifact upload, ownership verification, artifact registry
  sandbox/     isolated artifact deployment + execution; the "no live targets" boundary
  redteam/     orchestration of analysis types against the sandboxed artifact
  defense/     standards mapping (OWASP / NIST AI RMF / ...) + remediation
  reporting/   customer-facing reports and improvement suggestions
  research/    research sandbox for developing new techniques (model work: later)
  # --- cyber module (the engine) ---
  config/ db/ runtime/ agent/ engine/ api/ traffic/ gate/ guard/ egress/ evidence/
  notify/ report/ sidequestion/ mcp/
  # --- self-improvement + knowledge ---
  learning/    curriculum / actor / verifier, memory, practice phases
  ontology/    versioned semantic store + evolution gate
  benchmark/   held-out evaluation feeding the evolution gate
docs/          the engineering specification (start here)
tests/         the capability spec, as tests
```

## Safety is a feature, not scaffolding

The platform's value is autonomy *with brakes*: ownership verification, sandbox
isolation, the scope gate (no live targets), per-action approval, the untrusted-output
boundary, budgets, and the noise governor are capabilities in their own right and must
exist **before** any autonomous testing is wired on top. A build that weakens a gate is
a regression. See [docs/08-PLATFORM-AND-SANDBOX.md](docs/08-PLATFORM-AND-SANDBOX.md).
