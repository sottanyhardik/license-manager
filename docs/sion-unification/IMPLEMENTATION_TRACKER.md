# Implementation tracker (2027-01-01)

Rules for every package: no commit or push (owner commits); re-read a file right before editing; do not touch `item_pivot_service.py`, `test_pivot_trusted_totals.py`, `test_seed_browser_2509_command.py`, BOE, trade or docs screenshots; unique `TEST_DB_NAME` per pytest run; no writes to `lmanagement`; browser tests only via `scripts/test/run_data_bearing_browser_e2e.sh` with `PYTHON_BIN=backend/.venv/bin/python LM_E2E_BACKEND_PORT=8731`; Decimal only; thin views; existing API shapes unchanged; no migration.

## Checklist basis
The original 16-point brief text was not in my input. I rebuilt the 16 points from the brief phrases quoted in the task and audits (flow, plan controls, mapping priority, Not-verified, stage separation, views, filters, rules). If the owner's numbering differs, renumber; the evidence column stays valid.

## Checklist: 2 done, 10 partial, 4 missing (evidence read from code and audits; nothing re-run by the architect)

| # | Point | State | Evidence | Closed by |
|---|---|---|---|---|
| 1 | Licence to export items to SION resolution in one view | partial | `SionPlanningRuleViewSet._resolve_sions_for_license` (`views/sion_planning_rule.py` L670), `planning-norms`; no licence-scoped read API (EXISTING_SYSTEM_AUDIT A1.2) | BE-READ, FE-PLAN |
| 2 | Rules per SION with priority/version, explain a line | done | `services/sion/rule_catalog.py`, `/api/sion-rules/`, `test_sion_rule_catalog.py`, `test_sion_rules_api.py`, `/sion/rules` tab | - |
| 3 | Import-item mapping order (HSN, hierarchy, description, synonym, rule, manual) | partial | `utils/item_matcher.py` filters, no ranking, synonyms unused (CONFLICTING_RULES) | OD-5, OD-6; not built |
| 4 | Mapping method, confidence, approval, history | missing | M2M has no fields (DATABASE_DEPENDENCY_MAP) | OD-4; not built |
| 5 | "Not verified" status | missing | no non-test hit in `backend/apps` | BE-READ derives a read-only badge; persistence is OD-4 |
| 6 | Unmapped / multi-match detection | missing | no query or endpoint lists them (CONFLICTING_RULES 9) | BE-READ, FE-MAP |
| 7 | Plan all | done | `licenses/{id}/auto-plan/`, `plan-sion`, `plan-license`; `test_auto_plan_license_api.py`, `test_canonical_planning.py` | - |
| 8 | Plan selected | missing | no endpoint; per-row Save submits all rows | OD-3; not built |
| 9 | Edit quantity | partial | `PlanningEditor` inline edit with caps; `saveGroup` full replace drops provenance | OD-3; not built |
| 10 | Recalculate | partial | Auto plan and signal replan only; no row recalc; rule save does not replan | OD-7; not built |
| 11 | Reset to engine plan | partial | only Auto plan, which wipes edits; the overview will show engine vs saved so the difference is visible | BE-READ, FE-PLAN (display only) |
| 12 | Save | partial | `bulk-upsert` works (`test_item_plan_bulk_upsert.py`), full replace, no approval | OD-1, OD-3 |
| 13 | Planning, approval, allotment, utilization distinct | partial | Save writes only `LicenseItemPlan` (audit A1.3); no approval stage | OD-1; new endpoints tested as no-write |
| 14 | Views: licence, export item, import item, rule, summary | partial | licence and summary exist in pivot; others missing (PIVOT_RULE_INVENTORY 2) | BE-READ, FE-PLAN |
| 15 | Filters; no recomputation in pivot or React | partial | pivot lacks item/HSN/rule filters; 12+4+7+5 recompute points | filters in BE-READ; recompute removal is OD-8 |
| 16 | One engine; E132 39/58/69 regression tests | partial | engines share the walker; `test_e132_split_parity.py` covers a rule-58 style split only; no test loads the real 39/58/69 expressions (SION_RULE_INVENTORY 5) | TEST-E132 |

## Packages (smallest set)
Order: TEST-E132 and BE-READ in parallel; then TEST-BE and FE-MAP; then FE-PLAN.
Ownership is disjoint: every path appears in exactly one package. Backend paths are under `backend/apps/license/`.

### BE-READ (backend) - DONE 2027-01-01 (backend only)
Delivered: `GET /api/licenses/{id}/plan-overview/`, `/mapping-review/`, `GET /api/license-item-plans/views/?group_by=licence|export_item|import_item|rule`. Tests: `tests/test_license_plan_overview_api.py` (6 passed, unique TEST_DB_NAME). Not done: mapping-review `candidates` (no ranking exists, OD-5/6); rule outcome SHADOWED is derived from waterfall skip_reason WATERFALL_*.
Goal: read-only licence plan overview, mapping review and plan views (UNIFIED_ARCHITECTURE 3.1-3.3), composed from existing services. No writes, no ActivityLog, no migration.
Owns: NEW `services/sion/licence_plan_overview.py`, `services/sion/mapping_review.py`, `services/sion/plan_views.py`, `serializers/license_plan_overview.py`, `views/license_plan_overview.py`; EDIT `urls.py` (three route lines only).
Depends on: none.
Steps: grep `.claude/index` for `plan_sion`, `rule_catalog`, `_resolve_sions_for_license`, `LicenseItemPlanViewSet`; reuse, do not copy; permission `LicenseReadOnlyPermission`.
Done when: the contract in UNIFIED_ARCHITECTURE 3 is met and TEST-BE passes.

### TEST-BE (tests)
Goal: prove BE-READ.
Owns (NEW): `backend/apps/license/tests/test_license_plan_overview_api.py`, `test_sion_mapping_review.py`, `test_license_plan_views_api.py`.
Depends on: BE-READ.
Cases: NO_EXPORT_MANIFEST and MULTI_SION warnings with 200; engine plan equals `plan_sion(persist=False)`; Decimal strings at 3dp; mapping statuses MAPPED, NOT_VERIFIED (missing HSN), MULTI_MATCH, UNMAPPED; counts of `LicenseItemPlan`, `AllotmentItems` and import-item `available_quantity` unchanged after every GET; viewer allowed, anonymous refused; each `group_by` and filter.

### TEST-E132 (tests)
Goal: pin the real E132 39/58/69 semantics.
Owns (NEW): `backend/apps/license/tests/e132_real_rules_fixture.py`, `test_e132_real_rules_regression.py`.
Depends on: none.
Cases: the truth table in SION_RULE_INVENTORY section 3 using the stored expressions verbatim; 39 exclusive of 58 and 69; 58 and 69 overlap (characterisation, labelled pending the E132 overlap entry in OWNER_DECISIONS.md); 58 (p5) shadows 69 (p7) and a source line is planned once; `explain_line` for a CHEESE line, a plain PKO line and a 58 line (40/60 split preview sums to the input). Do not edit `sion_fixtures.py` or existing tests.

### FE-MAP (frontend)
Goal: mapping review panel for the Item Mapping tab.
Owns (NEW): `frontend/src/pages/sion/MappingReviewPanel.tsx`, `MappingReviewPanel.test.tsx`, `sionPlanApi.ts` (types and calls for all three BE-READ endpoints).
Depends on: BE-READ contract.
Rules: display server values only; status badge with text, not colour alone; no approve button; 390px layout check.

### FE-PLAN (frontend) - DONE 2027-01-01
Goal: licence-first Planning tab and wiring.
Owns: NEW `frontend/src/pages/sion/PlanningTab.tsx`, `PlanningTab.test.tsx`; EDIT `frontend/src/pages/sion/SionWorkspace.tsx` (Planning and Item Mapping panels only) and `SionWorkspace.test.tsx`; EDIT `frontend/e2e/sion-workspace.real.spec.ts` (add one licence-first case).
Depends on: BE-READ, FE-MAP.
Rules: Auto plan uses the existing `auto-plan` API behind a confirm dialog stating it replaces the saved plan and creates no allotment; engine vs saved side by side; group-by switch calls plan-views; no React recomputation of quantities; no edit to `PlanningEditor.tsx` or `ItemPivotReport.tsx`.
Browser check: one run through `scripts/test/run_data_bearing_browser_e2e.sh` only.

## Excluded (business decision needed, see OWNER_DECISIONS.md)
OD-1 approval stage; OD-2 multi-SION plan; OD-3 manual edit precedence (plan selected, row recalc, saveGroup fix); OD-4 mapping metadata and approve action; OD-5 multi-match policy; OD-6 synonyms; OD-7 replan on rule save; OD-8 pivot recompute removal and stage filter; OD-9 strategy spelling. The E132 58/69 overlap entry was already in OWNER_DECISIONS.md.

## Progress log
| Package | State | Evidence |
|---|---|---|
| BE-READ | not started | - |
| TEST-BE | done (uncommitted) | 23 passed: overview, mapping review, plan views, sion rules API (TEST_DB_NAME=test_lm_testbe_1) |
| TEST-E132 | done | backend/apps/license/tests/e132_real_rules_fixture.py, test_e132_real_rules_regression.py (6 passed); characterisation only, no planner run |
| FE-MAP | done 2027-01-01 | vitest src/pages/sion: 5 passed; tsc and eslint clean on owned files; not wired into the Item Mapping tab (FE-PLAN); 390px not checked in browser |
| FE-PLAN | done 2027-01-01 | vitest src/pages/sion 12 passed; tsc and eslint clean; e2e sion-workspace.real 11 passed via harness |
