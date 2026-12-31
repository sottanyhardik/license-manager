# Planning / mapping / SION audit (read-only, 2026-12-31)
Respects owner decisions (E126 no REBALANCE, CIF-short keeps qty, HSN/SION Not-verified policy, D1-D4, D-A..D-F, %-pool at allocation). Tolerances 200/500/100 and the 20.00 settlement buffer are treated as approved.

## Test coverage by rule (backend/apps/license/tests unless noted)
| Rule | Tests found | Verdict |
|---|---|---|
| E1 plan / auto-plan / classification | test_e1_plan, test_e1_auto_plan, test_e1_classification_sequence, allotment/test_allocate_items_e1_group_plan_cap | Covered |
| E5 | test_e5_plan, test_e5_auto_plan, test_e5_production_configuration, test_e1_e5_db_config | Covered |
| E126 | test_e126_plan, _auto_plan, _classification_sequence | Covered (confirm "no REBALANCE" asserted) |
| E132 | test_e132_plan, _auto_plan, _display_sequence | Covered; veg-oil wastage rebalance (`e132_plan.py:441`) assert-specific test not located |
| SION engine / profiles / percentage | test_sion_* (10+ files), test_sion_rule_isolation_audit | Covered |
| Planning tolerances 200/500/100 | test_planning_tolerances.py | Covered |
| Item Pivot totals/balance/query budget | test_item_pivot_* | Covered |
| Final settlement +20.00 buffer | allotment/test_module3_allocation_scenarios (#24-ish) | Partial: no exact-boundary test |
| Actual-target mapping | NONE | GAP |

## P1
1. `license/services/planning_actual_target_mapping.py` (`resolve_targets_for_source`:22, `apply_deterministic_target_mapping`:69, `validate_explicit_target`:94) has no test importing it; only two backfill management commands use it, and BOE `update` writes `planning_mapping_status` (`bill_of_entry/serializers.py:~310`) without calling `validate_explicit_target`. A user-selected target is stored as MAPPED_EXPLICIT with no check it belongs to the source row's legitimate set.
   Fix: call `validate_explicit_target` in the serializer; Test: unique target maps, ambiguous -> UNMAPPED_AMBIGUOUS, foreign target rejected, no mutation of qty/CIF (per owner "both mappings auto-replan; no agent DB writes").
2. Mapping change -> replan trigger: `replan_requests.py` exists (uses select_for_update) but no test ties a BOE/allotment mapping change to a replan request. Test: change mapping, assert one idempotent replan request, no duplicates on repeat save.

## P2
3. Item Pivot per-name availability multiplication (see financial-validation #7); no test with an import item mapped to 2 item names (check test_item_pivot_totals_and_selection_rule). Add one.
4. HSN/SION "Not verified" policy: no test located asserting missing HSN/SION -> mapped + Not verified, real conflict -> blocked, auto-link off. Verify via grep of `not_verified` in tests before adding.
5. E132 and E126 exact residual tolerance boundaries (199.999/200, 499.99/500, 99.999/100) tested for the helper only, not through each planner; add one parametrized boundary test per planner.
6. `planning_allocation.quantize_money` returns float; planner comparisons at 4dp can disagree with Decimal balances by 1e-4 (rate-derived). Return Decimal.

## P3
7. `sion_planning_execution` / `plan_lifecycle` use select_for_update (good); add a concurrency test that two simultaneous plan executions on one licence yield one active plan.
8. Documentation/test cross-ref: add a rule-to-test table in docs so "verified" rules (E1/E5/E126/E132) are traceable.

## Not checked
No tests were executed; coverage judged from file names and grep, not assertions. Per-rule assertion content (E126 no-REBALANCE, D1-D4) was not opened.
