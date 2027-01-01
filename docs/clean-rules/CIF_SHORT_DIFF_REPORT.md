# CIF-short before/after diff (Increment 11)

Date 2027-01-01. READ-ONLY analysis on the local `lmanagement` DB (re-synced periodically; numbers are a snapshot).
Question: what changes if "keep quantity, lower rate" (owner decision 2027-01-01) is applied to every planning path?

## Method
`docs/clean-rules/evidence/cif_short_diff.py` (run with `manage.py shell < ...`):
1. **Now:** `SionPlanningExecutionService.plan_sion(sion, persist=False)` for E1, E5, E126, E132.
2. **Variant:** the same module, built in memory only, with the two affordability reductions in `add_line` removed
   (`remaining_waterfall_cif / price` and `item_cif_before / price`), so the planner emits the full quantity at the rule price.
3. Both sets of lines are pushed through `CanonicalPlanningService._run_waterfall` (the pure allocation step that already implements
   keep-quantity / lower-rate), the variant with opening CIF capped at the planner's reconciled ceiling (`new_plan_cif_ceiling`).
4. Compared per licence/import item/rule. Every run ran inside a rolled-back transaction; `LicenseItemPlan` count 2255 before and after. No repo file was modified.

## Result (552 licences compared)
| SION | licences changed | lines changed | planned qty now -> variant | planned CIF now -> variant |
|---|---|---|---|---|
| E1 | 179 / 488 | 303 | 17.72M -> 22.09M (+25%) | 53.40M -> 54.88M |
| E5 | 149 / 281 | 155 | 12.03M -> 17.56M (+46%) | 26.46M -> 26.75M |
| E126 | 11 / 15 | 11 | 1.95M -> 2.14M (+10%) | 7.14M -> 7.13M |
| E132 | 21 / 88 | 21 | 17.38M -> 19.92M (+15%) | 37.60M -> 37.57M |

- No licence exceeds its CIF ceiling under either version (0 of 552), so the variant does not overspend.
- 330 lines become "more quantity at a lower rate". Effective rate as a share of the rule price: median 23%, 10th percentile 1%, 90th 91%.
  220 lines fall below 50% of the rule price, 79 below 10%, **15 at exactly 0**; 201 lines have their quantity at least tripled.
- 18 lines newly appear at a 0.00 rate (quantity-only cap lines); 47 tiny remnant lines (< 1 kg) disappear.
- 66 lines (E1 60, E5 6) keep the same rate but gain quantity and CIF (+1.70M total): CIF the current planner leaves unspent is now used.
- Worst examples: E132 licence 3411008159, 180,611 kg at 0.70 -> 1,431,395 kg at 0.08; E1 licence 1310049729, 13,416 kg -> 86,516 kg at 2.50 (+182k CIF).

## What it means
The canonical stage already does keep-quantity / lower-rate; the STANDARD path pre-shrinks quantity before it gets there, which is why
the two disagree. Applied literally, the decision turns many partly-funded plans into whole-quantity plans at very low effective rates,
which (a) raises planned quantity 10-46%, (b) claims import quantity that other rules or items could otherwise use, and (c) makes
unit-price columns in the pivot/planned report drop sharply. Plan CIF barely moves (within 3%).

## Limits of this analysis
- E132 uses the strategy path (`build_theoretical_strategy_plan`) for persistence; here it was pushed through the standard canonical step, so E132 figures are approximate.
- Only the quantity pre-shrink was varied; downstream consumers (Item Pivot attribution, allotment caps that treat plan qty as a cap) were not re-run.
- Preview uses live balances at run time.

## Options for the owner
1. **Apply as decided, everywhere** (largest change; expect the numbers above on next replan).
2. **Apply with a floor:** keep quantity only when the effective rate stays above X% of the rule price (or the CIF shortfall is under Y%); otherwise reduce quantity as today. Needs X/Y from you.
3. **Apply to the canonical/pivot path only** and leave STANDARD as is (two behaviours remain).
Nothing has been changed in the application.
