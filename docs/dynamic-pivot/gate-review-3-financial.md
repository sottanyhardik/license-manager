# Phase 2 THIRD-PASS gate review - FINANCIAL INTEGRITY

Static read-only review. BODY text of 02, 03, 04, 09, 05 and `backend/apps/license/services/item_pivot_service.py` (svc). "Second-pass conditions applied" sections treated as unverified. Nothing executed.

## VERDICT: APPROVE WITH CONDITIONS (6 remaining doc-only changes; none needs an owner decision)

## 1. The 7 changes from gate-review-2 (BODY evidence)
| # | Status | Evidence |
|---|---|---|
| 1 one aggregation predicate | RESOLVED (SUM/MIN/MAX) | 03 s3.2 defines G, D(F), 4 clauses; 09 s3.2 sample (`summable_over [licence.number]`) now consistent; `first` and run-time assertion removed. Residual: `count`/count-distinct not under the predicate (see b). |
| 2 unit/currency/dp | RESOLVED | FieldSpec `unit` incl. `price`; physical unit honestly dropped (OD-19); default dp qty3 cif2 price2 pct3 ratio4 count0 (03 s3.2, s8.2). |
| 3 depends_on graph | PARTIAL | Mechanism in body (atoms -> OD -> transitive block). Atom set and test list miss fields (see a). |
| 4 09 samples | RESOLVED | 09 s3.2: `cell.balance_qty` draft_only/export_allowed false/unverified true; s3.12 meta uses only `cell.plan_qty`, unverified false, blocked_fields []. |
| 5 F1-F11 mapping | PARTIAL | 03 s16.1 exists; one wrong defect label (F3b) and the added fixtures have no hand values (see e). |
| 6 export numeric | RESOLVED | 03 s5.3 step 6 + 09 s3.14: quantized numeric cell, error cell EMPTY + status; "#DIV/0 text" now appears only as a prohibition. |
| 7 having | PARTIAL | Scope/effect defined (s5.3 3b); `totals.scope="pre_having"` exists only in the JSON; 04 has no label for it and 09 s3.14 export has none (see d). |

## 2. (a) depends_on coverage vs svc
Covered: usage/billed/balance/provenance/plan atoms; all cell usage and balance fields, licence debited/allotted/customs_balance, `issues*`, group/summary, top-level `items[]`.
MISSED (usage-derived or stored, not in blocked list or atom set):
- `cell.source_items[].{allotted_quantity,debited_quantity,available_quantity}` (svc:386-393): STORED item columns, a fifth usage source with no atom (needs `svc.stored_item`).
- `cell.own_excess_qty`, `cell.excess_other_item_qty` (svc:340-343, usage-derived), `cell.percentage_target_qty` (plan x pct; confirm closure).
- `cell.is_within_planning_tolerance` (svc:565, from available_qty).
- `cell.item_cif_cap`, `has_item_cif_cap`, `has_explicit_item_cif_cap` (provenance atom; per the spec rule provenance -> OD-01 blocks, yet they are in neither list).
- `cell.restriction_percent` (rule/plan lookup; plan-only, state it).

## 3. (b) The aggregation predicate on 5 configs (hand values from 05)
1. SUM(cell.balance_cif) by licence.number: FORBID `grain_violation` (cell.key collapsed, not in summable_over). Also blocked (balance atom). Hand: F1 cell sum 2,800.00 vs licence 8,800.00 (not equal, correctly never shown); F2 8,600.00 = licence 8,600.00 (equal but still forbidden; conservative).
2. SUM(cell.plan_qty) by category: FORBID. G={cell.product_category}; cell.key (and licence.number) collapsed; 09 lists plan_qty `summable_over [licence.number]` only. Predicate is hierarchy-blind, so category/SION/item.name group-bys are all rejected. Hand (F9 plans N1 300 + N2 200 = 500): not obtainable; allowed only grouped by cell.key. Safe but spec should state plan_qty-by-category is unavailable, or list `cell.key` for plan_qty (plan rows are distinct, so adding is sound).
3. AVG(unit_price): FORBID (no `avg` agg; unit_price allows `none`; 400). Hand F2 naive 8.00 vs weighted 6.88; substitute `safe_div(sum cif, sum qty)` gives 6.88 at dp 2 (price default dp 2), equals totals.items only at that dp.
4. COUNT DISTINCT(licence): NOT OFFERED (17.4 D, DEFERRED). Gap: `count(field)` is a grammar aggregate (s8.1) with no predicate clause; `count(licence.number)` on cell rows counts rows. Equals distinct licences only when grouped by cell.key (key unique per licence). F10: 2 licences; grouped by cell.key per-key count is correct, any other group-by is silently wrong. Needs a rule.
5. SUM of a licence-grain field across cells: FORBID (clause 2: licence grain allows agg `none` only). Hand F2: licence debited 1,400.00 equals cell sum only by coincidence (cells floored; licence not). No cross-licence total offered (DEFERRED) though the service emits one.

## 4. (c) Unit algebra and default dp, 3 formulas by hand
1. FC cif / INR cif: s8.2 "same class and currency -> ratio; any other pair -> 422 unit_mismatch": single answer REJECT. Minor: code may read unit_mismatch or currency_mismatch (`+ -` say currency_mismatch explicitly, `/` does not). Unreachable anyway (no INR field, INR results rejected). FC cif / FC cif -> ratio dp 4: F1 2,800/8,800 = 0.3182.
2. pct(a, 0): `pct = safe_div(100*a, b, null)` -> null (not an error), dp 3. pct(200,100)=200.000. Differs from `/`, which gives error `div_zero`: two defined, different answers by spec; single per form. OK.
3. if/coalesce on null: `if(plan_qty != 0, planned_cif/plan_qty, null)` with plan_qty null: comparison null -> condition null selects b -> null. Single answer. Gap: only a NUMBER literal is said to adopt unit/currency; `null` literal adoption is not stated, yet the spec's own example uses it. `coalesce(cell.unit_price, 0)` returns 0 (adopts price): F6b (qty 0 -> None) becomes indistinguishable from F7 ("0.00"); semantic hazard, not an algebra ambiguity.
Result: spec gives one answer for all 3; two wording gaps (error code; null literal).

## 5. (d) having / OD-18 default
Rows are removed but grand total/subtotals stay over the pre-having set. A financial reader looking at a filtered table will see a total that does not equal the visible rows. The label exists only as JSON `totals.scope` and `meta.rows_before_having`; 04 specifies no on-screen label and 09 s3.14 no export label. As written it CAN mislead in UI and Excel. Fix by spec text: UI and export must print "Total of all N groups before HAVING (M shown)" whenever `meta.having_applied`; or default to post-having recompute.

## 6. (e) F1-F11 mapping vs 05 fixtures
Match 05 (hand value == service or pivot-risk): F1, F2, F4, F4b, F6a, F6b, F10 pass; F3 xfail F-04 (ARO in allotted); F5 xfail F-03/F-02 (hand 740/2,960 vs pivot 700); F6d xfail F-01 (licence balance 10,000 vs Financial 8,800); F9 xfail F-05/F-10; F6c pending OD-06; F7 "0.00" correct (svc:46-50: qty>0, balance 0 -> "0.00"); F8 trivial; F9b guard; F11 ok.
WRONG: F3b is mapped to F-03/F-02. 05 s4 defines F-03 = billed vs direct-sale rule and F-02 = cell/licence billed; F3b is partial `BOEAllotmentAllocation` netting (A2 30/120 vs pivot 50/200), which 05 assigns to F-04 ("No BOEAllotmentAllocation partial netting"). Refuted; use F-04.
Strict-xfail pitfalls: F3 hand balance qty 830 equals the pivot (1000-170); F6d item-level debit equals pivot. xfail(strict) must assert the diverging figures only (F3 split allotted/debited; F6d licence balance) or it XPASSes and fails the suite.
Added fixtures (% plan, F-07 merge, items vs grouped, having order, Excel rounding, items[] vs summary) have no hand-worked values.

## 7. (f) 05 s3 fourth "used" row: STILL MISSING (confirmed)
05 "Shared definitions" has cell, licence, item-summary projection, Financial. The service's fourth definition is top-level `items[]` (svc:673-693), `actual_qty = boe + allotted + billed`. Row text needed:
| Top-level `items[]` (per bucket, across licences) | qty = SUM(cell.debited_qty)+SUM(cell.allotted_qty)+SUM(cell.billed_qty), no per-cell floor; CIF = max0(SUM boe_used_cif+allotted_cif+billed_cif) | `available_qty = max0(SUM total_qty - used)`; `balance_qty_after_plan = max0(available - SUM plan_qty)`; `available_cif_before_plan`/`balance_cif_after_plan` always None | **included** | svc:673-693 |
New defect to log with it (reasoned): `actual_contributing` tests `cell["available_qty"] < 0` and `contributing` tests `cell["balance_qty_after_plan"] < 0`, but both are floored at 0 (svc:550-551, 564), so `items[].status` never becomes over_utilized/over_planned and `actual_excess_qty`/`planned_excess_qty` are always 0.

## REMAINING REQUIRED CHANGES
1. 03 s3.2: add atom `svc.stored_item` and block/classify the fields in s2 above (source_items stored qty, own_excess/excess_other, is_within_planning_tolerance, item_cif_cap family, percentage_target_qty, restriction_percent).
2. 03 s16.1: F3b -> F-04; state strict-xfail asserts only diverging figures (F3 split, F6d licence balance).
3. 03 s3.2/s8.1: define `count`/count-distinct under the predicate (forbid on cell rows unless grouped by cell.key, or add `count_distinct` with a licence-grain rule); state plan_qty-by-category is unavailable or add `cell.key` to its summable_over.
4. 04 + 09 s3.14: mandatory on-screen and Excel label when `having_applied` ("total before HAVING over N groups, M shown"), or flip OD-18 default to post-having recompute.
5. 05 s3: add the items[] row above and the F-12 defect (items[] status never fires); add hand values for the new fixtures.
6. 03 s8.1/8.2: say `null` literal adopts unit/currency in if/coalesce; give `/` currency mismatch one code; warn that coalesce(unit_price,0) conflates None with "0.00".

Caveats: static only; F-05/F-05b/F-12 reasoned, not reproduced.
