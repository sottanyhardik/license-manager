# Consolidation visual QA (2026-12-31)

Spec: `frontend/e2e/consolidation.visual.spec.ts`. Run: `cd frontend && npx playwright test e2e/consolidation.visual.spec.ts`.
It starts its own dev server (port 41731), mocks every `/api/` call with a few invented records (no real backend, no real data) and writes
`docs/ui-ux/screenshots/consolidation/<screen>-<1440|390>.png` plus `notes-<width>.json` (console errors, unmocked URLs, horizontal overflow).

31 captures: reports hub, header menus (Operations, Reports; mobile nav at 390), masters list + add drawer, users list + create/edit drawers,
allotments create drawer, trades list + linked-trade drawer, licence overview (top, Items tab, usage drill-down), ledger list, reconciliation.

## Result of the final run
- 31/31 captured, no console errors or page errors, no unmocked API calls, no horizontal page overflow at 1440 or 390.

## Found by looking, fixed
| Finding | Fix |
|---|---|
| Items tab: the Marking dropdown was off-screen to the right at 1440 px | Marking moved next to Item Names |
| Items tab: usage tables were as wide as the 14-column table, so CIF INR was cut off | Usage panel sticks to the visible width |
| Users drawer at 390 px: switches rendered as tall ovals. A global `button {min-height:44px}` mobile rule also hit Radix switches/checkboxes (this affects every switch on mobile) | Rule now skips `role=switch` and `role=checkbox` (`index.css`) |
| Drawer titles said "New Companies", "New Allotments" | Titles use the singular |

## Not fixed / to know
- Drawers show only what the mock supplies. The real allotment and user forms were not exercised (mock metadata has one field), so their full-size layout is unverified.
- The licence overview "Replan pending" banner sits flush under the page header card (not touched by this work).
- Mobile nav (390) is a separate panel, not the dropdowns; its Reports and Masters groups are below the fold and were not scrolled to.
- Not covered: keyboard focus order inside drawers, the ledger statement drawer (the mock returns no statement), the reconciliation-issues page.
- Axe was not run on these screens (the existing accessibility specs cover other routes).

## Dark mode pass
Run: `THEME=dark npx playwright test e2e/consolidation.visual.spec.ts` (files get a `-dark` suffix; `notes-<width>-dark.json` also holds an axe colour-contrast check per screen).
- 31/31 captured, no console errors, no horizontal overflow at 1440 or 390, and axe `color-contrast` reported no violations on any screen.
- Visually checked: reports hub, licence overview Items tab with usage drill-down, trade drawer, users edit drawer (390). Tokens, tables, drawers, select and switches all render correctly in dark.
- One run lost a test to a navigation race in the harness (users edit drawer, 390); it passed on rerun.
- Fixed afterwards: at 390 px the users drawer's sticky footer wrapped to two rows (about 14% of the screen). Reset Password is now icon-only below 640 px (accessible name unchanged) and sits next to Cancel; the bar is one row (66 px) down to 320 px wide.
- Axe only judges elements it can compute a background for; text over the drawer overlay and gradients can be reported as "incomplete" rather than failing, so a clean result is not proof of every pair passing.
