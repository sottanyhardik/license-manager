# 07 Frontend Audit (read-only)

Branch `feature/fix-to-production`, 2027-01-01. Scope `frontend/src` (~66k lines). Nothing was run; findings come from the `.claude/index/` plus targeted greps. Builds on (not repeated here): `docs/master-transformation/page-inventory.md`, `workspace-architecture.md`, `design-direction.md`. Items marked UNVERIFIED were not confirmed by reading the full code path.

## Inventory (short)
- Stack: React 19, RR7, TanStack Query provider in `main.tsx:3-34`, axios wrapper `api/axios.js`, shadcn `components/ui/*` (22 primitives), sonner toasts.
- Routes: ~34 `<Route path=` in `routes/AppRoutes.tsx` (lazy-loaded pages, `lazy()` at :4, :29). Module workspaces already exist: `pages/{licenses,allotments,boe,trades,incentive,masters}/*Workspace.tsx` (see workspace-architecture.md).
- Hooks (`hooks/`): 18 files, 10 are `.js` (`useApiCall`, `useFileUpload`, `useModal`, `usePagination`, `useToast`...). Contexts: Auth, ParsingStatus, Theme. API services: `services/api/*` (mix of `.js` and `.ts`).
- Fonts: exactly 2 families, IBM Plex Sans + IBM Plex Mono (`theme/tabler.css:70-71`, `main.tsx:8-12`, `styles/tailwind.css:108-109`). Within the 4-font cap. Only `font-[inherit]` x3 elsewhere. **PASS.**

## Ranked findings

### P1 Frontend owns money/qty/balance math that should come from backend
| # | Where | Issue |
|---|---|---|
| 1 | `pages/TradeForm.tsx:447,474,482,505,510,515,530-532` | Line amounts, `cif_inr = cif_fc * exc_rate`, `rate_pct`, `pct`, and invoice total computed in float JS (`parseFloat`, `Math.round(x*1000)/1000`). A BigInt half-up helper exists (`pages/tradeFormHelpers.ts:75-102`) but TradeForm bypasses it for most lines. Two rounding engines in one form; risk of drift vs server. Fix: route all through `tradeFormHelpers` and have backend return authoritative totals on save (display-only preview on client). |
| 2 | `components/planning/PlanningEditor.tsx:260,334,433-438,684-695,771,803-805` | Sums planned qty/CIF, `remaining = available - planned`, over/complete status with `1e-6` epsilon (:280-281, :435), and re-derives group totals (`original_planned_*`, `used_planned_*`, `remaining_planned_*`) from splits. Duplicates backend planning rules; client-side `toFixed(3)` error messages (:805). Backend should return per-group totals + status; client only validates draft delta. Decision D-A..D-F (memory) says %-pool and availability caps are backend-owned. |
| 3 | `pages/allotmentAction/AllotmentSummaryCard.tsx:7-14` | `parseInt` on required/allotted qty (truncates decimals, contradicts 3dp qty rule), `balanceValue = requiredValue - allotedValue`, progress % computed locally while `balanced_quantity` comes from server (inconsistent: one balance server, one client). |
| 4 | `components/TransferLetterForm.tsx:76,341` | `total_cif += parseFloat(...)` grouped client-side, `toFixed(2)`: a CIF total printed on a legal-ish document computed in float. |
| 5 | `pages/masters/tables/LedgerTab.tsx:647` + `licenseBalanceHelpers.ts:13` | `balancePct` derived client-side; `formatFiniteDecimal` silently turns NaN/garbage into `0.00` (hides bad data as a valid zero). |
| 6 | `pages/reports/ItemPivotReport.tsx:246` | Summing `total_cif` over licences client-side; elsewhere the file states "Backend-owned canonical pivot DTO, formats only" (:274). Inconsistent; move the sum into DTO. |
| 7 | `utils/numberFormatter.js:10,92`, `components/AccordionTable.tsx:326-335` | `parseFloat` then `Math.round(numValue)` for integer fields; decimals as strings are coerced to JS doubles for display (safe for display, unsafe if reused for math). Qty uses 2dp (`formatQuantity`, numberFormatter.js:77) vs the 3dp decision. UNVERIFIED which screens hit it. |

### P1 Oversized components (>600 lines; limit 600)
`pages/reports/ItemPivotReport.tsx` 1956; `masters/MasterList.tsx` 1928; `pages/TradeForm.tsx` 1673; `masters/tables/LicensesTable.tsx` 1438; `components/planning/PlanningEditor.tsx` 1267; `masters/tables/LedgerTab.tsx` 1156; `masters/MasterForm.tsx` 1156; `pages/LicenseLedger.tsx` 1073; `pages/AllotmentAction.tsx` 976; `pages/Dashboard.tsx` 878; `masters/NestedFieldArray.tsx` 841; `components/TaskDrawer.tsx` 775; `LicensePurchaseProfitReport.tsx` 687; `LicenseLedgerDetail.tsx` 687; `masters/hooks/useMasterFormSubmit.ts` 642; `LedgerUpload.tsx` 636 (16 files, plus `lib/accessibility.ts` 584 and `AccordionTable.tsx` 573 near the limit). Top 5 hold ~8.3k lines; split by section (filters / table / drawers / calc) only behind characterization tests (TradeForm and MasterForm already have them).

### P2 Duplicate / inconsistent patterns
8. **Data-fetching split-brain.** TanStack Query is installed and provided (`main.tsx`), but `useQuery(` appears in only ~15 files while 86 files import `api/axios` directly and ~47 page/component files use `useEffect` (fetch-on-mount). Example: `Dashboard.tsx:227-232` hand-rolls loading/error/refresh with `useCallback` + `api.get("dashboard/")`. Consequences: no request dedupe, no shared cache between list drawer and overview, manual loading/error states copied per page. Duplicate-call hunting needs runtime network traces (UNVERIFIED); `crawl-results.json` / `api-perf-results.json` in master-transformation is the starting point.
9. **Two `StatCard`s**: `components/StatCard.tsx` and `pages/license-overview/StatCard.tsx` (plus `SummaryCard`, `AllotmentSummaryCard`, `AlertCard`). Consolidate into one primitive.
10. **Tables: four idioms.** `components/DataTable.tsx`, `AccordionTable.tsx` (573 lines), `components/ui/table.tsx`, and 4 hand-written `<table>` files; `TradesListView`, `LicensesTable`, `LedgerTab`, `CustomsLedgerTable` (531 lines) each own their sort/header logic (`license-overview/SortableHeader.tsx` is local-only). Pick `DataTable` + `ui/table` as the only path.
11. **Selects: four idioms.** `react-select` (20 files, skinned via `reactSelectSkin.ts`), native `<select>` (16 files), shadcn `ui/select`, plus `AsyncSelectField` (428), `DebouncedAsyncSelect`, `HybridSelect`, `item-async-select`. Async-select variants overlap; unify behind one component with a11y helper `selectA11y.ts`.
12. **Confirmation.** `useConfirmDialog` + `ConfirmDialog` exist but `pages/AllotmentAction.tsx` (and 2 hooks; grep hit on `confirm(`) still use/declare a confirm path; verify no `window.confirm` remains (UNVERIFIED; hits may be the hook's own name).
13. **JS/TS mix.** Hooks, `api/axios.js`, `services/api/*.js`, `utils/*.js`, `routes/config.js`, `constants.js` are untyped JS in a strict-TS app; `hooks/useToast.js` (26 lines) wraps sonner. `axios.js` is the 39-dependent hotspot: typing it gives the biggest safety win per line.
14. **Routing config in 3 places**: `routes/AppRoutes.tsx`, `routes/config.js` (report `path:`), `routes/reportCatalog.ts`, `routes/navConfig.ts`. Reports exist in both `config.js:115` and `reportCatalog.ts:15-26`. Single source needed (navigation-migration-plan.md covers nav side).
15. **Legacy icon residue.** `components/Icon.tsx:17` and `primitives/EntityCard.tsx:40` still map `bi bi-*` strings (shim, 2 files). Acceptable but remove once config callers pass lucide names.
16. **Unused/legacy CSS**: `App.css` (299 lines, uses `--tb-font` at :186) plus `theme/tabler.css`; rule says avoid new `.css`; audit `App.css` for dead selectors. UNVERIFIED.

### P2 Redundant pages that should become tabs / merge
- `reports/SionE1|E5|E126|E132.tsx`: four 10-line wrappers around `SionNormReport.tsx` (417 lines) and four near-identical 21-line tests. Collapse to one `/reports/parle/sion/:norm` route (or tabs) with a norm param; routes in `reportCatalog.ts:23-26`.
- `reports/ActiveLicenses.tsx` (25), `ExpiringLicenses.tsx` (24), `DownloadLicense.tsx` (326): same "param + Excel export" pattern; one "Licence exports" page with 3 tabs.
- `license-ledger/download-requests` (+ `/:requestId`), `package-readiness/:jobId`, `/ledger-upload`, `/license-ledger/*`: five ledger routes; fold requests/readiness into tabs of the Ledger workspace (`LicenseLedgerWorkspace.tsx`).
- `/reconciliation` and `/reconciliation-issues` (`AppRoutes.tsx:182,190`): one page with two tabs.
- `/licenses/:id/overview` with `/licenses/:id/balance` redirect (`:232,238`) is fine; `/reports/item-pivot/rules` (`:118`) and `/sion/:tab?` (`:123`) plus `/planning` (`:128`) belong in a "Rules" workspace (cf. workspace-architecture.md).
- Item Pivot, Item Report, Planned Report, Purchase & Profit: four "Licence analysis" pages (`reportCatalog.ts:15-18`) share filters (`ItemPivotFilters`, `itemPivotFilterHelpers`); candidate for one analysis workspace with tabs.

### P3 Error handling
- Global: `GlobalErrorBoundary.tsx`, `ErrorBoundary.tsx`, `ErrorScreen.tsx`, `ui/error-state.tsx`, `errors/` pages (401/403/404) present: good coverage, but 4 overlapping error components; keep 2.
- `Dashboard.tsx:229` sets `setError(false)` boolean only: user sees a generic failure, no status/message/retry detail (shape UNVERIFIED past :240).
- `api/axios.js` has only 2 `catch` sites; refresh-token logic tested (`axios.refresh.test.ts`). Per-call error display is left to 68 toast-using files with no shared `extractError()`; message quality is inconsistent (UNVERIFIED sample).
- Empty `catch {}` count: 0 (good). `console.*` in 17 files; strip or gate.
- 76 `localStorage/sessionStorage` call sites (non-test) scattered; wrap in one `storage` util (key naming, JSON parse guard, SSR-safe). Confirm no tokens are stored there (security-audit.md owns this).

### P3 Forms / filters / modals
- Forms: `TradeForm` (custom state + `utils/formValidation.js`), `MasterForm` + `NestedFieldArray` (schema-driven, `masterFormHelpers`), `TransferLetterForm`, `ChangePasswordForm`, `Login`. Three validation styles; `formValidation.js:75-138` uses `Number(value)`. No react-hook-form/zod: accepted, but centralize validators.
- Guards exist and are reusable: `useUnsavedChanges`, `useSubmitLock`, `useBackButton`: confirm each form adopts them (`formGuards.test.tsx` covers some).
- Filters: `AdvancedFilter`, `ActiveFilters`, `DateRangeFilter`, `AllotmentFilters`, `ItemPivotFilters`, `filters/`, `useSmoothListFilters`: reuse exists; Allotment and Pivot filters are bespoke. Medium consolidation.
- Modals: shadcn `dialog`/`sheet` plus domain drawers (`RecordDetailsDrawer`, `TradeViewDrawer`, `TaskDrawer` 775, `OwnershipDetailsModal`, `TransferLetterModal`, `BoeMergeModal`, `LinkTradeModal`); `hooks/useModal.js` legacy. Fine; split TaskDrawer.

### P3 Buttons / typography consistency
- Buttons: single `ui/button` (29 dependents) is good; inconsistencies are in raw `<button>` with hand-rolled classes. Exact count UNVERIFIED (grep `<button` outside `ui/`).
- Tiny-type utilities like `text-xs font-extrabold uppercase tracking-widest` repeat inline (e.g. `AllotmentSummaryCard.tsx:95`); promote to a `Badge`/`Eyebrow` token per design-direction.md.

## Suggested order (PR-sized)
1. Route TradeForm and TransferLetterForm math through `tradeFormHelpers` + backend totals (#1, #4). Needs backend contract; flag as behavior change.
2. Have backend return planning group totals/status; delete derivation at `PlanningEditor.tsx:684-695` (#2).
3. Fix `AllotmentSummaryCard` `parseInt` and unify with server `balanced_quantity` (#3) — smallest, highest correctness value.
4. Collapse SionE1/5/126/132 and the three export pages (~0 risk, big line/test savings).
5. Decompose top-5 >1400-line files after characterization tests.
6. Migrate fetch-on-mount pages (Dashboard, Ledger) to Query; type `api/axios.js`.
7. Merge StatCard duplicates; standardize table/select primitives.

## Not checked
Runtime duplicate network calls, exact raw `<button>` count, dark-mode contrast (see accessibility-audit.md), bundle size, and full read of each hotspot; findings rely on grep + index.
