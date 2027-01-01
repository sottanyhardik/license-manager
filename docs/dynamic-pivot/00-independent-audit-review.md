# Independent review of Phase-1 audits (01, 02, 05)

Method: working-tree source read at cited lines (no DB, no tests run). Status per claim.

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1 | item_groups registration reuses stale `key` (svc:519-526) | CONFIRMED (P0 stands, by reasoning; not executed) | Second `for plan in plans_by_license[...]` (svc:519) never assigns `key`; line 524/526 use the `key` left by the LAST iteration of the first plan loop (svc:303). Every plan registers under that one key via `setdefault`, carrying the FIRST plan's name/sion/category/priority. A licence with plans in categories X and Y registers only `Y:sion` (labelled with plan-1 name); `X:sion` has a cell but no `item_groups` entry unless another licence in the same notification/purchase-status group or an unplanned item registers it. Columns/totals/summary (svc:625-630, 665-668) iterate `item_groups`, so X is dropped. Sub-claim in 01 R-01 "and from the previous licence if no plans" is REFUTED: both loops iterate the same `plans_by_license[license_obj.id]`, so an empty first loop means an empty second loop. |
| 2 | Fallback gives whole source usage to every target lacking mapped usage (svc:323-327) | CONFIRMED | Condition is `not boe_qty and not allot_qty and not is_percentage`; sums `usage_totals` of all `source_items` with no target attribution. Two targets sharing a source both get the full usage. Extra miss: `billed_qty/billed_cif` (svc:328-329) are ALWAYS whole-source, even when mapped usage exists, so billed double-counts across targets sharing a source. Also fires when mapped usage is legitimately zero. |
| 3 | Licence balance_cif vs Financial balance | CONFIRMED | Displayed: `max(total_cif - debited_cif - allotted_cif, 0)` (svc:589), debited/allotted from `usage_totals` (svc:259-260; no billed, no purchase/sale/opening). Filter: `calculate_financial_balance_for_licenses` (view:731-735) = Opening + Purchase - Sale - BOE - Allotments. `LicenseDetailsModel.get_balance_cif` (models/core.py:330) documents Financial as THE authoritative balance, so the pivot row shows a non-authoritative number. Group total (svc:623) sums the floored per-licence values. |
| 4 | Billed inconsistencies; `_merge_plan_cell` drops billed | CONFIRMED | Merge sums list (svc:98-118) excludes `billed_qty`, `billed_cif`, `item_cif_cap`, `has_item_cif_cap`; new distinct sources contribute debited/allotted but not billed, so `_add_balance_fields` (svc:32-43, which subtracts billed_cif) overstates balance. Licence totals omit billed; cell used-qty includes it (svc:548); item-summary (item_pivot_item_summary.py:85-87) omits billed -> three definitions of "used". |
| 5 | ARO counted as allotted | CONFIRMED | `get_item_usage_for_items` (item_usage.py:103,146) filters only `bill_of_entry__isnull=True`, no type filter, no partial-allocation netting. `get_outstanding_allotment_totals` (balance_calculator.py:~905-910) restricts to type AT and treats ARO as debited. Pivot allotted/debited split therefore differs from stored item fields. |
| 6 | Cache not invalidated by plan/BOE/allotment/trade/mapping | CONFIRMED | `view:item_pivot*` appears only at cache_signals.py:82,105,120,277 (import item, export item, import-item M2M, ItemNameModel). BOE/RowDetails (131,157), Allotment (191,209), LicenseDetails (33), HSCode (287), PurchaseStatus (305) do not; no signal for LicenseItemPlan, SionPlanningRule, LicenseTrade*. TTL 300 s (view:635). `registry_version()` only covers classifier rules. |
| 7 | Dead code | CONFIRMED, count PARTIAL | `generate_report` returns at view:792 (`return ItemPivotService.build(...)`); code after it through the end of `_build_license_row` (view:1298-~1845) is unreachable except via tests (`test_item_pivot_balance_consistency` calls `_build_license_row`). Measured ~1,050 lines for those two; 01's ~1,300 only holds if the legacy Excel branch/helpers are counted. `ItemPivotAggregationService` (item_pivot_aggregation.py:24): zero importers in backend/frontend (grep). |
| 8a | `license_balance_mv` multiplies rows | CONFIRMED | materialized_views.py: LEFT JOIN `bill_of_entry_rowdetails` and `allotment_allotmentitems` both via `lii`, then SUM both, GROUP BY licence. |
| 8b | No saved-view/report-definition model | CONFIRMED | Case-insensitive grep over backend/apps (excl. migrations/tests) = no files. |
| 8c | jsonschema | CONFIRMED absent | Not in backend/requirements.txt, requirements-test.txt, requirements_python314.txt; not importable in local env. 02's "verify" hedge is right; use DRF serializers. |
| 9 | Spot-checks | 12/12 accurate | IPS:32-43, 168-179 (mapped_usage), 190-191, 303, 318-322, 323-327, 373, 404, 442-445, 452, 589; IPIS:85-87; IU:103,146; view:618-635, 724-735, 792. No wrong line cites found. |

## Missed or contradictory
- Billed double count across targets sharing a source (svc:328-329) is not called out in 01/05 (05 F-05 covers only the fallback).
- Item-summary projection omits billed while the service includes it (05 row 21 notes it; 01 does not) - the three "used" definitions should be reconciled in one table.
- `canonical_item_id` of merged cells = first plan only (05 row 23 notes); the R-01 stale key makes the column label come from plan 1, compounding it.
- Balance definition: 01 treats balance_cif generically; 05 separates Customs vs Financial correctly. 01/02 should adopt 05's definition and the 05 "displayed vs filtered" finding (F-01).
- Not verified by execution: R-01 repro, query counts (~13), perf claims.

## Verdicts
- 01-existing-system-audit.md: accept with corrections.
- 02-data-architecture.md: accept (hedge on jsonschema stands; state it is absent).
- 05-financial-validation.md: accept with corrections (add billed whole-source double count; confirm ARO wording).

## Required corrections
1. 01 R-01: delete the "previous licence if no plans" parenthetical; state exact mechanism (first-plan metadata under last key; other categories orphaned) and add a failing test before any fix.
2. 01 R-06: restate dead-code size as ~1,050 lines (view:794-1845) plus legacy Excel; list it separately.
3. 01/05: add billed whole-source double count (svc:328-329) next to F-05.
4. 02: change jsonschema note to "not in requirements; use DRF serializers".
5. All three: unify "used" and "balance" definitions in one table (cell vs licence vs summary vs Financial).
6. Mark R-01, F-05 as "reasoned, not reproduced" until a test exists.

## Corrections applied (2026-12-31)
- 01: R-01 rewritten (exact stale-`key` mechanism, "previous licence" claim removed, failing test required, status "reasoned, not reproduced"); R-06 and key finding 7 restated as ~1,050 dead lines (view:794-1845) plus legacy Excel listed separately; new row R-02b (billed whole-source, svc:328-329); shared used/balance table added before section 6; ~13 query count and R-11 perf marked unexecuted.
- 02: jsonschema note (section 6) now states it is absent from all requirements files and not importable, use DRF serializers; shared used/balance table added at end of section 1.
- 05: F-05 marked "reasoned, not reproduced"; new F-05b (billed whole-source double count); shared used/balance table added before section 4.
