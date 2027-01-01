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

## 2. Frontend routes — re-audited 2027-01-01 against `AppRoutes.tsx` at HEAD (after c734b942)
Workspace kinds: **Shell** = `WorkspaceShell` (header + tabs; only Reconciliation, Users, Activity log use it today).
**Drawer** = list + create/edit/view in a `RecordDrawer`/`Sheet`, URL-driven via `useWorkspaceRoute` (no tabs).
**Page** = standalone screen.

| Route | Component | Kind | Guard |
|---|---|---|---|
| `/login`, `/forgot-password`, `/401`, `/403`, `*` | Login, PasswordReset, Unauthorized, Forbidden, NotFound | Page | public |
| `/`, `/dashboard` | Dashboard | Page | auth |
| `/licenses/*` | LicensesWorkspace: list + create/edit drawer (`/licenses/create`, `/:id/edit`); bare `/licenses/:id` → overview | Drawer | LICENSE_ROLES; create/edit LICENSE_MANAGER (else /403) |
| `/licenses/:id/overview` | LicenseOverviewPage, tabs overview · boes-allotments · planning · items · invoice-ledger · ledger (LEDGER_ROLES) | Page with tabs | LICENSE_OVERVIEW_ROLES |
| `/licenses/:id/balance` | redirect → overview | – | – |
| `/planning` | LicensePlanningWorkspace, tabs rules · simulation · versions · audit | Page with tabs | LICENSE_MANAGER |
| `/reports/item-pivot/rules` | PivotRulesPage (new since first inventory) | Page | LICENSE_MANAGER |
| `/allotments/*`, `/allotments/:id/allocate` | AllotmentsWorkspace; AllotmentAction | Drawer; Page | ALLOTMENT_ROLES; ALLOTMENT_MANAGER |
| `/bill-of-entries/*` | BoeWorkspace (create/edit drawer) | Drawer | BOE_ROLES |
| `/bill-of-entries/:id/generate-transfer-letter` | BOETransferLetter | Page | BOE_DOCUMENT_ROLES |
| `/trades/*` | TradesWorkspace (writers only for create/edit; view drawer) | Drawer | TRADE_ROLES |
| `/incentive-licenses/*` | IncentiveWorkspace | Drawer | INCENTIVE_LICENSE_ROLES (writes inside) |
| `/reconciliation`, `/reconciliation-issues` | ReconciliationWorkspace: tabs Work queues · Issues (read-only); audit log inside the queues panel | **Shell** | RECON_WRITE / RECON_READ |
| `/ledger-upload` | LedgerUpload | Page | LEDGER_UPLOAD_ROLES |
| `/license-ledger/*` | LicenseLedgerWorkspace (list + drawer; `/:id[/:company]` redirects to overview Ledger tab when the user holds LEDGER_ROLES + LICENSE_OVERVIEW_ROLES) | Drawer (+redirect) | LEDGER_ROLES |
| `/license-ledger/download-requests[/:requestId]`, `/package-readiness/:jobId` | LicenseDownloadRequests(+Detail), LicenseLedgerPackageReadiness | Page | LEDGER_ROLES / LEDGER_MANAGE_ROLES |
| `/reports` | ReportsHub | Page | REPORT_ROLES |
| `/reports/parle/sion-e1,e5,e126,e132`, `/reports/expiring-licenses`, `/active-licenses`, `/download-license`, `/item-pivot`, `/item-report`, `/planned-report`, `/license-purchase-profit` | SionE1…LicensePurchaseProfitReport | Page each | REPORT_ROLES |
| `/masters/:entity/*` | MasterWorkspace (list + drawer) | Drawer | MASTER_READ_ROLES (`routes/masterRoles.ts`; was "any user") |
| `/admin/users/*`, `/admin/activity-log` | UserList (+drawer), ActivityLog, tabs via `adminTabs.ts` (Users · Activity log) | **Shell** | USER_ADMIN_ROLES |
| `/settings` | redirect → `/admin/users` | – | – |
| `/profile`, `/pdf-viewer` | Profile, PDFViewer | Page | auth |

### What changed vs the first inventory
- `/bill-of-entries`, `/trades`, `/incentive-licenses`, `/allotments`, `/masters/:entity` are now splat routes to Drawer workspaces; create/edit are drawer states, so the separate `/…/create` and `/…/:id/edit` routes for those no longer exist (URLs still resolve inside the splat). Licenses joined them later (LicensesWorkspace).
- Masters list is now gated (MASTER_READ_ROLES); BOE write actions gated on BOE_MANAGER (a6124654).
- Tabbed Shell is adopted by 3 screens only; the others have no tabs, so the target "workspace tabs" (Import, Reporting, Master Data Centre) are still not realised.
- Design doc for all of this: `workspace-architecture.md` (written by another session, design-only at the time).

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
| 03 Imports | BOE register/details | `/bill-of-entries/*` BoeWorkspace (drawer) | Existing | tabs (Overview / Documents) not built |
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
