# Workflow Inventory

Derived from ROUTE-INVENTORY.md (§3-§4); each is a daily business flow that must keep working through the redesign. "Test" = what proves it after changes. Existing automated coverage is partial and unverified in this pass.

| # | Workflow | Steps today | Roles | Surfaces | Pain | Test (to write/run) |
|---|---|---|---|---|---|---|
| W1 | Register a licence | `/licenses` > Create > MasterForm (import/export item tabs, parse panels) > save | LICENSE_MANAGER | MasterForm, NestedFieldArray | 840-line nested form; no unsaved warning | create + validation error + save |
| W2 | Check/adjust licence balance | list row > LicenseBalanceModal or overview > balance tab | LICENSE_MANAGER/VIEWER | modal and page duplicate each other | two UIs | balance patch contract |
| W3 | Auto-plan / SION rules | `/planning`, or PlanningEditor from row, allocate, pivot | LICENSE_MANAGER | workbench, `window.confirm` delete | tab truncation at 6; placeholder tabs | rule save, plan delete |
| W4 | Allot items to a licence | `/allotments` > create > `/:id/allocate` | ALLOTMENT_MANAGER | 1854-line AllotmentAction | long single page | allocate, copy allotment |
| W5 | Record Bill of Entry | `/bill-of-entries` > create > edit; merge (BoeMergeModal) | BOE_MANAGER | MasterForm, custom modal | non-Radix destructive modal | merge confirm/cancel/Escape |
| W6 | Transfer letter | list row > TransferLetterModal or `/generate-transfer-letter` | TL_GENERATE | modal wrapping a page form | duplicated | generate + PDF |
| W7 | Trade in/out and link trade | `/trades` > TradeForm (financial) > LinkTradeModal | TRADE_MANAGER | 1644-line form | `window.confirm` on linked create | amounts unchanged, link |
| W8 | Reconcile | `/reconciliation` 8 tabs; link record | BOE/TRADE/ACCOUNT | duplicated page | two URLs | link, severity filters |
| W9 | Ledger upload and package | `/ledger-upload` > progress > `/license-ledger/*` > download requests > package readiness | LEDGER_MANAGER | blocking dialog | TRADE_VIEWER sees link then 403 | upload status, request detail |
| W10 | Reports and export | 11 report routes, Excel/PDF export | REPORT_ROLES | 8 reports unreachable from nav | | each report loads, export file opens |
| W11 | Tasks | FAB > TaskDrawer CRUD, complete/reject/reopen | any | 772-line custom drawer | `window.confirm` | create/complete/delete |
| W12 | Users and access | `/admin/users`, `/settings` | USER_MANAGER | two UIs | duplicate | create/edit/deactivate |
| W13 | Auth | login, forgot password, change password, 401/403 | public/any | | | login redirect `state.from`, 403 |
| W14 | Global find | Cmd/Ctrl+K palette | any | nav-only | no record search (do not add: out of scope) | open, filter, Escape focus return |

Gate for any redesign of a workflow: walk it in the browser against real dev data (not mocks) before marking it TESTED.
