# 06 - Implementation plan and file ownership

Rules for all packages: no commits (owner commits); re-read files right before editing (tree has owner edits in `item_pivot_service.py`, `test_pivot_trusted_totals.py`, `test_seed_browser_2509_command.py` - do not touch); unique `TEST_DB_NAME` per agent; no writes to `lmanagement`; Decimal only; keep all existing URLs/response shapes.

Order: BACKEND-CORE -> (BACKEND-API, TESTS in parallel after CORE interface lands) -> FRONTEND.

## WP1 BACKEND-CORE
Goal: shared walker + catalog facade; both engines delegate; behaviour identical.
Owns (create/edit):
- NEW `backend/apps/license/services/sion/__init__.py`, `condition_tree.py`, `rule_catalog.py`
- EDIT `backend/apps/license/services/pivot_rule_engine.py` (evaluate/validate_condition delegate only; keep `Match`, cache, public names)
- EDIT `backend/apps/license/services/sion_rule_engine.py` (evaluate_expression/validate_expression delegate only)
Must not touch: `item_pivot_service.py`, `sion_planning_execution.py`, `e132_plan.py` (except an optional deprecation comment in docstring), models, migrations.
Steps: (1) grep symbols/dependents for both engines; (2) write `condition_tree` per doc 04 section 4; (3) delegate, keep exception types; (4) `rule_catalog.list_rules`/`explain_line` reusing existing query shapes (`SionPlanningRule` + rows prefetch; `rules_for`/`classify_scope`); (5) run existing engine tests.
Done when: existing pivot + sion engine tests pass unmodified; TESTS WP1 corpus passes.

## WP2 BACKEND-API
Owns: NEW `backend/apps/license/views/sion_rules.py`, NEW `serializers/sion_rules.py` (or inside existing serializer module if convention), EDIT `backend/apps/license/urls.py` (one `router.register` line), EDIT `views/pivot_category_rule.py` (audit hook only).
Depends on WP1 signatures. Views thin. Permission `LicensePermission`. Contract: doc 05.
Done when: API tests (WP4) pass; existing `test_pivot_category_rule_api.py` and planning-rule API tests unchanged and green.

## WP3 FRONTEND
Owns: NEW `frontend/src/services/api/sionRuleApi.ts`; optional NEW read-only panel `frontend/src/pages/reports/pivotRules/RuleCatalogPanel.tsx` (explain-a-line box on the existing Pivot Rules page) and one import line in `PivotRulesPage.tsx`.
Not in scope: shared ConditionEditor refactor (phase 2), any change to `ItemPivotReport.tsx` or planning workspace.
Done when: `tsc`/lint clean on touched files; component renders with mocked API (vitest if present).

## WP4 TESTS
Owns (all NEW): `backend/apps/license/tests/test_sion_condition_tree.py`, `test_sion_rule_catalog.py`, `test_sion_rules_api.py`, `test_e132_split_parity.py`, `test_product_definition_parity.py`; fixture helper `backend/apps/license/tests/sion_fixtures.py`. Details in doc 07.
Must not edit existing tests.

## Explicit follow-ups (not built)
- Shared ConditionEditor; item_matcher/e132 derive from pivot rows; retire `e132_plan`; owner decision on active split 58 vs standalone CHEESE 39 / PKO 69 overlap.
