# NEXX-R — Design System

The source of truth is the CSS token layer in [`web/site/styles/tokens.css`](web/site/styles/tokens.css);
this document explains the decisions. The system targets Swiss-grid precision,
architectural minimalism, and an instrument/terminal register that reads technical
rather than consumer — distinct from the violet (SentinelOne) and orange (Cloudflare)
references studied in [DESIGN_RESEARCH.md](DESIGN_RESEARCH.md).

## Brand

- **Wordmark:** `NEXX — R`, set in the display face, with the em-dash separator in the
  signal-lime accent. Recognizable without a logo.
- **Register:** precise, factual, confident. Every marketing claim cites a checkable
  fact from the real implementation (sandbox-only execution, ownership verification,
  245 passing tests, Wilson-interval gate). No superlatives without a figure behind them.

## Color

Deep graphite surfaces, refined off-white ink, one restrained accent. Two themes.

| Token | Dark | Role |
| --- | --- | --- |
| `--bg` | `#0b0d10` | page |
| `--surface` / `--surface-2` | `#13171d` / `#181d24` | panels, elevated blocks |
| `--text` / `--text-muted` / `--text-dim` | `#e7e9ec` / `#9aa1ab` / `#666d78` | ink hierarchy |
| `--accent` | `#cbf24a` (signal lime) | one CTA, focus, active nav, the hairline motif — nowhere else |
| `--line` / `--line-strong` / `--line-grid` | white at 7.5% / 15% / 4.5% | hairlines, the visible grid |
| `--ok` `--warn` `--crit` `--info` | lime-green / amber / red / blue | semantic status |

Light theme (`[data-theme="light"]`) flips surfaces to off-white and darkens the accent
to `#4f8a00` for AA contrast on light. Theme choice is remembered in `localStorage`.

**Restraint rule (anti-slop):** the accent is a scalpel, not a highlighter. No multi-color
gradients, no glow spread, no neon fields. One focal radial wash in the hero; one accent
per interactive emphasis.

## Typography

- **Display / headings:** Space Grotesk 600 — geometric, technical, tight tracking (`-0.02…-0.03em`).
- **Body / UI:** Inter 400–600.
- **Labels / data / eyebrows:** JetBrains Mono 500, uppercase, `0.14em` tracking.
- **Scale:** fluid `clamp()` from phone to 1280px (`--fs-display` 2.6→5rem, etc.). Line
  heights: 1.05 display, 1.12 heads, 1.6 body. Body measure capped at ~64ch.

## Grid & layout

- **12 columns**, `--maxw 1240px`, `--gutter 24px`, side padding 24px (16px on phones).
- Breakpoints at **1024** and **760**. Hero and split sections collapse to one column
  below 1024; the capability grid goes 3→1 below 760.
- **The grid is visible where it is structural:** `.gridlines` renders hairline column
  guides on the architecture section as a deliberate motif, not hidden layout.
- **Space scale** on a 4px base (`--s1…--s11`, 4→180px); section rhythm uses `clamp()`.
- **Radii minimal** (6/10px); pills reserved for status chips only — no pill overuse.

## Components (in [`app.css`](web/site/styles/app.css))

Wordmark, slim sticky header + functional mobile menu, primary/ghost buttons, the
mono **kicker** (eyebrow with a hairline rule), the hero **system ledger** (a dt/dd
status panel of real facts), the **capability grid** (icon + noun label + one concrete
sentence + mono tag, separated by hairlines — not cards), the **numbered flow**,
**split** sections with purpose-built SVG diagrams on a self-contained dark canvas, the
CTA band, and the footer.

## Motion

One easing curve (`cubic-bezier(.2,.6,.2,1)`), durations 120/200/320ms. Hover shifts
color and nudges the CTA arrow 2px; nothing decorative. `prefers-reduced-motion` zeroes
all durations and disables smooth scroll.

## Accessibility baseline

Off-white on graphite clears WCAG AA for body and headings; the lime accent is used for
large text/icons and non-text emphasis on dark, and darkens on light for AA. Visible
`:focus-visible` ring in the accent, a skip link, semantic landmarks (`header`/`main`/
`nav`/`footer`), `aria-label`s on nav and diagrams, and `aria-expanded` on the menu.
A full WCAG 2.2 AA audit is scheduled (see FRONTEND_STATUS.md).
