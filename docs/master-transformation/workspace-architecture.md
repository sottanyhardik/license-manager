# Workspace architecture ("one module = one workspace")

Branch `feature/fix-to-production`, 2026-12-31. Design only; no source edited. Evidence: `frontend/src/routes/AppRoutes.tsx`, `routes/AllotmentsRoute.tsx`, `routes/authorizationRoles.ts`, `.claude/index/dependents.tsv`, targeted greps. Nothing was run. Items marked UNVERIFIED were not confirmed in code.

## 0. Findings that shape the design

1. Three workspaces already exist as splat routes with state derived from the URL: `/allotments/*` (`AllotmentsRoute` -> `MasterList` + create/edit `Sheet`), `/admin/users/*` (`UserList` + `Sheet` via `useMatch`), `/license-ledger/*` (`LicenseLedgerWorkspace` + statement `Sheet` via `useMatch`). They are the template; the shell generalises them.
2. `MasterList.tsx` (1836 lines) serves licenses, allotments, bill-of-entries, trades, incentive-licenses and every `/masters/:entity`. It already holds a create/edit `Sheet` that embeds `MasterForm isModal` (drawer used for allotments and "drawerEligible" master entities) and `TradeViewDrawer` (read-only, opened by local state, no URL). Licenses, BOE, incentive licenses and trades still navigate to full-page `MasterForm`/`TradeForm`.
3. Router is `BrowserRouter` (not a data router), so `useBlocker` is unavailable. `hooks/useUnsavedChanges.ts` (beforeunload + `guardClose`) is the existing guard; its header says in-app route changes are not blocked.
4. Existing primitives to reuse, not recreate: `components/PageHeader.tsx` (breadcrumbs, title, description, actions; 27 dependents), `components/StatCard.tsx` (5), `components/ui/sheet.tsx` (5), `ui/dialog.tsx`, `ui/tabs.tsx` (5), `DataTable.tsx` (9), `EmptyState.tsx`, `ConfirmDialog.tsx` + `hooks/useConfirmDialog.tsx`, `LoadingFallback.tsx` (`PageLoader`, `TableSkeletonLoader`, `FormSkeletonLoader`), `PermissionGate.tsx`, `hooks/useSubmitLock.ts`, `hooks/useUnsavedChanges.ts`, `utils/navigationUtils.js` (`navigateToList`, filter persistence), `api/queryClient.ts` (staleTime 30 s, retry 1). `layout/AdminLayout.tsx` has 1 dependent (the router).
5. Query keys in use: `['entity-list', entityName]` (MasterList), `["trade-view", id]` (drawer). Other pages use ad hoc keys or raw `api.get` in effects (planning, dashboard, reconciliation summary, ledger). Invalidation is therefore only reliable for MasterList entities today.
6. Several named modules have NO route and NO screen: Imports, Exports, Invoices, UDIN, Mapping. See section 2 for what each maps to; UDIN has no frontend or backend symbol I could find (word-match grep returned nothing; UNVERIFIED for backend).

## 1. Route inventory (AppRoutes.tsx)

Guards come from `routes/authorizationRoles.ts`. `ProtectedRoute` props: `requiredRole`, `requiredAnyRole`, `requireSuperuser`, none = any authenticated user. Backend paths are relative to the axios base.

| Route | Screen | Type | Backend API(s) | Guard |
|---|---|---|---|---|
| `/login`, `/forgot-password` | `Login`, `auth/PasswordReset` | auth | auth/token endpoints (not traced) | public |
| `/401`, `/403`, `*` | `errors/Unauthorized`, `Forbidden`, `errors/NotFound` | error | none | public (404 and 403 unguarded) |
| `/` | redirect to `/dashboard` | redirect | none | any user |
| `/dashboard` | `Dashboard` | overview | `dashboard/` | any user |
| `/licenses` | `masters/MasterList` (entity inferred from path) | list | `licenses/` (+ licence defaults query) | LICENSE_ROLES |
| `/licenses/create`, `/licenses/:id/edit` | `masters/MasterForm` (full page) | create / edit | `licenses/`, `licenses/:id/`, `licenses/parse-pdf/` | LICENSE_MANAGER |
| `/licenses/:id/overview` | `license-overview/LicenseOverviewPage` (tabs via `?tab=`: overview, boes-allotments, planning, items, invoice-ledger, ledger) | detail | `licenses/:id/`, `overview-summary/`, `overview-boes/`, `overview-allotments/`, `overview-items/`, `overview-invoice-ledger/` | LICENSE_OVERVIEW_ROLES |
| `/licenses/:id/balance` | `RedirectToLicenseOverview` (keeps `?search`) | redirect | none | none (the redirect target then enforces) |
| `/planning` | `planning/LicensePlanningWorkspace` (tabs rules, simulation, versions, audit; `?sion=`) | overview + edit | `masters/sion-classes/`, `sion-planning-rules` router (license app) and planning preview/execute endpoints (not traced) | LICENSE_MANAGER |
| `/allotments/*` | `AllotmentsRoute` -> `MasterList` + `MasterForm` drawer (`/allotments/create`, `/allotments/:id/edit` are matched inside) | list + create/edit | `allotments/`, `allotments/:id/copy/`, `allotment-actions/:id/generate-pdf/` | ALLOTMENT_ROLES; create/edit re-checked in `AllotmentsRoute` (ALLOTMENT_MANAGER, else `/403`) |
| `/allotments/:id/allocate` | `AllotmentAction` (1854 lines) | detail / action | `allotments/:id/`, `allotment-actions/:id/{available-licenses,allocation-initialization,allocate-items,delete-item/:itemId}/`, `item-report/{available-items,planned-item-names}/`, `masters/notification-numbers/`, `license-actions/:id/fetch-ownership/` | ALLOTMENT_MANAGER |
| `/reports` | `reports/ReportsHub` | overview | none (links) | REPORT_ROLES |
| `/reports/parle/sion-e1`, `-e5`, `-e126`, `-e132` | `reports/SionE1/E5/E126/E132` (share `SionNormReport`) | report | `buildSionReportPath` helper (SION report endpoints) | REPORT_ROLES |
| `/reports/expiring-licenses`, `/active-licenses` | `ExpiringLicenses`, `ActiveLicenses` | report | `reports/expiring-licenses/`, `reports/active-licenses/` | REPORT_ROLES |
| `/reports/download-license` | `DownloadLicense` | report / export | `licenses/bulk-balance-excel/` | REPORT_ROLES |
| `/reports/item-pivot`, `/item-report`, `/planned-report`, `/license-purchase-profit` | `ItemPivotReport`, `ItemReport`, `PlannedReport`, `LicensePurchaseProfitReport` | report | `reports/item-pivot/`, `reports/item-report/`, `reports/planned-report/`, `reports/license-purchase-profit/`, `item-pivot/{available-norms,update-balance,task-status/:id}/`, `item-report/available-items/`, `license-items/:id/` | REPORT_ROLES |
| `/bill-of-entries` | `MasterList` (default filter `is_invoice=False`) | list | `bill-of-entries/` (+ `update-product-name`, `bulk-update-product-names`, `update-invoice-no`, `resolve-dispute`) | BOE_ROLES |
| `/bill-of-entries/create`, `/:id/edit` | `MasterForm` (full page) | create / edit | `bill-of-entries/`, `bill-of-entries/parse-pdf/` | BOE_MANAGER |
| `/bill-of-entries/:id/generate-transfer-letter` | `BOETransferLetter` | document | `bill-of-entries/:id/` | BOE_DOCUMENT_ROLES |
| `/trades` | `MasterList` + `TradesListView` + `TradeViewDrawer` (state only) | list (+ read-only detail) | `trades/`, `trades/:id/`, `trades/:id/{copy-to-sale,copy-to-purchase}/`, unpair | TRADE_ROLES |
| `/trades/create`, `/trades/:id/edit` | `TradeForm` (1644 lines, full page) | create / edit | `trades/`, `trades/:id/`, `trades/prefill-invoice-number/`, `trades/:id/generate-{bill-of-supply,purchase-invoice}/`, `bill-of-entries/:id/`, `incentive-licenses/:id/`, `masters/companies/:id/` | TRADE_MANAGER |
| `/reconciliation` | `ReconciliationPanel` (8 tabs: missing-boe, missing-invoice, duplicate-debits, duplicate-boes, cif-comparison, qty-comparison, multi-boe, multi-invoice) | overview + action | `reconciliation/summary/`, `reconciliation/recalculate/`, `item-pivot/task-status/:id/`, per-tab endpoints in `useReconTabQuery` (not enumerated) | RECONCILIATION_WRITE_ROLES |
| `/reconciliation-issues` | `ReconciliationIssues` | list (read-only) | `reconciliation/summary/` | RECONCILIATION_READ_ROLES |
| `/incentive-licenses` | `MasterList` | list | `incentive-licenses/` | INCENTIVE_LICENSE_ROLES |
| `/incentive-licenses/create`, `/:id/edit` | `MasterForm` (full page) | create / edit | `incentive-licenses/` | INCENTIVE_LICENSE_MANAGER |
| `/ledger-upload` | `LedgerUpload` | create (import) | `upload-ledger/`, `ledger-task-status/:id/` | LEDGER_UPLOAD_ROLES |
| `/license-ledger/download-requests`, `/:requestId` | `LicenseDownloadRequests`, `LicenseDownloadRequestDetail` | list / detail | not traced (UNVERIFIED) | LEDGER_ROLES |
| `/license-ledger/package-readiness/:jobId` | `LicenseLedgerPackageReadiness` | detail (job) | `license-ledger/download-package/:jobId/` | LEDGER_MANAGE_ROLES |
| `/license-ledger/*` | `LicenseLedgerWorkspace` (-> `LicenseLedger` list + `LicenseLedgerDetail` in `Sheet`; `/license-ledger/:licenseId/:itemId?`) | list + detail | `license-ledger/{summary,license-wise}/`, `license-ledger/:licenseId/` | LEDGER_ROLES |
| `/pdf-viewer` | `PDFViewer` (outside `AdminLayout`) | viewer | protected media (`pdfApiPath`) | any user |
| `/settings` | redirect to `/admin/users` | redirect | none | superuser |
| `/profile` | `Profile` | detail / edit | profile/user endpoints (not traced) | any user |
| `/masters/:entity` | `MasterList` | list | `masters/:entity/` | any user (NOTE: any authenticated user may open any master list; writes are gated) |
| `/masters/:entity/create`, `/:id/edit` | `MasterForm` | create / edit | `masters/:entity/` | USER_ADMIN_ROLES |
| `/admin/users/*` | `UserList` + `UserForm` in `Sheet` (`/create`, `/:id/edit`) | list + create/edit | `api/users.js` endpoints | USER_ADMIN_ROLES |
| `/admin/activity-log` | `ActivityLog` | list | `masters/activity-logs/` | USER_ADMIN_ROLES |

## 2. Module to workspace map

Common tab rule: tabs render only if the module has that content AND the user has the role. Create/Edit are never tabs when a drawer is available; they are drawer states. "Inline panel" = a collapsible section in the page body (use for long forms that do not fit a 640 px sheet).

| # | Module | Workspace base URL | Routes absorbed (old URLs kept) | Tabs | Create / Edit | Details | Reuse | Feasibility |
|---|---|---|---|---|---|---|---|---|
| 1 | Licenses | `/licenses` | `/licenses`, `/create`, `/:id/edit`, `/:id/overview`, `/:id/balance`, `/planning`-link | Overview, All Records, Details (existing overview tabs become sub-tabs: BOEs & Allotments, Items, Invoice Ledger, Ledger, Documents), Activity | Full-width drawer (`sm:max-w-3xl`) hosting `MasterForm isModal` (already supports it for other entities; licence form is large, see risk) | Inline panel = existing `LicenseOverviewPage` content | `MasterList`, `MasterForm isModal`, `LicenseOverviewPage` | DEFER: owner-dirty `license-overview/*`; do create/edit drawer only, leave overview route as-is |
| 2 | Allotments | `/allotments` | `/allotments/*` (already a workspace), `/:id/allocate` | All Records, Allocate (contextual, per record), Documents | Drawer (exists) | Allocate = inline panel under the record, `AllotmentAction` mounted as the "Allocate" tab | `AllotmentsRoute`, `MasterForm`, `AllotmentAction` | Medium; `AllotmentAction` is 1854 lines and dirty, mount as is, do not decompose here |
| 3 | BOE | `/bill-of-entries` | `/`, `/create`, `/:id/edit`, `/:id/generate-transfer-letter` | All Records, Details, Documents (transfer letter) | Drawer hosting `MasterForm isModal` (parse-PDF panel included) | Drawer (read-only, new thin view like `TradeViewDrawer` using `DetailTable`) | `MasterForm`, `TransferLetterForm` (dirty) | Medium; `BoeParsePanel`, `BoeMergeModal` entangled in MasterForm |
| 4 | Trade | `/trades` | `/`, `/create`, `/:id/edit`, new `/:id` | Overview (KPIs), All Records, Documents (bill of supply / purchase invoice) | Full-width drawer or inline panel hosting `TradeForm` extracted as a component (pilot) | `TradeViewDrawer` (reuse as is, make it URL-driven via `/trades/:id`) | `TradeViewDrawer`, `TradesListView` | Pilot. TradeForm is 1644 lines with navigate() calls inside (L722, L871, L1576, L1585) |
| 5 | Imports | none | no route exists | n/a | n/a | n/a | Import data lives in licence items / `ExportItemsTable` in overview; `LedgerUpload` is the only "import" screen | NOT A MODULE TODAY. Recommend fold into Licenses (items tab) and Ledger; do not invent |
| 6 | Exports | none | no route exists | n/a | n/a | n/a | same as above; export actions are buttons (Excel/PDF) on lists and `reports/download-license` | NOT A MODULE TODAY. Fold into Reports |
| 7 | Invoices | `/trades` + `/bill-of-entries` | no route; invoices are Trades (bill/invoice) and BOE with `is_invoice` filter | n/a | n/a | n/a | n/a | NOT A MODULE TODAY. Decision needed from owner: view of Trades or separate list |
| 8 | Planning | `/planning` | `/planning` | Rules, Simulation, Versions, Audit Log (exist) | Rule editor stays inline (`PlanningEditor`, dirty) | Inline | `LicensePlanningWorkspace` | Already a workspace; only needs shell header/KPI. `?sion=` deep link must stay |
| 9 | Mapping | none (UNVERIFIED) | no dedicated route; closest are Planning (norm/item mapping) and master entities (`/masters/sion-classes`, item names) | n/a | n/a | n/a | n/a | NOT A MODULE TODAY. Fold into Planning (rule mapping) and Master Data |
| 10 | UDIN | none | none; no symbol found | n/a | n/a | n/a | n/a | NOT IN CODEBASE. Do not scaffold |
| 11 | Reconciliation | `/reconciliation` | `/reconciliation`, `/reconciliation-issues` | Overview, Missing BOE, Missing Invoice, Duplicates, Comparison, Multi-link, Issues (read-only, replaces second route), Activity (audit log exists) | `LinkRecordModal` stays a dialog | Row drawer (new, optional) | `ReconciliationPanel` tabs | Easy-medium. Role split: write vs read, tabs gated by `RECONCILIATION_*` |
| 12 | Reports | `/reports` | `/reports`, 11 report routes | Overview (hub), one tab/section per report; filters preserved in query string | none | none | `ReportsHub`, `REPORT_ROUTES` | Collapse by shell header only; keep each report route (they are deep-linked and heavy: ItemPivot has 90 inline styles, dirty filters). Do NOT merge into one component |
| 13 | Master Data | `/masters/:entity` | `/masters/:entity`, `/create`, `/:id/edit` | All Records (entity switcher), Create/Edit drawer | Drawer (`drawerEligible` exists) | Drawer | `MasterList`, `MasterForm` | Easy; mostly done. Gap: guard for list is "any user" |
| 14 | Administration | `/admin/users` | `/admin/users/*`, `/admin/activity-log`, `/settings` redirect, `/profile` (optional) | Users, Activity | Drawer (exists) | Drawer | `UserList`, `UserForm` | Easy; Users already the template |

Also in scope but not in the 14: Dashboard (leave), Ledger (module is Licenses-adjacent: `/license-ledger/*`, download requests, package readiness, `/ledger-upload`), PDF viewer (leave as is).

## 3. The one shared shell

### 3.1 Components (new files in `frontend/src/components/workspace/`, owned by the shell step)

Compose existing primitives; do not restyle them.

```
WorkspaceShell          props: { module, title, breadcrumbs, kpis?, primaryAction?, onRefresh, refreshing,
                                 tabs: WorkspaceTab[], activeTab, onTabChange, children }
  WorkspaceHeader       = PageHeader (breadcrumbs, title) + KPI row (StatCard[], skeleton while loading)
                          + primary Create (PermissionGate, hidden for viewers) + Refresh (spinner when fetching)
  WorkspaceTabs         = ui/tabs; tab list filtered by { id, label, visible?: boolean, roles?: string[] }
  RecordDrawer          = ui/sheet wrapper: { open, mode: 'create'|'edit'|'view', title, description, width, dirty,
                          onClose, children }; applies unsaved guard on close, focus return, 390 px full-width
  useWorkspaceRoute     = (module config) => { mode, recordId, tab, openCreate(), openEdit(id), openView(id), close(), setTab() }
  useWorkspaceMutation  = useMutation wrapper: submit lock + backend-confirmed toast + invalidate module keys
  workspaceKeys         = per-module key factory, e.g. ['trades','list'|'detail',id|'kpis']
```

State machine derived only from route: `mode = list | create | edit | view`, `recordId`, `tab`. No duplicate local state for these.

### 3.2 URL strategy (deep links keep working)

- Use the existing splat pattern: `<Route path="/trades/*" element={<ProtectedRoute requiredAnyRole={TRADE_ROLES}><AdminLayout><TradesWorkspace/></AdminLayout></ProtectedRoute>}/>`. Inside, `useMatch` parses: `""` -> list, `create`, `:id` (view), `:id/edit`. Tab and filters stay in query string (`?tab=`, existing filter params) as `LicenseOverviewPage` already does. Old URLs `/trades/create` and `/trades/:id/edit` are exactly the new URLs, so no redirects are needed; `/trades/:id` is new.
- Write-role checks move to a shared `requireWrite` inside the workspace (pattern from `AllotmentsRoute`): viewer on `/create` or `/:id/edit` gets `<Navigate to="/403" replace/>` before the list mounts. Keep `ProtectedRoute` for read access.
- Cases with different URLs today (`/licenses/:id/overview`, `/bill-of-entries/:id/generate-transfer-letter`, `/allotments/:id/allocate`, report routes, `/reconciliation-issues`, `/admin/activity-log`): keep as real routes and render the same workspace with `tab` preselected, so bookmarks and in-app `navigate()` calls (MasterList L1495, L1525, L1562, L716) continue to work. Add a redirect only where a route is retired (pattern: `RedirectToLicenseOverview`, keeps `location.search`).
- Create/edit/view are pushed history entries; close does `navigate(basePath + preservedSearch)`; Back closes the drawer (it pops to the list URL), it does not leave the module. Tab changes use `replace`. Refresh on a deep link reloads the same drawer (state is all in the URL). Filters: reuse `saveFilterState` / `navigateToList(..., {preserveFilters:true})` / `useBackButton` so the list does not remount (single element for list + drawer, as `AllotmentsRoute` explains).
- Drawer opening must not remount the list: keep list and drawer in one element, never nested `<Routes>` per child.

### 3.3 Behaviour contracts (the shell enforces; modules do not reimplement)

| Concern | Rule | Existing piece |
|---|---|---|
| Unsaved changes | `RecordDrawer` takes `dirty` and routes close, Cancel, Esc, overlay click, tab switch through `guardClose`; `beforeunload` while dirty. In-app link navigation is NOT blocked (BrowserRouter). Accept for now; true blocking needs `createBrowserRouter` (separate ADR, touches `main.tsx`, `App`) | `useUnsavedChanges` (1 dependent today: TradeForm only, UNVERIFIED which others) |
| Duplicate submit | every save/delete/recalculate goes through `useSubmitLock().run`; button `disabled={submitting}` | `useSubmitLock` |
| Success | toast and close only after the 2xx response; never optimistic. On error keep the drawer open with field errors; 4xx/5xx text from backend | `useToast`, `sonner` |
| Refresh after write | `queryClient.invalidateQueries({queryKey: workspaceKeys.module})` covering list, KPIs, detail and any `trade-view` style key; Refresh button does the same. Modules still on `useEffect`+`api.get` (planning, reconciliation summary, dashboard, ledger) must first be wrapped in `useQuery`; until then they call their own reload function from `onRefresh` | `['entity-list', entity]` in MasterList |
| Loading / empty / error | first load: `TableSkeletonLoader` / `FormSkeletonLoader`; background refetch: spinner on Refresh only, no flash; empty: `EmptyState` with the Create action (if permitted); error: inline alert + Retry; drawer fetch error as in `TradeViewDrawer` (`role="alert"`) | `LoadingFallback`, `EmptyState` |
| Permissions | UI hides, backend still authoritative; primary Create and tabs via `PermissionGate`/`hasAnyRole` with `authorizationRoles.ts` constants only | `PermissionGate` |
| KPI | one KPI query per workspace (backend summary endpoint where it exists: `dashboard/`, `reconciliation/summary/`, `license-ledger/summary/`, `overview-summary`); where none exists, KPIs come from list response totals. No new calculation in the frontend, no new API assumed | `StatCard` (dirty) |
| Design | Ledger direction only; no new CSS file, semantic tokens only (`design-direction.md` section 2) | |

## 4. File ownership partition (parallel agents)

Rule: an agent edits only files in its row. If a module needs a change in a shared file, it files a request to the shell step.

### 4.1 Shell step only (single owner, runs first)
`frontend/src/components/workspace/*` (new), `components/PageHeader.tsx`, `components/ui/sheet.tsx`, `components/ui/tabs.tsx`, `hooks/useUnsavedChanges.ts`, `hooks/useSubmitLock.ts`, `utils/navigationUtils.js`, `routes/AppRoutes.tsx`, `routes/AllotmentsRoute.tsx` (generalise or leave), `routes/authorizationRoles.ts`, `api/queryClient.ts`, `layout/AdminLayout.tsx` (also owner-dirty, see 4.3), `components/EmptyState.tsx`, `components/LoadingFallback.tsx`, `components/ConfirmDialog.tsx`, `pages/masters/MasterList.tsx` and `MasterForm.tsx` and `masterListConfig.ts` (shared by 5 modules + masters; changes here move five workspaces at once).

### 4.2 Per-module (after the shell lands; MasterList/MasterForm are frozen for them)

| Agent | Owns (exclusive) |
|---|---|
| Trades (pilot) | `pages/TradeForm.tsx`, `TradeConfigCard.tsx`, `TradeTransferLetter.tsx`, `tradeFormHelpers.ts`, `pages/masters/TradesListView.tsx`, `TradeViewDrawer.tsx`, `TradeMetaBadges.tsx`, `tradeDisplay.tsx`, new `pages/trades/TradesWorkspace.tsx`, their tests |
| Allotments | `pages/AllotmentAction*.tsx`, `AllotmentFilters*.tsx`, `pages/allotmentAction/*`, `masters/tables/AllotmentsTable.tsx`, new `pages/allotments/AllotmentsWorkspace.tsx` |
| BOE | `pages/BOETransferLetter.tsx`, `masters/BoeParsePanel.tsx`, `BoeMergeModal.tsx`, `LinkTradeModal.tsx`, `components/TransferLetter*.tsx`, new `pages/boe/BoeWorkspace.tsx` |
| Incentive licences + Master data | `masters/tables/IncentiveLicensesTable.tsx`, `GenericMasterCards.tsx`, `masters/entitySections.ts`, `NestedFieldArray.tsx`, new `pages/masters/MasterWorkspace.tsx` |
| Planning | `pages/planning/*`, `components/planning/*` |
| Reconciliation | `pages/ReconciliationPanel.tsx`, `ReconciliationIssues.tsx`, `pages/reconciliation/*` |
| Reports | `pages/reports/*`, `components/reports/*` |
| Administration | `pages/admin/*`, `pages/Profile.tsx` |
| Licenses | `masters/tables/LicensesTable.tsx`, `masters/LicenseParsePanel.tsx`, `ConditionBadge.tsx`, `ParsingStatusDisplay.tsx` (create/edit drawer only) |
| Ledger | `pages/LicenseLedger.tsx`, `LicenseLedgerDetail.tsx`, `LicenseDownloadRequest*.tsx`, `LedgerUpload.tsx`, `ledgerUploadHelpers.ts`, `licenseLedger*.ts` (NOT `LicenseLedgerWorkspace.tsx`) |

### 4.3 DO NOT EDIT (owner-dirty in the working tree)
The user named: `frontend/src/pages/LicenseLedgerWorkspace.tsx` and `.test.tsx`, `frontend/src/pages/license-overview/*` (git status shows `LicenseOverviewPage.tsx`, `.documents.test.tsx`, `.tabs.test.tsx` modified), `frontend/e2e/ledger.screenshots.spec.ts`.
`git status` also shows these modified, which is not covered by the directive but means the same risk (uncommitted, possibly another session): `layout/AdminLayout.tsx`, `components/{StatCard,DataTable,AlertCard,ConditionBadge,ParsingStatusDisplay,TransferLetterForm,reactSelectSkin}`, `components/ui/{card,select}.tsx`, `components/planning/PlanningEditor.tsx`, `pages/{Dashboard,TradeForm,AllotmentAction,LedgerUpload,LicenseLedger,LicenseLedgerPackageReadiness,ReconciliationPanel}.tsx`, `pages/planning/LicensePlanningWorkspace.tsx`, `pages/masters/{NestedFieldArray,TradeMetaBadges,TradesListView}.tsx`, `masters/tables/{GenericMasterCards,LedgerTab,LicensesTable}.tsx`, `reconciliation/Missing*Tab.tsx`, `reports/{ItemPivotFilters,LicensePurchaseProfitReport,NormCardGrid,itemReport/ItemReportFilters}`, `styles/tailwind.css`, `theme/tokens.js`. Before any agent edits one: confirm with the owner that the diff is committed or accepted. `TradeForm.tsx` and `TradesListView.tsx` (pilot) are in this list: the pilot cannot start until they are committed. `TradesListView.css` shows as deleted (design item landed uncommitted).

Licenses and Ledger adaptation: they stay as is. The shell mounts around them: `/licenses/:id/overview` and `/license-ledger/*` keep their elements and get only a header/breadcrumb wrapper supplied by the route in `AppRoutes.tsx` (shell-owned), which does not touch their files. If `LicenseOverviewPage` already renders its own `PageHeader`, a second header would duplicate; the shell step must check (UNVERIFIED) and skip the wrapper for those two routes.

## 5. Plan, tests, risks

### 5.1 Ordered migration
1. Shell step (S): components/workspace, route helper, `useWorkspaceMutation`, docs; unit tests only; no screen changes. Blast radius: new files + small additive edits to `PageHeader` (27 dependents, must stay API-compatible). Pre-req: owner commits or releases the dirty files in 4.3.
2. Pilot Trades: `TradesWorkspace` replacing the three `/trades` routes. Steps: (a) make `TradeViewDrawer` URL-driven (`/trades/:id`) with KPI header; (b) extract `TradeForm` body into a component usable in a drawer/panel (replace its three `navigate` calls with `onClose`/`onSaved` props; old URLs still render the workspace with `mode=create|edit`); (c) wire guard, lock, invalidation. Exit: characterization tests green, e2e trade flow green.
3. Easy wins in parallel (each independent): Administration, Master Data (+ incentive licences), Reconciliation (merge Issues as a tab, keep both URLs), Planning (shell header only).
4. Medium: Allotments, BOE (drawer create/edit; transfer-letter as tab).
5. Reports: shell header only, per-report routes kept.
6. Licenses create/edit drawer; Ledger shell wrapper. Only after owner frees the dirty files.
7. Retire full-page `MasterForm` routes only after a release with both working; never delete APIs.

### 5.2 Tests that pin current behaviour (must stay green)
`pages/TradeForm.characterization.test.tsx`, `TradeForm.behaviour.test.tsx`, `TradeForm.smoke.test.tsx`, `tradeFormHelpers.test.ts`; `masters/MasterList.smoke.test.tsx`, `MasterList.trades.test.tsx`, `MasterForm.smoke.test.tsx`, `TradesListView.test.tsx`, `TradeViewDrawer.test.tsx`, `masterListConfig.test.ts`, `NestedFieldArray.test.tsx`; `AllotmentAction*.test.tsx`, `AllotmentFilters.test.tsx`; `admin/UserList.test.tsx`, `UserForm.test.tsx`; `ReconciliationPanel.smoke.test.tsx`; `planning/*` tests (`LicensePlanningWorkspace*.test.tsx`); `reports/*.test.tsx`; `hooks/formGuards.test.tsx`; `components/{PageHeader,DataTable,AppHeader,CommandPalette,ConfirmDialog}.test.tsx`, `ui/sheet.test.tsx`, `ui/table.test.tsx`; `tests/typographyScale.test.ts`. E2E: `drawer-focus.spec.ts`, `trades.accessibility.spec.ts`, `trades.performance.spec.ts`, `trade-flows.real.spec.ts`, `boe-flows.real.spec.ts`, `money-flows.real.spec.ts`, `role-ui.real.spec.ts`, `authenticated-shell.responsive.spec.ts`. `AppHeader` and `CommandPalette` tests pin nav links: do not change menu URLs. I did not run any of these.

### 5.3 Risks
- Dirty working tree is the main blocker: pilot files are uncommitted; parallel agents will collide with another session's edits (memory notes shared-tree sessions).
- `MasterList` is 1836 lines and serves five business modules plus all masters; any edit in it hits everything. Keep it shell-owned and serialise changes.
- No data router: unsaved-change guard cannot block in-app navigation. Partial protection only.
- Query invalidation is inconsistent; modules on `useEffect` fetching will show stale data after a drawer save until wrapped in `useQuery`.
- Drawer width: large forms (TradeForm 1644 lines, licence form, BOE with parse panel) are cramped in 640 px; use `sm:max-w-3xl` or an inline panel; verify at 390 px.
- Header duplication: pages with their own `PageHeader` (overview, ledger, allotment page header component) would double up.
- `/masters/:entity` list is open to any authenticated user (backend authoritative, UNVERIFIED); not changed by this design but should be reviewed.
- Role consistency: BOE view roles include ACCOUNT_ACCESS and TL_GENERATE; drawers must not expose edit controls to them.

### 5.4 Too entangled for one pass (say plainly)
- Licenses: owner-dirty overview + 1441-line `LicensesTable` + 1159-line `LedgerTab`. Defer overview; only create/edit drawer, later.
- Ledger (`/license-ledger/*`): owner-dirty workspace and test; already a workspace in practice; wrap, do not rewrite.
- Allotments `/allocate`: 1854-line `AllotmentAction`, allocation math, dirty. Mount unchanged as a tab; no decomposition in this effort.
- Reports: 11 heavy, deep-linked screens (ItemPivot 90 inline styles); do shell header only, never a single merged component.
- Imports, Exports, Invoices, Mapping, UDIN: no module exists; require an owner decision, not a migration.
- TradeForm extraction is the pilot's real risk (navigate calls and unsaved logic inside the form).
