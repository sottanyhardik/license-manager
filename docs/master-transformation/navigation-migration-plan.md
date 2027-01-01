# Navigation migration plan (Part 17 §6, §2)

## Principles
Keep every existing URL working (redirect/alias), preserve role gates from `authorizationRoles.ts`, change one
workspace per PR, run frontend + relevant backend tests and browser check before the next.

## Done
| Step | Result |
|---|---|
| Sidebar regroup | `navConfig.ts` + `AppSidebar` (b043b07f) |
| Licence workspace Ledger tab | `/licenses/:id/overview?tab=ledger[&company=]`; `/license-ledger/:id[/:company]` redirects there for users with LEDGER_ROLES + LICENSE_OVERVIEW_ROLES, else drawer kept (commit 5fa55a1b) |

## Proposed order (each = one reviewed change)
1. **Sidebar/IA regroup** — replace top-bar menus with the 10-group sidebar using existing routes only; groups with no
   routes (Exports, DGFT Intelligence) are **not shown**. Single nav config shared by AppHeader/CommandPalette/mobile;
   delete the stale `routes/config.js` `routes[]` once confirmed unused. Role filtering via existing `hasAnyRole`.
2. **Breadcrumbs** — PageHeader already takes `breadcrumbs`; audit pages missing them.
3. **Licence workspace** (Licenses create/edit are still full pages; only the overview has tabs) — add Documents and Audit tabs only if backed by existing data (documents: header doc
   actions; audit: `masters/activity-logs/` filtered by licence — verify filter exists).
4. **Reconciliation Centre** — DONE: already one workspace with tabs (c734b942); sidebar now shows a single entry (read-only users land on the Issues tab).
5. **Reporting Workspace** (still open: 11 report pages, each its own route/heavy component; workspace-architecture.md advises shell header only, not one merged component) — one `/reports` shell with tabs for Item Pivot, Item Report, Planned, Purchase-Profit;
   keep `/reports/*` as aliases (they are deep-linked from nav and tests).
6. **Imports workspace** — BoeWorkspace exists as list + drawer; remaining = tabs (Register, Documents/transfer letter). CIF comparison stays in Reconciliation (no new APIs).
7. **Masters centre** — MasterWorkspace (entity list + drawer) exists; remaining = entity switcher as tabs. Units of Measurement only if owner wants a new master.
8. **Admin** — Users + Activity log tabs DONE (WorkspaceShell, `adminTabs.ts`); roles/settings/jobs/backup are new product work, needs owner decision.

## Needs owner decision before any work
- Exports module (conflicts with "no shipping bill scope").
- DGFT Intelligence/UDIN (no existing backend; new feature set).
- Roles & permissions editor, system config, background jobs, backup UI, custom report builder, DGFT reconciliation.

## Risks
- Role mismatches between guards (e.g. LEDGER_MANAGER lacks overview access) — new links must use the intersection.
- Many tests and the e2e screenshot specs assert current URLs; keep aliases until they are updated.
- Per-view backend permission classes are unaudited; a UI tab must not widen access.

## QA status
No browser QA executed for this plan. Existing registers: `browser-qa-register.md`, `defect-register.md`.
