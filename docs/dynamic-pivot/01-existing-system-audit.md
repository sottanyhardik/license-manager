# Item Pivot - Phase 1 Forensic Audit of the Existing System

Status: READ-ONLY AUDIT. No source, migration or database was touched; nothing was executed.
Branch `feature/fix-to-production`, HEAD `84a6d4ed`, read 2026-12-31 (working tree included).
Sibling documents (read, not edited): `02-data-architecture.md` (data sources, grain, proposal) and
`05-financial-validation.md` (formula-by-formula financial audit, finding ids F-01..F-11). This file is the
structural / dependency / risk inventory; where a money formula is judged, it cross-references `05` instead of repeating it.

Abbreviations (all paths under `backend/apps/license/` unless stated):
- **V** = `views/item_pivot_report.py` (2453 lines)
- **S** = `services/item_pivot_service.py` (833)
- **IS** = `services/item_pivot_item_summary.py` (174)
- **IU** = `services/item_usage.py` (235)
- **PC** = `services/product_classification.py` (510)
- **AG** = `services/item_pivot_aggregation.py` (202)
- **FE** = `frontend/src/pages/reports/`

Verification limit: "verified" = confirmed by reading the cited lines. Nothing is runtime-verified. `django` is not importable
in this shell's Python (`manage.py shell` fails with `ModuleNotFoundError`), and DB access was out of scope, so physical table
names, real indexes (`EXPLAIN`) and live data shapes are **unverified**.

---------------------------------------------------------------------------
## 0. Executive summary (what the system really is)

1. The pivot is a **Python projection**, not a query. One request loads licences, plans, usage and trade rows in a fixed number of
   ORM queries, then builds every cell, total, issue and summary in nested Python loops (`S:144-713`).
2. Live JSON path: `V:580 get` -> `V:638 generate_report` (filters + live-balance gate + prefetch) -> `V:793 return ItemPivotService.build(...)`.
   **Everything in `V:794-1845` after that `return` is unreachable legacy code** (old `generate_report` tail, `_build_license_row` `V:1298`),
   and so is the legacy Excel branch `V:2024-2314`. `V:267 _build_notification_summary` is called by nothing except tests.
3. Excel is **not** a second engine: it calls `generate_report` again (uncached) and lays out the same JSON (`V:1870-2023`).
4. The React page re-derives item-summary rows and the all-notification total on the client (`FE/itemPivotReportUtils.ts`), and the Excel
   path re-derives them a third time in floats (`V:131-225`). Three implementations of the "Item Summary" arithmetic exist.
5. New static findings not in `05` (section 7): stale loop variable `key` drives the column registry (R-01), stale `available_cif` leaks into two
   cell fields (R-02), JSON cache is not invalidated by BOE/allotment/plan/trade writes (R-03), unplanned-cell loop ignores multi-source
   plans (R-04).

---------------------------------------------------------------------------
## 1. Complete execution flow

```mermaid
flowchart TD
  A[GET /api/reports/item-pivot/ or /api/item-pivot/ list<br/>urls.py:58, urls.py:37, V:2336] --> P[ReportPermission<br/>V:568, accounts/permissions.py:115]
  P --> B[ItemPivotReportView.get V:580<br/>parse format/days/sion_norm/company_ids/exclude_company_ids/min_balance/license_status/expiry_*/purchase_status/license_numbers]
  B -->|bad date or company id| E400[400 JSON error V:596-600]
  B -->|format=excel| X[export_to_excel_streaming V:1846]
  B -->|json| K{cache.get<br/>view:item_pivot:registry_version:sha256 V:618-624}
  K -->|hit, TTL 300s| R200[JsonResponse cached]
  K -->|miss| G[generate_report V:638]
  X --> G
  G --> F1[Licence filter ORM V:664-722<br/>purchase_status default GE/MI/CO, status window, expiry, sion_norm+distinct, company in/exclude<br/>license_numbers overrides all V:664-676]
  F1 --> F2[candidate ids list V:730<br/>LicenseBalanceCalculator.calculate_financial_balance_for_licenses V:731<br/>balance_calculator.py:1655 -> 5 bulk maps :1682-1688]
  F2 --> F3[min_balance filter in Python, then id__in V:733-737]
  F3 --> F4[select_related 8 + prefetch import_license/items, export_license, license_documents, transfers V:758-784]
  F4 --> F5[valid_licenses = list V:785]
  F5 --> S[ItemPivotService.build S:144]
  S --> S1[plans query S:148]
  S --> S2[get_item_usage_for_items: BOE debits + open allotments IU:109]
  S --> S3[billed no-BOE cif + qty maps IU:157, IU:199, called S:200-201]
  S --> S4[active SionPlanningRule + rows -> CIF restriction map S:208-241]
  S1 & S2 & S3 & S4 --> L[per licence loop S:258]
  L --> PL[per plan: provenance, classify_product, qty/CIF math, restriction, capacity -> candidate cell S:267-415]
  PL --> M[_merge_plan_cell on key category:SION S:416, S:82]
  L --> UP[unplanned import items -> cells S:428-500]
  M & UP --> IG[register item_groups S:519-541]
  IG --> IS2[per cell avail/balance/over-used/over-planned + issues S:543-575]
  IS2 --> LR[licence row S:579-592]
  LR --> GT[group: sort columns S:603, balance_cif/unit_price per cell S:616, totals S:617-640, C969 table S:641-645]
  GT --> PS[project_item_summary per group S:646 / grand S:705, IS:47]
  PS --> SUM[global summary S:648-662, items rollup S:663-703]
  SUM --> REP[report dict, report_version canonical-item-pivot-v1 S:706-713]
  REP -->|json| CS[cache.set 300s V:635 -> JsonResponse V:636]
  REP -->|excel| XL[openpyxl per-notification sheets + TOTAL_Summary V:1876-2022 -> temp file -> StreamingHttpResponse V:2015-2022]
```

Dead branches (unreachable, still in the tree): `V:794-1297`, `V:1298-1845`, `V:2024-2314`; `_build_notification_summary V:267`;
`_planning_split_sheet_rows V:432`; `_write_notification_summary_block V:468`; `AG` (whole module).

---------------------------------------------------------------------------
## 2. Frontend-to-backend request flow

Frontend inventory (verified by file read/grep):

| Piece | File:line | Role |
|---|---|---|
| Route / nav / catalog | `frontend/src/routes/AppRoutes.tsx:35,67`; `routes/reportCatalog.ts:15`; `layout/AdminLayout.tsx:15` | `/reports/item-pivot`, roles `REPORT_ROLES` |
| Page | `FE/ItemPivotReport.tsx` (1951 lines) | state, fetch, matrix, summaries, export, balance-update polling |
| Filters | `FE/ItemPivotFilters.tsx` (251); `AsyncSelectField` `endpoint="masters/companies/"` (`:166,:186`) | company include/exclude, status, expiry, min balance, licence numbers |
| URL builder + client math | `FE/itemPivotReportUtils.ts` (116) | `buildItemPivotReportPath`, `visibleItemFields`, `itemSummaryRowsFromMatrix`, `sumItemSummaryGroups` |
| Norm picker | `FE/NormCardGrid.tsx` (112) | uses `available-norms` data |
| C969 table | `FE/C969EntitlementTable.tsx` (217) | renders `c969_entitlement` |
| Options hooks | `frontend/src/hooks/useMasterOptions.ts:83` (`usePurchaseStatusOptions`), `:89` (`masters/sion-classes/`) | filter option lists |
| Download | `frontend/src/utils/documentDownload.ts:67 openAuthedFile` (blob GET + anchor click) | Excel |
| Plan modal | `frontend/src/components/planning/LicensePlanningPanel` (imported `ItemPivotReport.tsx:17`) | opens from a licence row, does its own plan API calls (not audited here) |
| Balance-update polling | `FE/ItemPivotReport.tsx:546,569`; also `frontend/src/pages/ReconciliationPanel.tsx:69` | POST update-balance, GET task-status |
| Tests | `ItemPivotFilters.test.tsx`, `ItemPivotReport.render.test.tsx`, `ItemPivotReport.test.ts`; e2e `frontend/e2e/item-pivot.sticky.spec.ts`, `responsive.spec.ts:17`, `data-bearing.real.spec.ts:136` | |

No React-Query/SWR/hook layer exists for this report: the page uses `useState` + `useCallback` + raw `api.get` (axios). The only abort/race guard
is `reportAbortRef` (`ItemPivotReport.tsx:~440,486-492`). The legacy renderer branch (`licenses_by_norm_notification`,
`:453,666,677,838,861-864,1463,1603`) is dead against the current backend (the response has `groups`, `:854`).

```mermaid
sequenceDiagram
  autonumber
  participant U as User
  participant P as ItemPivotReport.tsx
  participant AX as api (axios)
  participant V as ItemPivotReportView / ViewSet
  participant C as Redis cache
  participant SVC as generate_report + ItemPivotService.build
  participant DB as Postgres
  U->>P: open /reports/item-pivot
  P->>AX: GET item-pivot/available-norms/ (:471)
  AX->>V: ViewSet.available_norms (V:2347)
  V->>DB: SionNormClassModel is_active .values(norm_class, description) (V:2355)
  V-->>P: [{norm_class, description}]
  U->>P: click a norm card (activeNormTab)
  P->>AX: GET reports/item-pivot/?format=json&days=30&sion_norm=..&min_balance=200&license_status=active.. (utils:buildItemPivotReportPath)
  AX->>V: get() V:580
  V->>C: get view:item_pivot:{registry_version}:{sha256(query)} (V:621)
  alt hit
    C-->>V: payload
  else miss
    V->>SVC: generate_report -> build
    SVC->>DB: ~15-25 ORM queries (section 4)
    SVC-->>V: report dict
    V->>C: set TTL 300s
  end
  V-->>P: JSON {groups, summary, items, grand_total, c969_entitlement?}
  P->>P: client sums for Item Summary / total (utils:itemSummaryRowsFromMatrix, sumItemSummaryGroups)
  U->>P: Excel
  P->>AX: GET reports/item-pivot/?format=excel&... responseType=blob (documentDownload.ts:67)
  AX->>V: get() -> export_to_excel_streaming (uncached, re-runs generate_report)
  V-->>P: xlsx stream "item_pivot_report.xlsx"
  U->>P: Update balances
  P->>AX: POST item-pivot/update-balance/ {license_status}
  AX->>V: update_balance (V:2423) -> Celery update_all_license_balances (tasks.py:594)
  V-->>P: 202 {task_id}
  loop every 2s
    P->>AX: GET item-pivot/task-status/{id}/ (V:2374)
  end
  P->>P: reload report on SUCCESS
```

Endpoints actually served (all prefixed `/api/`, `lmanagement/urls.py:45`; router `urls.py:37`, path `urls.py:58`):

| Method + path | Handler | Permission |
|---|---|---|
| GET `reports/item-pivot/` | `ItemPivotReportView.get` `V:580` | `ReportPermission` `V:568` |
| GET `item-pivot/` (list) | `ItemPivotViewSet.list` `V:2336` -> `ItemPivotReportView().get(request)` | `ReportPermission` `V:2334` |
| GET `item-pivot/available-norms/` | `V:2347` | same |
| GET `item-pivot/task-status/<id>/` | `V:2374` (Celery `AsyncResult`, no ownership check) | same |
| POST `item-pivot/update-balance/` | `V:2423` -> `tasks.update_all_license_balances` | `ReportPermission` has `required_roles_for_write = []` (`permissions.py:117-118`), and `BaseRolePermission.has_permission` returns False for writes with no write roles (`permissions.py:25-27`): **superuser only** |

Query parameters (`V:581-591`, builder `FE/itemPivotReportUtils.ts:11-24`): `format` (json|excel), `days` (accepted, unused, see R-12), `sion_norm`,
`company_ids`, `exclude_company_ids`, `min_balance` (default 200), `license_status` (active|expired|expiring_soon|all, default active),
`expiry_date_from/to` (YYYY-MM-DD), `purchase_status` (comma codes), `license_numbers` (overrides every other filter, `V:664-676`).

---------------------------------------------------------------------------
## 3. Database dependency map

Physical table names and live indexes were **not** introspected (see verification limit). Model names are exact; index/constraint facts are from `Meta` reads.

```mermaid
erDiagram
  LicenseDetailsModel ||--o{ LicenseImportItemsModel : "import_license"
  LicenseDetailsModel ||--o{ LicenseExportItemModel : "export_license"
  LicenseDetailsModel ||--o{ LicenseItemPlan : "license"
  LicenseDetailsModel ||--o| LicenseBalance : "balance"
  LicenseDetailsModel ||--o| LicenseFlags : "flags"
  LicenseDetailsModel ||--o{ LicenseTransferModel : "transfers"
  LicenseDetailsModel }o--|| PurchaseStatus : purchase_status
  LicenseDetailsModel }o--|| NotificationNumber : notification_number
  LicenseExportItemModel }o--o| SionNormClassModel : norm_class
  LicenseImportItemsModel }o--|| HSCodeModel : hs_code
  LicenseImportItemsModel }o--o{ ItemNameModel : "items (M2M, related_name license_import_item)"
  LicenseItemPlan }o--o| LicenseImportItemsModel : import_item
  LicenseItemPlan }o--o| ItemNameModel : item_name
  LicenseItemPlan }o--o| SionPlanningRule : planning_rule
  SionPlanningRule }o--|| SionNormClassModel : sion
  SionPlanningRule }o--o| ItemNameModel : "import_item (FK to ItemName)"
  SionPlanningRule ||--o{ SionPlanningUnitValueRow : unit_value_rows
  SionPlanningRule ||--o{ SionPlanningPercentageRow : percentage_rows
  RowDetails }o--|| LicenseImportItemsModel : sr_number
  RowDetails }o--|| BillOfEntryModel : bill_of_entry
  BillOfEntryModel }o--o| ItemNameModel : planning_target_item
  AllotmentItems }o--|| LicenseImportItemsModel : item
  AllotmentItems }o--|| AllotmentModel : allotment
  AllotmentModel }o--o| ItemNameModel : planning_target_item
  BillOfEntryModel }o--o{ AllotmentModel : "allotment (M2M)"
  LicenseTradeLine }o--|| LicenseImportItemsModel : sr_number
  LicenseTradeLine }o--|| LicenseTrade : trade
  LicenseTrade }o--o{ BillOfEntryModel : "boes (M2M)"
  ItemNameModel }o--o| SionNormClassModel : sion_norm_class
```

Tables/columns the live pivot reads (column lists are the ones the pivot code touches):

| Model (file:line) | Columns read by the pivot | Read where | Indexes / constraints seen in `Meta` |
|---|---|---|---|
| `LicenseDetailsModel` (`license/models/core.py:91`) | `id, license_number, license_expiry_date, license_date, exporter_id, archived_exporter_name, purchase_status_id, notification_number_id`; subtable props `condition_sheet, current_owner` | `V:664-737, 758-784`; `S:254-592` | `license_number` unique + index; `license_expiry_date` index (`core.py:~120-170`) |
| `LicenseFlags` (`core.py:2389`, related `flags`) | `is_active` | `V:683,694` (`flags__is_active`) | not read |
| `LicenseBalance` (`core.py:2365`, related `balance`) | stored `balance_cif` via `select_related('balance')` only; **not used for the figure** (live balance used, `V:724-737`) | `V:758-764` | |
| `LicenseExportItemModel` (`core.py:860`) | `license_id, norm_class_id, cif_fc` (`.only` `V:773-775`) | `S:254-259` | FK indexes only (not verified) |
| `LicenseImportItemsModel` (`core.py:902`) | `id, license_id, hs_code_id, quantity, allotted_quantity, debited_quantity, available_quantity, debited_value, cif_fc, description, condition_type, serial_number` (`.only` `V:767-772`); also `unit` (deferred load, `S:802`) | `S:251-500, 733-833` | unique `(license, serial_number)`; indexes `license, hs_code, available_quantity, available_value` |
| `ItemNameModel` (`core/models.py:359`) | `id, name, is_active, sion_norm_class_id`; M2M via import item | `V:752-756`; `S:443-447` | `name` unique, `normalized_name` index |
| `LicenseItemPlan` (`core.py:1269`) | `license_id, import_item_id, item_name_id, planned_quantity, planned_cif_fc, planning_rule_id, planning_rule_priority, allocation_provenance (JSON), is_active, is_deleted, is_cancelled` | `S:146-158`, per-cell `S:267-415` | indexes `license`, `import_item`, per-flag `db_index`; CHECK `active => not deleted/cancelled` (`core.py:1378-1385`). No uniqueness on `import_item` |
| `SionPlanningRule` (`core.py:1398`) + `SionPlanningUnitValueRow` (`:1497`) + `SionPlanningPercentageRow` (`:1544`) | `sion.norm_class, strategy, import_item_id (an ItemNameModel id), cif_restriction_percentage, priority, name, is_active` | `S:208-241` | index `(sion, is_active, priority)` |
| `RowDetails` (`bill_of_entry/models.py:380`) | `sr_number_id, bill_of_entry_id, transaction_type, qty, cif_fc` | `IU:109-141` | unique `(bill_of_entry, sr_number, transaction_type)` |
| `BillOfEntryModel` (`:185`) | `planning_target_item_id` (`:186`), company, port, hidden-BOE audit subquery (`annotate_and_exclude_hidden` `:58`) | `IU:127-133` | |
| `AllotmentItems` (`allotment/models/core.py:212`) | `item_id, allotment_id, qty, cif_fc`; header `allotment.bill_of_entry` M2M null-check | `IU:134-141` | unique constraints `:339-345`; indexes `status`, `(allotment,status)`, stable-identity idx |
| `AllotmentModel` (`:46`) | `planning_target_item_id` (`:47`) | `S:177` | |
| `LicenseTradeLine` (`trade/models.py:495`) / `LicenseTrade` (`:138`) | `sr_number_id, qty_kg, cif_fc`; `trade.direction='SALE'`; `trade.boes` M2M null-check | `IU:157-196, 199-235` | `direction` indexed; FK indexes (not verified) |
| `LicenseTransferModel` (`core.py:2024`) | ordering `-transfer_date,-id` | `V:777-780` | |
| `PurchaseStatus` (`core/models.py:696`), `NotificationNumber` (`:685`), `SionNormClassModel` (`:453`), `HSCodeModel` (`core/models.py:~416`, `hs_code` char(8) unique) | `code, label/name; code; norm_class, description, is_active; hs_code` | `V:664-676, 2355`; `S:511-518` | |

Not used by the live pivot (but referenced elsewhere): `license_balance_mv` / `item_balance_mv` (see `02` section 1.4), `LicenseBalance.balance_cif` as a figure.

---------------------------------------------------------------------------
## 4. Fixed query inventory

There is **no raw SQL** in the pivot path (`grep` for `.raw(`, `cursor`, `execute(` in `V`, `S`, `IS`, `IU`, `PC`, `AG` returns nothing). All data access is ORM.
Counts are structural (no execution); `test_item_pivot_query_budget.py:48-58` asserts the count is constant in licence count (N=1 vs N=20, tolerance +2).

| # | Query (ORM) | file:line | Join / grain | Notes |
|---|---|---|---|---|
| Q1 | `LicenseDetailsModel.objects.filter(purchase_status__code__in=ps_codes)` or `filter(license_number__in=lic_nos)` | `V:664-686` | FK join to PurchaseStatus | default `[GE, MI, CO]` `V:676`, hard-coded |
| Q1a | status filters `flags__is_active`, expiry range | `V:683-707` | reverse 1:1 `flags` | window is hard-coded `30 days`, not the `days` param |
| Q1b | `export_license__norm_class__norm_class=sion_norm` `.distinct()` | `V:711` | reverse 1:N join; `.distinct()` prevents fan-out | join-safe |
| Q1c | `exporter_id__in` / `exclude(exporter_id__in)` | `V:714-722` | none | |
| Q2 | `licenses.values_list('id')` -> Python list | `V:730` | | materialises candidate ids; later re-sent as `id__in` (`V:737`) |
| Q3 | `calculate_financial_balance_for_licenses(candidate_ids)` -> 5 bulk maps: purchase credit, opening balance, SALE trade, BOE debit, allotment | `V:731`, `balance_calculator.py:1655,1682-1688` (`:1291,:1535,:1266,:645,:1197`) | each does its own aggregate | internal query count not enumerated here; owned by protected service |
| Q4 | main licence query, `select_related` exporter, port, balance, notes, ownership__current_owner, purchase_status, notification_number | `V:758-766` | 1:1/FK joins, no fan-out | |
| Q5 | prefetch `import_license` (+ `hs_code` select_related, `.only(...)`) + nested prefetch `items` -> ItemNameModel (+`sion_norm_class`) | `V:749-756,767-772` | 2 queries | `.only` defers `unit` (see R-10) |
| Q6 | prefetch `export_license` (+`norm_class`), `.only(id, license_id, norm_class_id, cif_fc)` | `V:773-775` | 1-2 queries | when `sion_norm` set it is filtered to that norm (`V:750-753`), so `total_cif` counts only that norm's export lines |
| Q7 | prefetch `license_documents` | `V:776` | 1 query | **not read** by `S` (over-fetch; grep of `S` shows no use) |
| Q8 | prefetch `transfers` ordered `-transfer_date,-id` -> `transfers_ordered` | `V:777-780` | 1 query | used by `_latest_transfer_text` `S:69` |
| Q9 | `LicenseItemPlan.filter(license_id__in, is_active, not deleted, not cancelled).select_related(item_name, import_item, planning_rule).order_by(planning_rule_priority, id)` | `S:148-158` | FK joins | one row per plan split |
| Q10 | `RowDetails` DEBIT, `bill_of_entry` not null, minus genuinely-hidden BOEs; `select_related` BOE company/port/planning_target_item | `IU:122-134` (called `S:161`) | FK joins; hidden filter is a correlated Subquery (`bill_of_entry/models.py:58`) | over-fetches company/port objects the pivot never reads |
| Q11 | `AllotmentItems.filter(item_id__in, allotment__bill_of_entry__isnull=True).select_related(allotment__company, allotment__planning_target_item)` | `IU:135-141` | LEFT JOIN through M2M; `isnull=True` keeps only the no-match row, so no multiplication | |
| Q12 | `billed_no_boe_bulk_map`: `LicenseTradeLine.filter(sr_number_id__in, trade__direction='SALE', trade__boes__isnull=True).values(sr_number_id).annotate(Sum(cif_fc))` | `IU:157-196` (called `S:200`) | same null-join pattern, join-safe | |
| Q13 | `billed_no_boe_qty_bulk_map`: same with `Sum(qty_kg)` | `IU:199-235` (called `S:201`) | | second scan of the same rows |
| Q14 | `SionPlanningRule.filter(is_active=True).select_related(sion).prefetch_related(unit_value_rows, percentage_rows)` | `S:209-213` | 3 queries; loads ALL active rules for ALL norms, not just those in the result | |
| Q15 | **N+1:** `item.items.values_list("name", flat=True)` per unrecognised C969 line (bypasses the prefetch) | `S:803` | 1 query per unrecognised C969 item | only on C969 reports with `UNRECOGNISED` lines |
| Q16 | deferred-field load of `LicenseImportItemsModel.unit` per unrecognised C969 item | `S:802` vs `.only` `V:767-772` | 1 query per such item | |
| Q17 | `SionNormClassModel.filter(is_active).values(norm_class, description)` | `V:2355-2357` | | `available_norms` endpoint |
| Q18 | Excel: same `generate_report`; nothing else queries | `V:1870` | | whole Q1-Q14 set repeated, uncached |
| - | `update_balance`: Celery `update_all_license_balances` - writes `LicenseBalance`, `LicenseFlags`, import-item rows | `V:2423`, `tasks.py:594-671` | **WRITE path** (superuser only) | not part of a read report; flagged so the dynamic engine never calls it |

Other (non-pivot) callers of the same helpers: `get_item_usage_for_items` / `billed_*` are also used by the Customs-ledger exporters (`IU:1-14` docstring), so changing them has wide blast radius.

---------------------------------------------------------------------------
## 5. Calculation map

All values are Python `Decimal` serialised as strings (`_text`, `S:54-56`) except in the Excel summary helpers (float, `V:120-225`) and the frontend (`Number`, `FE/itemPivotReportUtils.ts`). Cross-reference: `05-financial-validation.md` section 3 judges each formula; ids below point at its findings.

### 5.1 Licence row (`S:254-259, 579-592`)
| Field | Formula | Cite |
|---|---|---|
| `total_cif` | SUM(`LicenseExportItemModel.cif_fc`) over the (norm-filtered) export items | `S:258` |
| `debited_cif` | SUM over all import items of `usage_totals[item].boe_cif` | `S:259` |
| `allotted_cif` | SUM of `usage_totals[item].allot_cif` | `S:260` |
| `planned_cif` | SUM of `plan.planned_cif_fc` over active plans (raw, not capped) | `S:351` |
| `balance_cif` | `max(total_cif - debited_cif - allotted_cif, 0)` - **excludes billed, purchase credit, SALE trades** (F-01) | `S:590-591` |
| issues | see 5.3 | `S:571-575` |

### 5.2 Cell (one per `product_category:SION` key per licence)
| Field | Formula | Cite |
|---|---|---|
| key | `f"{product_category or 'UNCLASSIFIED'}:{sion}"`; `sion = provenance.sion or first export norm` | `S:303`; unplanned `S:441` |
| category | `classify_product(hsn, description, default_sion)` (rule list, first match wins; A3627 and C969 delegated to their classifiers) | `S:279-286`, `PC:341-418` |
| `total_qty` (= `adjusted_total_qty`) | non-% plan: `provenance.total_quantity` else SUM source `quantity`; % plan: `provenance.theoretical_target_qty` else `base*pct/100`; then `target + own_excess - excess_to_other` floored 0 | `S:318-321, 332-342` |
| usage (boe/allot) | exact `(source_id, plan.item_name_id)` mapped usage from `BOE.planning_target_item` / `Allotment.planning_target_item`; **fallback** to full source-item usage when none mapped and plan is not % (F-05) | `S:168-183, 322-327` |
| billed | SUM `usage_totals[source].billed_*` over source items (never target-mapped) | `S:328-329` |
| `balance_qty` | % plan: `adjusted - boe - allot - billed`; else `provenance.audit_remaining_quantity`, and only if it equals `plan.planned_quantity` recompute `total - boe - allot - billed` (F-06) | `S:344-349` |
| `plan_qty`, `planned_cif` (+ `effective_*`) | raw `plan.planned_quantity`, `plan.planned_cif_fc`, floored 0 | `S:350-352` |
| `restriction_percent/value` | pct from active rule map (`{sion: {item_name_id or "__rule__": pct}}`); value = `SUM(source cif_fc) * pct / 100` | `S:214-241, 357-364` |
| `canonical_item_cif_capacity` | `source_total_cif * adjusted_total_qty / source_total_qty` (0 if no qty) - proportional display value, not a cap (F-08) | `S:373-374` |
| `available_cif` | only when `provenance.item_cif_cap` exists: `max(cap - max(boe+allot+billed cif, 0), 0)`; else `None` | `S:375-376` |
| merge of repeated key | plan fields summed; usage/entitlement summed only for **newly seen** `import_item_id`; billed and cap fields are not merged (F-07) | `S:82-137` |
| `available_qty` | `max(adjusted - (debited+allotted+billed), 0)` | `S:550` |
| `balance_qty_after_plan` | `max(available_qty - plan_qty, 0)` | `S:549-551` |
| `over_utilized_qty/cif`, `over_planned_qty/cif` | `max(used - adjusted,0)`; `max(used_cif - cap,0)` (cap only); `max(plan - available,0)`; `max(effective_planned_cif - available_cif,0)` | `S:556-562` |
| `balance_cif`, `unit_price` | `max(canonical_item_cif_capacity - (boe+allot+billed cif), 0)`; unit price = `balance_cif / balance_qty` quantised 0.01 HALF_UP, `None` if qty <= 0 | `S:32-51, 616` |
| `remaining_qty`, tolerance flag | `max(available - planned,0)`; tolerance **10.000** units (`IS:11`), flag when planned>0 and remaining <= 10 | `S:564`, `IS:24-35` |
| Unplanned cell | for import items **not** the `import_item_id` of any plan: `balance = max(qty - boe - allot - billed, 0)`, capacity = item `cif_fc` | `S:428-500, 454` |
| stale-variable fields | `item_available_cif_before_plan`, `item_balance_cif_after_plan` read the loop variable `available_cif`, not `cell["available_cif"]` (R-02) | `S:564` |

### 5.3 Group (notification x purchase status), totals, summaries
| Output | Formula | Cite |
|---|---|---|
| group key | `(notification_number_id, purchase_status_id)`; exporter/owner never split a group | `S:511-518` |
| column list `item_groups` | registered from plans (see R-01) + unplanned items; sorted by `pivot_category_sort_key(category, sion)`, category, sion, priority (`999999` sentinel), sequence, name | `S:519-541, 603-614`, `PC:495` |
| group `totals` (licence level) | plain sums of the licence-row strings | `S:617-622` |
| group `totals.items[key]` | per field **sum over licences having the cell**; `unit_price` re-derived from summed `balance_cif / balance_qty` | `S:624-640` |
| issues | `item_qty_over_utilized` / `item_cif_over_utilized` (critical), `item_qty_over_planned` / `item_cif_over_planned` (warning); kept only if a positive excess; de-duplicated per `(licence, canonical_item, sion, type)` | `S:565-575`, `S:59-66` |
| `project_item_summary` | buckets by `(canonical_item_id, sion)`; sums cell fields with floors; `balance_qty = max(available - planned, 0)`; `unit_price` for **RUTILE only**; `total_cif` = distinct-licence export CIF; rows rounded HALF_UP (3dp qty, 2dp CIF); status via `determine_planning_status` (tolerance 10) | `IS:47-174, 24-35` |
| `summary` | `total_actual_used_cif = boe + allot`; `final_balance_cif = max(actual_balance - planned, 0)`; `overdrawn_cif = max(used - total,0)`; `over_planned_cif`; `planning_coverage_percent = planned*100/actual_balance` | `S:648-662` |
| `items` rollup | per key: sum qty fields, `available = max(total - actual,0)`, `status` over_utilized > over_planned > planned > available; **`available_cif_before_plan` / `balance_cif_after_plan` hard-coded `None`** | `S:663-703` |
| `grand_total` | `project_item_summary(all_licenses)` + `summary` | `S:705-709` |
| C969 entitlement | per C969 import line: category by name only; `balance = max(total - debited - allotted - billed, 0)`; every configured category emitted even when empty | `S:733-833, 738` |

### 5.4 Excel / client re-derivations (second and third copies)
| Where | What is recomputed | Cite |
|---|---|---|
| Excel item summary | `_item_summary_rows_from_matrix`: reads group `totals.items`, `unit_price = planned_cif / balance_qty` **(float)**; `total_cif` = SUM licence `total_cif` of licences holding the item; all-notification rows via `_item_summary_rows_summed_over_groups` keyed by **display name + SION**; blanks zeros | `V:120-225`, `V:196-224` |
| React item summary | same logic in JS, `Number()` floats; `sumItemSummaryGroups` for the all-notification total, keyed `item_name\0sion` | `FE/itemPivotReportUtils.ts` (functions `itemSummaryRowsFromMatrix`, `sumItemSummaryGroups`, `summaryUnitPrice`) |
| Column visibility | "drop a field when all cells and the total are null/0; HSN and DESCRIPTION always shown; RUTILE adds UNIT PRICE after BALANCE QTY" is implemented twice | `V:68-89`; `FE/itemPivotReportUtils.ts` (`visibleItemFields`, `hasPivotValue`) |
| Field catalog | `PIVOT_ITEM_FIELDS` (`V:41-47`) mirrors `ITEM_FIELD_KEYS/LABELS` in the FE by comment (`V:38`) - manual sync |

Name collision to remember: **"UNIT PRICE"** means `balance_cif / balance_qty` in the RUTILE matrix block (`S:46`) but `planned_cif / balance_qty` in the Item Summary table ("PLAN $ / BAL QTY", `V:120`, `IS`/FE `summaryUnitPrice`). `IS:42` (summary `unit_price` for RUTILE) is a third variant. These are different numbers under similar labels.

Hard-coded domain values: default purchase statuses `GE, MI, CO` (`V:676`); 30-day expiry window (`V:687,697`); `min_balance` default 200 (`V:586`, FE utils); planning tolerance 10 (`IS:11`); cache TTL 300 (`V:635`); sort sentinels `999999` / `ZZZ_UNCLASSIFIED` (`S:521,607`); RUTILE-only unit price (`V:81`, `IS:73`, FE utils); all product categories, HSN prefixes and keywords (`PC:E5_PRODUCT_CONDITIONS`, `NORM_DISPLAY_SEQUENCES`); A3627 and C969 special classifiers (`PC:350-366`, `S:733+`).

---------------------------------------------------------------------------
### Shared definitions of "used" and "balance" (identical table in 01, 02, 05; verified against source 2026-12-31, read only)

| Level | "Used" | "Balance" | Billed (SALE, no BOE)? | Source |
|---|---|---|---|---|
| Cell (per licence x column key) | qty = debited + allotted + billed; CIF = boe_cif + allot_cif + billed_cif | qty = see 01 s5.2 (percentage / `audit_remaining_quantity` / `total - boe - allot - billed`); CIF = `max0(canonical_item_cif_capacity - used CIF)` | included | svc:548, svc:32-43 |
| Licence total (row columns) | `debited_cif` (all BOE debit rows) + `allotted_cif` (open allotments) | `balance_cif = max0(total_cif - debited_cif - allotted_cif)`; group total = sum of these floored values | **omitted** | svc:259-260, 589, 623 |
| Item summary projection | `actual = boe + allot` only | `available` is taken from the cell (already net of billed), so `total - actual != available` when billed exists | **omitted** | item_pivot_item_summary.py:85-87 |
| Financial (authoritative; min-balance filter) | opening + purchase credit - sale debit - BOE debit - allotments | `max0(...)`, 2 dp | n/a (uses trades directly) | balance_calculator.py:1690-1700; view:731-735; models/core.py:330 |

The pivot therefore shows three different "used" figures and a non-authoritative licence balance next to the Financial balance used for filtering. Not reconciled by any test.


## 6. Report output spec

### 6.1 JSON (`S:706-713`; `report_version: "canonical-item-pivot-v1"`)
```
{
  groups: [ {                                   // alias notification_groups
      notification_number, purchase_status:{id,name}, license_count,
      issue_license_count, issue_record_count,
      item_groups: [ {key:"CATEGORY:SION", canonical_item_id, name, sion, product_category, priority, sequence} ],   // = columns
      licenses: [ {
          license_id, license_number, expiry_date, exporter, purchase_status,
          condition_available, condition_sheet, transfer_available, latest_transfer,
          total_cif, debited_cif, allotted_cif, planned_cif, balance_cif,           // Decimal strings
          items: { "CATEGORY:SION": cell },                                          // cell fields listed in 5.2
          issues:[{item_key,canonical_item_id,sion,type,severity,...}], issue_count, highest_issue } ],
      totals: { total_cif, debited_cif, allotted_cif, planned_cif, balance_cif,
                items: { key: {total_qty, allotted_qty, allotted_cif, debited_qty, billed_qty, boe_used_cif,
                               billed_cif, balance_qty, balance_cif, restriction_value, plan_qty, planned_cif, unit_price} } },
      item_summary: [...], item_summary_totals: {...},                               // project_item_summary
      c969_entitlement?: {columns, rows, unrecognised_items} } ],
  summary == global_summary: {license_count,total_cif,actual_boe_cif,actual_allotment_cif,actual_balance_cif,
                              effective_planned_cif,total_actual_used_cif,final_balance_cif,overdrawn_cif,
                              over_planned_cif,planning_coverage_percent},
  items: [ per-key rollup with status, contributing_licenses, licenses ],            // S:663-703
  item_columns: [{key,name,sion}],
  grand_total: {notification_count, license_count, summary, item_summary, item_summary_totals},
  report_version, c969_entitlement?
}
```
Errors: `{"error": "..."}` with 400 (bad date/company id, `V:596-600`) or 500 with `str(e)` (`V:633`, `V:610`). Caching: JSON only (`V:618-636`). Contract tests: `test_item_pivot_totals_and_selection_rule.py`, `test_item_pivot_excel_export.py`, `test_item_pivot_item_summary.py`, `test_a3627_item_pivot_e2e.py`.

### 6.2 Excel (`V:1876-2022`, response `item_pivot_report.xlsx`)
- One sheet per group: name = `{notification[:24] sanitised}-{group_index}` (`V:1884-1885`); plus final sheet `TOTAL_Summary` (`V:2008-2013`).
- Fixed columns (9): SR NO, DFIA NO, EXPIRY DT, EXPORTER, TOTAL CIF, DEBITED CIF, ALLOTTED CIF, PLANNED CIF, BALANCE CIF (`V:1879`).
- Row 1 title (notification, purchase status, licence count `V:1889-1892`); row 2 product-category merged headers + fixed headers (`V:1926-1945`); row 3 field sub-headers (`V:1946-1965`); fixed columns merged rows 2-3; data from row 4; then TOTAL row, blank row, "Item Summary - Notification ..." table with SUBTOTAL (`V:196-224`, `V:1998-2007`).
- Item blocks: fields from `PIVOT_ITEM_FIELDS` (HSN, DESCRIPTION, TOTAL QTY, ALLOTTED QTY/CIF, DEBITED QTY/CIF, BILLED QTY/CIF, BALANCE QTY, [UNIT PRICE for RUTILE], RESTRICTION %, RESTRICTION VAL, PLAN QTY, PLANNED CIF), empty columns dropped (`V:77-89`), per-block tint cycle of 8 colours (`V:50-66`).
- Matrix cells are written as the JSON values (Decimal strings); whether Excel stores them as text or numbers was **not verified**. Item-summary cells are written as floats (`V:207-210`).
- Streamed from a temp file (`V:2015-2022`); the file is deleted when the generator is exhausted.

### 6.3 Baseline outputs
Baseline capture is **deferred**. No read-only way exists to snapshot real output: the only data sources are (a) the live DB, out of scope, and (b)
test fixtures that need a Django `TestCase` database (create/drop of `test_lmanagement`), which is a DB write by policy and, per project notes, collides
with parallel runs unless a unique `TEST_DB_NAME` is set. The shell used here also has no Django. What exists to build the baseline once approved:
`ItemPivotReportView().generate_report(min_balance=0, license_status="all")` under fixtures from `test_item_pivot_excel_export.py:41-117`
(`pivot_license`), `test_item_pivot_query_budget.py:25-39`, `test_a3627_item_pivot_e2e.py:48-87`; serialise the dict with sorted keys as a golden file and diff the
Excel cell grid through `test_item_pivot_excel_export.py:117-135`. The query-count assertion (`test_item_pivot_query_budget.py:48`) is already a baseline for query shape.

### 6.4 Existing tests (grep-verified, 15 backend files + FE)
Backend (`backend/apps/license/tests/`): `test_item_pivot_{a3627_classifiers, balance_consistency, empty_field_columns, excel_export, issues, item_summary, license_numbers, notification_summary, planned_import_item, query_budget, response_cache, totals_and_selection_rule}.py`, `test_a3627_item_pivot_e2e.py`, `test_c969_pivot_categories.py`, `test_c969_pivot_split.py`, `test_e1/e126/e132_*_sequence.py`, `test_product_classification_hsn_boundaries.py`; plus `backend/tests/test_authorization_permissions.py:479`. **Caution:** `test_item_pivot_notification_summary.py` exercises the dead `_build_notification_summary`, and `test_item_pivot_balance_consistency.py:72,149` calls the dead `_build_license_row`; they pass without protecting live behaviour. No test covers: multiple plans in different categories on one licence (R-01), cache invalidation on BOE/allotment/plan writes (R-03), the shared-source fallback (05 F-05).

---------------------------------------------------------------------------
## 7. Risk register

Severity: P0 = wrong data shown/served with no signal; P1 = wrong under common data or blocks a safe replacement; P2 = edge/consistency/maintainability; P3 = hygiene.
"Static" = from reading only; each needs a runtime fixture before being treated as confirmed.

| ID | Sev | Risk | Evidence |
|---|---|---|---|
| R-01 | P0 (reasoned, not reproduced - no test run) | **Stale loop variable registers the wrong column(s).** The second plan loop that fills `item_groups` (svc:519) never assigns `key`. It reuses the `key` left by the LAST iteration of the first plan loop (svc:303), so every plan of the licence registers via `setdefault` under that one key, carrying the FIRST plan's name, SION, category and priority. A licence with plans in two categories X and Y therefore registers only `Y:sion` (labelled with plan 1's name). Cells under `X:sion` exist in `LicenceRow.items` but get no column, totals or Item Summary row, unless another licence in the same notification/purchase-status group, or an unplanned item (svc:528+), registers that key. Pre-existing before the category change (`git show 16326862`). **A failing characterization test (2-category planned licence) is required before any fix.** | svc:303 (assigned), svc:519-526 (used, not assigned) |
| R-02 | P1 (static) | `item_available_cif_before_plan` and `item_balance_cif_after_plan` read the leaked loop variable `available_cif` instead of `cell["available_cif"]`; wrong whenever a cell has an explicit CIF cap and the licence has >1 plan. | `S:564` vs `S:375` |
| R-02b | P1 (reasoned, not reproduced) | **Billed is always whole-source** (svc:328-329), even when mapped usage exists; double counts across targets sharing a source. See finding in 05 F-05b. | svc:323-329 |
| R-03 | **P1** | **JSON cache is stale for the most-changing data.** `view:item_pivot*` is invalidated only by import-item, export-item, import-item M2M and ItemName signals (`core/cache_signals.py:82,105,120,277`). The BOE `RowDetails` (`:160-185`), `AllotmentItems` (`:212-238`), `BillOfEntryModel`, `LicenseDetailsModel` (`:36-60`), `PurchaseStatus` (`:303-325`) handlers do **not** include it, and there are no handlers for `LicenseItemPlan`, `LicenseTradeLine/LicenseTrade` or `SionPlanningRule` in that module. The code comment claiming signal invalidation on "source data" change is inaccurate (`V:616-617`). Effective staleness = 300 s TTL for debits, allotments, plans, trades, rule edits. Excel is uncached so JSON and Excel can disagree within the window. | `V:614-636`, `cache_signals.py` |
| R-04 | P1 (static) | **Unplanned-cell loop ignores multi-source plans.** `planned_import_item_ids` is built from `plan.import_item_id` only (`S:428`), but a plan's real sources come from `provenance.source_item_ids` (`S:278`). A source item that is in a plan's `source_item_ids` but is not that plan's `import_item_id` is also emitted as an *unplanned* cell, so its quantity/usage can appear twice in the licence (planned cell source + unplanned cell). Related to 05 F-05/F-10. | `S:278` vs `S:428-433` |
| R-05 | P0/P1 | Financial figures not reconciled with the licence engine: licence balance excludes billed/credit/trades (F-01), shared-source fallback double count (F-05), billed rule (F-03), allotment rule (F-04), merge drops billed/cap (F-07). Authoritative in `05` section 4; the dynamic engine must not republish them. | `05` section 4, `S:322-327, 590` |
| R-06 | P1 | **Three arithmetic implementations of Item Summary and three identity keys.** Matrix totals keyed `category:SION` (`S:624`); `project_item_summary` keyed `(canonical_item_id, sion)` (`IS:55`); Excel and FE re-key by display name + SION (`V:165-175`, FE utils). Different grouping can yield different row counts/totals for the same data; floats in Excel/FE vs `Decimal` in backend. Parity is held only by tests (`test_item_pivot_excel_export.py:195-276`). | cited |
| R-07 | P1 | **Fan-out/double-count hazards if a generic engine joins freely.** The live code is join-safe *because* it never joins grains: usage is read per import item (`IU:122-141`); `isnull=True` M2M joins (`IU:135, 178, 222`) add at most one NULL row; `export_license` filter is `.distinct()` (`V:711`). A generic report builder that joins import items x BOE rows x allotment rows x trade lines in one query would multiply rows (see `02` section 2.1, and the proven `license_balance_mv` trap `02` section 1.4). One import item can feed several plan cells (`S:278`) and one plan can have several sources (`S:82-137`). | |
| R-08 | P2 | **Hard-coded business configuration in code:** category rules and display order (`PC`), A3627/C969 registries (`registry_version()` in cache key `V:621`), RUTILE-only unit price, GE/MI/CO default, 30-day window, tolerance 10, `days` parameter ignored (`V:582,687`). Changing any requires a deploy; none is data-driven. | section 5.4 |
| R-09 | P2 | **~1,050 lines of unreachable code in `V` (`V:794-1845`) plus the separate legacy Excel branch (`V:2024-2314`, ~290 lines; not part of the 1,050)**, dead `AG` module (floats; its lookup `ItemNameModel.filter(importitems_items__license_import_item_id=...)` (`AG:111`) does not match the M2M `related_name="license_import_item"` on `LicenseImportItemsModel.items` (`core.py:909`), so it would raise `FieldError`; grep finds **no importer** of `item_pivot_aggregation` or `ItemPivotAggregationService` - this contradicts `02` section 1.2, which says `license/models/__init__.py` imports it; `05` agrees with the grep). Dead FE branch (`ItemPivotReport.tsx:861+`). Tests bind to dead helpers (section 6.4). | |
| R-10 | P2 | **Performance bottlenecks.** (a) Whole result set built in memory per request for a norm: all licences x plans x usage rows, no pagination, no streaming JSON. (b) `candidate_ids` Python list round-tripped as a large `IN (...)` (`V:730-737`). (c) Usage rows loaded as full ORM objects with `select_related` company/port (`IU:127-133`) though only `qty/cif_fc/target` are read. (d) `billed_*` run as two scans of the same rows (`IU:157-235`). (e) All active SION rules for all norms loaded every request (`S:209-213`). (f) C969 `UNRECOGNISED` path: per-item `values_list` (`S:803`) + deferred `unit` (`.only` `V:767-772`). (g) `license_documents` prefetched, unused (`V:776`). (h) Excel is synchronous in the request thread, re-runs the full build, writes a temp file (`V:1846-2023`). (i) FE refetches on every filter/tab change; each norm tab is a full server build; no client cache. Mitigations already present: batched usage, constant query count test, 300 s cache. | |
| R-11 | P2 (perf claims unexecuted) | **Indexes: no missing index is proven** (no `EXPLAIN` available). Candidates to verify: partial/composite index on `LicenseItemPlan(license_id) WHERE is_active AND NOT is_deleted AND NOT is_cancelled` ordered by `(planning_rule_priority, id)` (`core.py:1378` has only single-column indexes); `RowDetails(sr_number_id, transaction_type)` (existing unique index leads with `bill_of_entry`, so the `sr_number_id IN` filter relies on the FK index); `LicenseTradeLine(sr_number_id, trade_id)`. See `02` section 5 for the index plan. | |
| R-12 | P2 | **API contract oddities:** `days` accepted and echoed through `generate_report` but never used (`V:582,638,687`); `min_balance` silently coerces non-int to 200 (`_safe_int` `V:226`); `license_numbers` silently disables all other filters (`V:664-676`; FE comment `utils:~22`); `?format=excel` works only via a passthrough renderer hack (`V:570-578`); `ItemPivotViewSet.list` instantiates the APIView by hand (`V:2336-2345`); response mixes alias keys (`groups`/`notification_groups`, `summary`/`global_summary`) kept "for existing consumers" (`S:706-709`); no pagination, no schema (the OpenAPI mention is `core/openapi.py` only, not verified here). | |
| R-13 | P3 | **Error/permission hygiene:** 500 bodies return `str(e)` (`V:610,633`); `update-balance` is a write endpoint under a read-role class and is superuser-only while the FE shows the button to all report viewers (`permissions.py:25-27`, `FE:546`); `task-status/<id>` accepts any Celery id with no ownership/role-of-task check (`V:2374`); the balance update loops licences with per-licence `calculate_financial_balance` (`tasks.py:631`) and overwrites stored balances. | |
| R-14 | P3 | Temp-file hygiene: Excel temp file is unlinked only after the generator drains; a client abort leaves it in the temp dir (`V:2015-2022`). | |
| R-15 | P2 | **`reconcile_item_pivot` is not a verifier of the live pivot.** It is an independent re-implementation: uses stored `available_quantity`, groups plans by `plan.item_name` object without the active/deleted/cancelled filter (`management/commands/reconcile_item_pivot.py:62-78`), ignores `allocation_provenance`, hard-codes `GE/MI/CO` and the 30-day window (`:36-39`), prints floats (`:110,122-123`), only reports "PLANNED > AVAILABLE" / "No plan for available qty". Read-only (no writes), but a clean run proves nothing about pivot correctness. | |
| R-16 | P2 | **Item identity**: cells merge several `ItemNameModel`s into one category cell and report the first; unplanned `canonical_item_id` = first M2M item, nondeterministic for multi-name items, `None` when unmapped (`S:443-447`); conflicts with owner decision "ItemNameModel identity" (05 F-10). | |

API dependencies (consumers that must keep working): `GET reports/item-pivot/`, `GET item-pivot/` (list alias), `item-pivot/available-norms/`, `item-pivot/task-status/<id>/` (also polled by `ReconciliationPanel.tsx:69`), `POST item-pivot/update-balance/`; `masters/companies/`, `masters/sion-classes/`, purchase-status options; Python callers of the shared helpers: `item_usage` (Customs ledger exporters), `LicenseBalanceCalculator` (License List, ledger, tasks), `classify_product` (Item Report, plan reporting). Run `grep '^backend/apps/license/services/' .claude/index/dependents.tsv` before touching any of them.

---------------------------------------------------------------------------
## 8. Recommended replacement boundaries

Consistent with `02` option B (registry-driven layer over the protected services). The guiding fact: the pivot's figures come from Python state (`allocation_provenance` JSON, rule priority, `planning_target_item` mapping), so the dynamic engine should **consume cells**, not re-derive them from tables.

### 8.1 A dynamic engine can safely own
| Area | Today | Why safe |
|---|---|---|
| Request/filter model | hand-parsed query string `V:581-600` | pure validation; keep identical 400 behaviour and parameter names |
| Licence population filters (status, expiry, company, purchase status, norm, licence list) | ORM `V:664-722` | pure FK/own-column filters, join-safe; the live-balance gate (`V:730-737`) must still call `LicenseBalanceCalculator` |
| Column catalogue / field list / labels | `PIVOT_ITEM_FIELDS` + FE copies | one declarative source for BE + FE + Excel removes the manual-sync comment `V:38` |
| Column visibility and ordering | `_pivot_item_fields`, `visibleItemFields`, `NORM_DISPLAY_SEQUENCES` (display part only) | display-only; classification must not be coupled to it (`PC` comment says so) |
| Additive roll-ups of already-computed Decimal cell fields (group totals, notification x status grouping) | `S:617-640` | sums of cell fields are associative; ratios (`unit_price`, `average_unit_price`, coverage %) must be derived from summed numerator/denominator, never summed or averaged |
| Presentation exporters (Excel/PDF layout, tints, merges, blanking zeros) | `V:1876-2022`, `V:131-225` | read the JSON only; must consume the same Decimal strings and one shared summary implementation (removes R-06) |
| Saved views / saved filters / config versioning / audit of config | none exist (`02` section 1.3) | new tables only; no effect on figures |
| Cache layer | `V:618-636` | key must include config version + registry version; **add** invalidation for RowDetails, AllotmentItems, BOE, LicenseItemPlan, trade lines, SionPlanningRule (R-03) |

### 8.2 Must stay protected Python (no config-driven reimplementation)
| Area | Owner | Reason |
|---|---|---|
| Product classification and norm guards | `PC:341-418`, `a3627_classifier.py`, `c969_product_classifier.py`, `product_norm_guard.py` | ordered rules with exclusions, norm-specific registries, cache-key coupling via `registry_version()` |
| Plan reconciliation, provenance, percentage-pool arithmetic, own-excess / excess-to-other | `S:304-352` and the planning services that write `allocation_provenance` | encodes owner decisions (D-A..D-F, proportional split); not expressible as GROUP BY |
| Usage population (BOE debits, open allotments, hidden-BOE exclusion, billed no-BOE) | `item_usage.py` | shared by Customs-ledger exporters; single source of truth |
| Licence balances (Financial vs Customs) | `balance_calculator.py` | business-critical; F-01 shows the two already diverge |
| Cell merge, item-summary status/tolerance, issue detection, C969 entitlement | `S:82-137, 543-575, 733-833`, `IS:24-174` | stateful, order-dependent |
| `update-balance` / Celery balance writes | `tasks.py:594` | write path; never expose through a generic report engine |

### 8.3 Preconditions before any replacement ships
1. Fix or consciously accept R-01..R-04 and the `05` P0/P1 items (the engine would otherwise freeze the bugs into configuration).
2. Capture the golden baseline (6.3) from fixtures on an isolated test DB with a unique `TEST_DB_NAME`.
3. Delete or fence the dead code (R-09) so parity tests bind to live behaviour.
4. Collapse the Item Summary arithmetic to one backend implementation; FE and Excel become renderers (R-06).
5. Add multi-category-licence, cache-invalidation and shared-source fixtures (section 6.4).
6. Keep response shape and `report_version` stable; new engine output goes behind a new `report_version`/endpoint, existing endpoint untouched (`02` section 8).

---------------------------------------------------------------------------
## 9. Files inspected
Backend: `views/item_pivot_report.py`, `services/item_pivot_service.py`, `item_pivot_item_summary.py`, `item_pivot_aggregation.py`, `item_usage.py`,
`product_classification.py`, `balance_calculator.py` (1655-1701), `models/core.py` (Plan, Import/Export items, rules, flags, balance), `core/models.py`
(ItemName, HSCode refs), `bill_of_entry/models.py`, `allotment/models/core.py`, `trade/models.py`, `urls.py`, `lmanagement/urls.py`, `lmanagement/settings.py` (CACHES),
`core/cache_signals.py`, `core/cache_utils.py`, `accounts/permissions.py`, `tasks.py` (594-671), `management/commands/reconcile_item_pivot.py`,
`tests/test_item_pivot_query_budget.py`, `test_item_pivot_excel_export.py` (headers). Frontend: `ItemPivotReport.tsx`, `itemPivotReportUtils.ts`, `ItemPivotFilters.tsx`,
`utils/documentDownload.ts`, `hooks/useMasterOptions.ts`, routes/layout files. Docs read: `02-data-architecture.md`, `05-financial-validation.md`.
