# Accessibility Report (baseline, 2026-12-31)

Tool: `@axe-core/playwright` run by `frontend/e2e/ledger.screenshots.spec.ts` (WCAG 2.2 A/AA tags per VISUAL-QA-REPORT). Data: `screenshots/axe-summary.json`, 93 captures (31 routes x light 1440, light 390, dark 1440), **mocked API, empty tables**. AccessLint is not installed (see SKILL-INTEGRATION-REPORT).

## Result
38 of 93 captures still have at least one serious/critical violation:
| Rule | Captures | Where (examples) |
|---|---|---|
| `label` | 21 | `/trades/create` (13 controls), report filters (item-pivot, item-report, planned-report, profit), `/licenses/create` file input, `/bill-of-entries/create` |
| `color-contrast` | 7 | `/allotments`, `/bill-of-entries`, `/404` |
| `link-name` | 6 | list pages at 390 px |
| `aria-required-children` | 3 | `/planning` (custom tablist) |
| `button-name` | 3 | `/admin/users` (2 icon buttons) |
| `scrollable-region-focusable` | 1 | one table region |
Earlier round: 28 of 30 pages affected, now 12 of 30 (VISUAL-QA round 1).

## Known, not detected by axe (from code review, ROUTE-INVENTORY §5)
- Custom dialogs without verified focus trap/Escape/return: BoeMergeModal, LinkTradeModal, TaskDrawer, CommandPalette.
- Hover-open header menus; arrow-key behaviour unverified.
- Hand-rolled tables lacking `scope="col"` (download requests, planning tabs); progress bars without `role="progressbar"`.
- Zero aria/role hits in AdvancedFilter, OverviewTab, ItemsTab, AllotmentsTab, InvoiceLedgerTab, PasswordReset.

## Not yet audited
Keyboard-only run-through of any workflow; focus visibility on all controls; reduced-motion (`page-enter`, `PageTransition`); touch targets other than password toggle; screen reader; heading order; pages with real rows, open menus, dialogs, forms with errors; widths 1920/1366/1024/768/430/360.

## Plan
1. Fix `label` (21) at the shared field components first; `button-name`/`link-name` via aria-labels on icon-only controls.
2. Replace custom dialogs with Radix Dialog/Sheet (also gives focus trap/return).
3. Contrast on list pages (probably muted text on status cells; measure).
4. Add axe runs to dialogs, menus open, and seeded-data pages; keyboard test per workflow (W1-W14).
Exit: zero serious/critical axe on all captures, plus manual keyboard pass.
