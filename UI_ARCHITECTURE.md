# NEXX-R — UI Architecture

## Two surfaces, one design system

NEXX-R's frontend splits by need, not by habit:

1. **Public site** (`web/site/`) — marketing and documentation. Content-only, read by
   search engines, no app state. Built as **static HTML + CSS** with one small vanilla-JS
   block (theme + menu). A framework here would add weight for no gain.
2. **Application** (`web/app/`, planned) — the authenticated workspace: dashboards,
   interactive graph/ontology/learning views, live backend data, routing, auth state.
   This needs a component model and client state, so it will be **React + Vite +
   TypeScript**, consuming the FastAPI JSON API (`nexxr.api`).

Both consume the **same design tokens** (`web/site/styles/tokens.css`). When the app is
scaffolded, the tokens move to a shared location (`web/shared/tokens.css`) imported by
both, so brand/color/type stay identical across the marketing site and the product.

## File layout

```
web/
  site/                     # static public site (built)
    index.html
    styles/tokens.css       # design tokens — the source of truth
    styles/app.css          # components + layout + responsive
  app/                      # React/Vite SPA (planned)
  shared/tokens.css         # (planned) tokens shared by site + app
```

## Backend integration (planned for the app)

- The React app authenticates with the organization **security key** (same mechanism the
  API already enforces) and calls the existing endpoints: `/orgs`, `/orgs/{id}/keys`,
  `/artifacts`, `/artifacts/{id}/verify`, `/artifacts/{id}/sandbox`, `/runs`,
  `/runs/{id}`, `/runs/{id}/report`.
- Read-only **monitoring** endpoints (system health, agent/run records, environment
  status) do not all exist yet; they will be added to `nexxr.api` as each dashboard needs
  them — no business logic is duplicated in the frontend.
- **No fabricated data.** A dashboard that has no backing endpoint yet shows an explicit
  empty/loading state, never invented numbers. Sample data appears only in clearly
  labeled development fixtures.

## Conventions

- Design tokens as CSS custom properties; no hard-coded colors in components.
- Theme via `data-theme` on `<html>`, remembered in `localStorage`, default dark.
- Accessibility: semantic landmarks, visible focus, `prefers-reduced-motion` honored,
  WCAG 2.2 AA as the target (audit pending).
- CSS cache-busting via a version query during development (`?v=N`); the app build will
  hash assets.
