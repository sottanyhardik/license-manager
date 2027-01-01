# Duplicate Rules

_Merged from `audit-parts/` on 2027-01-01 (branch feature/fix-to-production). Code-read only: no tests run, no DB queried; line numbers as of audit._

Same rule in several places. Each needs: pick authority, centralize, replace callers, regression test, delete obsolete copy.

## License / DFIA / CIF-FOB-FX (LIC)

| # | Rule | Copies | Verdict |
|---|---|---|---|
| D-1 | Null threshold `< 100` | signals.py:316, tasks.py:615, sync_licenses.py:37, core/scripts/calculate_balance.py:210, dashboard.py:142,262 (>= 100.00) | Identical value, 6 literals; no shared constant. Rule "balance < 100 USD" |
| D-2 | `is_expired` derivation | signals.py:300, tasks.py:652, sync_licenses.py:204, validation_service.py:325 (helper) | Identical logic, 4 copies |
| D-3 | Licence credit | balance_calculator.py:92, models/core.py:293/:300 (via calculator), MV SQL :46, `calculate_item_credit_debit` :1799 | Same math, ORM + SQL |
| D-4 | Available value single vs bulk | models/core.py:1059 vs condition_pool.py:250 | Duplicate by design, "kept in lock-step" only by docstring; not contract-tested (tests cover each, 9 + 2 files) |
| D-5 | Item attributed balance single vs batch | balance_calculator.py:1749 vs :1769; bill_of_entry/serializers.py:70 re-batches again | Duplicate |
| D-6 | Hidden-BOE exclusion | `exclude_hidden` (balance_calculator.py:44) used at most sites; `annotate_and_exclude_hidden` direct at models/core.py:1020, condition_pool.py:103; NOT applied in core/scripts/calculate_balance.py:32-45 | Partial duplicate; one site missing (C-6) |
| D-7 | Unlinked-allotment filter | Balance Engine helper (balance_calculator.py:896) vs raw `allotment__bill_of_entry__isnull=True` at models/core.py:1032, condition_pool.py:107, models/core.py:1008 (fallback) | Legacy partial-allocation-unaware copy (C-4) |
| D-8 | Calculation pipeline for licence balance cache | signals.py:281, tasks.py:596, sync_licenses.py:160, update_balance_cif.py:122, core/scripts/calculate_balance.py:164 | 5 writers of `LicenseBalance.balance_cif` / flags; same source formula, different flag side-effects (C-2) |
| D-9 | CIF = INR / rate conversion | canonical_ledger_service.py:1297-1310, reconcile_license.py:100-105 (same helper logic) | Identical, 2 copies |
| D-10 | Default billing % 7.9 | FE constants.js:80-81, FE pages/TradeForm.tsx:149,390 (literals) | Duplicate; backend default is 0 (trade/models.py:551) |
| D-11 | Expiry warning days | FE constants.js:16 (30), FE Dashboard.tsx:86-88 (30/7/15) | Conflicting 30 vs 15 for "warning" |
| D-12 | Money rounding helpers | `quantize_2dp` (balance_calculator.py:39), `round2` FE (PlanningEditor.tsx:63; allocationMath.ts:19), trade `q2` | Equivalent HALF_UP at 2dp backend; FE uses Math.round (half away from zero for positives, float) |

## BOE / Allotment / Reconciliation / Trade (BAR)

| Dup ID | Rule | Locations | Identical? |
|---|---|---|---|
| D-01 | $20 buffer (ALT-09) | `paired_allocation_max.py:7`, `views_actions.py:1270,1420`, `allocation_service.py:65`, `validation_service.py:119,219`, `views_actions.py:602,1011` | Value same (20); logic not shared, 7 literals. Display ones use `float()+20` |
| D-02 | Final-settlement logic | `paired_allocation_max.py:46-58` vs `views_actions.py:1267-1270,1414-1420` | Re-implemented, slightly different (see C-02) |
| D-03 | cif_inr = cif_fc*rate | model `core.py:158`, view `views_actions.py:1265`, command `update_exchange_rate.py:69,88,109,116`, FE `useMasterFormCalculations.ts:182`, `TradeForm.tsx:474` | Backend model/view identical (HALF_UP); command differs (HALF_EVEN); FE float |
| D-04 | allotted qty/value/balance | `core.py:174-209`, `views.py:209-216`, `serializers.py:39-42`, `views_actions.py:1153-1160,1651-1660` | Same formula, four code paths (perf projections) |
| D-05 | Exchange-rate from BOE totals | `models.py:263,330,519`, `serializers.py:279`, `views_export.py:875` | Different precision/rounding (C-04) |
| D-06 | Unit price ceil 3dp | `core.py:153`, FE `useMasterFormCalculations.ts:155,172,193` | Same intent; FE float (C-01) |
| D-07 | Invoice numbering | `models.py:74` vs `models.py:431` | Different algorithms (C-07) |
| D-08 | Trade line amount | `models.py:558-566` vs FE `tradeFormHelpers.ts:94-102` | Identical by design (DEF-009), exact math; only exact mirror in scope |
| D-09 | Remaining balances | `reconciliation/allocation_service.py:68-200` (4 near-copies) | Same pattern; parameterised differences intentional |
| D-10 | BOE invoice stamping | `trade_service.py:457` vs `trade/serializers.py:531-537` | Not identical, see C-06 |
| D-11 | Allotment service layer | `allotment/services/allocation_service.py`, `validation_service.py` vs views_actions | Legacy; zero callers outside `services/__init__.py`; parallel formulas |
| D-12 | Tolerances | `settings.py:584-585` (1.00 / 1.000), `license_balance_ledger_builder.py:28` (10.00), `paired_allocation_max.py` (0.01 / 20), FE `allocationMath.ts:16` (0.005) | Four different tolerance schemes |

## SION / Planning / Pivot / Item Report (SPP)

| # | Duplicated rule | Copies | Identical? |
|---|---|---|---|
| D1 | Boolean condition tree + validation | `sion_rule_engine.py:154-216`, `pivot_rule_engine.py:45-110` | No (different leaf vocab; see C10) |
| D2 | E132 PKO/Cheese 40/60 | `e132_plan.py:85`, `sion_legacy_configurations.py:134`, DB rule 58 rows | No (C1-C3) |
| D3 | Percent split solver | `sion_planning_execution.py:907`, `percentage_group_solver.py:13` and `:105`, `split_by_percentage_planner.py`, `split_by_percentage_requirement_calculator.py`, `sion_percentage_capacity.py` | No (rounding differs, C5) |
| D4 | Unit price (balance CIF / balance qty) | `item_pivot_service.py:43-48`, `item_pivot_item_summary.py:42-44` | Yes |
| D5 | "Summary unit price = planned CIF / balance qty" | `frontend/src/pages/reports/itemPivotReportUtils.ts:67`, `views/item_pivot_report.py:120-123` | Yes between them; differs from D4 (C7) |
| D6 | Planning tolerance constants | `planning_tolerances.py:9-11`, `item_pivot_item_summary.py:11`, `plan_normalization.py:5`, `license_balance_ledger_builder.py:28` | No (C6) |
| D7 | `allocate_step` / `_allocate_step` waterfall price primitive | `planning_allocation.py:28`, `e132_plan.py:244`, `e126_plan.py` | Same math, 3 copies |
| D8 | HSN normalisation | digits-only `e132_plan.py:94`; alnum-lower `pivot_rule_engine.py:46`; alnum casefold `sion_rule_engine.py:154-158`; `a3627_classifier.normalize_hsn` | No (letters in HSN differ) |
| D9 | CIF restriction allowed values {2,3,5,10} | `serializers/incentive.py:426`, `frontend/src/pages/planning/AllocationStrategyEditor.tsx:251-254`, `LicensePlanningWorkspace.tsx:376` | Yes |
| D10 | Percent total = 100 check | backend `serializers/incentive.py:596`, `sion_planning_execution.py:53-58` (exact); frontend `AllocationStrategyEditor.tsx:384` (tolerance 0.001) | Near (C11) |
| D11 | Pivot read engines | `services/item_pivot_service.py` (live) vs ~500 unreachable legacy lines after `return` in `views/item_pivot_report.py:792-1290` and `_build_license_row:1298+` | Dead code, float math |
| D12 | SPLIT_BY_PERCENT vs SPLIT_BY_PERCENTAGE spelling | model `strategy` choice `SPLIT_BY_PERCENT` (`models/core.py:1481`); `rule_type` and workbench serializer `SPLIT_BY_PERCENTAGE` (`models/core.py:1463`, `views/sion_planning_rule.py:71`, `database_driven_sion_planner.py:146`); pivot accepts both (`item_pivot_service.py:348`) | Two vocabularies for one concept |

## Dashboard / Reports / MVs / Celery / Backfills (RDH)

| Rule | Copies | Note |
|---|---|---|
| Null threshold 100 | signals.py:316, tasks.py:615, calculate_balance.py:210, sync_licenses.py:37, 2 reports, 2 dashboard lines, 2 FE strings | Extract one constant (e.g. `NULL_DFIA_THRESHOLD_USD`) |
| `_build_license_data` | active_licenses_report.py:~190-260 / expiring_licenses_report.py:~180-250 | Near byte-identical |
| Grouped XLSX/PDF export helpers | allotment/views_export.py vs bill_of_entry/views_export.py (`_text_response`, `_decimal_or_default`, `shorten_exporter`, `add_grouped_export_action`) | Copy-paste modules |
| Balance refresh | signals `update_license_flags`, tasks `update_all_license_balances`, cmd `sync_licenses`, cmd `update_balance_cif`, `calculate_balance.update_balance_values` also mutates is_null (:204-214) | 5 writers of balance_cif/is_null |
| Expiring windows | dashboard.py (count + list), MV, expiring report | Dashboard already shares one context (good) |
| 89.5 default | allotment/views_export.py:35, update_exchange_rate.py:19 | |

## Frontend (FE)

| Rule | Copies | Identical? |
|---|---|---|
| Trade line amount | tradeFormHelpers.ts:94 ; NestedFieldArray.tsx:143 ; backend trade/models.py:558 | No (BigInt half-up vs float toFixed vs Decimal) |
| Incentive amount | tradeFormHelpers.ts:101 ; NestedFieldArray.tsx:158 ; models.py:632 | No |
| Allotment CIF/unit price | useMasterFormCalculations.ts:115-176 ; AllotmentAction.tsx:589 ; PlanningEditor.tsx:774 ; allotment/models/core.py:149-158 | No (3 rounding modes) |
| round2 | PlanningEditor.tsx:63 (+EPSILON) ; allocationMath.ts:18 (none) ; AllotmentAction.tsx:589 (inline) | No |
| Number formatters | numberFormatter.js ; PlanningEditor.tsx:66-67 (en-US) ; LedgerTab.tsx:154,168 ; itemReport/ItemReportTable.tsx:42-46 ; reconciliationHelpers.ts:47 ; license-balance/licenseBalanceHelpers.ts:6 ; LicensesTable.tsx:576 ; MasterList.tsx:1111 ; AllotmentsTable.tsx:53 ; ItemPivotReport.tsx:195 ; SionNormReport.tsx:76 ; LicenseLedger.tsx:140 ; ItemReportTotalsBar.tsx:18-52 (en-IN inline) | No: en-US vs en-IN grouping, 2 vs 3dp for qty (PlanningEditor 3dp, numberFormatter 2dp) |
| toFiniteNumber | licenseLedgerData.ts:105 ; LicenseLedgerDetail.tsx:36 ; itemPivotReportUtils.ts:5 | Not verified identical |
| Licence expiry (+2y) | useMasterFormCalculations.ts:44 ; license/models/core.py:2192 | Similar; overwrite-vs-fill-empty differs |
| Item-report dedupe totals | ItemReportTotalsBar.tsx:25-52 ; ItemReportTable.tsx:390-404 | Same intent; separate code |
| HSN literal | see FE-11 | Identical literal |
| Expiry thresholds | Dashboard.tsx:86-88 ; constants.js:16 ; dashboard.py:131 ; filtersets.py:170,416 ; item_report.py:28 (15d grace) | No |

