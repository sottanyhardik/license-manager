# Pivot and Item Report inventory (Audit C)

Method: index-guided code reading only. No source edited, no tests run, no DB writes. File:line references are from the working tree on 2027-01-01 (it also holds other people's uncommitted edits to `item_pivot_service.py`).

## 1. What exists

| Surface | Backend | Frontend | Data source |
|---|---|---|---|
| Item Pivot JSON | `views/item_pivot_report.py::ItemPivotReportView.get` -> `generate_report` (returns at L793 via `ItemPivotService.build`) | `pages/reports/ItemPivotReport.tsx` (1956 lines), `itemPivotReportUtils.ts`, `ItemPivotFilters.tsx` | persisted `LicenseItemPlan` (active, not deleted, not cancelled) + `get_item_usage_for_items` + `ItemBalanceCalculator` + `LicenseBalanceCalculator` |
| Item Pivot Excel | `export_to_excel_streaming` (L1846) | none | same `generate_report` payload, then re-summarised in the view |
| Item Report | `views/item_report.py::ItemReportView` (+ `export_to_excel`) | `pages/reports/ItemReport.tsx`, `itemReport/*` | live item balances (`ItemBalanceCalculator`, `available_value_bulk_map`), persisted plans |
| Pivot column rules | `PivotCategoryRule` via `services/pivot_rule_engine.classify_product` | `pivotRules/*` | display grouping only |
| Planning rule link | `plan.planning_rule`, `planning_rule_priority`, `allocation_provenance` | cell fields `planning_rule_id/name/strategy/priority` | planning output read-only |

## 2. Brief views vs what exists

| Brief view | Status | Evidence |
|---|---|---|
| Licence-wise | Covered. Rows are licences, grouped by notification + purchase status (`group_key`, L~548). | `ItemPivotService.build` output `groups[].licenses[]` |
| Export-item-wise | Not a view. Export items are only summed into licence `total_cif`; no per-export-item breakdown. | `total_cif = sum(export cif_fc)` |
| Import-item-wise | Partial. Columns are product-category x SION, not import lines. Lineage is kept in each cell's `source_items`, but the UI does not offer it as a view. | cell key `f"{category}:{sion}"`; `_source_item_row` |
| Rule-wise (by SION planning rule) | Gap. Columns are `PivotCategoryRule` categories. Planning rule is only an attribute (`planning_rule_id/name/strategy`, used for sort priority and as an `item_summary` prefix). No grouping, no filter, and the UI does not link to `/api/sion-rules/` or `explain_line`. | `grep rule` in `ItemPivotReport.tsx`: only a link to `/reports/item-pivot/rules` |
| Summary | Covered, two layers: `project_item_summary` (`item_pivot_item_summary.py`) and global `summary`/`grand_total`. | `item_pivot_service.py` end of `build` |
| Filters | Partial. Pivot accepts `sion_norm`, `company_ids`, `exclude_company_ids`, `min_balance`, `license_status`, `expiry_date_from/to`, `purchase_status`, `license_numbers`. Missing vs Item Report: item name, HSN, description, notification, restricted flag, min available qty, planning rule, planning status. Item Report has `item_names, hsn_code, product_description, norms, notification_numbers, is_restricted, min_avail_qty`. | views `get()` param lists |
| C969 flat entitlement | Covered (`_c969_entitlement_report`), built from import lines, not plans. | service end |

## 3. Where the pivot or React recomputes business quantities

Severity: H = a second calculation engine for a stored/shared result, M = derived display maths that can drift, L = presentation only.

### Backend: `ItemPivotService.build` (`services/item_pivot_service.py`)

| # | Location | What is recomputed | Sev |
|---|---|---|---|
| B1 | L~255-285 | Builds `cif_restriction_by_sion_item` from `SionPlanningRule` rows itself. Tests `strategy == "SPLIT_BY_PERCENT"` but the planning write path (`views/sion_planning_rule.py` L71, L215, `planning_usage_reconciliation` compare `SPLIT_BY_PERCENTAGE`) uses `SPLIT_BY_PERCENTAGE`. Both spellings exist in `core.py` L1463/L1481 (`SplitByPercent` choices). The percentage-row restriction branch only fires for rules stored with the old spelling. Needs owner/Agent check of which spelling production rows carry before changing. | M (possible silent miss) |
| B2 | L~380-410 | Percentage target `total_qty = base * pct / 100` fallback; `own_excess_qty`; `adjusted_total_qty = target + own_excess - excess_other`; `balance_qty` for percentage and non-percentage cells. Planning and `planning_usage_reconciliation` also compute percentage excess, so the same rule lives twice. | H |
| B3 | L~395 | Source-usage fallback: when no mapped usage, falls back to whole source item usage (`usage_totals`). Can attribute usage to a cell that was not the mapped target. Owner decision D2 ("NOT ATTRIBUTED") is not represented here. | M |
| B4 | L~430-445 | `canonical_item_cif_capacity = source_cif * adjusted_qty / source_qty` (proportional CIF) and `restriction_value = source_cif * pct / 100`. | M |
| B5 | L~447-520 | Unplanned items: own `balance_qty_unplanned = total - boe - allot - billed`, floored at 0. Same formula duplicated in `c969_balance_qty`. | M |
| B6 | L~586-605 | Per-cell `available_qty`, `balance_qty_after_plan`, `over_utilized_*`, `over_planned_*`, `remaining_qty`, and the issue list. Not read from `plan_utilization` / `planning_usage_reconciliation`. | H |
| B7 | `_add_balance_fields`, `_unit_price` | Per-cell `balance_cif` and `unit_price` (2dp half-up). The balance-qty floor is applied in several places; `balance_qty` in the cell can differ from `available_qty`. | M |
| B8 | totals block | Column totals of qty/CIF and `unit_price` re-derived from the summed totals. Group and global `summary` also derive `final_balance_cif`, `overdrawn_cif`, `over_planned_cif`, `planning_coverage_percent`. | M |
| B9 | `items` build | Second roll-up of the same cells into `items[]` (status, `planned_excess_qty`, `average_planned_unit_price`); third roll-up inside `project_item_summary`. Three aggregations of one matrix. | M |
| B10 | `project_item_summary` | RUTILE-only `unit_balance_*`, priority pick, exception counts. It says it consumes cells verbatim, which holds, but it is another aggregator. | L |
| B11 | `item_pivot_aggregation.py` | `ItemPivotAggregationService` has no non-test importer (dead, a separate aggregator). | L |
| B12 | `build` | The `LicenseItemPlan` filter is `is_active, not deleted, not cancelled`. There is no lifecycle or approval-state filter; the pivot shows any active plan line as "planned". Planning, approval, allotment and actual stages are not distinguished. | M |

### Backend: export and dead code in `views/item_pivot_report.py`

| # | What | Sev |
|---|---|---|
| V1 | `_summary_unit_price` converts to `float` and divides; `_item_summary_subtotal`, `_item_summary_rows_*`, `_build_notification_summary` (L267-405) re-sum and re-derive in the view. The Excel path therefore has its own maths, separate from `project_item_summary`. The code comment claims "no plan/usage arithmetic in the spreadsheet path", but summing and unit price are done here. Float, not Decimal. | H |
| V2 | `_effective_planned_cif/_quantity` (L233-262): manual-vs-norm selection, falling back to `available_quantity` for quantity. Only reachable from the legacy branch. | L (dead) |
| V3 | `generate_report` body after the `return` at L793 (about 500 lines to L~1290) is unreachable: the old `licenses_by_norm_notification` builder, with its own cell maths. The legacy Excel branch (L2025+) is reachable only if `"groups" not in report_data`, which never happens. Candidate for removal by the owner; not deleted here. | L (dead code, risk of confusion) |
| V4 | `min_balance` filter (L~720-737) reads live balances per licence; int-typed, so a Decimal threshold is truncated by `_safe_int`. | L |

### Frontend: `ItemPivotReport.tsx`, `itemPivotReportUtils.ts`

| # | Location | What is recomputed | Sev |
|---|---|---|---|
| F1 | `itemPivotReportUtils.ts` `summaryUnitPrice` = `planned_cif / balance_qty` in JS float. The backend already emits `unit_price` (balance CIF / balance qty, RUTILE) and `average_planned_unit_price`. The UI formula is a different definition (planned CIF / balance qty), so two unit prices exist. | H |
| F2 | `itemSummaryRowsFromMatrix`: `total_cif = sum(licence total_cif)` with `Number()`; `itemSummaryDisplayRows` overrides `balance_qty = available_qty`, `balance_cif = null`; `itemSummarySubtotal` re-sums every column (and unit price) in float; `sumItemSummaryGroups` re-merges across notifications and re-sums `total_cif`. Backend already sends `grand_total.item_summary`, `item_summary_totals`, and a subtotal is derivable there. | H |
| F3 | `ItemSummaryTable` (L231-250) `distinctCif` sums licence `total_cif` again (same value as F2/B8). | M |
| F4 | `FioriSummary` cards read `summary.*` verbatim (good) but `grand_total` row is `sumItemSummaryGroups` (F2), not the backend value. | M |
| F5 | `visibleItemFields`/`hasPivotValue` hide columns where every value is 0: uses `Number()`. Presentation rule, no quantity derived. | L |
| F6 | `pivotNumber` floors negatives with `Math.max(n, 0)` for display. A negative backend value (overdraw) is displayed as 0; the exception is shown elsewhere. | M |
| F7 | Legacy render (L863-1690, ~800 lines): `.toFixed`, `totalQty`, `totalAvail`, `totalPlanned`, `restriction` sums etc. Only rendered when `groups` is not an array, which the backend no longer returns. Dead but contains client-side maths and a parallel layout. | L (dead) |

### Item Report (`views/item_report.py`, `itemReport/*`)

| # | Location | What | Sev |
|---|---|---|---|
| R1 | L~220-235 | `float()` conversion of quantity, CIF, balance; `unit_price = cif_fc / quantity` else `available_balance / available_quantity`. Decimal rule broken; fallback unit price is a separate formula. | H |
| R2 | L~345-360 | Planned qty/CIF re-summed from `LicenseItemPlan` per import item (active, not deleted, not cancelled) with a planning-split (`planned_splits`) built in the view; does not use `plan_utilization`. Same active-flag filter as pivot, no lifecycle stage. | M |
| R3 | L~129-148 | Live item available CIF capped at licence balance (D-A). Uses the shared calculators (good) but the `min_balance` / `min_avail_qty` filter is applied in the view; `min_avail_qty` is parsed with `float()`. | L |
| R4 | `ItemReportTable.tsx` L383-404, `ItemReportTotalsBar.tsx` | Totals of `available_quantity`, planned qty/CIF, unique-licence CIF computed in the browser from floats (`reduce`). Backend sends no totals. Filter is page-wise (`priorPageGroups`), so totals can also depend on what is loaded. | H |
| R5 | `ItemReportTable.tsx` L43-47 | `Number().toLocaleString` 3dp/2dp display: matches the qty 3dp rule but via float. | L |

## 4. Cross-view consistency risks

- Pivot "available qty" (B6) vs Item Report `available_quantity` (`calculate_available_quantity_for_items`) use different code; pivot also has a whole-source fallback (B3). They can disagree for the same licence/item.
- Pivot unit price (B7/F1) and Item Report unit price (R1) are three different definitions.
- Pivot shows all active plan lines (B12). Item Report too (R2). Neither distinguishes planned / approved / allotted / actual stages beyond separate usage columns; saving a plan does not consume entitlement, which is consistent, but a "proposed vs committed" label is missing.
- `PivotCategoryRule` (display) vs `SionPlanningRule` (planning) are separate rule sets; `rule_catalog.list_rules` and `/api/sion-rules/explain` exist but the pivot does not call them, so a cell cannot currently say which planning rule or pivot rule put it there, except via `planning_rule_id`.
- E132: the real rules are 39 CHEESE, 58 VEG OIL 40/60, 69 PALM KERNEL OIL (mutually exclusive). Pivot has no E132 `PivotCategoryRule` rows (see 01-existing-system-audit); E132 only has a display sequence. Category of an E132 cell therefore comes from the generic classifier, not from rules 39/58/69, and the 40/60 split shows only as two planned cells via `allocation_provenance`.

## 5. Proposed fixes (not done; source edits are out of scope for this audit)

Ordered by value and risk. Each keeps API shapes additive.

1. Backend emits `planned_unit_price`, `subtotal`, and `grand_total.item_summary_subtotal` (Decimal strings); React and Excel consume them; delete F1/F2/V1 maths. (H, moderate)
2. Make the pivot read cell status and excess from `plan_utilization` / `planning_usage_reconciliation` instead of B2/B6. Needs a parity test over the existing fixtures first (tests `test_a3627_item_pivot_e2e`, `test_pivot_trusted_totals` exist).
3. Item Report: return Decimal strings and backend totals; remove browser `reduce` totals (R4) and `float()` (R1). Confirm the consumer `ItemReport.test.ts` shapes.
4. Decide B1 strategy spelling against production data (read-only SELECT) and normalise through one helper.
5. Add `planning_rule_id` and `rule_kind` filters plus a rule-wise grouping on the pivot, linking to `explain_line`. Additive only.
6. Remove dead code V3/F7/B11 once the owner agrees.

## 6. Decisions needed (not invented here)

- Unit price definition for the pivot summary (planned CIF / balance qty vs balance CIF / balance qty vs planned CIF / planned qty). The UI currently uses the first; RUTILE backend uses the second.
- Whether the pivot should show only approved/committed plan stages, or all active lines with a label (B12). Lifecycle stages beyond `is_active/is_deleted/is_cancelled` are not in the model.
- Whether the whole-source usage fallback (B3) should remain, given decision D2 (NOT ATTRIBUTED).
- Whether negative balances display as 0 (F6) or as a shortfall.

Evidence: no commands beyond `grep`, `sed`, and file reads were run. Nothing here is test-verified.
