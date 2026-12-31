# Route → API mapping (Part 17 §5)

Backend endpoints below come from resolving Django's URLconf (`get_resolver()`), 494 patterns incl. `.format` suffix
duplicates (excluded). All are under `/api/`. **Permission classes per view were not audited here**; frontend role gates
are in `sitemap-route-inventory.md`. Serializers/services/models are not mapped yet (next pass).

## Frontend area → backend endpoints (verified in URLconf; usage per screen is from reading page code only where stated)
| Area | Endpoints (view) |
|---|---|
| Licence register/overview | `licenses/` (LicenseDetailsViewSet, 30 routes): `{pk}/overview-summary,-boes,-allotments,-items,-invoice-ledger`, `item-usage`, `plan-utilization`, `auto-plan`, `recalculate`, `balance-ledger`, `balance-excel/-pdf`, `documents`, `hide-boe/restore-boe(-bulk)`, `ignore-warning/restore-warning`, `individual-item-cif-override`, `merged-documents`, `check-validity`; list-level `export`, `bulk-balance-excel`, `active-dfia-report`, `parle-report`, `parse-pdf`, `{id}/replan-status` |
| Licence actions / items | `license-actions/` (5), `license-items/`, `license-item-plans/`, `import-item-suggestion/` |
| Ledger | `license-ledger/` (LicenseLedgerViewSet, 26 routes incl. `{id}/ledger_detail/`, `license-wise/`, `summary/`, `download-package/{job}/`), `upload-ledger/`, `ledger-task-status/{task}/` |
| Allotments | `allotments/`, `allotment-actions/` (allocate-items etc.), `lines/` |
| BOE | `bill-of-entries/` (11 routes: merge, resolve-dispute, update-invoice-no, update-product-name, bulk-update-product-names, generate-transfer-letter, fetch-allotment-details, export, `parse-pdf/`) |
| Trades / payments | `trades/` (18 routes: link-trade, copy-to-sale/purchase, counterpart, summary, bill-of-supply, purchase-invoice, transfer-letter, sales-classification-review…), `payments/`, `invoice-documents/view/{token}/` |
| Incentive licences | `incentive-licenses/` |
| Reconciliation | `reconciliation/` (summary, missing-boe, missing-invoice, duplicate-boes, duplicate-debits, multi-boe, multi-invoice, cif-comparison, qty-comparison, link, merge-boe, note, recalculate, audit-log) |
| Reports | `reports/{active-licenses,expiring-licenses,inventory-balance,item-pivot,item-report,license-purchase-profit,planned-report}/`, viewsets `item-pivot/`, `item-report/`, `planned-report/`, `active-licenses/`, `expiring-licenses/`, `inventory-balance/` |
| Planning rules | `sion-planning-rules/` (11), `pivot-category-rules/` (6), `pivot-column-orders/` |
| Masters | `masters/{companies,ports,hs-codes,head-norms,sion-classes,groups,item-names,exchange-rates,notification-numbers,product-descriptions,purchase-statuses,scheme-codes,transfer-letters,unit-prices,activity-logs}/` |
| Dashboard | `dashboard/` |
| Auth/users | `auth/{login,logout,refresh,me,change-password,password-reset,password-reset-confirm,users}/` |
| Ops (API only, no UI found) | `tasks/` (7), `sync/*` (6), `mds/status/`, `health/`, `masters/throttle-*`, `media/…` (ProtectedMediaView) |

## Sitemap entries with no backend support found
Shipping bills / FOB / export documents · UDIN registry, search, fetch, bulk, notifications · DGFT reconciliation ·
roles & permissions editor · company settings · system config · background-job monitor · backup/recovery · custom
report builder · units-of-measurement master. (Searched `backend/apps` for UDIN/shipping/DGFT-notification terms: only
a parser comment and one file-field name.)
