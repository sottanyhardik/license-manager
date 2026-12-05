# System Final Acceptance

Generated: 2026-12-02

## Acceptance Status

**NOT COMPLETE**

The audit, remediation, repository-wide verification, independent review, and final acceptance remain incomplete. Safe remediation has been performed for several isolated technical defects, but broader backend verification, current Playwright failures, and the newly scoped pivot/planning work still block acceptance. The four approved owner-decision items have focused backend verification evidence.

## A. Overall System Assessment

| Dimension | Current status | Evidence |
|---|---|---|
| System condition | Active feature branch with substantial pre-existing WIP | Baseline `git status --short --branch`; latest branch `feature/v5` |
| Architecture quality | V5-02B architecture boundary repaired in focused verification | Public `parse_condition_percentage` replaced the cross-app private `_parse_pct` import; focused architecture guard passed with 12-test parser/architecture run |
| Functional completeness | Cannot be accepted yet | The latest full backend gate is stale and was not rerun after focused approved-decision fixes; Playwright full suite still has historical failures; pivot/planning specification remains partly unimplemented |
| Security | Cannot be accepted yet | Entity-level accounting access policy approved as role-level across activated entity books; verification and full security audit not complete |
| Data integrity | High-risk protected areas identified | CIF, balance, BOE/allotment, invoice quantity, mapping, reporting, and permissions remain protected workflows |
| Performance | Cannot be accepted yet | Query/performance audit not complete; some E2E timeouts remain |
| Test maturity | Broad suite exists; several gates pass; backend and Playwright still fail | Frontend unit/build gate pass; MDS and MDS-client pass; backend gate and Playwright full suite fail |

## B. Work Completed In This Audit Pass

- Read repository instructions and protected business-rule references.
- Captured branch and dirty worktree baseline.
- Created and maintained the six requested audit tracking documents under `docs/audit/`.
- Ran frontend, backend, MDS, MDS-client, and Playwright verification commands and recorded outcomes.
- Fixed DEC-50 duplicate automatic audit scheduling for derived balance-cache saves.
- Fixed mapping workspace multi-name confirmation and future exact auto-apply behavior.
- Fixed item-pivot summary identity projection for split target cells with known canonical item identities.
- Aligned CIF attribution regression fixtures with approved D-A override semantics.
- Fixed responsive Playwright test harness failures caused by route config variable shadowing and an over-specific main-content locator.
- Aligned Item Report Playwright contract to the current auto-save combobox workflow, approved DD-MM-YYYY date format, and numeric 3-decimal quantity precision. Focused Item Report Playwright verification later passed with 1 test.

## C. Verification Results

| Verification | Status | Evidence |
|---|---|---|
| Backend tests | Full gate stale/failing historically; focused approved-decision checks passed | Latest full backend gate `sh scripts/dev/quality-gate.sh backend` exited 1 before SYS-OD/V5 focused remediation. Focused reruns now show V5-02B 12 passed, SYS-OD-001 10 passed, SYS-OD-002 38 passed, SYS-OD-003 23 passed. Full backend gate was not rerun by targeted-testing policy. |
| Frontend unit/build gate | Passed | `sh scripts/dev/quality-gate.sh frontend` exit 0. lint PASS with 20 warnings and 0 errors; typecheck PASS; Vitest PASS with 159 files and 1129 tests; build PASS |
| MDS | Passed | `sh scripts/dev/quality-gate.sh mds` exit 0 with migration check PASS and 26 pytest tests passed |
| MDS-client | Passed | `sh scripts/dev/quality-gate.sh mds-client` exit 0 with 34 tests OK |
| Playwright | Failed overall; responsive spec repaired | Initial `npm run test:e2e` exit 1 with 406 collected, 128 passed, 216 skipped, 62 failed in 29.8m. After responsive remediation, `cd frontend && npm run test:e2e` exit 1 with 181 passed, 216 skipped, 9 failed in 3.3m. `npx playwright test e2e/responsive.spec.ts --project=chromium --reporter=line` exit 0 with 106 passed in 2.9m |
| Business-rule regression | Focused approved-decision regressions passed; broader acceptance pending | DEC-50 targeted file passed with 13 tests; CIF attribution passed with 6 tests; mapping/item-pivot focused regressions passed; SYS-OD-001 stored quantity focused group passed with 10 tests. |
| Migration checks | Passed in gates run | Backend and MDS migration checks passed in their quality gates |
| Static checks on changed backend files | Passed | `cd backend && ruff check <changed files> && .venv/bin/python -m flake8 <changed files> --select=F821,F822,F823` exit 0 |
| Environment doctor | Failed | `sh scripts/dev/doctor.sh` exit 1 with 14 OK and 3 missing |

## D. Owner Decision Status

| Decision ID | Approved option | Current implementation status |
|---|---|---|
| SYS-OD-001 | Option A — canonical live stored available quantity at three decimals | Focused backend regressions passed; full backend gate not rerun |
| SYS-OD-002 | Option B — greater valid linked invoice/BOE quantity with mismatch flag | Existing implementation verified with focused quantity regressions; full backend gate not rerun |
| SYS-OD-003 | Option A — existing accounting role-level access across activated entity books | Focused accounting API/trade-accounting regressions passed; full backend gate not rerun |
| V5-02B | Option A — public `parse_condition_percentage` interface | Implemented and focused parser/architecture guard passed |

## E. Outstanding Technical Issues

- The approved-decision focused backend checks passed for V5-02B, SYS-OD-001, SYS-OD-002, and SYS-OD-003. Backend acceptance still requires a future full gate or approved broader release verification.
- The latest recorded full Playwright suite still failed historically after responsive remediation, but the subsequently reproduced focused failures named in the handoff were remediated and verified. A full Playwright rerun has not been performed under the targeted-testing policy.
- Full security, performance, query, and documentation audits are not complete.
- Independent code review has not yet been performed for all remediation batches.

## F. Git Safety

| Item | Status |
|---|---|
| Branch | `feature/v5` |
| Initial status | Dirty before audit began with substantial modified and untracked files |
| Files changed by this execution | Audit docs, `backend/apps/reconciliation/item_cif_audit_signals.py`, `backend/apps/license/api/views/item_pivot_intelligence.py`, `backend/apps/license/services/product_intelligence/import_item_approval.py`, `backend/apps/license/services/item_pivot_item_summary.py`, `backend/apps/license/tests/test_bl_ledger_03_cif_attribution.py`, `frontend/e2e/responsive.spec.ts`, `frontend/e2e/reports-menu.spec.ts` |
| Pre-existing changes | Preserved; no reset, clean, stash, destructive checkout, push, merge, deploy, or production DB action performed |
| Secrets | No `.env*`, tokens, passwords, private keys, or credentials intentionally read or printed |

## G. Final Acceptance Status

**NOT COMPLETE**

Acceptance is blocked by stale full-suite backend and Playwright gate status, incomplete security/performance audit coverage, and the broader pivot/planning implementation. The four previously open owner decisions are approved, and this split-planning batch has independent review with no Critical or Important findings.

## 2026-12-02 targeted Playwright remediation update

- Item Report mobile sticky list contract was updated to the current auto-save combobox workflow, DD-MM-YYYY export dates, and numeric 3-decimal Excel quantity format. Verification: `cd frontend && npx playwright test e2e/reports-menu.spec.ts -g "both Item Report tabs render a sticky licence-wise list on mobile" --project=chromium --reporter=line` exited 0 with 1 passed in 12.4s.
- BOE workspace endpoint isolation failure was classified as a test fixture defect. The mocked BOE list rows now include `approved_item_names`, matching the Import Items tab contract that fetches detail only when list rows lack approved item-name metadata. Verification: `cd frontend && npx playwright test e2e/boe-workflow.spec.ts -g "row expands into the shared workspace; each tab calls only its own endpoint" --project=chromium --reporter=line` exited 0 with 1 passed in 2.3s; `cd frontend && npm run test -- src/features/bill-of-entry/__tests__/BoeRecordWorkspace.test.tsx` exited 0 with 1 file and 6 tests passed.
- Allotment workspace visual failures were classified as stale E2E expectations. The current component contract uses `Allotted Licences` for allocation rows and exposes linked BOEs from Overview through `View linked BOEs`; the E2E was aligned to that contract. Verification: focused allotment visual tests exited 0 with 1 passed each; `cd frontend && npm run test -- src/features/allotment/__tests__/AllotmentRecordWorkspace.test.tsx` exited 0 with 1 file and 11 tests passed.
- Norm item mapping direct licence URL regression was classified as a product regression from the licence detail route migration. The inline Import Items tab now restores `NormMappingPanel` with the existing licence write gate, preserving the old `/licenses/:id/overview?tab=items` workflow after redirect into the licence register. Verification: `cd frontend && npx playwright test e2e/norm-item-mapping.spec.ts -g "confirm an explicit SION parent and open its Planning products" --project=chromium --reporter=line` exited 0 with 1 passed in 1.8s; `cd frontend && npm run test -- src/features/licenses/LicenceRegister.test.tsx` exited 0 with 1 file and 15 tests passed.
- A parallel Playwright reproduction attempt for two allotment tests failed to start one worker because the configured Vite port was already in use. That command was a scheduling error, not a product/test failure; the same tests were rerun serially and passed.
- A related Vitest command was first run with unsupported Jest flag `--runInBand` and exited 1 before tests executed. It was rerun with the project Vitest syntax and passed.


## 2026-12-02 targeted remaining Playwright remediation

Targeted remediation completed for the three currently reproduced Playwright failure groups named by the handoff: licence overview accessibility, primary navigation route/highlight, and Item Pivot sticky layout. Each fix was verified only with focused Playwright and directly affected component tests. Full Playwright and backend acceptance remain not rerun in this batch by instruction.

The previous owner-decision scoped backend blockers are no longer awaiting owner approval. Focused checks for SYS-OD-001, SYS-OD-002, SYS-OD-003, and V5-02B passed; full backend gate verification was not rerun under the targeted-testing policy.


## 2026-12-02 targeted verification updates

| Area | Command | Result |
|---|---|---|
| V5-02B focused verification | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_condition_percentage_parser.py tests/architecture/test_architecture.py::test_no_new_cross_app_private_imports -q` | 12 passed, exit 0 |
| V5-02B allotment caller regression | `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_cross_surface_dc_pool_cap.py -q` | 6 passed, exit 0 |

| SYS-OD-001 stored quantity focused verification | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_inventory_balance_report.py::test_json_response_matches_envelope_shape apps/license/tests/test_signals.py::TestLicenseSignalHelpers::test_update_all_import_items_available_value_updates_open_percent_and_marker_items apps/license/tests/test_sion_planning_rules.py::test_mixed_legacy_and_strategy_rules_share_one_available_quantity_waterfall apps/license/tests/test_stored_available_quantity_hidden.py -q` | 10 passed, exit 0 |
| SYS-OD-002 linked quantity focused verification | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_sale_trade_quantity_consumption.py apps/license/tests/test_quantity_parity.py apps/license/tests/test_boe_invoice_representation.py -q` | 38 passed, exit 0 |
| SYS-OD-003 accounting focused verification | `cd backend && .venv/bin/python -m pytest apps/accounting/tests/test_api.py apps/accounting/tests/test_frontend_support_api.py apps/accounting/tests/test_trade_accounting.py -q` | 23 passed, exit 0. An earlier command with `test_posting_engine.py::test_cross_entity_account_rejected` was an invocation error, exit 4, because that test name does not exist. |
| Backend static checks for approved-decision batch | `cd backend && ruff check <changed backend files> && .venv/bin/python -m flake8 <changed backend files> --select=F821,F822,F823` | Passed, exit 0 |

| BOE serializer individual-item CIF batching and cap parity | `cd backend && .venv/bin/python -m pytest apps/bill_of_entry/tests/test_boe_list_query_count.py -q` | 4 passed, exit 0 |
| Split planning optimizer foundation | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` | 18 passed, exit 0 |
| BOE serializer and split optimizer static checks | `cd backend && ruff check apps/bill_of_entry/api/serializers.py apps/bill_of_entry/tests/test_boe_list_query_count.py apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/bill_of_entry/api/serializers.py apps/bill_of_entry/tests/test_boe_list_query_count.py apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` | Passed, exit 0 |

| Plan-line linked BOE planning consumption | `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py -q` | 16 passed, exit 0 |
| Plan-mode candidate linked BOE planning consumption | `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_available_licenses_plan_mode.py -q` | 15 passed, exit 0 |


## 2026-12-03 value-optimization evidence

| Area | Command | Result |
|---|---|---|
| Split and value optimizer focused verification | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` | 22 passed, exit 0 |
| Split and value optimizer static checks | `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` | Passed, exit 0 |

Status: the mandatory WPC/SWP-style value-optimization calculation is implemented and verified as a pure backend service. It is not yet wired to persisted planning groups, APIs, Item Pivot group view, frontend workspaces, or Excel exports.


## 2026-12-03 value-optimization review-fix evidence

| Area | Command | Result |
|---|---|---|
| Value optimizer review-fix RED→GREEN subset | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py::test_value_optimization_rejects_duplicate_product_keys apps/license/tests/test_split_planning_optimizer.py::test_value_optimization_rejects_negative_financial_and_quantity_inputs -q` | RED before fix with 4 failed; GREEN after fix with 4 passed, exit 0 |
| Split and value optimizer focused verification after review fixes | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` | 26 passed, exit 0 |
| Split and value optimizer static checks after review fixes | `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` | Passed, exit 0 |

Independent review result: no Critical findings. Important findings for duplicate keys and negative inputs were fixed and retested. Minor notes remain deferred because they do not affect financial correctness in the current calculation-only slice.

## 2026-12-03 planning-group persistence evidence

| Area | Command | Result |
|---|---|---|
| Planning-group model tests | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py -q` | 4 passed, exit 0 |
| Migration and static checks | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py && .venv/bin/python -m flake8 apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py --select=F821,F822,F823` | Passed, exit 0 |

Status: planning-group persistence is implemented as an additive backend foundation. It is not yet exposed through API/frontend workflows or reconciled into Item Pivot group views.

## 2026-12-03 planning-group review-fix evidence

| Area | Command | Result |
|---|---|---|
| Planning-group review-fix model tests | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py -q` | 8 passed, exit 0 |
| Planning-group migration and static checks after review fixes | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py && .venv/bin/python -m flake8 apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py --select=F821,F822,F823` | Passed, exit 0 |

Independent review result: no Critical findings. Important findings for validation and append-only history were fixed and retested. The remaining Important product-scope item, integration into `LicenseItemPlan`, allotment, BOE, and SION execution records, remains pending and is not claimed complete.


## 2026-12-03 planning-group API evidence

| Area | Command | Result |
|---|---|---|
| Planning-group API RED check | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py -q` before route implementation | 5 failed with `NoReverseMatch` for missing `planning-groups` route |
| Planning-group model/API focused verification | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py -q` | 13 passed, exit 0 |
| Planning-group migration and static checks | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/models/planning.py apps/license/models/__init__.py apps/license/api/serializers/planning_group.py apps/license/api/views/planning_group.py apps/license/urls.py apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py && .venv/bin/python -m flake8 apps/license/models/planning.py apps/license/models/__init__.py apps/license/api/serializers/planning_group.py apps/license/api/views/planning_group.py apps/license/urls.py apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py --select=F821,F822,F823` | Exit 0; `makemigrations` reported no changes detected; `ruff` reported all checks passed |

Status: PlanningGroup API foundation is implemented and focused-verified. It remains a backend configuration surface only until plan provenance, optimizer integration, frontend, Item Pivot group view, allotment/BOE references and exports are completed.


## 2026-12-03 planning-group API review and plan-provenance evidence

| Area | Command | Result |
|---|---|---|
| PlanningGroup API independent review | Subagent `01a239d9-8183-7c43-b256-9700c18eabf2` read-only review | 4 Important findings, 1 Minor finding, no Critical findings. Important findings fixed. Minor lifecycle action-label finding deferred. |
| PlanningGroup API review-fix RED subset | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_hides_inactive_memberships_after_update_and_search apps/license/tests/test_planning_group_api.py::test_planning_group_api_rejects_duplicate_normalized_canonical_names apps/license/tests/test_planning_group_api.py::test_planning_group_api_disallows_delete_and_preserves_group apps/license/tests/test_planning_group_api.py::test_planning_group_serializer_locks_group_when_creating_next_version -q` before fixes | 4 failed, confirming inactive membership leakage, normalized duplicate acceptance, DELETE 204, and missing version lock |
| Plan-line planning-group provenance RED subset | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py::test_license_item_plan_can_store_nullable_planning_group_provenance apps/license/tests/test_planning_groups.py::test_license_item_plan_serializer_exposes_planning_group_provenance -q` before schema change | Failed on missing `planning_group` and `planning_group_item` fields after test-import correction |
| PlanningGroup model/API/provenance focused verification | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py -q` | 19 passed, exit 0 |
| PlanningGroup migration and static checks | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/models/planning.py apps/license/models/__init__.py apps/license/api/serializers/planning_group.py apps/license/api/serializers/incentive.py apps/license/api/views/planning_group.py apps/license/api/views/item_plan.py apps/license/urls.py apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py apps/license/migrations/0078_license_item_plan_planning_group_provenance.py && .venv/bin/python -m flake8 apps/license/models/planning.py apps/license/models/__init__.py apps/license/api/serializers/planning_group.py apps/license/api/serializers/incentive.py apps/license/api/views/planning_group.py apps/license/api/views/item_plan.py apps/license/urls.py apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py apps/license/migrations/0078_license_item_plan_planning_group_provenance.py --select=F821,F822,F823` | Exit 0; `makemigrations` reported no changes detected; `ruff` reported all checks passed |

Status: PlanningGroup backend configuration and plan-line provenance foundation are implemented and focused-verified. They are not yet a complete end-to-end planning workflow because optimizer-generated plans, allotment, BOE, Item Pivot group view, frontend, exports and automatic reconciliation integration remain pending.


## 2026-12-03 PlanningGroup optimizer adapter evidence

| Area | Command | Result |
|---|---|---|
| PlanningGroup optimizer adapter RED check | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_optimizer_adapter.py -q` before implementation | Collection failed with `ModuleNotFoundError: No module named 'apps.license.services.planning_group_optimizer'` |
| PlanningGroup optimizer adapter focused check | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_optimizer_adapter.py -q` | 3 passed, exit 0 |
| Affected optimizer/planning-group regression | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py -q` | 48 passed, exit 0 |
| Affected migration/static checks | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/services/planning_group_optimizer.py apps/license/services/split_planning_optimizer.py apps/license/models/planning.py apps/license/api/serializers/planning_group.py apps/license/api/serializers/incentive.py apps/license/api/views/planning_group.py apps/license/api/views/item_plan.py apps/license/urls.py apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py apps/license/migrations/0078_license_item_plan_planning_group_provenance.py && .venv/bin/python -m flake8 apps/license/services/planning_group_optimizer.py apps/license/services/split_planning_optimizer.py apps/license/models/planning.py apps/license/api/serializers/planning_group.py apps/license/api/serializers/incentive.py apps/license/api/views/planning_group.py apps/license/api/views/item_plan.py apps/license/urls.py apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py apps/license/migrations/0078_license_item_plan_planning_group_provenance.py --select=F821,F822,F823` | Exit 0; `makemigrations` reported no changes detected; `ruff` reported all checks passed |

Status: The persisted PlanningGroup adapter is implemented and focused-verified. It remains a backend calculation/provenance slice until connected to live entitlement selection, SION eligibility, plan preview/confirmation APIs, Item Pivot group view, allotment/BOE lifecycle, frontend and exports.

## 2026-12-03 acceptance update

The system remains **NOT COMPLETE** and **NOT READY_FOR_OWNER_ACCEPTANCE**. A focused backend foundation is now verified for live planning entitlement calculation and PlanningGroup optimizer integration, but plan preview API, transactional confirmation, allotment/BOE propagation, automatic recalculation, product/group pivots, frontend workflows, Excel exports, performance verification and final independent review remain incomplete.

New focused evidence:

| Verification | Status | Evidence |
|---|---|---|
| Live entitlement service | Passed focused tests | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 5 passed |
| PlanningGroup live optimizer adapter | Passed focused tests | Included in `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 54 passed |
| Static checks | Passed targeted checks | `ruff check ...` and `flake8 --select=F821,F822,F823 ...` exit 0 |

Outstanding acceptance blockers remain unchanged in principle: the workflow is not yet end-to-end from preview through confirmation, allotment, BOE, recalculation, pivots, frontend and exports.

## 2026-12-03 plan preview/confirmation update

PlanningGroup live preview and a first confirmation foundation are implemented and focused-verified, but the system remains **NOT READY_FOR_OWNER_ACCEPTANCE**. Confirmation currently covers VALUE_OPTIMIZATION groups and persists `LicenseItemPlan` rows with provenance. It does not yet complete downstream allotment consumption, BOE reconciliation, automatic recalculation, Item Pivot reconciliation, frontend workflow, Excel export, idempotency keys, or all planning modes.

New focused evidence:

| Verification | Status | Evidence |
|---|---|---|
| Preview and confirmation API | Passed focused tests | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 56 passed |
| Static checks | Passed targeted checks | `ruff check ...` and `flake8 --select=F821,F822,F823 ...` exit 0 |

## 2026-12-03 idempotency/stale confirmation update

PlanningGroup confirmation now has a focused-verified idempotency table and stale preview fingerprint check. The system remains **NOT READY_FOR_OWNER_ACCEPTANCE** because direct-sale integration, all planning modes, allotment/BOE lifecycle, recalculation, pivots, frontend, exports, performance and final review remain incomplete.

New focused evidence:

| Verification | Status | Evidence |
|---|---|---|
| Idempotent and stale-safe confirmation | Passed focused tests | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 59 passed |
| Migration consistency | Passed | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exit 0 with no changes detected |
| Static checks | Passed | Targeted `ruff check` and `flake8 --select=F821,F822,F823` exit 0 |

## 2026-12-03 direct-sale entitlement update

Direct-sale quantity and CIF are no longer hardcoded to zero in the live entitlement facade. The implementation uses existing SALE trade line helpers for billed-without-BOE rows and focused tests verify the SYS-OD-001 quantity/CIF impact. The system remains **NOT READY_FOR_OWNER_ACCEPTANCE** because downstream allotment, BOE, recalculation, pivots, frontend, exports, performance and final review remain incomplete.

New focused evidence:

| Verification | Status | Evidence |
|---|---|---|
| Direct-sale entitlement | Passed focused tests | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 60 passed |
| Migration consistency | Passed | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exit 0 with no changes detected |
| Static checks | Passed | Targeted `ruff check` and `flake8 --select=F821,F822,F823` exit 0 |

## 2026-12-03 PlanningGroup confirmed-plan allotment provenance

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| PlanningGroup plan-to-allotment provenance | Verified focused backend slice | RED: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py::TestPlanLineLedgerResidual::test_planning_group_confirmed_plan_allocation_retains_plan_provenance -q` failed because `AllotmentItems.plan_line_id` was `None`; GREEN: same command exit 0 with 1 passed | `allocate-items` now persists the server-resolved active `LicenseItemPlan` on PLAN-mode `AllotmentItems` rows after stable business-dimension validation. Runtime cap checks still use stable target dimensions, not a client-supplied plan id. |
| Affected allotment regression | Verified | `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py -q` exit 0 with 17 passed | Confirms existing over-plan rejection, deletion restoration, BOE-linked allotment no-double-counting, and actual-mode behavior still pass. |
| PlanningGroup plus allotment regression | Verified | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q` exit 0 with 77 passed | Extends the prior 60-test planning milestone with 17 allotment plan-line regressions. |
| Migration/static checks | Verified | `cd backend && ruff check apps/allotment/api/views_actions.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/allotment/api/views_actions.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` exit 0 | No schema change required. |

Next dependency: complete broader allotment integration for confirmed PlanningGroup plans, including API response provenance, duplicate/idempotent allotment creation, concurrent allotment protection, and then BOE/invoice reservation conversion.

## 2026-12-03 PlanningGroup allotment API provenance expansion

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| Allocation response provenance | Verified focused backend slice | RED: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py::TestPlanLineLedgerResidual::test_planning_group_confirmed_plan_allocation_retains_plan_provenance -q` failed with missing `created_items[0]["plan_line_id"]`; GREEN: same command exit 0 with 1 passed | `allocate-items` now returns server-resolved `plan_line_id`, `planning_target_item_id`, `planning_group_id` and `planning_group_item_id` for PLAN allocations. |
| Allotment detail serializer provenance | Verified focused backend slice | RED: same focused test failed with missing `allotment.allotment_details[0]["plan_line"]`; GREEN: same command exit 0 with 1 passed | `AllotmentItemSerializer` now exposes read-only `plan_line`, `planning_group_id` and `planning_group_item_id` for downstream UI/reconciliation drilldown. |
| Affected allotment regression and checks | Verified | `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/allotment/api/views_actions.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/allotment/api/views_actions.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` exit 0; 17 tests passed; Ruff passed; Flake8 passed; no migrations detected | No schema change required for serializer/response expansion. |
| Combined PlanningGroup/allotment regression | Verified | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q` exit 0 with 77 passed | Extends previous 60-test PlanningGroup milestone with allotment provenance regressions. |

Next dependency: complete BOE/invoice reservation conversion and reconciliation for PlanningGroup-derived allotments, then automatic recalculation and Plan Not Debited reporting.


## 2026-12-03 Codex continuation — allotment provenance review fix and BOE auto-link provenance

Branch and state verified on `feature/v5`; worktree remains dirty with extensive pre-existing modified and untracked work preserved. No reset, clean, stash, rebase, merge, push, deployment, production migration, or production data change was performed.

Completed in this slice:
- Processed independent review from Parfit for the allotment provenance slice.
- Added regression coverage proving a stale raw `plan_line_id` in an allocate-items request is ignored and the current server-resolved planning target is used.
- Split the unknown planning target rejection case so raw availability fallback remains pinned.
- Made `AllotmentItemSerializer.plan_line` explicitly read-only and added a serializer trust-boundary regression.
- Added BOE auto-link integration coverage for a PlanningGroup-derived PLAN allotment exact-matching a BOE.
- Extended `AUTO_LINK_ALLOTMENT` audit evidence to include `allotment_item_id`, `plan_line_id`, `planning_target_item_id`, `planning_group_id`, and `planning_group_item_id` for linked allotment items.
- Confirmed exact auto-link still converts the reservation into BOE linkage without double-counting the balance, preserving existing balance math.

Changed files in this slice:
- `backend/apps/allotment/api/serializers.py`
- `backend/apps/allotment/tests/test_allocate_items_plan_line_balance.py`
- `backend/apps/reconciliation/services/allotment_auto_link.py`
- `backend/apps/reconciliation/tests/test_allotment_auto_link.py`
- execution/audit docs

Migrations:
- None created. `makemigrations --check --dry-run` reported `No changes detected`.

Verification evidence:
- `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py::TestPlanLineLedgerResidual::test_allotment_item_serializer_keeps_plan_line_read_only -q` → 1 passed, exit 0. Red run before serializer change failed because `plan_line.read_only` was False.
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allotment_auto_link.py::AutoLinkTests::test_planning_group_plan_allotment_auto_link_preserves_plan_provenance -q` → 1 passed, exit 0. Red run before service change failed with missing `allotment_item_id` in log item.
- `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/allotment/api/views_actions.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/allotment/api/views_actions.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 19 passed, Ruff passed, Flake8 passed, no migrations, exit 0.
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 37 passed, Ruff passed, Flake8 passed, no migrations, exit 0.

Review findings and fixes:
- Important review finding fixed by adding direct stale raw `plan_line_id` coverage. The implementation already ignored the raw id, and the test now pins that behavior.
- Minor review finding fixed by making serializer `plan_line` read-only.
- Self-review of BOE auto-link change found no balance formula change. The change only enriches append-only reconciliation log evidence from existing linked allotment item and plan FK fields.

Remaining incomplete requirements:
- Full all-five planning-mode confirmation coverage and persistence validation.
- Confirmation concurrency stress tests.
- Allotment idempotency and duplicate request protection beyond current plan-line cap enforcement.
- Formal BOE allocation, invoice, trade and SYS-OD-002 quantity precedence lifecycle integration for PlanningGroup-derived rows.
- Automatic recalculation and discrepancy reporting.
- Product and PlanningGroup Item Pivot reconciliation, Plan Not Debited, dashboard, frontend workflows, Excel exports, performance validation and full acceptance gates.

Exact next task:
- Continue test-first into formal BOE/invoice lifecycle integration: add a failing test that a PlanningGroup-derived allotment linked through `BOEAllotmentAllocation` and invoice allocation preserves plan/group/import-item provenance and applies reservation-to-actual conversion without double counting under SYS-OD-002.

Resume commands:
- `cd /Users/drushahardiksottany/PycharmProjects/license-manager && git status --short`
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q`

## 2026-12-03 Codex continuation — formal BOE allocation provenance

Completed in this slice:
- Added PlanningGroup-derived allotment coverage for formal `BOEAllotmentAllocation` creation.
- Extended allotment-side allocation audit snapshots with `plan_line_id`, `planning_target_item_id`, `planning_group_id`, and `planning_group_item_id`.
- Preserved existing independent invoice-side and allotment-side BOE allocation ledgers and balance formulas.

Changed files in this slice:
- `backend/apps/reconciliation/services/allocation_service.py`
- `backend/apps/reconciliation/tests/test_allocation_service.py`
- execution/audit docs

Migrations:
- None created. `makemigrations --check --dry-run` reported `No changes detected`.

Verification evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py::BOEAllotmentAllocationTests::test_planning_group_allotment_allocation_snapshot_preserves_plan_provenance -q` failed with `KeyError: 'plan_line_id'`.
- Green: same command passed, 1 passed, exit 0.
- Regression: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q && ruff check apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/services/allotment_auto_link.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/api/serializers.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 62 passed, Ruff passed, Flake8 passed, no migrations, exit 0.

Review notes:
- Self-review found this is an audit evidence extension only. It does not alter remaining-balance calculation, allocation validation, reversal, or edit/supersede behavior.

Remaining incomplete requirements:
- SYS-OD-002 invoice/BOE greater-valid quantity precedence across full lifecycle remains to be verified and integrated with PlanningGroup-derived flows.
- Confirmation for all planning modes, concurrency, recalculation, pivots, frontend, exports, performance and full acceptance remain incomplete.

Exact next task:
- Run a broader focused backend regression for planning + allotment + reconciliation, then continue test-first into invoice/BOE quantity precedence and Plan Not Debited/recalculation integration.

## 2026-12-03 Codex continuation — focused backend regression checkpoint

Regression evidence:
- `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py apps/allotment/tests/test_allocate_items_plan_line_balance.py apps/reconciliation/tests/test_allotment_auto_link.py apps/reconciliation/tests/test_allocation_service.py -q` → 122 passed in 55.56s, exit 0.

Current status:
- PlanningGroup preview/confirmation, live entitlement facade, allotment plan provenance, BOE exact auto-link provenance, and formal BOE-allotment allocation provenance have focused backend coverage.
- System remains NOT READY for owner acceptance. The full lifecycle, frontend, exports, recalculation, performance and final acceptance gates are still incomplete.

Exact next task:
- Continue with SYS-OD-002 invoice/BOE quantity precedence in the full lifecycle. Add a failing integration test that links a PlanningGroup-derived allotment to BOE and invoice/trade records where invoice and BOE quantities differ, verifies the greater valid normalized quantity is used once, preserves original quantities and provenance, and reports the mismatch without double-counting.

Resume commands:
- `cd /Users/drushahardiksottany/PycharmProjects/license-manager && git status --short`
- `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_allocation_service.py apps/reconciliation/tests/test_allotment_auto_link.py apps/allotment/tests/test_allocate_items_plan_line_balance.py -q`

## 2026-12-03 Codex continuation — SYS-OD-002 report selector integration verified

Implemented SYS-OD-002 read-only reconciliation report integration for formal invoice/BOE allocations. `qty_comparison()` now includes active, current `InvoiceBOEAllocation` rows even when the legacy `trade.boes` M2M is not populated, reports original invoice quantity, original BOE quantity, greater-valid `consumption_total`, `quantity_source`, and `quantity_mismatch`, and suppresses only duplicate legacy rows for the same trade. Unrelated legacy quantity mismatches remain visible. Source `LicenseTradeLine.qty_kg` and `RowDetails.qty` are preserved. No balance math, allocation validation, reversal, or migration behavior was changed.

Changed files in this milestone:
- `backend/apps/reconciliation/selectors.py`
- `backend/apps/reconciliation/tests/test_reconciliation.py`
- Prior SYS-OD-002 lifecycle evidence remains in `backend/apps/reconciliation/services/allocation_service.py` and `backend/apps/reconciliation/tests/test_allocation_service.py`.

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::QtyComparisonQueryTests::test_formal_invoice_boe_allocation_reports_greater_valid_quantity_evidence -q` initially failed with `AssertionError: 0 != 1`, proving the selector ignored formal allocations.
- Green focused: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::QtyComparisonQueryTests::test_formal_invoice_boe_allocation_reports_greater_valid_quantity_evidence apps/reconciliation/tests/test_reconciliation.py::QtyComparisonQueryTests::test_formal_quantity_rows_do_not_hide_unrelated_legacy_quantity_mismatches -q` → 2 passed in 32.86s, exit 0.
- Related regression and checks: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py apps/reconciliation/tests/test_allocation_service.py apps/license/tests/test_sale_trade_quantity_consumption.py apps/license/tests/test_quantity_parity.py apps/license/tests/test_boe_invoice_representation.py -q && ruff check apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py apps/reconciliation/services/allocation_service.py apps/reconciliation/tests/test_allocation_service.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 91 passed in 55.22s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked SYS-OD-002 Option B behavior, source quantity preservation, no double-counting in `ItemBalanceCalculator`, API/report compatibility, and legacy mismatch visibility. No Critical or Important findings remain for this slice.
- Limitation retained for later lifecycle work: formal quantity report rows are allocation-pair evidence. Broader aggregate dashboards, frontend presentation, exports, partial/multiple invoice UI flows, automatic recalculation and final acceptance remain incomplete.

Current status:
- SYS-OD-002 backend allocation audit evidence and reconciliation selector evidence are implemented and focused-regression verified. The full ERP remains NOT READY because frontend, exports, all planning modes, confirmation concurrency/idempotency hardening, recalculation, pivots, performance and full acceptance gates remain open.

Exact next task:
- Continue the autonomous loop into the next incomplete backend dependency: inspect remaining planning confirmation/idempotency/stale-preview implementation and add failing tests for the highest-risk unverified gap that is not already covered by the current SYS-OD-002 regressions.

## 2026-12-03 Codex continuation — PlanningGroup confirmation stale-preview gate verified

Implemented an additional stale-preview protection gate for PlanningGroup confirmation. Confirmation now requires a `preview_fingerprint` from the preview endpoint instead of allowing a direct confirm request to silently generate and confirm a fresh server-side preview. This closes the bypass where a user could confirm without proving which preview was reviewed. The preview fingerprint material now excludes volatile `calculated_at` provenance so identical material inputs produce a reproducible fingerprint across preview and confirm while the response payload can still display live provenance.

Changed files in this milestone:
- `backend/apps/license/api/views/planning_group.py`
- `backend/apps/license/tests/test_planning_group_api.py`

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_requires_preview_fingerprint -q` failed with status 201 instead of 400, proving direct confirmation bypassed preview-fingerprint validation.
- Intermediate diagnostic: after requiring the fingerprint, existing confirmation/idempotency tests failed with `STALE_PREVIEW` because the fingerprint included volatile `calculated_at`. Root cause was traced to `_preview_material()` hashing unsanitized provenance.
- Green focused: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_requires_preview_fingerprint apps/license/tests/test_planning_group_api.py::test_planning_group_api_confirms_live_preview_into_plan_lines_with_provenance apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_retries_same_idempotency_key_without_duplicate_plan_lines apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_rejects_same_idempotency_key_with_different_payload apps/license/tests/test_planning_group_api.py::test_planning_group_confirm_rejects_stale_preview_fingerprint_after_balance_change -q` → 5 passed in 33.39s, exit 0.
- Related planning regression and checks: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_planning_entitlement_service.py -q && ruff check apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/services/planning_group_optimizer.py && .venv/bin/python -m flake8 apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/services/planning_group_optimizer.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 25 passed in 34.01s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked stale-preview semantics, idempotency retry behavior, conflict behavior, request fingerprint stability and migration impact. No Critical or Important findings remain for this slice.
- API behavior intentionally changed for this incomplete V5 workflow: clients must call preview first and send `input_fingerprint` as `preview_fingerprint` to confirm. Existing backend tests were updated to follow that workflow. Frontend confirmation behavior still needs to be verified and updated if it does not send the fingerprint.

Current status:
- PlanningGroup VALUE_OPTIMIZATION confirmation has stronger stale-preview validation and reproducible input fingerprints. The full ERP remains NOT READY because all planning modes, frontend confirmation retry/stale handling, direct-sale source integration, recalculation, pivots, exports, performance and final acceptance remain incomplete.

Exact next task:
- Inspect the React PlanningGroup confirmation workflow and API client usage. Add or update frontend tests so confirmation sends the preview `input_fingerprint`, handles `PREVIEW_FINGERPRINT_REQUIRED`, stale `STALE_PREVIEW`, and idempotent retry responses without fake success states.

## 2026-12-03 Codex continuation — PlanningGroup all-mode backend preview/confirmation path verified

Implemented backend PlanningGroup preview/confirmation routing for all configured modes:
- `VALUE_OPTIMIZATION` continues to use the existing value optimizer.
- `QUANTITY_SPLIT`, `FIXED_RATE_SPLIT`, and `FLEXIBLE_RATE_SPLIT` now use the existing pure split optimizer and persist resulting plan lines through the same confirmation/idempotency/stale-preview path.
- `PRIORITY_BASED_QUANTITY` now allocates deterministically by configured PlanningGroupItem priority, respecting live entitlement max quantity, requested quantity, CIF budget, and configured member rate.

The API no longer rejects non-`VALUE_OPTIMIZATION` groups at preview/confirm. Confirmed plan rows continue to carry PlanningGroup, PlanningGroupItem, canonical item, import item and provenance through the existing `LicenseItemPlan` persistence path.

Changed files in this milestone:
- `backend/apps/license/services/planning_group_optimizer.py`
- `backend/apps/license/api/views/planning_group.py`
- `backend/apps/license/tests/test_planning_group_api.py`

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_previews_and_confirms_quantity_split_mode -q` failed because preview returned a 400 response without `input_fingerprint`, proving non-value modes were rejected.
- Green: same command passed, 1 passed in 33.39s, exit 0.
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_previews_and_confirms_priority_based_quantity_mode -q` failed because preview returned a 400 response without `input_fingerprint`, proving priority mode was still unsupported.
- Green: same command passed, 1 passed in 33.25s, exit 0.
- Related planning regression and checks: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py -q && ruff check apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py && .venv/bin/python -m flake8 apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 57 passed in 35.11s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked mode routing, provenance continuity, deterministic Decimal quantization, no new migrations, and no replacement of the pure split optimizer. No Critical or Important findings remain for this slice.
- Limitation retained for later work: API-level tests now cover value optimization, quantity split and priority quantity. Fixed/flexible API paths share the split adapter and are covered by pure optimizer tests, but still need dedicated API lifecycle tests, frontend workflows and export reconciliation before final acceptance.

Current status:
- PlanningGroup backend preview/confirmation is no longer limited to `VALUE_OPTIMIZATION`. The full ERP remains NOT READY because frontend workspace, direct-sale source completeness, allotment idempotency, BOE/invoice lifecycle UI, recalculation, pivots, exports, performance and full acceptance gates remain open.

Exact next task:
- Add dedicated API lifecycle tests for `FIXED_RATE_SPLIT` and `FLEXIBLE_RATE_SPLIT` confirmations, then continue to frontend PlanningGroup workspace/API integration so preview fingerprints, stale conflicts and idempotent retry behavior are exercised from the UI.


## 2026-12-03 Codex continuation — PlanningGroup fixed/flexible API lifecycle coverage verified

Implemented dedicated API lifecycle coverage for `FIXED_RATE_SPLIT` and `FLEXIBLE_RATE_SPLIT` planning groups. The adapter now resolves inherited group-level fixed and flexible rates/bounds for active PlanningGroupItem rows, so group-level owner configuration is reflected in preview allocations and persisted `LicenseItemPlan` rows. Flexible rate mode accepts a below-USD-3 minimum rate when policy/configuration allows it. Existing preview fingerprint, idempotency retry, stale-preview rejection, deterministic provenance and `LicenseItemPlan` persistence paths are reused.

Changed files in this milestone:
- `backend/apps/license/services/planning_group_optimizer.py`
- `backend/apps/license/tests/test_planning_group_api.py`

Test-first evidence:
- Red: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py::test_planning_group_api_fixed_rate_split_inherits_group_rate_and_idempotently_confirms apps/license/tests/test_planning_group_api.py::test_planning_group_api_flexible_rate_split_inherits_group_bounds_allows_below_three_and_rejects_stale_preview -q` failed with both allocations reporting rate `0.00` instead of inherited `1.70` and `1.20`.
- Green focused: same command passed, 2 passed in 32.67s, exit 0.
- Related planning regression and checks: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py -q && ruff check apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py && .venv/bin/python -m flake8 apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_groups.py --select=F821,F822,F823 && .venv/bin/python manage.py makemigrations --check --dry-run` → 59 passed in 36.63s, Ruff passed, Flake8 F821/F822/F823 passed, no migrations, exit 0.

Review notes:
- Self-review checked that the implementation changes only group/member rate resolution in the PlanningGroup adapter, keeps Decimal arithmetic, does not alter persistence schema, does not bypass preview fingerprint validation, and preserves existing member-level fixed/flexible overrides. No Critical or Important findings remain for this slice.
- No production deployment, push, merge, rebase or production/shared database operation was performed.

Current status:
- PlanningGroup backend API acceptance now has direct lifecycle tests for all five modes. The full ERP remains NOT READY because frontend PlanningGroup workspace, direct-sale source completeness, allotment idempotency/concurrency hardening, full BOE/invoice/trade reconciliation UI, ledgers, Plan Not Debited, recalculation, pivots, exports, performance and full acceptance gates remain open.

Exact next task:
- Inspect the existing frontend API/client routing and React design-system patterns, then add a real PlanningGroup frontend workspace that lists groups, previews allocations, sends `preview_fingerprint` on confirmation, handles `PREVIEW_FINGERPRINT_REQUIRED` and `STALE_PREVIEW`, and shows confirmation history without fake data or inert controls.


## 2026-12-03 Codex continuation — PlanningGroup frontend preview/confirmation workspace introduced

Implemented the first real API-backed PlanningGroup frontend workspace. The workspace lists active PlanningGroups, displays the selected group, accepts total quantity/CIF inputs, calls the preview endpoint, displays allocation rows and the returned `input_fingerprint`, confirms by sending that fingerprint as `preview_fingerprint`, and surfaces stale-preview/API errors without showing a fake success state. It is wired to `/planning-groups` behind the existing `LICENSE_MANAGER` route guard and added to the main route config.

Changed files in this milestone:
- `frontend/src/api/planningGroupApi.ts`
- `frontend/src/api/index.ts`
- `frontend/src/pages/planning-groups/PlanningGroupWorkspace.tsx`
- `frontend/src/pages/planning-groups/PlanningGroupWorkspace.test.tsx`
- `frontend/src/routes/AppRoutes.tsx`
- `frontend/src/routes/config.ts`

Test-first evidence:
- Red: `cd frontend && npm test -- PlanningGroupWorkspace.test.tsx` failed because `./PlanningGroupWorkspace` did not exist.
- Green focused: `cd frontend && npm test -- PlanningGroupWorkspace.test.tsx` → 1 test file passed, 2 tests passed, exit 0.
- Frontend typecheck: `cd frontend && npm run typecheck` → exit 0.
- Frontend lint on touched files: `cd frontend && npx eslint src/api/planningGroupApi.ts src/pages/planning-groups/PlanningGroupWorkspace.tsx src/pages/planning-groups/PlanningGroupWorkspace.test.tsx src/routes/AppRoutes.tsx src/routes/config.ts` → exit 0.

Review notes:
- Self-review checked that the UI uses real `planning-groups/`, `planning-groups/:id/preview/`, and `planning-groups/:id/confirm/` calls through the central axios client, preserves the preview-fingerprint confirmation contract, does not use fake/demo data, and keeps route authorization aligned with existing license-manager planning access.
- Limitations retained for later work: this is a first vertical frontend workspace. It does not yet include full member management, editing group definitions, confirmation history API display, pagination/sorting, Playwright coverage, exports, or reconciliation dashboard integration.
- No production deployment, push, merge, rebase or production/shared database operation was performed.

Current status:
- PlanningGroup backend all-mode API coverage and a frontend preview/confirm workflow are implemented and focused-verified. The full ERP remains NOT READY because direct-sale source completeness, allotment idempotency/concurrency hardening, full BOE/invoice/trade reconciliation UI, ledgers, Plan Not Debited, automatic recalculation, pivots, exports, performance and full acceptance gates remain open.

Exact next task:
- Resume at direct-sale source completeness for SYS-OD-001. Inspect direct-sale/trade source models and balance services, add failing tests showing missing source data is not silently treated as verified zero, then connect verified direct-sale quantity into available quantity without double-counting BOE-linked sales or formal invoice/BOE allocations.

## 2026-12-03 SYS-OD-001 focused update

Acceptance remains NOT COMPLETE. A focused backend slice now distinguishes verified-zero direct-sale evidence from incomplete direct-sale source coverage in planning entitlement results and uses the balance engine's BOE/allocation-aware direct-sale source query. Evidence: 2-test RED→GREEN cycle, 37 related regressions passed, backend static checks passed, and migration dry-run had no changes detected. Full backend/frontend/Playwright acceptance and broader direct-sale API/UI exception surfacing remain unverified.

## 2026-12-03 allotment idempotency focused update

Acceptance remains NOT COMPLETE. A focused backend slice now protects allotment allocation retries from duplicate reservation by storing and replaying completed idempotency-key responses. Evidence: RED→GREEN idempotency test, full canonical allocation scenario file passed with 29 tests, touched-file static checks passed, and migration dry-run had no changes detected. Full allotment cancellation/reversal, BOE conversion reconciliation, frontend workflows, and full regression gates remain unverified.

## Execution update — 2026-12-04 10:42 IST — SYS-OD-001 direct-sale source completeness API/UI surfacing

| Field | Evidence |
|---|---|
| Feature | PlanningGroup preview provenance and frontend visibility for direct-sale source completeness. |
| Status | Verified focused slice. System remains NOT READY. |
| Root cause | `PlanningEntitlementResult` carried `direct_sale_source_status`, warnings, and source refs, but optimizer/API preview provenance and the PlanningGroup UI did not expose that evidence. |
| Implementation | `PlanningEntitlementResult.as_optimizer_entitlement()` now includes `source_transaction_refs`; `PlanningGroupOptimizer` carries direct-sale source status, warnings, and source refs into allocation provenance for all live modes; `PlanningGroupWorkspace` renders direct-sale source completeness badges from allocation provenance. |
| Database | No model change. `makemigrations --check --dry-run` reported no changes. |
| Tests | RED backend API test failed with missing `direct_sale_source_status`; RED frontend test failed with missing “Direct-sale source incomplete” text. GREEN verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_entitlement_service.py apps/license/tests/test_planning_group_api.py -q` → 28 passed, exit 0. `cd frontend && npm test -- --run src/pages/planning-groups/PlanningGroupWorkspace.test.tsx` → 3 passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py && .venv/bin/python -m flake8 apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/api/views/planning_group.py apps/license/tests/test_planning_group_api.py --select=F821,F822,F823` → passed, exit 0. `cd frontend && npm run typecheck -- --pretty false` → passed, exit 0. |
| Review | Second-pass review found the slice additive and provenance-only. It does not alter quantity/CIF calculation, source row selection, or permissions. |
| Remaining | Direct-sale exception workspace category, duplicate-source exception reporting, stale cached balance reconciliation workflow, reversals/corrections coverage, broader UI surfacing outside PlanningGroup, and full acceptance gates remain pending. |
| Next action | Continue SYS-OD-001 by adding missing-direct-sale-source exception reporting to the reconciliation/exception workspace, then continue allotment idempotency conflict/concurrency tests. |

## Execution update — 2026-12-04 10:50 IST — SYS-OD-001 missing direct-sale-source reconciliation queue

| Field | Evidence |
|---|---|
| Feature | Reconciliation exception category for missing direct-sale source coverage. |
| Status | Verified focused backend slice. System remains NOT READY. |
| Root cause | Direct-sale source completeness was available in planning entitlement evidence, but reconciliation had no actionable queue or summary count for import items where stored availability differs from canonical recalculation and no direct-sale source rows exist. |
| Implementation | Added `reconciliation.selectors.missing_direct_sale_source()` using `PlanningEntitlementService`; added `GET /api/reconciliation/missing-direct-sale-source/`; added `missing_direct_sale_source` to reconciliation summary. Rows include licence, import item, canonical item, HSN, stored versus canonical availability, direct-sale source status, reason, recommended action, warnings, and source refs. |
| Database | No model change. `makemigrations --check --dry-run` reported no changes. |
| Tests | RED tests failed with missing selector/route. GREEN verification: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q` → 4 passed, exit 0. Related regression: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py -q` → 29 passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` → passed, exit 0. |
| Review | Second-pass review found the selector reuses the canonical planning entitlement service and does not infer direct-sale quantities. It is read-only and permission-gated by existing `ReconciliationPermission`. Performance is acceptable for focused correctness but may need batching/caching before large-data acceptance because it evaluates entitlement per import item. |
| Remaining | Frontend tab/card for the new queue remains to be added; duplicate-source exception reporting, stale cached balance reconciliation workflow, reversals/corrections coverage, and broad acceptance gates remain pending. |
| Next action | Add the ReconciliationPanel frontend tab/card for `missing-direct-sale-source`, then continue duplicate-source and stale-cache reconciliation coverage. |

## Execution update — 2026-12-04 10:52 IST — ReconciliationPanel missing direct-sale-source frontend workspace

Acceptance remains NOT COMPLETE.

Focused frontend implementation completed for the missing direct-sale-source reconciliation queue. The workspace uses the actual backend endpoint and paginated envelope, validates row shape before rendering, distinguishes missing/incomplete source coverage from verified zero, preserves Decimal precision and HSN strings, shows stored versus canonical quantities without frontend recalculation, exposes warnings/reasons/source references in expandable details, and avoids fake resolution actions.

Verification evidence:
- Frontend RED before implementation: `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 1 with 4 failed and 1 passed.
- Frontend GREEN focused: same command exited 0 with 5 passed.
- Related frontend regression: `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/planning-groups/PlanningGroupWorkspace.test.tsx` exited 0 with 8 passed.
- Backend queue/summary contract: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q` exited 0 with 4 passed.
- Typecheck: `cd frontend && npm run typecheck` exited 0.
- ESLint: `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/useReconTabQuery.ts` exited 0 with 20 existing warnings and 0 errors.

Open acceptance gates: duplicate-source exception reporting, stale cached balance reconciliation, direct-sale lifecycle coverage, full backend regression, full frontend regression, critical Playwright journeys, independent review closure, and final ERP acceptance remain pending.

## Execution update — 2026-12-04 10:57 IST — Missing direct-sale source review fixes

| Field | Evidence |
|---|---|
| Scope | Closed independent review findings for the ReconciliationPanel missing-direct-sale-source frontend slice. |
| Changes | `MissingDirectSaleSourceTab.tsx` now formats Decimal strings with scaled `BigInt` display arithmetic, labels `VERIFIED_SOURCE_ROWS`, and removes the unsupported `item` query parameter from the import-item drilldown link. `ReconciliationPanel.smoke.test.tsx` now covers large precise Decimal values and the supported import-item route. |
| Review findings resolved | Summary contract expected `duplicate_sources` was already fixed. Decimal precision no longer goes through JavaScript `Number`. Status label support includes `VERIFIED_SOURCE_ROWS`. Import-item navigation now uses the existing licence overview items tab route only. |
| RED evidence | `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 1 before the fix because the large Decimal value rendered through `Number` and the import-item link still contained the unsupported `item` parameter. |
| GREEN evidence | `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 0 with 7 passed. `(cd frontend && npm run typecheck)` exited 0. `(cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/useReconTabQuery.ts)` exited 0 with 20 existing warnings and 0 errors. `(cd backend && TEST_DB_NAME=test_lmanagement_recon_directsale .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q)` exited 0 with 8 passed in 37.91s. |
| Remaining | ERP remains NOT READY. Continue duplicate-source detection beyond current duplicate trade source reference and duplicate formal invoice/BOE allocation coverage, then stale cached balance reconciliation and SYS-OD-001 closure. |
| Next action | Inspect current duplicate-source selector/model coverage and add the next RED regression for authoritative source-line/effective-movement/conflicting-relationship duplicates. |

## Execution update — 2026-12-04 11:03 IST — Duplicate source-line detection and stale cached balance workspace

| Field | Evidence |
|---|---|
| Scope | Continued SYS-OD-001 closure after the missing direct-sale-source review fixes. |
| Duplicate-source change | Added deterministic detection for duplicate sale source-line identities using `LicenseTradeLine.transaction_pair_uuid` scoped to sale consumption lines and licence item. Legitimate sale/purchase counterpart lines sharing the same UUID remain unflagged. Existing duplicate source document and duplicate active formal invoice/BOE allocation coverage was preserved. |
| Stale-cache change | Added a native ReconciliationPanel `Stale Cached Balances` summary card and tab backed by `GET reconciliation/stale-cached-balances/`. The tab displays original, debited, allotted, direct-sale, stored and canonical quantities, discrepancy difference, source completeness, warnings, and a real dry-run button calling `POST reconciliation/reconcile-cached-balance/` with `dry_run: true`. |
| RED evidence | Duplicate source-line test initially failed with `0 != 1` for the expected missing `DUPLICATE_TRADE_SOURCE_LINE` row. Stale-cache frontend smoke test initially failed because no `Stale Cached Balances` tab existed. |
| GREEN evidence | `cd backend && TEST_DB_NAME=test_lmanagement_dup_source_line .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests::test_detects_duplicate_sale_source_line_identity apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests::test_legitimate_sale_purchase_counterpart_lines_are_not_duplicate_source_lines -q` exited 0 with 2 passed. `cd backend && TEST_DB_NAME=test_lmanagement_dup_source_full .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests -q` exited 0 with 6 passed, with coverage parse warnings from shared `.coverage`. `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` exited 0. `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 0 with 8 passed. `(cd frontend && npm run typecheck)` exited 0. `(cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/StaleCachedBalancesTab.tsx src/pages/reconciliation/useReconTabQuery.ts)` exited 0 with 20 existing warnings and 0 errors. `(cd backend && TEST_DB_NAME=test_lmanagement_stale_cached .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::StaleCachedBalanceReconciliationTests apps/reconciliation/tests/test_reconciliation.py::DuplicateSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q)` exited 0 with 12 passed in 36.23s. |
| Files changed in this slice | `backend/apps/reconciliation/selectors.py`, `backend/apps/reconciliation/tests/test_reconciliation.py`, `frontend/src/pages/ReconciliationPanel.tsx`, `frontend/src/pages/ReconciliationPanel.smoke.test.tsx`, `frontend/src/pages/reconciliation/StaleCachedBalancesTab.tsx`, plus durable audit/status docs. |
| Remaining | ERP remains NOT READY. SYS-OD-001 still needs broader duplicate-source classifications for conflicting source identities and duplicate reversal/correction evidence, apply-action UI with operator reason if required, direct-sale lifecycle coverage across creation/linkage/partial/reversal/correction/BOE/formal allocation, full backend/frontend gates, Playwright journeys, independent review after the new slice, and the remaining ERP acceptance queue. |
| Next action | Continue with RED backend tests for conflicting source relationships and duplicate reversal/correction source identities in `backend/apps/reconciliation/tests/test_reconciliation.py`, then extend `duplicate_sources()` without classifying by amount/date/product similarity. Resume command: `cd /Users/drushahardiksottany/PycharmProjects/license-manager && git status --short && sed -n '428,540p' backend/apps/reconciliation/selectors.py`. |

## Execution update — 2026-12-04 11:08 IST — SYS-OD-001 duplicate-source and stale cached balance reconciliation

| Field | Evidence |
|---|---|
| Feature | ReconciliationPanel missing direct-sale-source UI, duplicate-source exception queue, and stale cached balance reconciliation workflow. |
| Status | Verified focused slice. System remains NOT READY. |
| Root cause | SYS-OD-001 had backend direct-sale source completeness evidence, but the operator workspace lacked missing-source UI, duplicate authoritative source detection, and an audited way to compare and correct stale import-item availability caches against the canonical formula. |
| Implementation | Added ReconciliationPanel cards/tabs for missing direct-sale-source and duplicate-source queues; added read-only `missing_direct_sale_source`, `duplicate_sources`, and `stale_cached_balances` reconciliation selectors and endpoints; added `reconcile-cached-balance` dry-run/apply action using `PlanningEntitlementService` and row-level `select_for_update(of=("self",))`; applied corrections update only derived `available_quantity`/`available_value` and write a `ReconciliationLog` entry. |
| Database | No model change. No migration generated. |
| Tests | RED duplicate-source and stale-cache tests failed on missing selectors/routes/summary key before implementation. GREEN verification: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py -q --reuse-db` → 40 passed, exit 0. `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/useReconTabQuery.test.tsx` → 2 files passed, 10 tests passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py` → passed, exit 0. `cd backend && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` → passed, exit 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` → no changes detected, exit 0. `cd frontend && npm run typecheck -- --pretty false` → passed, exit 0. `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/useReconTabQuery.ts` → exit 0 with 20 existing warnings and 0 errors. |
| Review | Focused review requested from subagent `01a23f89-82be-75a1-b6a4-4a5ed28a0170`; pending at time of this log update. Local second-pass found no data deletion, no fake UI actions, and no new migration. Minor maintainability note: `ReconciliationPanel.smoke.test.tsx` contains duplicated mock response blocks from the frontend error-state tests and should be cleaned during the next frontend pass. |
| Remaining | SYS-OD-001 still needs broader direct-sale lifecycle coverage for reversals/corrections and duplicate effective movement prevention beyond current authoritative identifiers, plus frontend stale-cache queue/action surfacing. Full ERP acceptance, ledgers, allotment concurrency, reports/exports, security, performance, and Playwright remain pending. |
| Next action | Handle code-review findings when available, then continue SYS-OD-001 by adding the stale cached balance queue/action to the ReconciliationPanel UI or proceed to allotment idempotency/concurrency if review requires no changes. |

## Execution update — 2026-12-04 11:12 IST — Review fixes for SYS-OD-001 reconciliation slice

| Field | Evidence |
|---|---|
| Scope | Closed focused review findings for duplicate-source detection and stale cached balance reconciliation. |
| Review findings fixed | Critical: `reconcile-cached-balance` no longer applies corrections when `source_completeness` is `INCOMPLETE`, preserving missing direct-sale source uncertainty. Important: applying a cached-balance correction now requires `LICENSE_MANAGER` in addition to reconciliation write access. Important: duplicate trade source references are grouped by direction, source document number, `from_company_id`, and `to_company_id` to avoid false duplicates across unrelated parties. Important: legacy quantity-comparison rows are no longer suppressed trade-wide when a formal allocation mismatch exists. Important/Minor frontend findings: `StaleCachedBalancesTab` now shows returned dry-run evidence, handles malformed responses safely, and shows a loading skeleton. |
| Tests | `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py -q --reuse-db` → 43 passed, exit 0. `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/useReconTabQuery.test.tsx` → 2 files passed, 12 tests passed, exit 0. |
| Static/type checks | `cd backend && ruff check apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py` → passed, exit 0. `cd backend && .venv/bin/python -m flake8 apps/reconciliation/selectors.py apps/reconciliation/api/views.py apps/reconciliation/tests/test_reconciliation.py --select=F821,F822,F823` → passed, exit 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` → no changes detected, exit 0. `cd frontend && npm run typecheck -- --pretty false` → passed, exit 0. `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/DuplicateSourcesTab.tsx src/pages/reconciliation/StaleCachedBalancesTab.tsx src/pages/reconciliation/useReconTabQuery.ts` → exit 0 with 20 existing warnings and 0 errors. |
| Review status | Independent review findings from subagent `01a23f89-82be-75a1-b6a4-4a5ed28a0170` were addressed with regression coverage. No known Critical or Important findings remain for this focused slice. |
| Remaining | ERP remains NOT READY. SYS-OD-001 still needs broader direct-sale lifecycle coverage for reversals/corrections and duplicate effective movement prevention beyond current authoritative identifiers. Remaining master queue includes allotment concurrency/idempotency hardening, CIF and quantity ledgers, full transaction reconciliation, reports/pivots/exports, security, performance, and full acceptance. |
| Next action | Continue with SYS-OD-001 duplicate reversal/correction source identity tests or move to the next dependency, allotment idempotency/concurrency, starting with RED PostgreSQL-backed concurrent allotment tests. |

## 2026-12-04 Item Pivot / Mapping / Optimization acceptance note

Status remains **NOT COMPLETE**. The requested item-centric pivot, canonical mapping consolidation, multi-licence optimization objective, split policy framework, plan generation workspace, and export parity are not yet acceptance-verified. A design/audit checkpoint was added at `docs/superpowers/specs/2026-12-04-item-pivot-mapping-optimization-audit.md`. Product-code implementation is blocked on owner decisions for exact split percentage and rate semantics.

## 2026-12-04 Item Pivot canonical projection acceptance note

A focused backend projection defect was fixed and verified: canonical Item Pivot summary rows now preserve `canonical_item_id + normalized_sion` identity. Overall acceptance remains **NOT COMPLETE** because frontend presentation, exports, full reconciliation, optimizer policy decisions and independent review closure remain outstanding.


## Execution update — 2026-12-04 — Item Pivot Excel export/UI parity slice

| Field | Evidence |
|---|---|
| Feature | Item Pivot By Product / Total Summary export and UI parity for canonical item × normalized SION identity. |
| Status | Focused slice verified. System remains NOT READY. |
| Root cause | Export and UI parity were not yet pinned after the backend projection change. The UI displayed the broader `sions` collection ahead of the scoped row `sion`, which made two separate backend rows appear to share `E1, E5`. Excel expiry dates were exported as ISO text cells, and the workbook had no hidden identity metadata for downstream audit of `identity_key`. |
| Implementation | `ItemPivotReport` now keys summary rows by `identity_key` or canonical item + scoped SION and displays `item.sion` before aggregate `sions`. The Excel matrix export converts expiry dates to date cells with `DD-MM-YYYY` formatting. The Total Summary export now includes hidden `TOTAL_Summary_Identities` metadata rows carrying `identity_key`, canonical item id, SION, item name, HSN codes and licence count. Item Summary metric writer now writes Decimal values instead of converting through float. |
| Files changed | `backend/apps/license/api/views/item_pivot_excel.py`; `backend/apps/license/api/views/item_pivot_helpers.py`; `backend/apps/license/tests/test_item_pivot_excel_export.py`; `backend/apps/license/tests/test_item_pivot_total_summary_identity.py`; `frontend/src/pages/reports/ItemPivotReport.tsx`; `frontend/src/pages/reports/ItemPivotReport.render.test.tsx`. Note: `test_item_pivot_total_summary_identity.py` and `ItemPivotReport.tsx` already had pre-existing dirty edits in the worktree. |
| Tests | RED: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_excel_export.py::test_item_pivot_excel_writes_expiry_as_date_cell_with_dd_mm_yyyy_format -q` exited 1 because expiry was text `2027-01-03`. RED: `cd frontend && npm test -- --run src/pages/reports/ItemPivotReport.render.test.tsx -t "renders separate canonical item rows"` exited 1 because rows displayed `E1, E5` and React warned about duplicate key `2`. Review RED: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_total_summary_identity.py::TotalSummaryIdentityTests::test_excel_total_summary_preserves_canonical_item_and_sion_identity_from_api apps/license/tests/test_item_pivot_excel_export.py::test_item_pivot_total_summary_preserves_approved_decimal_precision -q` exited 1 before implementation because `TOTAL_Summary_Identities` did not exist. GREEN focused backend: same two review tests exited 0 with 2 passed. Related backend regression: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_excel_export.py apps/license/tests/test_item_pivot_total_summary_identity.py -q` exited 0 with 29 passed. Related frontend regression: `cd frontend && npm test -- --run src/pages/reports/ItemPivotReport.test.ts src/pages/reports/ItemPivotReport.render.test.tsx src/pages/reports/ItemPivotReport.requests.test.tsx` exited 0 with 3 files passed and 28 tests passed. |
| Static/checks | `cd backend && ruff check apps/license/api/views/item_pivot_excel.py apps/license/api/views/item_pivot_helpers.py apps/license/tests/test_item_pivot_excel_export.py apps/license/tests/test_item_pivot_total_summary_identity.py` exited 0. `cd backend && .venv/bin/python -m flake8 apps/license/api/views/item_pivot_excel.py apps/license/api/views/item_pivot_helpers.py apps/license/tests/test_item_pivot_excel_export.py apps/license/tests/test_item_pivot_total_summary_identity.py --select=F821,F822,F823` exited 0. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exited 0 with `No changes detected`. `cd frontend && npm run typecheck -- --pretty false` exited 0. `cd frontend && npm run lint -- src/pages/reports/ItemPivotReport.tsx src/pages/reports/ItemPivotReport.render.test.tsx src/pages/reports/ItemPivotReport.test.ts src/pages/reports/ItemPivotReport.requests.test.tsx` exited 0 with 20 existing warnings and 0 errors. |
| Review | Independent reviewer `01a240be-5477-74d1-a735-83f109d1487d` reported two Important findings and one Minor. Fixed Important hidden identity metadata by adding hidden `TOTAL_Summary_Identities` sheet and tests. Fixed Important Decimal precision risk by writing Decimal values directly in Item Summary metric cells and adding 3dp/2dp export coverage. Fixed Minor by checking date-cell type before calling `.date()` in the test. |
| Remaining | Item Pivot WPC and By Import Item export contracts need focused parity confirmation after this slice. Canonical mapping consolidation, universal search verification, PlanningGroup/optimizer integration, ledgers, reconciliation, permissions, performance and full acceptance remain incomplete. |
| Next action | Continue Item Pivot acceptance with focused WPC and By Import Item export/UI parity checks, then canonical mapping tests. |
