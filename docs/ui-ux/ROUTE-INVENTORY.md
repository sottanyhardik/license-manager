# Route Inventory — Phase A (full UI redesign)

Generated 2026-12-31 on branch `feature/fix-to-production` from code (not from `docs/ui-modernization/ROUTES.md`, which is stale — see section 9).
Sources: `frontend/src/routes/{AppRoutes.tsx,ProtectedRoute.tsx,authorizationRoles.ts,config.js}`, `layout/{AdminLayout,Sidebar}.tsx`, `components/{TopNav,CommandPalette,TaskFAB,TaskDrawer,...}.tsx`, every page under `frontend/src/pages/`, `.claude/index`.

Conventions
- **Superuser bypasses every role check** (`AuthContext.hasRole/hasAnyRole`; `requireSuperuser` is superuser only). Unauthenticated -> `/login` (with `state.from`); unauthorised -> `/403`.
- `ProtectedRoute` shows a bare `<div className="p-4">Loading...</div>` while auth loads (no skeleton, no `role=status`).
- "Resp." = responsive status from grep of `sm:/md:/lg:/xl:`, `overflow-x`, `useIsMobile`, `col-md` counts in the page file(s). **No screen was rendered/measured; everything is "static-grep only".** `unverified` = zero hits.
- "Legacy" = Bootstrap-era utility/class names or `var(--tb-*)` tokens still in JSX (`form-control`, `btn`, `row`/`col-md-*`, `card-body`, `table table-hover`, `text-muted`, `badge bg-*`, `container-fluid`). Regex is approximate (it also matches Tailwind `mb-N`), so treat counts as an upper bound.
- Priority: **P0** = daily operator workflow and/or giant component / large blast radius; **P1** = regular use, medium risk; **P2** = rare, thin wrapper, or already modern.

Role sets (exact lists, reused below)
- `LIC_R` = LICENSE_MANAGER, LICENSE_VIEWER
- `ALL_R` = ALLOTMENT_MANAGER, ALLOTMENT_VIEWER
- `BOE_R` = BOE_MANAGER, BOE_VIEWER, TL_GENERATE, ACCOUNT_ACCESS
- `TRD_R` = TRADE_MANAGER, TRADE_VIEWER
- `INC_R` = INCENTIVE_LICENSE_MANAGER, INCENTIVE_LICENSE_VIEWER
- `LEDGER4` = LICENSE_MANAGER, TRADE_MANAGER, TRADE_VIEWER, LEDGER_MANAGER
- `LEDGER3` = LICENSE_MANAGER, TRADE_MANAGER, LEDGER_MANAGER
- `REPORT_ROLES` = REPORT_VIEWER, LICENSE_MANAGER, TRADE_MANAGER, ALLOTMENT_MANAGER, BOE_MANAGER, INCENTIVE_LICENSE_MANAGER
- `RECON_RW` = BOE_MANAGER, TRADE_MANAGER, ACCOUNT_ACCESS
- `RECON_R` = TRADE_MANAGER, TRADE_VIEWER, BOE_MANAGER, BOE_VIEWER, ACCOUNT_ACCESS, TL_GENERATE
- `OVW_R` = LICENSE_MANAGER, LICENSE_VIEWER, BOE_MANAGER, BOE_VIEWER, TRADE_MANAGER, TRADE_VIEWER
- `UM` = USER_MANAGER

---

## 1. Summary table (57 declared routes = 78 concrete URLs once `/masters/:entity` is expanded)

| # | Route | Page (file, lines) | Module | Roles | Resp. | Pri |
|---|---|---|---|---|---|---|
| 1 | `/login` | Login (240) | Auth | public | static: 4 bp hits | P1 |
| 2 | `/forgot-password` | PasswordReset (103) | Auth | public | static: 3 bp | P2 |
| 3 | `/401` | Unauthorized (15, ErrorScreen) | Errors | public | unverified | P2 |
| 4 | `/403` | Forbidden (15, ErrorScreen) | Errors | public | unverified | P2 |
| 5 | `/` | redirect -> `/dashboard` | Shell | any authenticated | n/a | P2 |
| 6 | `/dashboard` | Dashboard (885) | Dashboard | any authenticated (widgets role-gated in page) | static: 9 bp | P0 |
| 7 | `/licenses` | MasterList(1763)+LicensesTable(1441) | Licenses | LIC_R | static: 6+13 bp | P0 |
| 8 | `/licenses/create` | MasterForm (1137) | Licenses | LICENSE_MANAGER | static: 9 bp | P0 |
| 9 | `/licenses/:id/edit` | MasterForm | Licenses | LICENSE_MANAGER | same | P0 |
| 10 | `/licenses/:id/overview` | LicenseOverviewPage (244) + 5 tabs | Licenses | OVW_R | static: sparse | P0 |
| 11 | `/licenses/:id/balance` | redirect -> `/licenses/:id/overview` (keeps `?search`) | Licenses | **none (no ProtectedRoute)** | n/a | P2 |
| 12 | `/planning` | LicensePlanningWorkspace (473) | Planning | LICENSE_MANAGER | static: 9 bp | P0 |
| 13 | `/allotments` | MasterList + AllotmentsTable (195) | Allotments | ALL_R | static: 6 bp (table 0) | P0 |
| 14 | `/allotments/create` | MasterForm | Allotments | ALLOTMENT_MANAGER | static | P0 |
| 15 | `/allotments/:id/edit` | MasterForm | Allotments | ALLOTMENT_MANAGER | static | P0 |
| 16 | `/allotments/:id/allocate` | AllotmentAction (1854) | Allotments | ALLOTMENT_MANAGER | static: 11 bp | P0 |
| 17 | `/bill-of-entries` | MasterList (BOE branch) | BOE | BOE_R | static | P0 |
| 18 | `/bill-of-entries/create` | MasterForm | BOE | BOE_MANAGER | static | P0 |
| 19 | `/bill-of-entries/:id/edit` | MasterForm | BOE | BOE_MANAGER | static | P0 |
| 20 | `/bill-of-entries/:id/generate-transfer-letter` | BOETransferLetter (93) + TransferLetterForm (432) | BOE | BOE_MANAGER, BOE_VIEWER, TL_GENERATE | TransferLetterForm: unverified | P1 |
| 21 | `/trades` | MasterList -> TradesListView (291) | Trades | TRD_R | static: 1 bp | P0 |
| 22 | `/trades/create` | TradeForm (1644) | Trades | TRADE_MANAGER | static: 5 bp | P0 |
| 23 | `/trades/:id/edit` | TradeForm | Trades | TRADE_MANAGER | static | P0 |
| 24 | `/reconciliation` | ReconciliationPanel (201) + 8 tab files | Reconciliation | RECON_RW | static: 3 bp | P1 |
| 25 | `/reconciliation-issues` | ReconciliationIssues (281) | Reconciliation | RECON_R | static: 3 bp | P1 |
| 26 | `/incentive-licenses` | MasterList + IncentiveLicensesTable (249) | Incentive | INC_R | static: 5 bp | P1 |
| 27 | `/incentive-licenses/create` | MasterForm | Incentive | INCENTIVE_LICENSE_MANAGER | static | P1 |
| 28 | `/incentive-licenses/:id/edit` | MasterForm | Incentive | INCENTIVE_LICENSE_MANAGER | static | P1 |
| 29 | `/ledger-upload` | LedgerUpload (633) | Ledger | LICENSE_MANAGER, LEDGER_MANAGER | static: 5 bp | P1 |
| 30 | `/license-ledger` | LicenseLedger (1078) | Ledger | LEDGER4 | static: 61 bp (best in app) | P0 |
| 31 | `/license-ledger/download-requests` | LicenseDownloadRequests (15 lines, minified) | Ledger | LEDGER4 | `overflow-x-auto`, min-w 760 | P1 |
| 32 | `/license-ledger/download-requests/:requestId` | LicenseDownloadRequestDetail (7 lines, minified) | Ledger | LEDGER4 | `overflow-x-auto`, min-w 800 | P1 |
| 33 | `/license-ledger/package-readiness/:jobId` | LicenseLedgerPackageReadiness (64) | Ledger | **LEDGER3 (no TRADE_VIEWER)** | unverified | P1 |
| 34 | `/license-ledger/:licenseId/:itemId` | LicenseLedgerDetail (680) | Ledger | LEDGER4 | static: 15 bp | P1 |
| 35 | `/license-ledger/:licenseId` | LicenseLedgerDetail | Ledger | LEDGER4 | same | P1 |
| 36-46 | `/reports/parle/sion-e1`, `/sion-e5`, `/sion-e126`, `/sion-e132`, `/reports/expiring-licenses`, `/reports/active-licenses`, `/reports/download-license`, `/reports/item-pivot`, `/reports/item-report`, `/reports/planned-report`, `/reports/license-purchase-profit` | see Reports section | Reports | REPORT_ROLES (all 11) | per page | P0/P1/P2 |
| 47 | `/pdf-viewer` | PDFViewer (107) | Utility | any authenticated; **no AdminLayout** | unverified (0 bp) | P2 |
| 48 | `/settings` | Settings (672) + MdsStatusCard (209) | Admin | superuser only (`requireSuperuser`) | static: 8 bp | P1 |
| 49 | `/profile` | Profile (229) + ChangePasswordForm (224) | Account | any authenticated | static: 6 bp | P2 |
| 50 | `/masters/:entity` | MasterList (generic branch) | Masters | **any authenticated** | static | P1 |
| 51 | `/masters/:entity/create` | MasterForm | Masters | USER_MANAGER | static | P1 |
| 52 | `/masters/:entity/:id/edit` | MasterForm | Masters | USER_MANAGER | static | P1 |
| 53 | `/admin/users` | UserList (361) | Admin | USER_MANAGER | static: 9 bp | P1 |
| 54 | `/admin/users/create` | UserForm (293) | Admin | USER_MANAGER | static: 3 bp | P2 |
| 55 | `/admin/users/:id/edit` | UserForm | Admin | USER_MANAGER | same | P2 |
| 56 | `/admin/activity-log` | ActivityLog (471) | Admin | USER_MANAGER | static: 2 bp | P2 |
| 57 | `*` | NotFound (15, ErrorScreen) | Errors | public | unverified | P2 |

Not routed but exists: `pages/errors/ServerError.tsx` (code 500, no route, not imported anywhere except itself — dead unless `GlobalErrorBoundary` uses its own screen).

### `/masters/:entity` concrete expansion (8 entities from `routes/config.js` `masterEntities`, x3 patterns = 24 URLs)

| Entity | List | Create | Edit | API (via MasterList/MasterForm: `masters/${entity}/`) |
|---|---|---|---|---|
| companies | `/masters/companies` | `/masters/companies/create` | `/masters/companies/:id/edit` | `masters/companies/` |
| ports | `/masters/ports` | `.../create` | `.../:id/edit` | `masters/ports/` |
| hs-codes | `/masters/hs-codes` | `.../create` | `.../:id/edit` | `masters/hs-codes/` |
| head-norms | `/masters/head-norms` | `.../create` | `.../:id/edit` | `masters/head-norms/` |
| sion-classes | `/masters/sion-classes` | `.../create` | `.../:id/edit` | `masters/sion-classes/` |
| groups | `/masters/groups` | `.../create` | `.../:id/edit` | `masters/groups/` |
| item-names | `/masters/item-names` | `.../create` | `.../:id/edit` | `masters/item-names/` |
| exchange-rates | `/masters/exchange-rates` | `.../create` | `.../:id/edit` | `masters/exchange-rates/` |

The route param is **not validated**: any string (`/masters/transfer-letters`, `/masters/foo`) mounts MasterList and relies on backend metadata/404 (unverified what the user sees). Entities used elsewhere but not in nav: `transfer-letters`, `notification-numbers`, `purchase-statuses`, `product-descriptions`, `activity-logs` (the last has its own page).

### Total
**57 `<Route>` declarations** (56 path routes + 1 catch-all; 1 is an in-file redirect component, 1 is a `Navigate` root). **78 concrete URL shapes** after expanding masters. **~20 further in-page surfaces** (tabs/modals/drawers, section 4) are not URL routes except `?tab=` on overview and `?tab=`/`?sion=` on planning.

---

## 2. Cross-cutting shell findings (apply to every AdminLayout route)

| Sev | Where | Problem (evidence) | Heuristic |
|---|---|---|---|
| High | `layout/AdminLayout.tsx` footer `QUICK_ACTIONS` | "New License / New Allotment / New BOE / Reports" buttons render for **every** user; no `hasRole`. A viewer clicks -> `/403`. `Reports` -> `/reports/item-pivot` needs REPORT_ROLES. | Error prevention |
| High | `routes/config.js` `reportEntities` | Only 5 report links (License Downloads, Item Pivot, Item Report, Planned, Purchase & Profit). **SION E1/E5/E126/E132, Expiring, Active, Download License are in no nav, palette or link** (grep). URL-only. `/reconciliation-issues` `/reconciliation-issues` also has zero inbound links. | Recognition over recall |
| High | `/license-ledger/download-requests/:requestId` | Links "Data Readiness"/"Resolve Data" to `/license-ledger/package-readiness/:jobId`, which excludes TRADE_VIEWER (LEDGER3). A TRADE_VIEWER sees the link then 403s. | Consistency/error prevention |
| Med | `layout/Sidebar.tsx` (155) | **Dead** (no importer). 5 inline `style=`, hover via `onMouseEnter` style mutation, white-on-`--tb-card-bg`. Delete in redesign. `routes/config.js` `routes[]` (dashboard/licenses/...) is only consumed by Sidebar. | — |
| Med | `components/TopNav.tsx` (381) | Hover-delay menus (150 ms close timer) + `role="menu"` with `Link role="menuitem"`; no arrow-key menu navigation verified; Masters/Reports menus not role-filtered (Masters show to everyone though create needs USER_MANAGER). 46 aria/role hits (good), 5 inline styles. Cmd/Ctrl+K opens palette. | Flexibility, A11y |
| Med | `AdminLayout` | `container-fluid` legacy class; sticky footer `style={{minHeight:44}}` and `TaskFAB bottomOffset={44}` hard-coded coupling; footer duplicates nav as an always-on bar (cost: ~44-90 px viewport on data-dense tables). | Aesthetic/minimalist |
| Med | `ProtectedRoute` | Bare "Loading..." text; redirect `/` -> `/dashboard` lacks `replace`. | Visibility of status |
| Low | `CommandPalette.tsx` (174) | Custom `role="dialog"` wrapper around cmdk; navigation-only (no record search, no actions like "new trade"; no "New Trade" / "New Incentive"). `components/CommandPalette.test.tsx` exists. | Flexibility |
| Low | `TaskFAB` (87)/`TaskDrawer` (772) | Global to all AdminLayout pages; drawer is hand-rolled `role="dialog"`; uses `window.confirm("Delete this task?")`; 5 inline styles. Hidden when page is in an iframe. | Error prevention |
| Low | Global | `window.confirm` still used in 4 places: TaskDrawer (delete task), PlanningEditor (delete plan), TradeForm (create linked trade), AllotmentsTable (copy allotment). `ConfirmDialog`/`useConfirmDialog` exist but are not used there. | Consistency |

---

## 3. Per-module detail

### 3.1 Auth and error pages

**`/login`** — Login.tsx (240). Forms: sign-in (`<form noValidate>`, username+password). API: `POST /auth/login/`. Actions: submit, link to `/forgot-password`, safe-redirect via `location.state.from` or `?redirect=` (`getSafeRedirect`). Tables/dialogs: none. UX: sets `document.title` in effect (duplicates `usePageTitle`); only 2 aria/role hits; 1 inline style; 8 legacy-class hits. P1 (first screen).

**`/forgot-password`** — PasswordReset.tsx (103). `POST /auth/password-reset/`. One form. 0 aria/role hits (no live region for success/error), 7 legacy hits. P2.

**`/401`, `/403`, `*`** — Unauthorized/Forbidden/NotFound, all thin `ErrorScreen` (79 lines) delegates. `/401` has **no inbound path** (nothing redirects to it). 404 is rendered outside AdminLayout (no nav -> dead end except the single CTA). P2.

### 3.2 Dashboard

**`/dashboard`** — Dashboard.tsx (885, 0 inline styles, 8 aria). API: `GET dashboard/`. Components: PageHeader, StatCard(157), AlertCard(108), EmptyState, Skeleton, Recharts BOE trend. Actions: quick-create (`/allotments/create`, `/bill-of-entries/create`), ~12 `navigate()` drill-downs into filtered lists (`/licenses?is_expired=...&license_expiry_date__gte=...`, `/bill-of-entries?is_invoice=all`, `/bill-of-entries/:id/edit`, `/allotments/:id/allocate`, `/licenses?search=`). Role-gated sub-widgets via `hasAnyRole` (lines 179-208). Tables: 4 `<table>`s. UX problems: giant (885) single file; drill-downs are `navigate()` inside `onClick` handlers (check cards are real `<button>`/links — not verified); links encode filters in query strings that MasterList must parse (coupling: `location.search` handling in MasterList lines ~340-406). Priority P0 (landing page for everyone).

### 3.3 Licenses

**`/licenses`** — MasterList.tsx (1763) -> `LicensesTable.tsx` (1441, 1 inline style, 31 aria) + `LedgerTab` (1159) + `BalanceTab` (528, **dead — no importers**). Filters: `AdvancedFilter` (303, 0 aria), `ActiveFilters`, `DateRangeFilter`; defaults from `masterListConfig.getDefaultFilters`. Pagination: DataPagination. API: `GET licenses/` (+ filters), `GET license-actions/:id/ownership-data/`, `POST license-actions/:id/fetch-ownership/`, `GET license-actions/:id/download-ledger/`, `GET licenses/:id/merged-documents/`, `GET licenses/:id/balance-pdf/`, `GET licenses/:id/item-usage/`, `PATCH licenses/:id/`, `PATCH license-items/:id/`, `GET masters/item-names/`, `PATCH licenses/:id/individual-item-cif-override/`, planning via PlanningEditor (`sion-planning-rules/*`, `license-item-plans/*`). Dialogs: LicenseBalanceModal (1059), OwnershipDetailsModal (168), ConfirmDialog (via `useConfirmDialog`), planning panel (LicensePlanningPanel 59/PlanningEditor 1265). Actions: row `Edit` + overflow menu, bulk delete, export (PDF/Excel via `masterApi export/`), card vs table views (EntityCard 254, 5 inline styles). Roles: view LIC_R; write = LICENSE_MANAGER (`ENTITY_WRITE_ROLES` inside MasterList; duplicated outside ProtectedRoute). UX problems: single `MasterList` serves 5 business entities + 8 masters with `entityName` string-switches in ~60 places (apiPath derived in 5 separate branches, lines 470-480, 645-648, 701-706, 723-728); persisted filter state restore (`restoreFilterState`) invisible to user -> "why is this list filtered?" risk; edit-in-modal (LicenseBalanceModal) AND a full page (`/licenses/:id/overview`) both show balance -> two surfaces for the same task. P0.

**`/licenses/create`, `/licenses/:id/edit`** — MasterForm.tsx (1137) + hooks `useMasterFormData` (211), `useMasterFormSubmit` (642), `useMasterFormCalculations` (318) + `NestedFieldArray` (840) + `LicenseParsePanel` (152, PDF parse) + `entitySections.ts` (config). API: `POST/PATCH licenses/`, `POST licenses/parse-pdf/`, `GET masters/sion-classes/:id/`, `GET /license-items/`, `masters/*` lookups (via AsyncSelectField/HybridSelect), `POST import-item-suggestion/`, `GET /masters/product-descriptions/`. Forms: sectioned form (License Identification, Financial, Status Flags, Conditions & Notes) + nested import/export item arrays as tabs (`activeNestedTab`, lines ~983-1034). Dialog: LicenseBalanceModal. Roles: LICENSE_MANAGER. UX problems: sections use `col-md-*` Bootstrap grid classes and `var(--tb-*)` color tokens in config data (entitySections.ts), mixed with Tailwind; nested-array tabs not `role=tab`-verified; no `beforeunload`/dirty-guard in MasterForm (TradeForm has one); long form with no sticky save bar (unverified); validation/ARIA live region exists via AdminLayout `#form-announcements` but wiring not verified. P0.

**`/licenses/:id/overview`** — LicenseOverviewPage (244) + `license-overview/*` (~35 files). Tabs (`?tab=`, default overview, via `useSearchParams`, `TABS` const): `overview` (OverviewTab 245: LicenseMetricsGrid, SionNormCard(126)/InlineNormEditor, QuantityUtilization, CustomsLedgerSection/CustomsLedgerTable(533), FinancialSummary/FinancialLedgerTable(192), FinalReconciliationSection), `boes-allotments` (BoesTab 216 + AllotmentsTab 183), `planning` (PlanningEditor 1265, `canWrite=hasRole("LICENSE_MANAGER")`), `items` (ItemsTab 122), `invoice-ledger` (InvoiceLedgerTab 102). API: `GET licenses/:id/`, `licenses/:id/overview-{summary,items,boes,allotments,invoice-ledger}/`, `PATCH licenses/:id/`, `POST licenses/:id/recalculate/`, `GET/POST licenses/:id/replan-status/`, `GET licenses/:id/balance-pdf/`, `POST licenses/:id/{hide,restore}-boe[-bulk]/`, `GET licenses/:id/documents`-type stored docs, planning rule API. Actions: Auto Plan (LICENSE_MANAGER via PermissionGate), view licence copy / transfer letter(s), download PDF/Excel, hide/restore BOE (bulk), inline norm edit, recalculate. Roles: OVW_R. UX problems: aria/role hits are near zero in tab files (OverviewTab 0, ItemsTab 0, AllotmentsTab 0, InvoiceLedgerTab 0, BoesTab 1); sticky TabsList uses `top-2` over a sticky TopNav (z-order/offset unverified); mutations (hide/restore, recalc) in a read-mostly dashboard for VIEWER roles — gating beyond PermissionGate unverified; `/licenses/:id/balance` redirect has no auth wrapper (harmless, redirect then guarded). P0.

**`/planning`** — LicensePlanningWorkspace.tsx (473) + `planning/*` (AllocationStrategyEditor 402, ExpressionTreeEditor 124, ResidualPolicyEditor 97, SionAsyncItemSelect 145, SplitAllocationPreview 26, ruleFormValidation 186). Tab surfaces: top SION tab strip (`role=tablist`, arrow-key handler, **only first 6 SIONs rendered: `filteredSions.slice(0, 6)`** — others reachable only by search/URL, silent truncation); inner tabs `rules | simulation | versions | audit` via Tabs. State in URL: `?sion=`, `?tab=`, license-number param. API: `GET masters/sion-classes/`, `sion-planning-rules/` CRUD, `.../reorder/`, `.../plan-sion/`, `.../preview-sion/`, `.../preview-scoped/`, `.../save-scoped/`, `.../plan-license/`, `.../import-items/`, `.../:id/allocation-strategy/`. Dialogs: ConfirmDialog (delete rule), rule editor form (inline). Tables: rules list, preview, Versions (**placeholder: 1 synthetic row**), Audit (**placeholder: derived from `modified_on` of 10 rules, columns "Action = Rule configuration"**) — misleading. Roles: LICENSE_MANAGER. UX: giant single-line JSX (long `<TabsContent>` lines), `top-[68px]` hard-coded sticky offset tied to TopNav height; Simulation CTA "Preview impact" correct empty-state. P0.

### 3.4 Allotments

**`/allotments`** — MasterList + AllotmentsTable (195, 0 bp, `window.confirm` on copy) + TradesListView-style EntityCard/DetailTable. Filters: AllotmentFilters (47) + FilterPanel; defaults `{type:"AT", is_boe:"False", is_allotted:"all"}`. API: `GET allotments/`, `POST allotments/:id/copy/`, `GET allotment-actions/:id/generate-pdf/`, `DELETE allotments/:id/`. Dialogs: ConfirmDialog, plus native `window.confirm` (copy). Roles view ALL_R, write ALLOTMENT_MANAGER. P0.

**`/allotments/create`, `/allotments/:id/edit`** — MasterForm (allotment branch; nested items). `AllotmentFormModal.tsx` (524) is **dead code** (no importers) though it duplicates the form (`GET masters/exchange-rates|companies|ports`, `POST/PUT allotments/`). Roles ALLOTMENT_MANAGER. P0.

**`/allotments/:id/allocate`** — AllotmentAction.tsx (1854, the 2nd largest page). API: `GET allotments/:id/`, `GET allotment-actions/:id/allocation-initialization/`, `.../available-licenses/`, `POST .../allocate-items/`, `DELETE .../delete-item/:itemId/`, `GET .../generate-pdf/`, `POST license-actions/:id/fetch-ownership/`, `GET licenses/:id/merged-documents/`, `POST allotments/:id/copy/`, `GET item-report/available-items/`, `GET item-report/planned-item-names/`, `GET masters/notification-numbers/`. Components: HybridSelect, DataPagination, ActiveFilters, EmptyState, ConfirmDialog (modern, replaces confirm), LicensePlanningPanel (planning drawer), TransferLetterForm (inline). Actions: filter available licences, allocate items (per-item qty/CIF), delete allocation, copy allotment, PDF, transfer letter. 35 aria/role hits (best of the big pages), 57 legacy hits, 2 inline styles. UX: allocation is the highest-stakes repetitive task; qty math is in-page (separate `license-balance/allocationMath.ts`); single 1.8k-line component. P0.

### 3.5 Bill of Entry

**`/bill-of-entries`** — MasterList BOE branch (default `{is_invoice:"False"}`). API: `GET bill-of-entries/`, `.../export/` (xlsx), `POST .../:id/update-invoice-no/`, `.../update-product-name/`, `.../bulk-update-product-names/`, `.../:id/resolve-dispute/`, `.../:id/merge/` (`boeApi`). Dialogs: **BoeMergeModal (130, custom backdrop `<div role=dialog>`, not Radix)**, TransferLetterModal (37 -> TransferLetterForm 432, `h-[95vh] w-[95vw]`), ConfirmDialog. Inline-edit of invoice_no for ACCOUNT_ACCESS (`canEditInvoice`). Roles: BOE_R view; BOE_MANAGER write. UX: BoeMergeModal/LinkTradeModal are hand-rolled, z-[1060], no focus trap/restore verified (only `aria-modal`); inline editing via `autoFocus` in DataTable. P0.

**`/bill-of-entries/create`, `/:id/edit`** — MasterForm BOE branch + `BoeParsePanel` (113, PDF parse). API: `POST bill-of-entries/parse-pdf/`, `PATCH bill-of-entries/:id/`, `GET bill-of-entries/fetch-allotment-details/?allotment_id=`, `GET bill-of-entries/` (duplicate check). Roles BOE_MANAGER. P0.

**`/bill-of-entries/:id/generate-transfer-letter`** — BOETransferLetter (93) -> TransferLetterForm (432; 4 inline styles, 1 aria hit, 0 bp). API: `GET bill-of-entries/:id/`, `GET masters/transfer-letters/?search=`, `GET masters/companies/`, `POST /allotment-actions/:id/generate-transfer-letter/` (and trade/BOE variants). Roles: BOE_MANAGER, BOE_VIEWER, TL_GENERATE (note `/bill-of-entries` list also admits ACCOUNT_ACCESS who cannot reach this page). Same form is also a 95vw modal. P1.

### 3.6 Trades

**`/trades`** — MasterList trades branch -> TradesListView (291) (pairs sale/purchase via `groupLinkedTrades`), TradeMetaBadges (27), EntityCard. API: `GET trades/` (ordering `-invoice_date`), `POST trades/:id/link-trade/`, `.../unpair-and-delete/`, `.../:id/generate-bill-of-supply/`, `.../generate-purchase-invoice/`, `POST trades/` (create counterpart). Dialogs: **LinkTradeModal (97, custom div dialog)**, TransferLetterModal, ConfirmDialog. Roles TRD_R / TRADE_MANAGER. UX: pair/single grouping hides sort order from the user; 1 bp hit in 291-line file. P0.

**`/trades/create`, `/trades/:id/edit`** — TradeForm.tsx (1644, 22 inline styles, 36 aria, **78 legacy hits** = the most legacy markup in the app) + TradeConfigCard (99) + tradeFormHelpers. API: `GET/POST/PATCH trades/`, `GET trades/prefill-invoice-number/`, `GET bill-of-entries/:id/`, `GET incentive-licenses/:id/`, `GET masters/companies/:id/`, `GET /license-items/`, `POST trades/:id/:action/`, PDF generation endpoints. Has `beforeunload` guard (only form with one), `window.confirm` for "Create linked sale/purchase". Dialog: TransferLetterModal. P0.

### 3.7 Reconciliation

**`/reconciliation`** — ReconciliationPanel (201) with 8 tabs (`missing-boe`, `missing-invoice`, `duplicate-debits`, `duplicate-boes`, `cif-comparison`, `qty-comparison`, `multi-boe`, `multi-invoice`) -> `pages/reconciliation/*` (MissingBoeTab 111, MissingInvoiceTab 109, DuplicateDebitsTab 88, DuplicateBoesTab 77, ComparisonTab 68, MultiLinkTab 57, ReconciliationAuditLog 135, LinkRecordModal 84). API: `GET reconciliation/summary/`, `POST reconciliation/recalculate/` (async -> polls `item-pivot/task-status/:taskId/`), `POST reconciliation/link/`, `.../note/`, `.../merge-boe/`, `GET reconciliation/audit-log/`. Shared: DataTable (342), StatCard, useConfirmDialog. Roles RECON_RW. UX: 8 tabs in a row (overflow handling `min-w-max` only on the Issues page); MissingBoeTab/MissingInvoiceTab/DuplicateDebitsTab have **0 aria and 0 breakpoint hits**; merge/link are destructive/irreversible -> relies on dialog confirm (verify). P1.

**`/reconciliation-issues`** — ReconciliationIssues (281), read-only duplicate of same 8 tab labels, `min-w-max` TabsList with `aria-label`. API: `GET reconciliation/summary/`. Roles RECON_R (6 roles). **No inbound link anywhere.** UX: two near-identical pages (/reconciliation and /reconciliation-issues) for the same data. P1.

### 3.8 Incentive licenses

**`/incentive-licenses`** (+`/create`, `/:id/edit`) — MasterList + IncentiveLicensesTable (249) + MasterForm (incentive branch). Default filter `sold_status: ""`. API: `masters/incentive-licenses/` list (MasterList apiPath line ~476), `GET incentive-licenses/:id/` (used by TradeForm). Roles INC_R / INCENTIVE_LICENSE_MANAGER. Note: write-role is owned in 2 places (ProtectedRoute and `ENTITY_WRITE_ROLES`). P1.

### 3.9 Ledger

**`/ledger-upload`** — LedgerUpload (633, 36 legacy). `POST upload-ledger/` (multipart batches, field `ledger`), poll `GET ledger-task-status/:task_id/`. Dialog: per-license progress modal (Radix Dialog, max-h-[85vh]). Roles LICENSE_MANAGER, LEDGER_MANAGER. UX: batch upload w/ progress is long-running; progress modal blocks while user may want to navigate (task tracking by TaskFAB not integrated — unverified). P1.

**`/license-ledger`** — LicenseLedger (1078), `licenseLedgerData.ts`, `licenseLedgerFilters.ts`. API: `GET license-ledger/license-wise/?...`, `.../summary/?...`, `.../:id/?license_type=`, `GET license-ledger/export/`, `POST license-ledger/download-package/` (+ `/:jobId/retry/`, `download-package-pdf/`), `GET .../download-package/:jobId/`, `GET .../:id/custom-ledger-pdf/`, `POST license-ledger/download-requests/`. Components: PageHeader, ActiveFilters, DateRangeFilter, AsyncSelectField, EmptyState, StatCard. 61 breakpoint hits (best-covered page). Actions: filter, expand licences, export Excel, create bulk download package, open `/license-ledger/:id`. Roles LEDGER4. P0.

**`/license-ledger/download-requests`**, **`/:requestId`** — two files of **7 and 15 physical lines that contain the whole UI minified onto 1-2 lines** (unreadable/unmaintainable, no a11y roles/`scope`, hand-rolled `<table>` with `<th className="p-3">` without `scope`). API: `GET/POST license-ledger/download-requests/`, `GET .../:id/` (3-s polling while `processing_count>0`), `POST .../:id/retry/`, signed file downloads. Roles LEDGER4. Progress bar `style={{width}}` has no `role="progressbar"`. Download failure -> toast, but `retryDownloadRequest(...).then(refetch)` in detail page has no catch -> silent failure. P1.

**`/license-ledger/package-readiness/:jobId`** — LicenseLedgerPackageReadiness (64) with Tabs (Missing Purchase Documents, Orphan Recovery Candidates, ...), `services/licenseLedgerReadiness.ts` (`POST .../purchase-trades/:id/upload/`, `.../recover-orphan/`, `POST trades/:id/sales-classification-review/`). Roles LEDGER3 (see shell findings). P1.

**`/license-ledger/:licenseId[/:itemId]`** — LicenseLedgerDetail (680). API: `GET license-ledger/:id/`, PDFs. Components StatCard. Optional `:itemId` narrows to an item. 15 bp hits. Roles LEDGER4. P1.

### 3.10 Reports (all REPORT_ROLES, all inside AdminLayout)

| Route | Page (lines) | API | Notes / UX problems | Resp. | Pri |
|---|---|---|---|---|---|
| `/reports/item-pivot` | ItemPivotReport (**1956**, **90 inline styles**, 33 legacy) + ItemPivotFilters (248) + C969EntitlementTable (222) + NormCardGrid (112) | `GET reports/item-pivot/?...`, `GET item-pivot/task-status/:id/`, `POST item-pivot/update-balance/`, `masters/notification-numbers/` | Largest page; async task polling; inline edit; the worst inline-style offender; 6+ `useEffect`s | static: 28 bp | P0 |
| `/reports/item-report` | ItemReport (485) + `itemReport/{ItemReportTable 413 (**49 inline styles**), ItemReportFilters 378, ItemReportTotalsBar 64, hooks}` | `GET reports/item-report/`, `item-report/available-items/`, `PATCH license-items/:id/`, `PATCH licenses/:id/`, notification-numbers | inline edit in a 413-line table, sticky columns; DataPagination | static: 2+7 bp | P0 |
| `/reports/planned-report` | PlannedReport (380) | `GET reports/planned-report/`, `planned-report/available-items/` | Follows item-report pattern; 4 aria | static: 2 bp | P1 |
| `/reports/license-purchase-profit` | LicensePurchaseProfitReport (699) + ItemUtilizationMatrix (188), hooks | `GET reports/license-purchase-profit/?from_date&to_date&norm&license_number&exclude_license_number&exporter_id` | State in URL; 2 tables; StatCard | static: 5 bp | P1 |
| `/reports/download-license` | DownloadLicense (326) | `POST licenses/bulk-balance-excel/` | Toggle chip filters (`aria-pressed`); **orphan route** | static: 3 bp | P1 |
| `/reports/expiring-licenses` | ExpiringLicenses (24) -> LicenseExportPanel (158) | `GET license/reports/expiring-licenses/?format=excel&days=` | Thin; blob download; **orphan route** | static: 1 | P2 |
| `/reports/active-licenses` | ActiveLicenses (25) -> LicenseExportPanel | `GET license/reports/active-licenses/?format=excel&days=` | Same; **orphan route** | static: 1 | P2 |
| `/reports/parle/sion-e1`, `-e5`, `-e126`, `-e132` | SionE1/E5/E126/E132 (10 each) -> SionNormReport (443, 10 inline styles, 1 aria) | `GET` built by `buildSionReportPath` (`reports/...`) | 4 routes = 1 component with a `sionNorm` prop; **orphan routes** (no nav). "Parle" is a hard-coded customer name in the URL | static: 4 bp | P2 |

### 3.11 Admin and account

**`/settings`** — Settings (672; 1 inline style, 17 legacy) + MdsStatusCard (209, `GET mds/status/`). Superuser only. **Duplicates `/admin/users`**: full user CRUD (`GET auth/users/`, `GET auth/users/available-roles/`, `POST/PUT/DELETE auth/users/:id/`) in a Radix Dialog + ConfirmDialog. Two user-management UIs with different role gating (superuser vs USER_MANAGER) and different layouts. Menu label "Users & Roles" (TopNav, palette) -> Settings; "User Management" -> `/admin/users`. P1.

**`/admin/users`** (+`/create`, `/:id/edit`) — UserList (361) + UserForm (293); `api/users.js` (`auth/users/`, `.../reset-password/`, `.../available-roles/`). `useSmoothListFilters`, ROLE badges via `roleConstants`, EmptyState, ActiveFilters. Roles UM. Sidebar-only link `Users` existed (dead Sidebar) — **no TopNav entry for `/admin/users`**; reachable only through Cmd+K ("User Management") — for non-superuser USER_MANAGER users it is effectively hidden (TopNav shows Users & Roles/Settings only to superusers; verify lines ~294-306). P1/P2.

**`/admin/activity-log`** — ActivityLog (471). `GET masters/activity-logs/`. Date range filter, ActiveFilters, EmptyState. Roles UM. P2.

**`/profile`** — Profile (229) + ChangePasswordForm (224, 10 legacy). `GET /auth/me/`, `POST /auth/change-password/`. Any authenticated. P2.

**`/pdf-viewer`** — PDFViewer (107). `GET <url param normalised by pdfApiPath> (blob)`. `?url=`; any authenticated; **outside AdminLayout** (no nav, no way back except browser). Blob URL embedded (iframe/object). P2.

### 3.12 Masters (`/masters/:entity[...]`)

Generic MasterList + MasterForm for the 8 entities above (see expansion table). Roles: list = **any authenticated user**; create/edit = USER_MANAGER; delete/inline write gated by `canWrite = isSuperAdmin() || hasRole('USER_MANAGER')` inside MasterList (second gate). `GenericMasterCards` (114) is the card view. Metadata-driven (`metadata.filter_config`, `search_fields`) so column/field layout comes from the backend — redesign must stay metadata-driven. UX: Masters menu shown to everybody though most users cannot edit; no entity validation; exchange-rates/item-names likely the highest-traffic (`item-names` merge decisions are operator work per project notes). P1.

---

## 4. Modal / drawer / tab-only workflows (no URL of their own)

| Surface | File (lines) | Opened from | API | Dialog tech | Problems |
|---|---|---|---|---|---|
| LicenseBalanceModal | components/LicenseBalanceModal.tsx (1059) | MasterList (licenses), MasterForm | `PATCH licenses/:id/`, `PATCH license-items/:id/` (x3), `GET masters/item-names/` | Radix Dialog | 1 aria hit in 1059 lines, 7 inline styles, 0 bp hits, 33 legacy; duplicates the Overview page and BalanceTab (dead). Biggest modal in the app. P0 |
| AllotmentFormModal | components/AllotmentFormModal.tsx (524) | **nobody (dead)** | `allotments/`, `masters/*` | Radix | Delete in redesign. |
| TransferLetterModal | components/TransferLetterModal.tsx (37) | MasterList (BOE/trade/allotment rows), TradeForm | via TransferLetterForm | Radix `h-[95vh] w-[95vw]` | Full-screen modal wrapping a form that is also a page. P1 |
| OwnershipDetailsModal | components/OwnershipDetailsModal.tsx (168) | MasterList (licenses) | `GET license-actions/:id/ownership-data/` | Radix | 0 aria hits (relies on Dialog). P2 |
| BoeMergeModal | pages/masters/BoeMergeModal.tsx (130) | MasterList (BOE) | `POST bill-of-entries/:id/merge/` | **custom div + `role=dialog`** | No Radix focus trap; backdrop-click behaviour; destructive. P0 |
| LinkTradeModal | pages/masters/LinkTradeModal.tsx (97) | MasterList (trades) | `POST trades/:id/link-trade/` + trades search | **custom div** | Same as above. P1 |
| LinkRecordModal | pages/reconciliation/LinkRecordModal.tsx (84) | Missing BOE / Missing Invoice tabs | `POST reconciliation/link/` | Radix | OK. P2 |
| ConfirmDialog | components/ConfirmDialog.tsx (197, 2 inline styles) | Settings, AllotmentAction, Planning, ExpressionTreeEditor, MasterList, ReconciliationPanel | — | Radix | The target pattern; 4 call sites still use `window.confirm`. |
| TaskFAB + TaskDrawer | components/TaskFAB.tsx (87) / TaskDrawer.tsx (772) | AdminLayout (all pages, not in iframe) | `tasks/` CRUD, `tasks/:id/{complete,reject,reopen,remarks}/`, `tasks/assignable-users/` | custom `role="dialog"` | 772-line custom drawer; 5 inline styles; 0 bp hits; `window.confirm` delete. P1 |
| CommandPalette | components/CommandPalette.tsx (174) | TopNav button, Cmd/Ctrl+K | none (static route list + REPORT_ROLES) | custom + cmdk | Nav-only. P2 |
| LicensePlanningPanel | components/planning/LicensePlanningPanel.tsx (59) -> PlanningEditor (1265) | MasterList (licenses), AllotmentAction, ItemPivotReport | `sion-planning-rules/*`, `license-item-plans/*` | panel/dialog (near-full viewport) | `window.confirm` on delete plan. P0 |
| Overview tabs | overview / boes-allotments / planning / items / invoice-ledger | `/licenses/:id/overview?tab=` | see 3.3 | Radix Tabs | tab files lack aria; hidden until active (lazy by `isActive`). |
| Planning workspace tabs | SION tablist (first 6 only) + rules / simulation / versions / audit | `/planning?sion=&tab=` | see 3.3 | custom tablist + Radix Tabs | Truncation to 6; placeholder tabs. |
| Reconciliation tabs | 8 tabs on `/reconciliation`; same 8 on `/reconciliation-issues` | — | see 3.7 | Radix Tabs | Duplicate pages. |
| Package-readiness tabs | missing / orphans / ... | `/license-ledger/package-readiness/:jobId` | see 3.9 | Radix Tabs | — |
| MasterForm nested-item tabs | NestedFieldArray (840) | MasterForm (licenses import/export items, BOE items, allotment items) | `import-item-suggestion/`, `masters/product-descriptions/` | custom tab buttons (`activeNestedTab`) | 840-line; inline edit rows. |
| Ledger upload progress | LedgerUpload (inline Dialog, 633 file) | `/ledger-upload` | `ledger-task-status/:id/` | Radix | Blocking. |
| Settings user dialog | Settings (inline Dialog) | `/settings` | `auth/users/` | Radix | Duplicate of UserForm. |
| TopNav mobile drawer | TopNav (`role="dialog"` mobile nav layer) | hamburger | none | custom | Focus return handled (`mobileTriggerRef`). |

---

## 5. Existing UX problems — ranked (concrete, code-evidenced)

| Sev | Problem | Where | Fix direction |
|---|---|---|---|
| High | God components: ItemPivotReport 1956, AllotmentAction 1854, MasterList 1763, TradeForm 1644, LicensesTable 1441, PlanningEditor 1265, LedgerTab 1159, MasterForm 1137, LicenseLedger 1078, LicenseBalanceModal 1059 | see Section 7 | Redesign by composing new primitives, not by restyling in place |
| High | Footer quick-actions and nav items shown regardless of role -> guaranteed `/403` for viewers | AdminLayout, TopNav Masters, `/license-ledger/download-requests/:id` links | Role-filter every entry point from one source of truth (`authorizationRoles`) |
| High | Role rules duplicated in 4 places (AppRoutes, TopNav `NAV_GROUPS`, CommandPalette, MasterList `ENTITY_WRITE_ROLES`) | — | Single route/role manifest |
| High | 8+ routes unreachable from navigation (SION x4, expiring, active, download-license, reconciliation-issues) | `config.js` | Reports hub / complete nav |
| Med | `window.confirm` in 4 flows; custom non-Radix dialogs (BoeMergeModal, LinkTradeModal, TaskDrawer) with unverified focus trap | see section 4 | One ConfirmDialog + one Dialog/Sheet primitive |
| Med | Inline styles: ItemPivotReport 90, ItemReportTable 49, TradeForm 22, SionNormReport 10, LicenseBalanceModal 7 | — | Tokens + Tailwind |
| Med | Two user-management UIs; two reconciliation pages; modal + page both for license balance | — | Consolidate |
| Med | Planning "Versions"/"Audit Log" tabs show fabricated/derived placeholder rows | LicensePlanningWorkspace 377-378 | Hide until real data or label "preview" |
| Med | Silent truncation of SION tabs to 6 | LicensePlanningWorkspace 282 | Overflow menu / select |
| Med | Minified 1-line pages with no `scope`, no progressbar role, un-caught retry | LicenseDownloadRequests(+Detail) | Rewrite with shared Table |
| Med | Filters auto-restored from storage (`restoreFilterState`) with no visible "filters active" reset in all lists | MasterList ~385 | Persistent active-filter bar (ActiveFilters exists) |
| Low | `ProtectedRoute` "Loading..." plain text; `/` redirect w/o `replace`; `/pdf-viewer` outside layout | — | Skeleton, replace, layout |
| Low | Dead code: Sidebar (155), AllotmentFormModal (524), BalanceTab (528), FormField (203), DataFilter (68), Timeline (48), `ServerError` page, `routes/config.js` `routes[]` | — | Delete before redesign to shrink blast radius |

### A11y issues (AA gate)
- Custom modals/drawers (BoeMergeModal, LinkTradeModal, TaskDrawer, CommandPalette, mobile nav) declare `role="dialog"`/`aria-modal` but are not Radix: focus trap, Escape, scroll-lock and focus-return are **unverified** except mobile nav (focus return coded).
- Zero aria/role hits: AdvancedFilter (303), C969EntitlementTable, OverviewTab, ItemsTab, AllotmentsTab, InvoiceLedgerTab, MissingBoe/Invoice/DuplicateDebits tabs, PasswordReset, StatCard, OwnershipDetailsModal.
- Progress bars drawn as `<div style={{width}}>` without `role="progressbar"` (download request detail).
- Clickable `<div onClick>` without role: 3 grep hits outside overlays (backdrop divs in BoeMergeModal/LinkTradeModal are intentional backdrops but lack keyboard equivalents).
- Tables: `DataTable` has region+`tabIndex=0` (good) but hand-rolled tables in download requests/planning tabs lack `scope="col"` (the ui-modernization log claimed `scope` fixes elsewhere).
- Hover-open nav menus (TopNav) with delayed close — keyboard/touch parity unverified.
- Colour contrast, reduced-motion (`PageTransition`, `page-enter`), focus-visible ring: not audited.

---

## 6. Counts

- **`<Route>` declarations: 57** (4 public auth/error, 1 catch-all, 3 outside AdminLayout: `/`, `/licenses/:id/balance`, `/pdf-viewer`, and 49 inside AdminLayout; reports are 11 declarations generated from `REPORT_ROUTES`).
- **Concrete URLs: 78** (57 - 3 masters patterns + 24 entity URLs).
- **Layouts:** 49 inside `AdminLayout`; 5 outside (`/login`, `/forgot-password`, `/401`, `/403`, `*`) + `/pdf-viewer` (protected, no layout) + `/` and `/licenses/:id/balance` redirects.
- **Distinct role rule sets:** about 19 (see role legend), plus public and any-authenticated.
- **Modal/drawer/tab surfaces catalogued: 21** (section 4).

---

## 7. Shared components — blast radius (importers counted by static import scan of non-test files; lazy/dynamic imports counted separately)

| Component | Lines | Serves routes (via) | Importers |
|---|---|---|---|
| **MasterList** `pages/masters/MasterList.tsx` | 1763 | `/licenses`, `/allotments`, `/bill-of-entries`, `/trades`, `/incentive-licenses`, `/masters/:entity` x8 = **12 route patterns / 5 business lists + 8 master lists** | 5 route declarations in AppRoutes (lazy) |
| `masters/tables/LicensesTable` | 1441 | `/licenses` | MasterList |
| `masters/tables/LedgerTab` | 1159 | `/licenses` (row expansion) | LicensesTable |
| `masters/tables/IncentiveLicensesTable` / `AllotmentsTable` / `GenericMasterCards` / `TradesListView` | 249 / 195 / 114 / 291 | `/incentive-licenses`, `/allotments`, `/masters/*`, `/trades` | MasterList |
| **MasterForm** `pages/masters/MasterForm.tsx` (+3 hooks 642/318/211, entitySections 133, parse panels 152/113) | 1137 | `/licenses/create|:id/edit`, `/allotments/create|:id/edit`, `/bill-of-entries/create|:id/edit`, `/incentive-licenses/create|:id/edit`, `/masters/:entity/create|:id/edit` = **10 route patterns, 20 concrete+8 entity** | 5 route declarations (lazy) |
| `masters/NestedFieldArray` | 840 | all MasterForm routes with line items | MasterForm |
| **DataTable** `components/DataTable.tsx` | 342 | reconciliation x2 pages (7 tabs/files), MasterList generic masters | 8 files |
| DataPagination | 126 | MasterList, ItemReport, AllotmentAction | 3 |
| **PageHeader** | 64 | most pages | 22 |
| EmptyState | 61 | Settings, Dashboard, LicenseLedger, AllotmentAction, ActivityLog, UserList | 6 |
| ConfirmDialog (+`useConfirmDialog`) | 197 | Settings, Allotment allocate, Planning, MasterList, Reconciliation | 5 + hook 2 |
| ActiveFilters | 179 | 10 pages (ledger, allotment, users, activity, planning, masters, reports) | 13 |
| AdvancedFilter | 303 | MasterList only | 1 |
| DateRangeFilter | 108 | ledger, allotment, activity log, pivot, item report | 6 |
| FilterPanel | `components/filters/FilterPanel.tsx` | AdvancedFilter, AllotmentFilters | 2 |
| AsyncSelectField / HybridSelect / DebouncedAsyncSelect | 426 / 145 / 213 | forms + report filters: TradeForm, MasterForm, AllotmentAction, ledger, item/pivot/profit reports, overview header | 7 / 6 / 2 |
| StatCard (`components/`) | 157 | Dashboard, Reconciliation x2, LicenseLedgerDetail, LicensePurchaseProfit, overview metrics | 6 |
| EntityCard + DetailTable (`components/primitives`) | 254 / — | trades, allotments, MasterList cards | 3 |
| **TopNav** | 381 | every AdminLayout route (49) | 1 (AdminLayout) |
| **AdminLayout** | 90 | 49 routes | AppRoutes |
| CommandPalette | 174 | every AdminLayout route (Cmd+K) | lazy from TopNav |
| TaskFAB / TaskDrawer | 87 / 772 | every AdminLayout route | AdminLayout / lazy |
| LicenseBalanceModal | 1059 | `/licenses`, `/licenses/create|:id/edit` | 2 |
| TransferLetterModal -> TransferLetterForm | 37 -> 432 | `/bill-of-entries`, `/trades`, `/allotments/:id/allocate`, transfer-letter pages | 2 / 3 |
| OwnershipDetailsModal | 168 | `/licenses` | 1 |
| PlanningEditor (+LicensePlanningPanel 59) | 1265 | `/licenses/:id/overview?tab=planning`, `/licenses` (row), `/allotments/:id/allocate`, `/reports/item-pivot` | 4 / 3 |
| LicenseExportPanel | 158 | `/reports/expiring-licenses`, `/reports/active-licenses` | 2 |
| SionNormReport | 443 | 4 SION report routes | 4 |
| ErrorScreen | 79 | `/401`, `/403`, `*`, (`ServerError` unrouted) | 4 |
| `components/ui/*` (shadcn primitives: button, card, dialog, dropdown-menu, input, select, tabs, tooltip, badge, checkbox, switch, skeleton, alert, label, separator, sonner, textarea) | 17 files | everything | n/a |
| Dead (delete first) | Sidebar 155, AllotmentFormModal 524, BalanceTab 528, FormField 203, DataFilter 68, Timeline 48 | none | 0 |

Redesign order implied by blast radius: (1) `ui/*` tokens + AdminLayout/TopNav (49 routes), (2) MasterList (12 patterns) + MasterForm (10 patterns), (3) PageHeader/DataTable/ConfirmDialog/filters, (4) the three 1.6-1.9k page components, (5) thin wrappers.

---

## 8. Not verified

- No page was rendered; responsive status is grep-based only. Visual layout at 360/768/1024/1440 px, contrast, reduced-motion, focus order and screen-reader output need manual/Playwright checks.
- Role gating of in-page actions (Dashboard widgets, Overview mutations, report inline edits, MasterList row actions) not exhaustively traced; only top-level ProtectedRoute lists and obvious `hasRole` sites were read.
- Exact endpoints for some components (SionNormReport's `buildSionReportPath`, report hooks, PlanningEditor/LicensePlanningPanel internals, TaskDrawer, MasterForm nested lookups) were extracted by grep, not read end to end.
- Behaviour of `/masters/<unknown-entity>`, and whether GlobalErrorBoundary renders `ServerError`, unverified.
- Whether `/admin/users` is surfaced in TopNav for non-superuser USER_MANAGER users (TopNav lines ~290-310 only skimmed).

## 9. Prior doc (`docs/ui-modernization/ROUTES.md`) — stale vs code

- Marks nearly everything FROZEN; contains **no rows** for: `/planning`, `/licenses/:id/overview`, `/licenses/:id/balance`, `/reconciliation`, `/reconciliation-issues`, `/license-ledger/download-requests[/:id]`, `/license-ledger/package-readiness/:jobId`, `/reports/planned-report`, `/reports/license-purchase-profit`.
- Lists `/license-ledger/:id/:companyId?`; actual is `/license-ledger/:licenseId/:itemId` and `/license-ledger/:licenseId`.
- States MasterForm = 1954 lines; actual 1137 (hooks extracted).
- "FROZEN/modernized" does not match code: TradeForm still has 22 inline styles/78 legacy hits, ItemPivotReport 90 inline styles, Sidebar/AllotmentFormModal/BalanceTab are dead but unreported.
