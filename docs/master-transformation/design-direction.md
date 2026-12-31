# Design direction (single, "Ledger")

Branch `feature/fix-to-production`, 2026-12-31. Docs-only; no source was edited. Evidence: code greps (counts below), 6 screenshots viewed from `docs/master-transformation/screenshots` (dashboard, license-ledger, reconciliation, masters_companies, reports_item-pivot, planning), and the existing `docs/ui-ux/*` audits. Nothing here was verified on a running server; items marked VERIFY need a visual diff.

## 1. The one direction

Keep the incumbent identity that is already committed (`a7b76908`, `d3c2bc28`): **Ledger** = warm paper canvas, ink-blue structure (`--tb-brand #0B4A6F`), one brass accent used sparingly, hairline-ruled tables, tabular figures for IDs and amounts, IBM Plex. Shadcn `new-york` primitives alias `--tb-*`. This is a refinement of the existing system, not a redesign and not a second style. `docs/ui-ux/EXISTING-DESIGN-AUDIT.md` pre-dates these commits; where it disagrees with the code (button raw palette, 79 raw tables) the code wins (see 6).

Mode (Impeccable): **Operate**. Scanability, consistency, density and keyboard use outrank expression. No gradients, glass, icon-in-circle KPIs, side-stripe cards, or new hues.

## 2. Token rules

1. Sources of truth: `frontend/src/theme/tabler.css` (`--tb-*`, `:root` and `[data-theme="dark"]`), shadcn aliases in `frontend/src/styles/tailwind.css`, status tones in `frontend/src/theme/tokens.js` (`TONE_MAP`). Do not add a third layer, a component-token layer, or run a token generator.
2. Use semantic classes only: `bg-card`, `bg-muted`, `text-foreground`, `text-muted-foreground`, `border-border`, `bg-primary`, `text-success|warning|destructive|info`. No Tailwind palette classes (`bg-blue-600`), no `#hex`, no `style={{}}` for colour or spacing.
3. Type: four sizes only, `text-xs/sm/base/lg` = 12/14/16/20 (`src/tests/typographyScale.test.ts` enforces). Weight and `tabular-nums` carry hierarchy. Numeric columns: right-aligned, mono, tabular.
4. Controls: 32/36 px on desktop, 44 px on `(pointer:coarse)` (already in `ui/button.tsx`). Radius from `--tb-radius-*`. Focus: 2 px `--primary` ring, never removed.
5. Elevation: one card style = surface + 1 px `--border` + at most the `sm` shadow. Dense data lives in tables, not repeated cards.
6. Icons: `lucide-react` only. Motion: Framer Motion, shared durations, reduced-motion aware.
7. CSS files: do not add any. Current count is 5 (`App.css`, `index.css`, `theme/tabler.css`, `styles/tailwind.css`, `pages/masters/TradesListView.css`), one over the stated cap of 4.

Measured now (non-test `.ts/.tsx`): 236 inline `style={{` (ItemPivotReport 90, ItemReportTable 49, TradeForm 22, SionNormReport 10, NormCardGrid 7); 168 raw-palette classes (Dashboard 41, masters/tables/LedgerTab 28, LicensesTable 15, license-overview/StatCard 12, ItemPivotReport 8, ParsingStatusDisplay 8); 19 hex literals (ItemPivotReport 9, TransferLetterForm 6, NestedFieldArray 2, NormCardGrid 1, ConditionBadge 1); 3 files with a raw `<table`; 0 arbitrary `text-[Npx]`; `components/ui/*` is clean except `switch.tsx` thumb `bg-white` (acceptable, low).

## 3. Component rules

- One page frame: `PageHeader` (breadcrumb, title, subtitle, actions) then content. One KPI component (`components/StatCard.tsx`), one empty state (`EmptyState.tsx`), one table (`DataTable.tsx` / `ui/table.tsx` with `scope`), one dialog (Radix `ui/dialog`, `ui/sheet`, `ConfirmDialog`).
- Filters: all controls same height and border; selects via the react-select skin (`components/reactSelectSkin.ts`) or `ui/select`, never bare native `<select>` styled differently beside them.
- States: every list has skeleton, empty (with next action) and error (with retry) states; copy must not reference UI that does not exist.
- Colour never alone: status = tone + text (+ icon).

## 4. Shared primitives: change once, first (blast radius = every module)

Do these before any module work. Owner-dirty files are excluded (section 7).

| # | Change | Files | Why |
|---|---|---|---|
| P1 | Card outline weight: unify to hairline + `sm` shadow. Screens show two lineages: soft cards (dashboard) and heavy dark 1 px outline cards (ledger filters, planning empty state, reconciliation activity). VERIFY which class or component produces the dark outline. | `components/ui/card.tsx`, `components/primitives/EntityCard.tsx`, `theme/tabler.css` (`.card`) | Biggest visible inconsistency, hits all 10 modules |
| P2 | StatCard: remove icon-in-circle and the `before:from-*/5` glow gradient; label (xs, muted) + mono value + optional delta/tone text. Retire the duplicate. | `components/StatCard.tsx`, then `pages/license-overview/StatCard.tsx` (owner-dirty dir, do last, with care) | Violates Ledger's own rule; used by Dashboard, Reconciliation, overview |
| P3 | App shell chrome: the fixed bottom quick-action bar + `TaskFAB` overlap content on every page at 1440x900 (rows are cut off under it), carry a stray "License Manager" text, and the FAB shows a colourful picture-like glyph. Reserve bottom padding on the scroll container (or make the bar non-fixed) and give the FAB a lucide icon. | `layout/AdminLayout.tsx` (bar ~L54-92, `TaskFAB bottomOffset={44}`), `components/TaskFAB.tsx` | Hides data on every route; looks generic |
| P4 | Form control parity: bare native `<select>` and native `type=date` render beside react-select with a different height, chevron and radius (ledger Sort, item-pivot Min Balance/Status). Route them through one skin. | `components/reactSelectSkin.ts`, `components/ui/select.tsx`, `ui/input.tsx` | Every filter bar |
| P5 | `DataTable` contract: sticky header, `numeric` column, density, skeleton/empty/error slots, auto `scope`; then migrate card-per-row lists (masters) onto it. | `components/DataTable.tsx`, `components/ui/table.tsx` | Masters and reports depend on it |
| P6 | Legacy purge, last and only after the importer check (`grep '^path' .claude/index/dependents.tsv`): dead barrel `components/ui/index.js` (exports missing primitives); Bootstrap-style selectors in `theme/tabler.css` (`.btn`, `.card`, `.table`, ~99 selectors, 94 `!important`); stale preflight comment `styles/tailwind.css:3-17`; `index.html:14` points at `main.jsx` (file is `main.tsx`, build passes, confirm). | listed | Removes the competing styling authority; high blast radius, so low priority |
| P7 | Dark-mode hex: `ConditionBadge.tsx`, `TransferLetterForm.tsx`, `NestedFieldArray.tsx` use hex and break dark mode; map to `TONE_MAP`. | those files | Dark-mode correctness |

## 5. The ten modules and ranked punch lists

Routes from `frontend/src/routes/AppRoutes.tsx`; 42 static routes per `page-inventory.md`. Pages live in `frontend/src/pages`.

### M1 Shell, Auth, Profile
Routes: `/login`, `/forgot-password`, `/401`, `/403`, `*` (404), `/profile`. Files: `layout/AdminLayout.tsx`, `components/AppHeader.tsx`, `CommandPalette.tsx`, `TaskFAB.tsx`, `TaskDrawer.tsx`, `ErrorScreen.tsx`, `pages/Login.tsx`, `Forbidden.tsx`, `Profile.tsx`, `pages/auth/`, `pages/errors/`.
1. P3 (bottom bar/FAB overlap, stray label). 2. Quick-action bar duplicates AppHeader menus: keep as a single "New" menu in the header actions or hide below the content fold (needs owner call, UX not visual). 3. `AppHeader` active-tab indicator vs hover contrast in dark mode: VERIFY. 4. Error screens: confirm `ErrorScreen.tsx` glyph uses `text-muted-foreground` (axe fix already landed). 5. Login: single card, no decoration; VERIFY at 390 px.

### M2 Dashboard
Route `/dashboard`, `/`. File: `pages/Dashboard.tsx` (886 lines), `components/StatCard.tsx`, `AlertCard.tsx`.
1. Replace 41 raw-palette classes with tone tokens (licence links render bright blue, not `--primary` ink blue). 2. P2 on the Snapshot tiles; Urgent Alerts cards drop the tinted gradient, keep tone border-left-free: tone text + icon. 3. Expiring-soon table: use `DataTable` numeric columns, status via `Badge` tone with text. 4. Section labels ("URGENT ALERTS", "SNAPSHOT") are letterspaced caps; reduce to `text-xs` semibold muted, no tracking. 5. A zero alert ("Expiring soon 0, critical") should read as calm (muted tone), not red.

### M3 Licences (list, create/edit, overview)
Routes: `/licenses`, `/licenses/create`, `/licenses/:id/edit`, `/licenses/:id/overview`, `/licenses/:id/balance` (redirect). Files: `pages/masters/tables/LicensesTable.tsx` (1441), `LedgerTab.tsx` (1159), `pages/license-overview/*`, `pages/license-balance/`, `components/ConditionBadge.tsx`, `ParsingStatusDisplay.tsx`, `masters/LicenseParsePanel.tsx`.
**Owner-dirty, edit with care: `pages/license-overview/LicenseOverviewPage.tsx` and its tests.** Treat the whole `license-overview/` dir as shared with the owner's in-flight work.
1. LedgerTab (28) and LicensesTable (15) raw palette to tokens. 2. ConditionBadge hex to `TONE_MAP`. 3. ParsingStatusDisplay (8 palette) to `Alert`/`Badge` tones. 4. `license-overview/StatCard.tsx` onto shared StatCard (after P2; owner-dirty dir). 5. Inline-edit affordances (`InlineEditableText`, `InlineNormEditor`): visible focus ring and an edit icon, not hover-only.

### M4 Planning and Allotments
Routes: `/planning`, `/allotments/*`, `/allotments/:id/allocate`. Files: `pages/planning/*`, `components/planning/PlanningEditor.tsx` (1265), `pages/AllotmentAction.tsx` (1854), `AllotmentFilters.tsx`, `pages/allotmentAction/`.
1. Planning empty state says "Choose a norm from the left panel" but no left panel exists on the page (norm strip is above): fix copy to the real control. 2. Disabled primary ("New Rule") reads as washed-out ghost; use `disabled` token styling plus a tooltip/hint for why. 3. Toolbar of seven buttons: keep one primary, group the rest in the existing `...` menu. 4. Raw `bg-amber-*` in planning (earlier axe hit): token tone. 5. `AllotmentAction.tsx` size is a refactor job, not design; only fix palette/inline styles found there.

### M5 Bill of Entry
Routes: `/bill-of-entries`, `/create`, `/:id/edit`, `/:id/generate-transfer-letter`. Files: `pages/masters/tables/*` (BOE table), `pages/BOETransferLetter.tsx`, `components/TransferLetterForm.tsx`, `TransferLetterModal.tsx`, `masters/BoeParsePanel.tsx`, `BoeMergeModal.tsx`.
1. `TransferLetterForm.tsx` 6 hex to tokens. 2. `BoeMergeModal` (and `LinkTradeModal`): move onto Radix `ui/dialog` (checklist item; behaviour preserved) so focus trap and Esc match everywhere. 3. Form sections: one grouping pattern (heading + hairline), labels visible, errors under field. 4. Dates: show one format (`DD-MM-YYYY`, already used in tables) in the form inputs; native `dd/mm/yyyy` pickers look different. 5. Parse panel states: loading/empty/error.

### M6 Trades and Incentive licences
Routes: `/trades`, `/trades/create`, `/trades/:id/edit`, `/incentive-licenses`, `/create`, `/:id/edit`. Files: `pages/TradeForm.tsx` (1644), `TradeConfigCard.tsx`, `TradeTransferLetter.tsx`, `masters/TradesListView.tsx` + `.css`, `TradeViewDrawer.tsx`, `TradeMetaBadges.tsx`, `tradeDisplay.tsx`.
1. TradeForm 22 inline styles to utilities. 2. Fold `TradesListView.css` (the 5th CSS file) into Tailwind classes to get back to the cap of 4. 3. `TradeMetaBadges` to `Badge` tones. 4. Drawer (`TradeViewDrawer`) onto `ui/sheet` conventions (focus, width, 390 px bottom-sheet). 5. Money fields: right-aligned mono.

### M7 License Ledger, Downloads, Upload, PDF
Routes: `/license-ledger/*`, `/license-ledger/download-requests[/:requestId]`, `/license-ledger/package-readiness/:jobId`, `/ledger-upload`, `/pdf-viewer`. Files: `pages/LicenseLedger.tsx`, `LicenseLedgerDetail.tsx`, `LicenseLedgerPackageReadiness.tsx`, `LicenseDownloadRequests.tsx`, `LicenseDownloadRequestDetail.tsx`, `LedgerUpload.tsx`, `PDFViewer.tsx`.
**Owner-dirty, edit with care: `pages/LicenseLedgerWorkspace.tsx` (+ `LicenseLedgerWorkspace.test.tsx`).** Do not restyle it in a shared sweep; apply P1/P4 via the primitives and let the owner merge.
1. P4 for Sort/date controls and P1 for the heavy-outline Filters card. 2. Filter panel is taller than the first data row at 1440x900: collapse Include/Exclude numbers and date range under an "Advanced" disclosure (default closed; keep behaviour/state). 3. Header action row has four disabled-looking buttons ("Clear Visible", "Choose Folder & Start", "Preview PDF", "Download Excel") that look identical to enabled outline buttons; use real disabled tokens and one primary. 4. `LedgerUpload` drop zone: focus ring, error list with row numbers. 5. Progress/readiness pages: `role=status`, not colour-only.

### M8 Reconciliation
Routes: `/reconciliation`, `/reconciliation-issues`. Files: `pages/ReconciliationPanel.tsx`, `ReconciliationIssues.tsx`, `pages/reconciliation/`.
1. P2: seven KPI tiles wrap 5+2 with an orphan row and icon circles; use one 7-up or 4+3 grid of plain tiles. 2. Eight tabs overflow risk at 390 px: scrollable tab list with visible edge fade or a Select under `md`. 3. Empty state ("Try adjusting your search or filter criteria") is wrong when no filters exist: say "No unmatched BOEs". 4. "Recent Reconciliation Activity" uses the heavy-outline card (P1). 5. "Read-only issues view" link is underlined link beside a primary button; make it a ghost button.

### M9 Reports
Routes: `/reports` and 11 reports (`/reports/item-pivot`, `item-report`, `planned-report`, `license-purchase-profit`, `expiring-licenses`, `active-licenses`, `download-license`, `parle/sion-e1|e5|e126|e132`). Files: `pages/reports/*`, `components/reports/`, `routes/reportCatalog.ts`.
1. `ItemPivotReport.tsx` (90 inline styles, 9 hex, 8 palette) and `itemReport/ItemReportTable.tsx` (49 inline): largest design-debt files; convert to utilities and tokens in small PRs, no logic change. 2. Filter grid: P4 parity; the Purchase Status multi-select grows the row to 130 px and leaves a hole beside Min Balance; cap chips to one line with "+N". 3. `NormCardGrid.tsx` / `SionNormReport.tsx` (10 inline, 1 hex): norm tiles use green and blue fills not in the token set; use `TONE_MAP` tones. 4. Pivot tables: sticky first column + header, numeric right/mono (P5). 5. Export buttons: one pattern (icon + "Excel") with loading state.

### M10 Masters and Administration
Routes: `/masters/:entity`, `/create`, `/:id/edit` (companies, groups, ports, hs-codes, head-norms, sion-classes, item-names, exchange-rates), `/admin/users/*`, `/admin/activity-log`, `/settings` (redirects to `/admin/users`). Files: `pages/masters/MasterList.tsx` (1763), `MasterForm.tsx`, `NestedFieldArray.tsx`, `masterListConfig.ts`, `pages/admin/*`, `pages/settings/`.
1. `MasterList` renders each record as a card row with a saturated purple left stripe (off-palette; reads as generic cards) and 6-8 columns of small-caps label/value pairs: move to `DataTable` with sticky header, one-line rows, wrap only on address (P5). 2. Drop the purple stripe; if a row-state cue is needed use tone dot + text. 3. Search + Filters stacked as two bordered boxes with a lone date range: one filter bar, the date range as a popover. 4. `NestedFieldArray` 2 hex. 5. Admin users and activity log: already axe-clean; apply P1 and keep as the reference for table density.

## 6. Skills used and attribution

| Skill | Status | What it produced |
|---|---|---|
| `impeccable:impeccable` (invoked, audit/critique, Operate mode) | Installed v4.13.16. `context` reported no PRODUCT.md and no DESIGN.md; per its rule, scoped fixes against existing code proceed. I did NOT run `init`, so no PRODUCT.md exists. | Mode = Operate; refinement-not-redesign rule; "brief wins"; generic-AI patterns flagged (icon-in-circle KPIs, gradient glow cards, side-stripe rows, letterspaced caps labels): P2, M2-4/5, M10-1/2. Update available (v4.13.22) not applied. |
| `ui-ux-pro-max:design-system` (invoked) | Installed | Token discipline: no raw hex in components, semantic layer for light/dark, state specs: section 2 rules 1-2, P7. Generator and validator scripts not run. |
| `ui-ux-pro-max:ui-ux-pro-max` (invoked) | Installed | Priority list (contrast, 44 px coarse targets, no emoji icons, reserve space, labels/errors near field, reduced motion): P3, P4, M7-3, M8-3. `--design-system`/`--persist` search NOT run (it proposes a new style and writes `design-system/`). |
| Humanizer, Onyx, Hallmark | Not installed / not applicable | Not used. Copy fixes (M4-1, M8-3) are from Impeccable-style critique. |

Conflicts resolved:
1. Impeccable (no PRODUCT.md, "new surface/redesign goes through init + new-work") vs scope: this is a refinement of an existing, committed identity, so `init`/new-work are out of scope; recommend `init` later if the owner wants PRODUCT.md.
2. ui-ux-pro-max style/palette search can return a different style or palette vs the "single direction" rule: rejected; its searches were not used to choose visual style. Ledger wins.
3. ui-ux-pro-max 44 px minimum targets vs dense Operate controls: 36 px desktop, 44 px on coarse pointers only (already implemented). 4. ui-ux-pro-max/design-system three-layer tokens (primitive/semantic/component) vs existing two-layer `--tb-*` to shadcn alias: keep two layers; no component-token layer.
5. `EXISTING-DESIGN-AUDIT.md` (button raw palette, 79 raw tables, "Deep Navy") vs current code: code wins; those items are already fixed or reduced (3 raw-table files remain).
6. ui-ux-pro-max body text >= 12 px and 16 px base vs owner's four-size scale (12/14/16/20): the owner scale stands; it satisfies the 12 px floor.

## 7. Guardrails

- **Owner-dirty, edit with care** (uncommitted owner edits at start of this task): `frontend/src/pages/LicenseLedgerWorkspace.tsx`, `LicenseLedgerWorkspace.test.tsx`, `frontend/src/pages/license-overview/LicenseOverviewPage.tsx`, `LicenseOverviewPage.documents.test.tsx`, `LicenseOverviewPage.tabs.test.tsx`; treat everything under `license-overview/` as in-flight. Also dirty and unrelated: `e2e/ledger.screenshots.spec.ts`.
- Visual changes only: no data flow, API, or logic edits. Gates for each change: `cd frontend && npm run lint && npm run typecheck && npm run build`, plus a light/dark/390 px screenshot diff (needs a running dev server; not done here).
- Order: P1-P4 and P7, then P5, modules in the order M2, M8, M9, M10, M7, M5, M6, M4, M3, M1 (by value per effort), P6 last.

## Primitives implemented

- **P1 done (root cause found):** Tailwind v4 preflight resets borders to `currentColor`, so a bare `border` on `Card` drew the dark foreground outline. `components/ui/card.tsx` now uses `border-border` (hairline token) + existing `shadow-sm`. All 36 Card importers inherit it.
- **P2 done (shared StatCard only):** `components/StatCard.tsx` lost the icon circle, gradient glow and hover ring/translate; now label (xs, muted) + mono value, tone colours the value text (primary/neutral stay foreground). `icon` prop kept optional and ignored so the 5 callers compile unchanged. SKIPPED: `pages/license-overview/StatCard.tsx` (owner-dirty dir).
- **P3 done:** `layout/AdminLayout.tsx` reserves `pb-20` under the content so the FAB no longer covers the last rows; stray "License Manager" text removed. FAB already used a lucide icon (no change). Bar duplication with header menus left (owner call).
- **P4 partial:** added `nativeSelectClass` (ui/select.tsx; same h-9/radius/border/focus as `SelectTrigger sm`), applied to ItemPivotFilters, ItemReportFilters, LicensePurchaseProfitReport, LicenseLedger Sort; react-select skin radius 6 -> 8 to match. SKIPPED: `LicenseLedgerWorkspace.tsx` (owner-dirty), AllotmentFilters, TaskDrawer, planning/* native selects, `type=date` inputs, native chevron (still browser-drawn).
- **P5 partial:** DataTable already had sticky header, numeric columns, auto `scope`, skeleton and empty state; added `label`, `maxHeight`, `error` (alert slot) and `emptyMessage` props, defaults unchanged. SKIPPED: density prop and migrating MasterList card rows (behaviour-risk, own PR).
- **P6 partial:** deleted the dead barrel `components/ui/index.js` (zero importers, re-exported missing primitives). `index.html` already points at `main.tsx` and the stale preflight comment was already gone. SKIPPED: purging Bootstrap-style selectors in `theme/tabler.css` (legacy `.card/.btn/.table/.entity-card` classes still referenced; needs a per-selector usage audit).
- **P7 done:** `ConditionBadge` now maps to `TONE_MAP` (AU info, 2% danger, 3% warning, 5% primary, 10% success; unknown neutral) and its unused palette was removed from `theme/tokens.js`; `TransferLetterForm` status colours use `TONE_MAP`; `NestedFieldArray` hex/rgba replaced with `--destructive`/`--warning`/`--ring` via `color-mix`.

### M1 Shell/Auth/Profile (executed)
- Item 1 (P3): already landed in AdminLayout (frozen); TaskFAB already uses lucide `CheckSquare`. No change.
- Item 2: owner call (UX), skipped. Item 4: verified, `ErrorScreen.tsx` glyph uses `text-muted-foreground`.
- Items 3 and 5 are visual VERIFY items (dark-mode tab contrast, Login at 390 px); need a browser smoke, not run here.
- No source files changed in M1. Residual: TaskFAB has a hardcoded `rgba(15,23,42,0.06)` border (minor, light-only).

### M5 Bill of Entry (executed)
- Item 1: `TransferLetterForm.tsx` hardcoded `#fff` and `rgba(59,130,246)` removed (brand-gradient inline style and blue shadows dropped; Button default primary used).
- Item 2: already done, `BoeMergeModal` and `LinkTradeModal` are on Radix `ui/dialog`. No change.
- Items 3, 4, 5 (section grouping, DD-MM-YYYY input format, parse panel states) skipped: need design calls and a browser smoke; BOE form lives in MasterForm (out of module).

### M2 Dashboard: execution notes (2026-12-31)
- Done 1: `Dashboard.tsx` raw slate/blue/amber/red classes replaced with tokens (`text-foreground`, `text-muted-foreground`, `border-border`, `bg-muted`, `text-primary`, `destructive`/`warning` tints); zero raw-palette classes remain.
- Done 2/4/5: section labels no longer caps/tracked; `AlertCard.tsx` drops the tint and icon-circle, and a zero count renders muted with a plain border.
- Already satisfied: StatCard (P2) was done upstream. Skipped 3: expiring-table `DataTable`/Badge migration (larger rewrite; tables still use `Table*` primitives with `numeric` cells); table headers keep `uppercase tracking-wide`.

### M7 execution notes
- Done: item 4 (LedgerUpload drop zone keyboard focus ring via focus-within; input is now sr-only so it is tabbable), item 5 (readiness page loading/summary `role=status`, error `role=alert`).
- Skipped: item 4 row-numbered error list (upload errors are only available as a joined string, no row data client-side).
- Deferred: owner-dirty (LicenseLedgerWorkspace.tsx) items 1-3 (P4/P1, Advanced disclosure, disabled/primary header buttons).
- Not checked: LicenseLedger.tsx P1/P4 (uses frozen primitives); PDFViewer/Download pages untouched.

## M4 execution log (Planning and Allotments)
- Done: M4-1 empty-state copy now points to the norm tabs above; M4-3 removed three toolbar buttons (Re-plan all, Plan all expired, Plan expiring soon) that duplicated the existing `...` menu items; M4-4 all `amber-*`/`sky` warning tones in planning, PlanningEditor, AvailableLicenseCard and AllotmentAction alert replaced with `warning` token utilities.
- M4-2 partial: New Rule gets a "Select a SION norm first" title hint; the disabled look itself lives in shared `ui/button` (frozen), skipped.
- M4-5: no refactor; only palette fixed. Sky badge for non-INDIVIDUAL cif_mode left as is.
- Verified: tsc clean; vitest planning + components/planning + AllotmentAction suites 57/57 pass.

## M3 Licences implemented

- **Done:** raw palette to tokens in `pages/masters/tables/LicensesTable.tsx` and `LedgerTab.tsx` (emerald to `success`, amber/orange to `warning`, blue to `info`; soft fills `/10`, rings `/30`, row accent `border-l-success`) and `components/ParsingStatusDisplay.tsx` (info/success/destructive/muted tokens). Class swaps only, no logic.
- **Already done:** item 2 (ConditionBadge to `TONE_MAP`) landed in P7.
- **Deferred: owner-dirty:** item 4 (`license-overview/StatCard.tsx`) and item 5 (`InlineEditableText`/`InlineNormEditor` focus ring + edit icon) live in `license-overview/`. `LicenseParsePanel.tsx` not changed (no punch-list item).

### M9 Reports: applied
- Done (item 3, partial): `NormCardGrid.tsx` now takes tile colours from `TONE_MAP` (success/primary) instead of local var maps; off-token rgba blue/green glow shadow replaced with one shadow token.
- Skipped, needs its own PRs: item 1 (ItemPivotReport/ItemReportTable inline-style conversion), item 2 (filter chip cap, ItemPivotFilters), item 4 (sticky first column, P5), item 5 (export button pattern), SionNormReport inline font sizes.
- Verified: tsc clean; NormCardGrid tests pass (3/3).

### M10 execution notes
- Done: M10-2 dropped the saturated indigo left stripe from generic master rows (`tables/GenericMasterCards.tsx`). M10-4 already clean (no hex in `NestedFieldArray.tsx`).
- Skipped: M10-1 DataTable migration of MasterList (1836 lines, card rows span licenses/allotments/trades; too large for a PR-sized no-logic diff). Tone-coded stripes in Licenses/Incentive/Trades tables kept as semantic row-state cues (destructive/success/primary), not off-palette.
- Skipped: M10-3 filter-bar merge (touches MasterList filter layout, needs visual QA); M10-5 P1 on admin pages not touched.

### M8 Reconciliation - applied
- Done: KPI grid now 4-up (md) / 7-up (2xl) instead of 5+2 wrap (item 1 layout); "No unmatched BOEs" / "No unmatched invoices" empty states (item 3); "Read-only issues view" is a ghost Button (item 5).
- Skipped: plain tiles without icon circles (StatCard frozen); heavy-outline audit card (Card frozen); tab Select under md (tabs already scroll horizontally, no edge fade added).

### M6 execution notes (Trades and Incentive licences)
- Done: TradeForm inline styles 22 -> 2 (table column widths to `w-[N%]`, billing-mode toggle to cn utilities; the remaining two are data-driven direction colours, also 2 in TradeConfigCard); `TradesListView.css` folded into `!text-[var(--tb-*)]` utilities and deleted (the `.page-actions a` rule was obsolete since the `a` reset moved to `@layer base`); `TradeMetaBadges` now uses `Badge` tones.
- Already satisfied: `TradeViewDrawer` already sits on `ui/sheet`.
- Skipped: right-aligned mono money fields (needs per-input audit; not done); direction badge in TradeForm header/TradeConfigCard keep dynamic tint via `directionMeta`.
- Verified: tsc clean; 6 trade test files (64 tests) pass. Smoke-test the trades list in light/dark advisable.
