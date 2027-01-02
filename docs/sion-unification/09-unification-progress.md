# SION unification: progress (2027-01-02)

Branch `feature/fix-to-production`. Nothing here is committed unless the git log says so.
Audit set (read-only, written 2027-01-02): `00-current-state-audit.md`, `01-rule-engine-specification.md`,
`02-planning-engine-specification.md`, `03-downstream-dependency-map.md`, `04-migration-plan.md`.

## Baseline (before this round of changes)
- Backend `apps/license/tests apps/allotment/tests apps/bill_of_entry` (`-n 4`): 2574 passed, 2 xfailed;
  1 failed + 1 error in `test_license_ledger_package_jobs.py` from a duplicate-username collision between
  workers (the file passes 5/5 on its own; not SION).
- Frontend vitest: 132 files, 864 tests passed.

## Done in this round
| Change | Evidence |
|---|---|
| Pivot column order is derived from the planning rules (priority, split members in order), then stored columns | `pivot_rule_engine.planning_column_orders`, `test_planning_drives_pivot_columns.py` (fails without the change) |
| `GET /api/pivot-column-orders/effective/?norm=` names the rule behind each column | same test file; live E126/E132 checked |
| Planning workbench **Columns** tab and **Classification rules** tab; `/sion/rules` redirects to `/sion/planning?view=pivot-rules`; the standalone Rules tab is removed from `/sion/:tab` | `PivotColumnsTab.test.tsx`, `SionWorkspace.test.tsx`; checked in the browser on E126 |
| Bug: editing a planning rule silently dropped `cif_restriction_percentage` (view copied 8 named fields) | `test_sion_rule_update_fields.py` (failed before the fix: 200 but value stayed NULL) |
| Reordering pivot rules saves on drop and queues a re-plan for the planned licences that moved column | `test_pivot_rule_preview.py::test_reorder_queues_a_replan_...` |

## Measured, and why the pivot columns were NOT re-keyed by plan item name
Live active plan lines whose pivot category differs from the plan's item name: A3627 12/99, E1 1086/1488 (73%),
E126 3/37, E132 210/329 (64%), E5 460/713 (65%). Most are deliberate grouping, e.g. `DWP/SWP` vs `DWP`,
`PKO` vs `PALM KERNEL OIL`, `CITRIC ACID` vs `CITRIC ACID / TARTARIC ACID`. A blanket switch would rename most
columns on E1/E5/E132. The per-plan-item view the brief asks for (one row per canonical planned item) should be the
new Planning tab, fed by `license-item-plans/views/?group_by=import_item`, with the existing pivot columns untouched
until the owner decides.

## Not done (ordered; see 04-migration-plan.md)
1. Plan version + rule-execution audit fields (migration steps 1-4). No plan version exists; every replan hard-deletes the licence's rows.
2. Saving a SION planning rule queues no replan (OD-7; needs a throttle: up to ~570 E1 licences).
3. Pivot still re-derives classification, split cells and balances (03-downstream-dependency-map R1-R12); allotment cap vs pivot BOE usage can disagree.
4. BOE validates its target against the rules, not the plan.
5. Unified Import Item Pivot tab, Planning Dashboard tab, Rule Execution and Audit tab.
6. Playwright spec for the merged workspace; data dry-run migration (no data was written to the database).
