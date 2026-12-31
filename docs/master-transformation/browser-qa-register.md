# Browser QA register (2026-12-31)

Read-only crawl as `demo_superuser`, 1440x900, `scripts/qa/browser_crawl.mjs`. Screenshots: `screenshots/`. Raw: `crawl-results.json`.
Covers: load, redirect, console errors, HTTP>=400, horizontal overflow, error boundary. **Not yet covered:** per-control actions, forms, create/edit/delete, 390px, dark mode, restricted-role checks, parametrised routes (`/:id`).

| Route | Result | Console | Failed requests |
|---|---|---|---|
| /dashboard | PASS | 0 | 0 |
| /licenses | PASS | 0 | 0 |
| /licenses/create | PASS | 0 | 0 |
| /allotments | PASS | 0 | 0 |
| /allotments/create | PASS | 0 | 0 |
| /bill-of-entries | PASS | 0 | 0 |
| /bill-of-entries/create | PASS | 0 | 0 |
| /trades | PASS | 0 | 0 |
| /trades/create | PASS | 0 | 0 |
| /incentive-licenses | PASS | 0 | 0 |
| /incentive-licenses/create | PASS | 0 | 0 |
| /planning | PASS | 0 | 0 |
| /license-ledger | PASS | 0 | 0 |
| /license-ledger/download-requests | PASS | 0 | 0 |
| /ledger-upload | PASS | 0 | 0 |
| /reconciliation | PASS | 0 | 0 |
| /reconciliation-issues | PASS | 0 | 0 |
| /reports | PASS | 0 | 0 |
| /reports/active-licenses | PASS | 0 | 0 |
| /reports/expiring-licenses | PASS | 0 | 0 |
| /reports/item-pivot | PASS | 0 | 0 |
| /reports/item-report | PASS | 0 | 0 |
| /reports/license-purchase-profit | PASS | 0 | 0 |
| /reports/planned-report | PASS | 0 | 0 |
| /reports/download-license | PASS | 0 | 0 |
| /reports/parle/sion-e1 | PASS | 0 | 0 |
| /reports/parle/sion-e5 | PASS | 0 | 0 |
| /reports/parle/sion-e126 | PASS | 0 | 0 |
| /reports/parle/sion-e132 | PASS | 0 | 0 |
| /masters/companies | PASS | 0 | 0 |
| /masters/exchange-rates | PASS | 0 | 0 |
| /masters/groups | PASS | 0 | 0 |
| /masters/head-norms | PASS | 0 | 0 |
| /masters/hs-codes | PASS | 0 | 0 |
| /masters/item-names | PASS | 0 | 0 |
| /masters/ports | PASS | 0 | 0 |
| /masters/sion-classes | PASS | 0 | 0 |
| /admin/users | PASS | 0 | 0 |
| /admin/users/create | PASS | 0 | 0 |
| /admin/activity-log | PASS | 0 | 0 |
| /profile | PASS | 0 | 0 |
| /settings | PASS (redirects to /admin/users) | 0 | 0 |
