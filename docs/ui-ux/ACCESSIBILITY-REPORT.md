# Accessibility Report (updated 2026-12-31)

Tool: `@axe-core/playwright`, WCAG 2.0/2.1/2.2 A+AA tags. Every figure below comes from a Playwright run against the Vite dev server with a **mocked API** (no production data). Scans were ad hoc specs (deleted after use); screenshots they produced are in `screenshots/`. AccessLint is not installed (SKILL-INTEGRATION-REPORT). The original baseline is kept further down as "Baseline".

## 1. What was scanned and the result

| Round | Scope | Found (serious/critical) | After fixes |
|---|---|---|---|
| A | 11 migrated pages (dashboard, users, activity log, Sion classes with an expanded row, item pivot, planning, license ledger, licences, trades, allotments, bills of entry) x light 1440, dark 1440, light 390 | 3 critical, 7 serious (table below) | Re-scan: users, item pivot, planning no critical; then 7 list/admin pages x 3 configs no serious/critical |
| B | Seeded list pages, dark 1440 (licences, trades, allotments, bills of entry) | licences: `aria-required-children` + 4x `nested-interactive`; allotments: 8x `color-contrast` | allotments + trades re-scan: no contrast violations in light and dark; licences re-scan: no serious/critical |
| C | Expanded licence row, tabs Overview/Planning/History, light 1440, dark 1440, light 390 | Planning (light): 1x `color-contrast` (`bg-amber-50`) | Planning tab re-scan: 0 violations in all three configs |
| D | Dark pages with status data (dashboard, users, activity log, license ledger) | none (colour-contrast rule only) | n/a |
| E | Full 93-capture re-scan (`ledger.screenshots.spec.ts`, 31 routes x light 1440 / dark 1440 / light 390, mocked empty data) | Committed baseline (a7b76908): 38 of 93 captures with a serious/critical violation | **3 of 93**, all `/nope` (404) `color-contrast` (the decorative "404" glyph, `text-border`, 1.3:1); fixed afterwards by `text-muted-foreground` in `ErrorScreen.tsx`, and a targeted re-scan of `/nope` shows no violations in light 1440, dark 1440, light 390 |

Findings and fixes (all committed on `feature/fix-to-production`):

| Rule | Where | Fix |
|---|---|---|
| `button-name` (critical) | `/admin/users` role/status filter dropdowns | `aria-label` on the two `SelectTrigger`s |
| `label` (critical) | `/reports/item-pivot` company multi-selects | `ariaLabel` on both `AsyncSelectField`s |
| `aria-required-children` (critical) | `/planning` SION tab strip (search box inside the tablist) | tabs moved into their own tablist element; role/label only when tabs exist |
| `link-name` (serious) | 390 px list pages, icon-only "Add New" link | `aria-label="Add New"` on the link (`MasterList`) |
| `color-contrast` (serious) | activity log muted ids, DELETE/LOGOUT chips, 500 badge; "Super Admin" badge in dark; `.empty-sub` | danger-text token for chips/badges; `.empty-sub` uses the secondary text colour; muted opacity removed |
| `color-contrast` (serious) | allotments, 8 nodes: `text-muted-foreground/70` | `.text-muted-foreground/40..70` rendered at full muted-foreground (one rule in `tailwind.css`) |
| `aria-required-children` + `nested-interactive` | licence list rows (`div role=button` containing the PDF link button; `role=list` without listitems) | header is a plain click target, chevron is a real labelled `<button aria-expanded aria-controls>`, rows wrapped in `role=listitem` |
| `color-contrast` | Planning button `text-amber-600` on `bg-amber-50` (3.07:1) | `text-amber-800` (6.84:1) |

Dark-theme status tokens (computed, WCAG relative luminance, on the dark card `#1A2027` and an 18% tint): danger text was 4.28:1 on its 12% tint and info text 4.17:1. Danger is now `#FF7B72` (6.51:1 on the card, 4.87:1 on an 18% tint), info `#58A6FF` (6.50 / 4.74), danger-text `#FF8A84`. Success, warning and brand were already at 4.7:1 or more. A dark-only shim remaps raw palette classes (`text-amber-700`, `bg-emerald-50` ...) that had no dark variant to the status tokens (about 100 usages in 19 files); verified by computed styles in a browser, not by a full-page scan of every consumer.

## 2. Component-level a11y work (not axe-detectable)

- **Dialogs:** `ConfirmDialog`, `LinkTradeModal`, `BoeMergeModal` now use Radix `Dialog` (focus trap, Escape, focus return, scroll lock). `ConfirmDialog` is `role="alertdialog"` named by its title; 4 unit tests cover role/name, initial focus, Escape, Enter, and Enter-on-Cancel. Four native `window.confirm()` calls were replaced. TaskDrawer and CommandPalette still carried their own dialog markup when last checked; the other session was moving them onto `Sheet`.
- **Tables:** about 40 files import the shared `ui/table.tsx` (including its tests and `DataTable`): headers get `scope="col"`, each table is a labelled keyboard-focusable scroll region, numeric columns right-aligned with tabular figures, sortable headers expose `aria-sort`. The accordion expand control is a labelled button with `aria-expanded`. Nested tables are not a second tab stop (`focusable={false}`). A code-reviewer pass found and we fixed: 12px to 14px text regression on 10 tables, lost sticky scroll on the item utilisation matrix, a nested focus stop.
- **react-select:** one theme (`reactSelectSkin.ts`) driven by semantic variables, so focus ring and option colours follow light/dark; selected option text uses `--primary-foreground`.
- **Typography:** exactly four sizes (12/14/16/20px), enforced by `src/tests/typographyScale.test.ts`; computed sizes in all 93 baseline captures were only those four.
- **Targets and names:** mobile quick-action buttons and brand link named; password toggle widened to 40px; footer text raised from 10.5px/40% opacity to token colours.

## 3. Not done / open (do not read this report as a pass)

- The 93-capture set was re-run in full (round E). The earlier `label` failures (`/trades/create` 13 controls, item-report / planned-report / profit report filters, `/licenses/create` and `/bill-of-entries/create` file inputs) were fixed by associating labels (commit message: "associate labels with controls"). Caveats: the capture harness swallows navigation errors, so some captures come out blank when the dev server reloads mid-run (the first two re-runs had 53 and 7 blank captures with false `document-title`/`html-has-lang` hits; the run counted here had 2 captures without a header, `/login` dark which has none by design and `/reports/item-report` at 390, which was in its loading state; that route passed in a separate scan); axe only reports serious/critical in this spec; the pages have empty tables.
- Licence Documents tab: cannot be scanned. Its data (`detail` in `LicensesTable.tsx`) is never set in the app (pre-existing dead code from release commit `e8c84614`); left as is by decision.
- Not audited: keyboard-only walk-through of any workflow, arrow-key behaviour of tabs and header menus, screen reader, reduced-motion in the running app, heading order, forms in error state, open menus, dialogs under axe (only unit-tested), widths 1920 / 1366 / 1024 / 768 / 430 / 360.
- `LicenseBalanceModal` still carries its own react-select and table styling (another session's uncommitted file at the time).
- Data: all scans used mocked rows, so row-level problems in real data are not covered.

## Baseline (2026-12-31, before the work above)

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
