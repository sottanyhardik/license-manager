# Sitemap route inventory (Part 17 §5)

Generated 2026-12-31 from `frontend/src/routes/AppRoutes.tsx`, `routes/config.js`, `routes/authorizationRoles.ts`,
`components/AppHeader.tsx`. Nothing here was run in a browser; QA column = "untested" unless stated.

## 1. Navigation today
There is **no sidebar**. Navigation is the top bar `AppHeader` (desktop menus + mobile drawer) and `CommandPalette` (⌘K).

| Menu | Entries (role gate) |
|---|---|
| Dashboard | `/dashboard` |
| Licenses | `/licenses` (LICENSE_ROLES), `/planning` (LICENSE_MANAGER), `/incentive-licenses`, `/license-ledger` (LEDGER_ROLES), `/ledger-upload` (LEDGER_UPLOAD_ROLES) |
| Operations | `/allotments`, `/bill-of-entries`, `/trades`, `/reconciliation` (RECON_WRITE), `/reconciliation-issues` (RECON_READ) |
| Reports | `/reports` + `reportEntities` in config.js (downloads, item-pivot, item-report, planned-report, purchase-profit) |
| Masters | `masterEntities` in config.js (8 entities) |
| User menu | `/profile`, `/admin/activity-log`, `/admin/users` |

Update: commit c734b942 (after this inventory was first drafted from a partial read) already introduced `components/workspace/WorkspaceShell` and per-module workspaces for Trades, BOE, Allotments, Incentive, Masters, Admin and Reconciliation; re-verify the route table below against it. Sidebar now comes from `routes/navConfig.ts` (commit b043b07f), not the AppHeader menus.

Note: `routes/config.js` `routes[]` is a second, older nav list (7 entries, all `protected:false`) — confirm whether it is still consumed before relying on it.

## 2. Frontend routes (all registered in AppRoutes.tsx)
| Route | Component | Guard |
|---|---|---|
| `/login`, `/forgot-password`, `/401`, `/403`, `*` | Login, PasswordReset, Unauthorized, Forbidden, NotFound | public |
| `/`, `/dashboard` | Dashboard | auth |
| `/licenses`, `/licenses/create`, `/licenses/:id/edit` | MasterList / MasterForm (licenses entity) | LICENSE_ROLES |
| `/licenses/:id/overview` | LicenseOverviewPage (tabs: overview, boes-allotments, planning, items, invoice-ledger, **ledger** (new, LEDGER_ROLES)) | LICENSE_OVERVIEW_ROLES |
| `/licenses/:id/balance` | redirect → overview | – |
| `/planning` | LicensePlanningWorkspace | LICENSE_MANAGER |
| `/allotments/*`, `/allotments/:id/allocate` | AllotmentsRoute, AllotmentAction | ALLOTMENT_ROLES |
| `/bill-of-entries`, `/create`, `/:id/edit`, `/:id/generate-transfer-letter` | MasterList, MasterForm, BOETransferLetter | BOE_ROLES / BOE_DOCUMENT_ROLES |
| `/trades`, `/create`, `/:id/edit` | MasterList, TradeForm | TRADE_ROLES |
| `/incentive-licenses`, `/create`, `/:id/edit` | MasterList, MasterForm | INCENTIVE_LICENSE_ROLES |
| `/reconciliation`, `/reconciliation-issues` | ReconciliationWorkspace (WorkspaceShell; tabs "Work queues" = ReconciliationPanel, "Issues (read-only)" = ReconciliationIssues; audit log inside the panel). Both URLs are real routes that preselect the tab (commit c734b942) | RECON_WRITE / RECON_READ |
| `/ledger-upload` | LedgerUpload | LEDGER_UPLOAD_ROLES |
| `/license-ledger/*` | LicenseLedgerWorkspace (list + drawer; `/:id[/:company]` now redirects to overview Ledger tab for users with LEDGER_ROLES + LICENSE_OVERVIEW_ROLES) | LEDGER_ROLES |
| `/license-ledger/download-requests[/:requestId]`, `/package-readiness/:jobId` | LicenseDownloadRequests(+Detail), LicenseLedgerPackageReadiness | LEDGER_ROLES / LEDGER_MANAGE_ROLES |
| `/reports` | ReportsHub | REPORT_ROLES |
| `/reports/parle/sion-e1,e5,e126,e132`, `/reports/expiring-licenses`, `/active-licenses`, `/download-license`, `/item-pivot`, `/item-report`, `/planned-report`, `/license-purchase-profit` | SionE1…LicensePurchaseProfitReport | REPORT_ROLES |
| `/masters/:entity[/create, /:id/edit]` | MasterList / MasterForm | per-entity (see AppRoutes) |
| `/admin/users/*`, `/admin/activity-log` | UserList, ActivityLog | USER_ADMIN_ROLES |
| `/settings` | redirect → `/admin/users` | – |
| `/profile`, `/pdf-viewer` | Profile, PDFViewer | auth |

## 3. Target sitemap → reality
Status key: **Existing** · **Partial** (exists inside another screen) · **Missing** (no route and no API found) · **Out of scope** (owner decision).

| Module | Target page | Existing route / component | Status | Migration |
|---|---|---|---|---|
| 01 Dashboard | KPIs, activity, summary | `/dashboard` Dashboard | Existing | keep |
| 02 Licenses | Register | `/licenses` | Existing | keep |
| | Details & Ledger | `/licenses/:id/overview` (+Ledger tab) | Existing (done this session) | keep |
| | Allotment | overview "BOEs & Allotments" tab; `/allotments` | Partial | split tab later |
| | Debits / BOE | overview BOEs tab | Partial | – |
| | Balance | `/:id/balance` redirect → overview | Duplicate (redirect) | keep alias |
| | Transfers | `license-actions/bulk-update-license-transfer`, transfer letters | Partial | locate UI |
| | Expiry & Renewal | `/reports/expiring-licenses` | Partial | link from workspace |
| | Documents | overview header doc actions | Partial | Documents tab |
| | Audit | none per licence | Missing | `/masters/activity-logs/` exists globally |
| 03 Imports | BOE register/details | `/bill-of-entries[/…]` | Existing | – |
| | Import transactions / item-wise | none distinct | Missing/Partial | overview Items tab per licence |
| | CIF reconciliation | ReconciliationPanel ComparisonTab (`cif-comparison/`) | Partial | move under Reconciliation |
| 04 Exports | Shipping bills, FOB, export docs | no route, no API (only a `shipping_bill_fileuploaddetails` field name) | **Out of scope** (owner: no shipping-bill scope) | drop module |
| | Export invoices / transactions | `/trades` (sale side) | Partial | – |
| 05 Planning | Planning workspace | `/planning` | Existing | – |
| | SION rules / rule priority | `sion-planning-rules/` API; UI location not yet verified | Partial | verify |
| | Item mapping, unified mapping, exceptions | `masters/item-names`; no exceptions UI found | Partial/Missing | verify |
| 06 Reports | Item Pivot, Item Report, Planned, Purchase-Profit, Active/Expiring, SION E1/E5/E126/E132 | `/reports/*` | Existing | unify in Reporting Workspace |
| | Custom builder | none (pivot-category-rules is rule config, not a builder) | Missing | propose only |
| 07 Reconciliation | BOE, Invoice, duplicates, missing records | `/reconciliation` tabs: MissingBoe, MissingInvoice, DuplicateDebits, DuplicateBoes, Comparison, MultiLink | Existing | merge with `/reconciliation-issues` |
| | Audit trail | `reconciliation/audit-log/` API | Existing API; UI unverified | verify |
| | DGFT reconciliation | none | Missing | – |
| 08 DGFT Intelligence | UDIN registry/search/fetch/bulk, notifications | only "UDIN" text in `license/parsers/dfia_pdf.py`; no model/route/API | **Missing** | proposal only; needs product decision |
| | PDF intelligence | `licenses/parse-pdf/`, `bill-of-entries/parse-pdf/` (used by forms) | Partial | – |
| 09 Masters | Item master, HSN, SION, companies, currency, units | `/masters/:entity` (companies, ports, hs-codes, head-norms, sion-classes, groups, item-names, exchange-rates) | Existing; Units of Measurement missing | – |
| 10 Admin | Users | `/admin/users` | Existing | – |
| | Activity logs | `/admin/activity-log` | Existing | – |
| | Roles & permissions, company settings, system config, jobs, integrations, backup | none as UI (roles are fixed group names in `authorizationRoles.ts`; `tasks/` is a user-task tracker, not background jobs; `sync/`, `mds/status`, `throttle-*` are APIs only) | Missing | proposal only |
