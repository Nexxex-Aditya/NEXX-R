# NEXX-R — Frontend Status

What exists, what was verified in a browser, and what remains. Honest status, not a
roadmap dressed as completion.

## Built this session

| Item | State | Notes |
| --- | --- | --- |
| Design tokens | ✅ | `web/site/styles/tokens.css` — color, type, space, grid, motion; dark + light |
| Component CSS | ✅ | `web/site/styles/app.css` — header, hero, caps grid, splits, flow, CTA, footer, mobile menu |
| **Public homepage** | ✅ **verified in browser** | `web/site/index.html` — hero, platform (6 capabilities), architecture + diagram, self-improvement + diagram, how-it-works, CTA, footer |
| Two purpose-built SVG diagrams | ✅ verified | the sandbox/scope boundary; the benchmark-gated evolution — drawn from the real subsystems |
| Theme toggle (dark/light, remembered) | ✅ | `localStorage`; falls back to dark |
| Functional mobile menu | ✅ verified | Menu button reveals the nav (no dead control) |
| Responsive @ desktop + 375px | ✅ verified | no horizontal overflow; nav collapses; caps 3→1; splits stack |

**Browser QA performed** (localhost:8137): hero, capability grid, architecture diagram,
self-improvement section, flow, CTA, footer at desktop width; hero + open mobile menu at
375×812. One real bug caught and fixed during QA (the Menu button showed on desktop); one
caught by inspection (CSS `var()` does not resolve in SVG presentation attributes — the
diagrams were rebuilt on a self-contained dark canvas with literal colors).

## Stack decision

Public, content-only pages are **static** (semantic HTML + the CSS token system, one
small vanilla-JS block). No framework is warranted for marketing pages, so none was
added (per the brief: evaluate the real requirement). The **authenticated dashboard app**
(Overview, Agent Observatory, Ontology Studio, Learning Observatory, Graph Explorer,
Environment Management, Records, Settings) will be a **React + Vite + TypeScript** SPA
under `web/app/`, sharing these tokens and calling the FastAPI backend. Node 24 / npm 11
are available on this machine for that build. See [UI_ARCHITECTURE.md](UI_ARCHITECTURE.md).

## Frontend ↔ backend integration matrix (current)

| Surface | Data source | Status |
| --- | --- | --- |
| Public site facts (245 tests, standards, controls) | static, sourced from the real implementation | ✅ accurate, no fabricated metrics |
| App dashboards | FastAPI (`nexxr.api`) | ⬜ not started — needs the React app + read/monitoring endpoints |

No dashboard shows fabricated data. The homepage's "system ledger" lists real, checkable
properties of the implementation, not invented operational metrics.

## Pending (next sessions, in order)

1. Remaining public pages: Platform detail, Architecture, Documentation (search + nav),
   Account (login/register) — reuse the design system.
2. `web/app/` React/Vite scaffold: app shell (nav, command palette, theme, breadcrumbs).
3. Dashboard modules bound to real backend endpoints; add missing read-only monitoring
   endpoints in `nexxr.api` as needed.
4. Data-viz layer (graph explorer, time-series, timelines) on real data only.
5. WCAG 2.2 AA audit (contrast math, keyboard traversal, screen-reader pass) → `UI_QUALITY_AUDIT.md`.
6. Performance pass (font loading, image/asset budget, CLS) with real browser tooling.

## How to run

```powershell
python -m http.server 8137 --directory web/site
# then open http://localhost:8137/
```
