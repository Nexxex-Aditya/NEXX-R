# Licensing & Provenance

NEXX-R is **original, proprietary** work. This page records the posture and the hygiene
that keeps it that way. (Engineering guidance, not legal advice — confirm with counsel
before distribution.)

## 1. Posture

- NEXX-R is built from the specification in this `docs/` set. It is our own code.
- It is **proprietary / all rights reserved** by default (`pyproject.toml`:
  `LicenseRef-Proprietary`). Choose and add a `LICENSE` file reflecting the owner's
  decision before any distribution.
- NEXX-R **does not incorporate third-party copyleft source.** Capabilities and
  architectural ideas are implemented independently; specific third-party source is not
  copied in.

## 2. The rule that protects the proprietary posture

Functionality and ideas are not owned — specific source code is. So NEXX-R may freely
implement any capability (autonomous testing, planner/worker orchestration, a scope
gate, a recording proxy, a versioned knowledge layer, a self-improvement loop) as long
as it is written from our own design rather than copied from someone else's codebase.

Therefore:
- **Do not copy or line-by-line translate third-party source** into NEXX-R, especially
  not from any copyleft-licensed project. A translation is still a derivative work and
  would impose that project's license on us.
- **Design from the capability spec** in `docs/`, write our own schema, our own code,
  our own tests.
- Reference material may be *read* for understanding; it must not be transcribed.

## 3. If you ever add third-party code

Only add third-party source under a **permissive** license (MIT, BSD, Apache-2.0), and
only deliberately:
- keep its `LICENSE`/`NOTICE` with the vendored code (e.g. under a `vendor/` subdir);
- record it in a root `THIRD-PARTY.md` (name, license, version/commit, URL);
- note any modifications (Apache §4).
Never add strong-copyleft (GPL-family) source — it is incompatible with the
proprietary posture. If a capability seems to need such a dependency, implement it
ourselves or find a permissive alternative.

## 4. Provenance hygiene
- Keep a root `THIRD-PARTY.md` even if it lists only permissive libraries (our
  `pyproject.toml` dependencies).
- Our dependencies are standard permissive Python libraries; keep them pinned.
- Do not paste snippets of unknown provenance into the codebase.

## 5. Operational / ethical obligation (ships with the product)

NEXX-R is offensive-capable security tooling. Its safety controls — ownership
verification, sandbox isolation, the scope authority (no live targets), per-action
approvals, the untrusted-output boundary, budgets — are part of the licensed product and
must remain enabled. Customer use, and the self-improvement loop's practice, stay within
the sandbox and the customer's own verified artifact. Document this for operators in
`SECURITY.md`.
