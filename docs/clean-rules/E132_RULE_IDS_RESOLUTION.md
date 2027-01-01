# E132 rule ids 80 / 69 / 81: resolution (Increment 17)

Date 2027-01-01. READ-ONLY on the local `lmanagement` DB (snapshot). No rule data was changed (owner applies rule edits in the UI).

## 1. What the ids mean
Rule ids are database keys, not constants. The local DB has 78 rules, max id 79, and **no rule 80 or 81** (nothing is named that either).
The directive's specification maps to these rules *by meaning*:
| Directive | Meaning | Local rule |
|---|---|---|
| "Rule 80" | E132 VEG OIL split: PALM KERNEL OIL 40% / CHEESE 60% | **58** (`SPLIT_BY_PERCENT`, priority 5, rows PKO 40 @1.80 / CHEESE 60 @7.00) |
| "Rule 69" | independent single-item PKO | **69** (no strategy, priority 7, price 1.80) |
| "Rule 81" | independent single-item CHEESE | **39** (no strategy, priority 4, price 7.00), by elimination |
If production numbers them 80/69/81, the same invariants apply; they are now checked by meaning so the ids do not matter.

## 2. Tool: `manage.py check_e132_rule_invariants [--norm E132]` (read-only, exits non-zero on violation)
Service `apps/license/services/e132_rule_invariants.py`, 6 tests. It verifies: exactly one active split "VEG OIL" with rows PKO 40 + CHEESE 60 (= 100);
active standalone PKO and CHEESE rules, single-item (no strategy, no percentage rows, not in the split's group);
and that **no real import line is claimed by two of the three rules** (violation) and, as warnings, no hypothetical probe line either.
Run it on production before and after any rule edit.

## 3. Finding: the split and standalone PKO rule overlap on real lines
On the local DB the check fails: **28 real E132 import lines match both rule 58 and rule 69** (e.g. HSN 15119020/15141120/15132110 with descriptions
such as "Edible Vegetable Oil/Fats / Frying Fat (HSN 0406) / Palm based"). Cause: rule 69's first clause is
`(HSN NOT starts 0406) OR (description NOT contains 0406)`, the complement of "both", while the split triggers on `(HSN starts 0406) OR (description contains 0406)`.
A line with an HSN of 15xx but a description that mentions 0406 satisfies both.

Practical effect today: **none**. A preview of the E132 plan (rolled back, nothing saved) shows the 11 overlapping lines that receive a plan are planned only by rule 58
(priority 5 runs before 69's priority 7, and the split's 40% + 60% consumes the whole source quantity). It is a latent risk: if the split could not be funded
(CIF exhausted), the unused quantity would fall through to rule 69 as 100% PKO. That is the mixing the directive forbids.
(Supersedes the earlier note that 39/58/69 are mutually exclusive; the other session already corrected it in 4cf1109c.)

## 4. Proposed fix (owner applies in the rule editor; validated, not applied)
Change rule 69's first clause operator from `OR` to `AND`:
`(HSN NOT starts 0406) AND (description NOT contains 0406)` AND `(HSN starts 1513 OR description contains 1513)`.
The editor's own validator accepts it. Verified in memory against all 814 real E132 lines (`evidence/e132_rule69_fix_check.py`):
| | now | with the fix |
|---|---|---|
| lines rule 69 matches | 132 | 99 |
| overlapping pairs (58/69, 39/69, 58/39) | **28** | **0** |
| lines 69 gains | | 0 |
| lines 69 loses | | 33 (28 overlaps, now the split's alone, + 5 below) |

## 5. Open business question (5 lines)
5 real lines, all "Edible Vegetable Oil … Fats - Cheese (04069000" with HSN 15132110 (import items 34365, 34370, 34375, 34380, 34385; licences 0311052393/4/5),
mention both oil and cheese. The split excludes them (`description NOT CONTAINS CHEESE`), the CHEESE rule needs an HSN starting 0406, so today only rule 69 plans them (100% PKO).
After the fix **no rule would match them**. Options: (a) accept that they are unplanned; (b) relax the split's `NOT CONTAINS CHEESE` so mixed oil+cheese lines are planned 40/60
(then CHEESE-only lines stay with the CHEESE rule); (c) leave rule 69 as is and accept the latent overlap. This needs your decision; (b) changes how those lines are planned.
