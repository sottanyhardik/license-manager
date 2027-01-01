# DEF-018 options and impact analysis (2027-01-01)

> **Update 2027-01-01: owner approved option B. Implemented (uncommitted until review is closed).** Corrections to this draft found while implementing:
> - The acceptance criterion in section 7 was wrong for the variant "BOE->N1, allotment->N2 + one UNMAPPED allotment" (and for "BOE->N1, both allotments unmapped"). Option B restores *mapped* usage only. Unmapped usage that sits next to mapped usage on the same source is carried by no cell, exactly as before, and needs the D1/D2 rule (option C). Those two variants stay strict xfails (`test_l6_unmapped_usage_next_to_mapped_usage_is_carried_by_some_cell`).
> - Root cause confirmed by the fix: the two targets do land in one merged cell. Adding mapped usage for the second target turned the variants "BOE->N1, both allotments->N2" and "BOE->N2, both allotments->N1" green, plus "boe unmapped, both allotments->N2" (fallback cell then mapped row).
> - Review (`code-reviewer`, 2027-01-01) found a regression in the first implementation: repeated persisted plan rows for the SAME target and source would have had their mapped usage added twice (debited 400 instead of 200). Reproduced with a failing test, fixed by tracking mapped slices by (cell, target, sources); three regression tests added.
> - Known, out of scope: the result still depends on plan order when a mapped row and a whole-source fallback row share a cell (fallback after mapped is dropped). Same class as the unmapped-next-to-mapped xfails; option C.

# (original draft follows)

Status: analysis only. No code, rule or data was changed. Blocked on owner approval (financial attribution).
Branch: `feature/fix-to-production` @ `dcb52e93`. Nothing here merges or touches `feature/v5`.

## 1. The defect
Item Pivot drops usage (BOE debits, outstanding allotments) that is mapped to the *second* plan target of a source item that is planned into two or more targets.

Reproduced by 4 strict xfails in `backend/apps/license/tests/test_pivot_trusted_totals.py` (`test_l6_*`), fixture `_build_l6`:
source I1 (qty 1000 / CIF 4000) planned into N1 (600 / 2400) and N2 (400 / 1600); BOE 200/800 mapped to one target; allotments 100/400 and 50/200 mapped to the other or unmapped.
Hand ledger (and Item Report, which ignores mapping): BOE 200/800, allotted 150/600, balance 1000 - 200 - 150 = **650**.

| Variant | Pivot today |
|---|---|
| BOE -> N1, allotments -> N2 (+ one unmapped) | allotted 0/0.00, balance **800** (allotment usage dropped) |
| BOE -> N1, both allotments -> N2 | same |
| BOE -> N2, both allotments -> N1 | BOE disappears, balance **850** |
| Licence row vs cells | licence row still shows allotted 600; cells show 0. They disagree. |

Direction of error: availability is **overstated** (800 / 850 vs 650).

## 2. Where it comes from (from the earlier audit; re-read now, not re-proven by a debugger)
`backend/apps/license/services/item_pivot_service.py`
- `~L296-L350`: each plan row builds a candidate cell. Usage comes from `mapped_usage[(source_id, plan.item_name_id)]`; if a plan has none and is not a percentage split, it falls back to the whole source's usage (`usage_totals[...]`, L349-352).
- `~L434`: rows with the same `product_category:SION` key are merged with `_merge_plan_cell`.
- `_merge_plan_cell` (L101-L127): usage/entitlement fields are added only `if new_source_ids`, i.e. only when the candidate brings a source item the cell does not have. The comment justifies this as "repeated split rows have the same source entitlement/usage". That holds for the **fallback** (both rows carry the whole source's usage), but not for **mapped** usage, where each row carries a *different* slice.
- Both targets share one source, so `new_source_ids` is empty and the second row's mapped usage is discarded.
Not verified in this pass: that the L6 targets really land in one merged cell (the fixture comment says they get separate cells). Confirm with a debugger before implementing.

## 3. Who and what is affected
- Output surfaces (all use `ItemPivotService`): `/reports/item-pivot`, its Excel export, the per-notification Item Summary and the all-notification total, licence-level allotted/balance columns. Item Report is unaffected and stays correct, so today the two reports disagree for these licences.
- Not affected: licence CIF balance (`LicenseBalanceCalculator`), allotment/BOE writes, planning results, stored item balances.
- Prevalence on the **local** database (`lmanagement`, read-only counts; it may be a stale copy): 24 source items in 24 licences are planned into two or more targets; 9 of them have a BOE or allotment mapped to a target. So at most 9 source items are exposed (fewer if the mapped target is the first plan row). **Production prevalence is unknown**; the same queries should be run there by the owner.
- Risk if left: overstated availability on those licences in the pivot, which people may use when deciding allocations. The allocation engine itself does not read the pivot.

## 4. Options
| | Option | Change | Financial-rule impact | Effort / risk |
|---|---|---|---|---|
| **A** | Bring `feature/v5`'s pivot engine across (merge or cherry-pick) | ~1,184 added / 933 removed lines in `item_pivot_service.py`, `item_usage.py`, `item_report.py` (which v5 reworks); v5 is 105 commits ahead / 293 behind | Adopts D1-D3 **and** everything else v5 changed | Highest. Needs an explicit override of the no-merge rule. **Probe:** I ran this branch's `test_pivot_trusted_totals.py` against a temporary export of v5: 25 of 41 failed, 16 passed, including tests unrelated to DEF-018 (fixture building even fails with `ALLOTMENT_POOL_EXCEEDED`). v5 follows different rules from this branch's landed fixes (e.g. DEF-007 negative balances, DEF-016 ARO), so a port would silently change other figures. The probe does not show whether v5 fixes DEF-018 (it failed 2 of the 3 mapped variants there, but for fixture reasons). Not recommended. |
| **B** | Minimal local fix: add mapped usage once per transaction, keep the fallback dedupe | Mark each candidate cell's usage as `mapped` or `fallback`. In `_merge_plan_cell`, always add mapped usage fields (v5 does the same: "usage is transaction-deduplicated by the caller ... always added"); keep "once per source" for fallback usage. ~15-25 lines plus the 4 xfails become passing tests | No new rule: the already-approved mapping decides where usage goes; only the dropped part is restored. Conservation (each BOE/allotment counted exactly once) is the invariant. Unmapped rows on two STANDARD plans stay as today (D1 proportional split **not** implemented) | Low to medium. Touches the core pivot builder; needs the trusted-totals suite plus a reviewer with financial focus. |
| **C** | B plus owner decisions D1 / D2 (and N1, N4) reimplemented locally | B, plus proportional split of unmapped rows between fallback STANDARD plans by planned CIF (largest-remainder rounding), a NOT ATTRIBUTED row for usage mapped to an unplanned item, billed-without-BOE apportioned by split % | Implements the approved D1-D3 on this branch; changes figures for licences with unmapped usage on shared sources | High. Roughly v5's `apportion()` plus attribution code (hundreds of lines); needs the `cif-balance-auditor` (Opus) review the decision record asks for. Do as a separate change after B. |
| **D** | Leave, document | Keep the xfails; add a note on the pivot | None | Zero effort; the overstatement persists. |

## 5. Recommendation
**B now, C later as its own approved change.** B restores usage the engine already has and the Item Report already counts, introduces no new attribution rule, and lets the 4 strict xfails (`test_l6_*`) turn into regression tests. C is the right home for D1/D2/D3, because those are real rule changes that need their own reconciliation and review. A is not recommended: it drags in unrelated changes, and the probe shows it would not pass this branch's own oracles.

## 6. Decisions needed from the owner
1. Approve B (restore mapped usage to the second target; conservation as the rule), or choose A / C / D.
2. Confirm that, for a source planned into two targets, usage mapped to a target belongs in **that target's cell** (the existing mapping rule), rather than being split by plan share.
3. Confirm C (D1/D2/D3 locally) is wanted later, and whether it should precede the dynamic-pivot field registry. My view: yes, because dynamic grouping would inherit the attribution bug.
4. (Information) Run the prevalence counts on production to size the impact: source items with >= 2 plan targets and any BOE/allotment mapped to a target.

## 7. Acceptance criteria for B
- `test_l6_usage_mapped_to_the_second_target_is_not_dropped` (3 cases) and `test_l6_licence_row_and_cells_tell_the_same_story_for_mapped_usage` pass with `xfail` removed; the three passing `test_l6_*` cases still pass.
- For every L6 variant: total BOE 200/800 and allotted 150/600 appear exactly once across cells; licence row allotted = sum of its cells; balance = 650 and equals the Item Report.
- The whole `test_pivot_trusted_totals.py` stays green (37 pass now; the 5 xfails drop to 1, DEF-019 `test_l5`).
- `test_item_pivot_*` suites and the pivot Excel export tests unchanged and green.
- Browser check on a disposable DB: `pivot-render.real.spec.ts` 11/11 plus a new mapped-second-target case with the rendered balance equal to the Item Report.
- Independent review by `code-reviewer` and a financial reviewer; full baseline re-run; no change to stored balances or planning output.

## 8. Not covered here
DEF-019 (%-pool in the pivot cell), DEF-013 (paired SALE billed CIF), DEF-016 approval status, and the server-side item summary exports. The v5 comparison used only tests from this branch; no v5 behaviour was verified beyond that.
