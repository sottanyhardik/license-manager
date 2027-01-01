# ROUTE_INVENTORY
Source: `frontend/src/routes/AppRoutes.tsx` (32 distinct path declarations, 2027-01-01). Deeper per-route detail: `docs/ui-ux/ROUTE-INVENTORY.md`, `docs/ui-modernization/ROUTES.md`.

| Path | Owner agent |
|---|---|
| /login, /forgot-password, /401, /403, /profile | 03 Auth |
| /, /dashboard | 04 Dashboard |
| /licenses/*, /licenses/:id/overview, /licenses/:id/balance, /license-ledger/*, /license-ledger/download-requests(/:requestId), /license-ledger/package-readiness/:jobId, /ledger-upload, /incentive-licenses/* | 05 License |
| /bill-of-entries/*, /bill-of-entries/:id/generate-transfer-letter, /pdf-viewer | 06 BOE |
| /allotments/*, /allotments/:id/allocate | 07 Allotment |
| /trades/* | 08 Trade |
| /planning | 09 Planning |
| /reports, /reports/item-pivot/rules | 10 Reporting/Pivot |
| /reconciliation, /reconciliation-issues, /masters/:entity/*, /settings, /admin/users/*, /admin/activity-log | 11 Remaining |
| * (404) | 02 Design System |

Every route unassigned = 0. Sub-routes under `/x/*` are enumerated by the owner in its module report.
