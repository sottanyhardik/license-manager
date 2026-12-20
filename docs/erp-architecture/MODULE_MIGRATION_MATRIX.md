# Module migration matrix (generic CRUD coverage)

Facts from code @ `9a4dcf94`. "Generic BE" = built by `MasterViewSet.create_viewset`. "Generic FE" = rendered by
`pages/masters/MasterList`/`MasterForm`. Extends (does not replace) `docs/MODULE_EXECUTION_MATRIX.md`.

| Module | Model / endpoint | Generic BE | Generic FE | Domain logic kept separate | Status |
|---|---|---|---|---|---|
| Company (customer/supplier/exporter party) | `companies` (`CompanyViewSetClass`) | ✅ | ✅ `/masters/:entity` | MDS write-through | Done |
| Port | `ports` | ✅ | ✅ | delete protection | Done |
| HS code | `hs-codes` | ✅ | ✅ | — | Done |
| Head SION norm / SION class / export / import | `head-norms`, `sion-classes` (+SION export/import viewsets) | ✅ | ✅ | SION rule engine | Done |
| Product description / Unit price | `product-descriptions`, `unit-prices` | ✅ | ✅ | — | Done |
| Group / Item head / Item name | `groups`, `item-names` (+item head) | ✅ | ✅ | — | Done |
| Exchange rate | `exchange-rates` | ✅ | ✅ | — | Done |
| Transfer letter / Purchase status / Scheme code / Notification no. | `transfer-letters`, `purchase-statuses`, `scheme-codes`, `notification-numbers` | ✅ | ✅ | — | Done |
| Licence | `license/api/views/license.py` | ✅ | ✅ `/licenses` + record workspace | balance engine (protected) | Done |
| Incentive licence | `views_incentive.py` | ✅ | ✅ | — | Done |
| Allotment | `allotment/api/views.py` | ✅ | ✅ + record workspace | allocation service | Done |
| BOE | `bill_of_entry/api/views.py` | ✅ | ✅ + record workspace | frozen ledger, reconciliation | Done |
| Trade (3 viewsets) | `trade/api/views.py` | ✅ | ✅ `TradesListView` | T1–T4 pricing service | Done |
| Accounting masters (books, CoA, cost centre, bank account, TDS) | `apps/accounting` | ❌ own `AccountingView` | ❌ `AccountingWorkspace` | posting engine (ADR-004) | Intentionally separate |
| Customer / Supplier (separate) | — no model — | — | — | — | Owner decision (B1); `Company` covers parties |
| Country / Currency / Category / Unit | — no model — | — | — | — | Owner decision (B1) |
| Bank (master) | `BankAccount` in accounting | — | — | — | Accounting-owned |
| Users / roles / permissions | `apps/accounts` | not generic | own pages | RBAC | Out of generic scope |
