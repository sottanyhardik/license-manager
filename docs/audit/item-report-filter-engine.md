# Item Report filter engine audit and acceptance

## Existing implementations

The Item Report route offers **By product (Item Name × SION)** and **By import item**. Both render a licence-grouped table of original import rows. The product endpoint first projects the Item Pivot's canonical product identities. The import endpoint starts with the original import row and applies live item balance and quantity rules. The same canonical HSN can occur on distinct import rows and under distinct Item Names.

| Entry point | Selection and presentation |
| --- | --- |
| `GET /api/reports/item-report/` | Import rows read through `LicenseImportItemsModel`. The full report includes plan breakdown, transfer information and other licence metadata. The screen requests `layout=list` for its shared table fields. |
| `GET /api/reports/item-report/products/` | Item Pivot-backed canonical product projection. `include_items=1` includes unique original source import IDs for the grouped table. |
| `GET /api/reports/item-report/products/drilldown/` | Canonical product key and the same scope, with the licence and attributed BOE, allotment and invoice references. |
| `GET /api/item-report/available-items/` | Active canonical Item Names linked to imports. The historical selector uses positive cached item value. The report selector opts into `scope=report` to include linked names regardless of cache state. |
| `GET /api/item-report/planned-item-names/` | Active canonical targets referenced by plan lines, for the Allotment screen. |
| `GET /api/reports/item-report/?_format=excel` | Uses the report projection once and preserves the legacy workbook layout, Plan Group merging and planning-split rows. `layout=wpc` selects the WPC workbook. |
| `GET /api/reports/item-report/products/?_format=excel` | Canonical product and licence-detail sheets from one traced pivot build. |
| Browser Export Excel | Full qualified table groups and their displayed totals. It preserves mapping corrections shown in the table and the worksheet's existing columns. |

The import row has a licence FK, an optional HSN FK, and M2M canonical Item Names. The standard import Norms filter follows those links to the Item Name's primary SION norm. Product View retains its export-norm scope and canonical product identities. The standard notification and purchase filters follow the licence FKs. Existing report permissions apply on both endpoints.

The prior toolbar filtered Product View descriptions in React after loading its full row set. Import View used a backend description predicate. The separate HSN control used contains, and Product View applied it to the canonical product HSN list. Product View ignored Restricted and Min Qty. The shared form also lacked the 10 and 50 quantity options. The Planning editor already supplied a recursive tree, and the Planning backend already supplied normalization, duplicate and conflict validation, and matching.

## Preserved filter rules

| Filter | Default and evaluation |
| --- | --- |
| Min Balance | 200. Import rows use existing live item available value including the licence cap and condition-pool rules. Product View uses the existing live licence balance floor before pivot projection. |
| Min Qty | 0. A nonzero threshold applies after the bulk live quantity calculation. The threshold is inclusive. |
| Status | Active. Active requires the active flag and expiry strictly after today minus 30 days. Expiring Soon requires the active flag and expiry from today through day 30, inclusive. Expired uses expiry before today without an active-flag filter. All omits the status restriction. |
| Expiry From and To | Unset. Inclusive dates intersect the selected status. |
| Include and Exclude | Both empty. Include matches selected exporters and Exclude removes selected exporters. An excluded exporter is removed even if also included. |
| Restricted | All. Restricted and Not Restricted test the import row's boolean. |
| Purchase Status | The screen selects active master statuses plus Unassigned when the master is available. Multiple codes match any selected code. Unassigned matches a null licence status. Empty on Import View omits the restriction. Product View keeps the pivot's historical omitted-status fallback. |
| Norms | Empty. Import View matches any selected primary norm on a linked canonical name. Product View scopes the pivot by export norm and counts each licence once. |
| Notification | Empty. Multiple codes match any selected code. |
| Licence Numbers | Empty. The form accepts comma or whitespace-separated text and deduplicates it. Matching uses exact licence numbers. |
| Canonical Item Names | Empty. Import View matches linked Item Name IDs and Product View matches canonical product IDs. Both retain original import IDs. |
| Planning Status | All. Import View recognizes live plan rows and their explicit source IDs. Product View uses the existing product-level planning status. |
| Search | Empty. One SQL predicate matches case-insensitive description containment or HSN prefix. It applies with the standard filters and handles every term as text. |

## Rules and API changes

- `search` is additive on both report endpoints and the product drill-down. The toolbar waits 300 ms after the last edit. Older API-specific description and HSN parameters remain available where previously supported.
- `rule` accepts the Planning expression JSON shape. The field and operator allowlist is scoped to the report. The normalizer prunes empty nested groups, and an explicitly supplied empty root matches zero rows. Omitted `rule` applies no advanced selection. Invalid rules return HTTP 400 with a `rule` message.
- Within a rule, ALL and ANY retain Planning's grouping, case folding and whitespace normalization. The HSN rule engine also normalizes punctuation, whereas universal HSN search is a literal prefix. Norm emptiness uses the absence of any linked primary SION. For a multi-norm import row, a full tree is evaluated for each linked norm context and the row qualifies if any context matches.
- In the editor, valid drafts update the matching-row preview after a short debounce. Apply puts the rule in the shareable URL. Named sets are saved in the browser's local storage. Search and standard filter selections also survive reload through the URL.
- Optional JSON `page` and `page_size` return a slice of the qualified rows with `count` for the full scope. Product requests page product rows, or import rows with `include_items=1`. The JSON page size is capped at 200. Excel requests ignore paging.
- Product View scopes the pivot input licences by applicable SQL predicates and selects canonical identities and original source rows from that projection. The pivot attribution formulas, financial balance calculations and source references are shared with the existing engine.

## PostgreSQL and performance

No migration or index was added. The import description and HSN FK have B-tree indexes, and the HSN code has a unique text index. A leading-wildcard description predicate across a joined OR cannot use the description B-tree. M2M selection uses `EXISTS` for direct Item Names and Norms. Financial values, quantity and plan data continue to use bulk reads. Existing query-count regression tests cover the report views.

A local PostgreSQL `EXPLAIN ANALYZE` used 200,000 synthetic imports and 2,000 HSNs in temporary tables. For search `00004200`, the broad query returned 124 results in 40.5 ms, using a hash join and a sequential scan of the import rows. Scoping to 30 licences reduced execution to 0.42 ms with an import licence index scan of 1,200 candidate rows. The HSN-only prefix used an index scan in 0.15 ms. These timings cover the search predicate and exclude pivot and financial projection time.

Exact advanced-rule normalization uses the shared Python evaluator over streamed SQL candidates. The current paginated API slices after the report computes live balances and aggregate counts. The browser still loads the full filtered result for grouped sorting and workbook export. End-to-end production-scale response time and memory therefore remain acceptance items.

## Verification scope

The focused integration matrix covers all six balance thresholds, all eight quantity choices, all four statuses, inclusive expiry bounds, include/exclude conflicts, both restricted values, eight purchase status codes and Unassigned, canonical names, notifications, norms, exact licence numbers, combined filters, and universal search with grouped rules. The operator tests exercise every exposed comparator, Planning normalization, malformed rules, empty groups and duplicate prevention. Existing report regressions cover financial values, mapping identity, query counts, export columns, and planning splits. Frontend tests cover debounce, reset, URL hydration, nested groups, named rule sets, live preview, loading and errors, filtered requests, pagination, and all-row export.

The test matrix uses representative intersections of the controls. A complete Cartesian enumeration, production data verification and a production-scale end-to-end benchmark were outside the executed matrix. Repository-wide results are recorded in the acceptance update.

## Files changed

| Area | Files |
| --- | --- |
| Report APIs and selection | `backend/apps/license/api/views/item_report.py`, `item_report_products.py`, `backend/apps/license/services/item_report_matching.py`, `item_report_products.py` |
| Shared Planning | `backend/apps/license/services/sion_rule_engine.py`, `frontend/src/api/planningRuleApi.ts`, `frontend/src/pages/planning/ExpressionTreeEditor.tsx` |
| Report UI and request state | `frontend/src/pages/reports/ItemReport.tsx`, `itemReport/ItemReportFilters.tsx`, `ItemReportRules.tsx`, `reportQueryString.ts`, `ruleState.ts`, `ruleRequestError.ts`, `useItemReportData.ts`, `useItemReportFilters.ts`, `useItemReportProducts.ts` |
| Workbook presentation | `backend/apps/core/exporters/excel/cell_formats.py`, `backend/apps/license/services/exporters/item_report_wpc.py`, `frontend/src/pages/reports/itemReport/exportLicenceItems.ts` |
| Regression tests | `backend/apps/license/tests/test_item_report_matching.py`, `test_item_report_products.py`, `test_item_report_view.py`, `test_item_report_wpc.py`, `frontend/src/pages/reports/ItemReport.products.test.tsx`, `itemReport/exportLicenceItems.test.ts` |

## Acceptance results

| Check | Executed result |
| --- | --- |
| Focused backend Item Report | 58 passed on the final focused run, including raw and product XLSX, the standard filter matrix, field operators, numeric and alphabetic search across both branches, pagination and the canonical mapping regressions. |
| Frontend gate | Lint, TypeScript, 1,126 unit tests across 159 files, and production build passed. The workbook test reopened the actual generated file to check typed dates, Indian grouping, precision and leading zero identifiers. |
| Django and backend static checks | System and migration checks passed. Repository Flake8 passed. Changed Python files passed Ruff. Repository Ruff reported four unused imports outside the changed files. |
| Backend repository tests | 245 passed and one failed. The architecture test reported the Allotment import of private `condition_pool._parse_pct`. |
| Backend app tests | 4,408 passed, 17 failed and one expected failure. The serial gate executed 1,428 cases before the remaining 2,998 cases ran in six workers. Failures were in ledger attribution, canonical mapping, planning, pivot reconciliation, signals, licence overview, stored quantity, BOE query budgets and the inventory report. The Planning waterfall assertion reproduced when the original evaluator was substituted in memory. |

Final acceptance is open. The requested report behavior passed its focused checks. The broader backend suite is red, the SPA still loads the full qualified result, and the exact Planning matcher runs over streamed candidates outside SQL. Only the search predicate received a production-sized synthetic query-plan check.
