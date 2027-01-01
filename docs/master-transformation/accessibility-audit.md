# Accessibility audit (measured, 2026-12-31)

Method: axe-core 4.x via `@axe-core/playwright`, tags `wcag2a, wcag2aa, wcag21a, wcag21aa, wcag22aa`, run by `frontend/e2e/a11y-sweep.real.spec.ts` on the disposable seeded DB as a superuser. 39 routes x 3 configurations (light 1440px, light 390px, dark 1440px) = 117 page scans. Raw data: `a11y-results-*.json`.
Validity checks built into the run: a page only counts if `<main>` rendered (retry after a rate-limit pause); dark mode verified by `data-theme="dark"` and body luminance 24 (light: 245); 117/117 pages rendered. A first attempt scored 37 blank pages as "clean" because the sweep itself tripped the 180 req/min API limit; that run was discarded.
Policy: the repo's own gate (`expectNoSeriousOrCriticalAxeViolations`) treats serious and critical as release blockers.

## Result: 23 of 39 pages clean; 16 pages carry a blocking violation. Identical in all three configurations except one 390px-only finding, so the issues are structural, not viewport or theme specific.

| Rule | Impact | Pages | Nodes | Where |
|---|---|---|---|---|
| `label` | critical | 11 | 73 | react-select search inputs with no accessible name (`#react-select-N-input`): /licenses, /allotments, /allotments/:id/allocate, /bill-of-entries, /trades, /trades/create, /trades/:id/edit, /incentive-licenses, /masters/item-names, /masters/sion-classes; plus a file input on /masters/companies |
| `aria-valid-attr-value` | critical | 4 | 4 | Radix tab triggers whose `aria-controls` points at an unmounted panel: /reconciliation, /reconciliation-issues, /admin/users, /admin/activity-log |
| `aria-required-parent` | critical | 1 | 3 | /licenses/create: `role="tab"` elements outside a `tablist` |
| `button-name` | critical | 1 | 2 | /trades/:id/edit: destructive icon buttons (delete line) with no name |
| `list` | serious | 1 | 1 | /licenses/create: `<ul>` with invalid children |
| `color-contrast` | serious | 1 | 1 | /allotments/:id/allocate: `.opacity-50` text |
| `scrollable-region-focusable` | serious | 1 | 1 | /trades/create: horizontally scrollable region not keyboard reachable |
| `target-size` | serious | 1 (390px only) | 1 | /admin/users/create: touch target under 24px |

Structure (WCAG 2.4.2 / 1.3.1, not in the axe tags above): 9 routes keep the generic title "License Manager" (/licenses/:id/overview, /planning, /reconciliation, /reconciliation-issues, /reports, /reports/license-purchase-profit, /admin/users, /admin/users/create, /admin/activity-log); /planning, /trades/create and /trades/:id/edit have no `<main>`; /allotments/:id/allocate has no single `<h1>`. All routes set `lang="en"`; no image lacks `alt`.
Clean (no axe findings in any configuration): dashboard, licence overview, allotment/BOE/incentive create, ledger, ledger requests, ledger upload, all reports, HS codes, profile, user create (at 1440).

Not covered: automated axe finds roughly a third of WCAG issues. Not run: keyboard-only walkthroughs, screen-reader testing, focus order and focus traps in drawers/dialogs beyond the existing `drawer-focus.spec.ts`, zoom/reflow at 200-400%, reduced-motion, pages behind data states (empty/error/loading), post-interaction states (open menus, dialogs, validation errors), non-superuser role views.

## Re-test after fixes (2026-12-31)
Fixed DEF-022 to DEF-026 (critical and the three cheap serious findings). Evidence:
- Full sweep re-run (same method, 117 page scans, all rendered): **39/39 pages clean at 1440px light, 39/39 dark, 39/39 at 390px** after the final target-size fix (38/39 in the sweep itself; `/admin/users/create` was fixed afterwards and is covered by the gate). Zero regressions: no page gained a violation it did not have before. Pre-fix baseline kept as `a11y-baseline-before-fixes-*.json`; post-fix raw data in `a11y-results-*.json`.
- New permanent gate `frontend/e2e/a11y-critical.real.spec.ts`: zero serious/critical axe violations on the 17 previously failing routes at 1440px and 390px (passes).
- Root causes, in order of impact: `DateRangeFilter` ids were optional and defaulted to `undefined`, so its From/To labels linked to nothing (every list page); react-select inputs had no name; `WorkspaceShell` rendered tabs with no tab panel; `MasterForm` hand-rolled tabs without a `tablist`; icon-only delete buttons and line-table inputs in `TradeForm` had no names.
- Unit tests added: `selectA11y.test.ts` (4), `WorkspaceShell.test.tsx` (5), `DateRangeFilter.a11y.test.tsx` (4), nested-tabs test in `MasterForm.smoke.test.tsx` (1).
Still open (DEF-027, not in this round): nine routes keep the generic page title, `/planning`, `/trades/create` and `/trades/:id/edit` have no `<main>`, `/allotments/:id/allocate` has no single `<h1>`. Automated axe coverage remains a subset of WCAG; keyboard-only and screen-reader walkthroughs are still not done.

## DEF-027 fixed (uncommitted)
Nine generic titles now specific; TradeForm and planning no longer nest a second `<main>`; allocate page has one `<h1>`. Gate covers title/main/h1 on 21 routes: pass at 1440 and 390.
