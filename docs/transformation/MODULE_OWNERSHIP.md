# MODULE_OWNERSHIP
Rule: an agent edits ONLY files it owns. Shared files have one owner; others request changes via the owner (write a request in EXECUTION_TRACKER.md).

| Agent | Owns | Worktree branch |
|---|---|---|
| 01 Architect (main session) | routing glue, integration, migrations coordination, merges | feature/fix-to-production |
| 02 Design System | `frontend/src/App.tsx`, `routes/*`, `layout/*`, `styles/*`, `components/ui/*`, `theme/*`, DESIGN.md | wt/design-system |
| 03 Auth | `pages/Login.tsx`, `pages/auth/*`, `pages/Profile*`, `pages/errors/*` | wt/auth |
| 04 Dashboard | `pages/Dashboard*`, `dashboardContract.ts` | wt/dashboard |
| 05 License | `pages/licenses/*`, `license-overview/*`, `license-balance/*`, `LicenseLedger*`, `LedgerUpload*`, `incentive/*`, `License*` | wt/license |
| 06 BOE | `pages/boe/*`, `BOETransferLetter.tsx`, `PDFViewer*` | wt/boe |
| 07 Allotment | `pages/allotments/*`, `allotmentAction/*`, `Allotment*` | wt/allotment |
| 08 Trade | `pages/trades/*`, `Trade*` | wt/trade |
| 09 Planning | `pages/planning/*` | wt/planning |
| 10 Reports/Pivot | `pages/reports/*` | wt/reports |
| 11 Remaining | `pages/reconciliation/*`, `ReconciliationIssues.tsx`, `pages/masters/*`, `pages/settings/*`, `pages/admin/*` | wt/remaining |
| 12 Playwright | `tests/e2e/*`, Playwright config | wt/e2e |
| 13 QA | read-only; writes `REGRESSION_LOG.md` | — |
| 14 Integration/Perf | bundle config (`vite.config.js`), backend query perf (no logic change) | wt/perf |

Frozen (no agent edits): backend calculation/planner/ledger/CIF code (see /FREEZE.md), migrations, existing business rules.
Agent branches are temporary worktrees merged only into `feature/fix-to-production`; no other branch is touched.
