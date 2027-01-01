# SION Unification: Final Delivery Report

Branch `feature/fix-to-production` (pushed). Date 2027-01-01.

## 1. Original architecture
Two independent rule systems, not duplicates of each other:
- **Planning** (`SionPlanningRule`, `sion_planning_execution.py`, `canonical_planning_service.py`): allocates import-item quantities per SION norm. Already DB-driven, with SPLIT_BY_PERCENT strategy.
- **Pivot** (`PivotCategoryRule`, `pivot_rule_engine.py`): classifies licence lines into report columns.
- Each had its own JSON condition-tree walker/validator, its own editor UI, and a legacy hard-coded E132 classifier (`e132_plan.py`, 40/60 veg-oil split) in production services.

## 2. New architecture
- One shared condition-tree walker (`services/sion/condition_tree.py`) used by both engines.
- One read-only rule catalog (`services/sion/rule_catalog.py`): list rules, explain a line, preview a percentage split.
- One condition editor component (`components/condition-tree/ConditionTreeEditor.tsx`) behind both editors.
- A `/sion/:tab` workspace (Overview, Planning, Rules, Item Mapping, Allocations, Validation, History) plus a sidebar entry.
- **Not merged, on purpose:** planning allocation and pivot classification stay separate engines; they solve different problems.

## 3. Modules merged
Condition evaluation/validation (backend), condition editor (frontend), rule discovery/explain (new shared API).

## 4. Duplicate logic removed
- Two tree walkers -> `condition_tree` (public names, exceptions and messages unchanged).
- Two editor implementations -> one component (151 -> 70 lines of wrappers + 88 shared).
- Hard-coded `e132_plan.py` moved out of production to `apps/license/tests/legacy/` as a test-only golden oracle; seed command owns its own constants.

## 5. New services
`services/sion/condition_tree.py`, `services/sion/rule_catalog.py`, `views/sion_rules.py`, `serializers/sion_rules.py`.

## 6. Models and migrations
None. `ActivityLog.module` is free text, so the approved `PIVOT_RULE` type needs no migration. No data was written to `lmanagement`.

## 7. APIs
- New: `GET /api/sion-rules/` (filters: norm, kind, active), `POST /api/sion-rules/explain/` (read roles allowed via `LicenseReadOnlyPermission`).
- Changed: pivot rule create/update/delete/reorder now write `PIVOT_RULE` audit rows (reorder stores old and new order). Audit failure never fails the request.
- Existing endpoints and response shapes unchanged.

## 8. Frontend
`/sion` workspace, Rules-page "Explain a line" panel, sidebar "SION Workspace" (LICENSE_MANAGER), shared condition editor, 390px overflow fix found by the new layout smoke test.
Item Mapping, Allocations and History tabs are link cards, not embedded pages.

## 9. Tests executed
- Backend `apps/license` full suite (mid-work): 2252 passed, 4 xfailed, 0 failed.
- After e132 move: 660 passed, 1 xfailed (selected subset). After audit change: 31 passed (rules API + pivot rule API).
- Frontend: typecheck and eslint clean on touched files; vitest 74 passed (condition-tree, planning, pivotRules); routes+components 86 passed.
- **Full backend suite (2027-01-01, after all SION commits):** 3683 passed, 4 xfailed, 0 failed, 3m28s (`pytest -n 4 -x`, own test DB). Run on the working tree, which also held uncommitted changes from other work (BOE, trade, item_pivot), so it does not isolate the SION commits.
- **Full frontend vitest (2027-01-01):** 128 files, 853 tests passed, 0 failed, 8s. Run on the working tree, so it may include uncommitted frontend edits from other work.

## 10. Playwright
- `sion-workspace.real.spec.ts`: 10/10 passed (runs 3 and 4; run 2 failed once with an empty split preview, cause not found).
- `condition-editor-layout.real.spec.ts`: first run 3/4 (real 390px overflow bug), fixed, second run 4/4.
- Screenshots and logs: `docs/sion-unification/e2e/`.
- Not covered: rule export (none exists), split-row editor UI, rule reorder/delete in the UI.

## 11. QA findings and fixes
- Independent reviewer: approve, no blockers.
- Fixed: explain never previewed a 40/60 split for real rules (strategy `SPLIT_BY_PERCENT` not checked); explain 403 for viewers; reorder audit lacked old order; 390px editor overflow.

## 12. Remaining issues / owner decisions
- **E132 rules 58 vs 69 overlap (corrects an earlier wrong entry that called them mutually exclusive):** rule 69 is an OR of NOTs, so a line with HSN 0406 but no "0406" in the description still satisfies it. Evaluated with the engine: a 0406 + 1513 line with no CHEESE matches BOTH 58 and 69 (39 does not). Priority (58 p5 over 69 p7) decides today, so no double plan is observed, but it is not exclusive by condition. 39 vs 58 is exclusive (CHEESE). Decision for the owner: see `OWNER_DECISIONS.md`. Nothing changed.
- Brief's Rules 80/69/81 do not exist; real data is rule 58. Tests use a mirror fixture.
- Legacy oracle prices differ from DB rule 58 (Cheese 5.50 vs 7.00); parity test compares quantities only.
- Pivot vs `e132_plan` classification parity is an xfail (fresh DB has no E132 pivot rules).
- Old-vs-new historical output comparison not run (engines equivalent by construction).
- Activity Log `?module=` filter: browser check found the page ignored it; fixed (`ActivityLog.tsx`) and verified by `activity-log-module-filter.real.spec.ts` (1/1). After "Clear" the URL still carries `?module=` until reload.
- Deleting the legacy oracle is deferred until DB rules are proven equivalent.

## 13. Git
Mine: `b1272a94`, `6bb5f82b`, `9f66b61a`, `e490543e`, `fbc23afd`, `d93ff7a4`, `641f7d53`. Other commits in the range (`3f244625`, `2040d673`, `7d115435`, `cc2b61fe`) came from other work.
