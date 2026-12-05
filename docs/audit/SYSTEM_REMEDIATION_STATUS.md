# System Remediation Status

Generated: 2026-12-02

## Current Phase

Discovery, baseline verification, safe remediation, and decision-blocked failure isolation are in progress. Application remediation has been performed only for safe technical defects with focused regression evidence; the four previously pending owner decisions are now approved, and decision-dependent implementation is in progress.

## Progress Register

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| Phase 1 discovery | Verified baseline captured | Instructions, business rules, safety, orchestration, ERP status, code map, audit docs read | Baseline branch and dirty state recorded; pre-existing dirty files preserved |
| Audit documents | In progress | `SYSTEM_AUDIT_MASTER.md`, `SYSTEM_FINDINGS_REGISTER.md`, `SYSTEM_OWNER_DECISIONS.md`, `SYSTEM_IMPLEMENTATION_PLAN.md`, `SYSTEM_REMEDIATION_STATUS.md`, `SYSTEM_FINAL_ACCEPTANCE.md` created | Documentation-only change |
| Quality baseline | In progress | Frontend gate pass; backend gate fail; MDS and MDS-client pass; full Playwright baseline fail; responsive spec repaired | Non-responsive Playwright failure root-cause analysis pending |
| Protected business-rule audit | In progress | DEC-50/null-DFIA search completed; stored quantity, signal available-value, and architecture boundary root-cause tracing started | Stored quantity/report/signal fixes unblocked by SYS-OD-001 Option A; architecture boundary unblocked by V5-02B Option A |
| Safe remediation | In progress | DEC-50 duplicate audit scheduling, mapping workspace multi-name propagation, split target summary identity, legacy multi-name auto-apply contract, CIF attribution test alignment, and responsive Playwright test harness fixed with targeted tests passed | Previously protected backend failures have focused approved-decision verification; non-responsive Playwright failures still need triage or full-suite rerun when approved |
| Independent review | Pending | None | Required after major implementation batches |
| Final acceptance | Pending | None | Cannot claim complete |
| Owner decisions approved | Verified focused regressions | User approval on 2026-12-02 for SYS-OD-001 A, SYS-OD-002 B, SYS-OD-003 A, V5-02B A | Backend architecture, stored quantity, linked invoice/BOE quantity, and accounting access focused verification passed; full backend gate not rerun |
| BOE serializer CIF batching review fix | Verified | `cd backend && ruff check apps/bill_of_entry/api/serializers.py apps/bill_of_entry/tests/test_boe_list_query_count.py && .venv/bin/python -m flake8 apps/bill_of_entry/api/serializers.py apps/bill_of_entry/tests/test_boe_list_query_count.py --select=F821,F822,F823` exit 0; `cd backend && .venv/bin/python -m pytest apps/bill_of_entry/tests/test_boe_list_query_count.py -q` exit 0 with 4 passed | Batched source import rows and individual-item CIF balances for BOE list/detail serialization |
| Backend static checks for approved-decision batch | Verified | `cd backend && ruff check apps/license/services/condition_pool.py apps/allotment/api/views_actions.py apps/license/tests/test_condition_percentage_parser.py apps/license/tests/test_inventory_balance_report.py apps/license/tests/test_signals.py apps/license/tests/test_sion_planning_rules.py apps/license/tests/test_stored_available_quantity_hidden.py && .venv/bin/python -m flake8 ... --select=F821,F822,F823` exit 0 | Ruff reported all checks passed; flake8 undefined-name checks passed |
| SYS-OD-003 accounting role-level access | Verified focused regressions | `cd backend && .venv/bin/python -m pytest apps/accounting/tests/test_api.py apps/accounting/tests/test_frontend_support_api.py apps/accounting/tests/test_trade_accounting.py -q` exit 0 with 23 passed; earlier attempted non-existent test path exited 4 and was classified as invocation error | Existing accounting API/trade-accounting subset preserves role-level access and entity-as-book behavior; no production code change required in this batch |
| SYS-OD-002 linked invoice/BOE quantity | Verified existing implementation | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_sale_trade_quantity_consumption.py apps/license/tests/test_quantity_parity.py apps/license/tests/test_boe_invoice_representation.py -q` exit 0 with 38 passed | Existing tests cover max invoice/BOE quantity, mismatch representation, and quantity parity; no production code change required in this batch |
| SYS-OD-001 stored available quantity | Verified focused regressions | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_inventory_balance_report.py::test_json_response_matches_envelope_shape apps/license/tests/test_signals.py::TestLicenseSignalHelpers::test_update_all_import_items_available_value_updates_open_percent_and_marker_items apps/license/tests/test_sion_planning_rules.py::test_mixed_legacy_and_strategy_rules_share_one_available_quantity_waterfall apps/license/tests/test_stored_available_quantity_hidden.py -q` exit 0 with 10 passed | Tests reconciled to approved Option A three-decimal canonical cache; writer already matched approved formula |
| V5-02B public parser | Verified | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_condition_percentage_parser.py tests/architecture/test_architecture.py::test_no_new_cross_app_private_imports -q` exit 0 with 12 passed; `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_cross_surface_dc_pool_cap.py -q` exit 0 with 6 passed | Public `parse_condition_percentage` implemented; cross-app `_parse_pct` import removed |

## Commands Run In This Audit Pass

| Command | Exit | Result |
|---|---:|---|
| `pwd && git branch --show-current && git status --short --branch` | 0 | Branch `feature/v5`; baseline dirty state captured |
| `sed -n ... CLAUDE.md AGENTS.md ...` | 0 | Repository instructions read |
| `sed -n ... .claude/rules/business-rules.md .claude/rules/safety.md ...` | 0 | Business and safety rules read |
| `sed -n ... docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md docs/claude/ORCHESTRATION.md .claude/index/CODE_MAP.md` | 0 | Execution status, orchestration, code map read |
| `find docs ...` | 0 | Existing audit/owner/system docs inventoried |
| `find .claude/skills -maxdepth 2 -name SKILL.md` | 0 | Project skill inventory captured |
| `rg -n "DEC-50\|Null-DFIA\|..." docs .claude backend frontend` | 0 | Decision/code evidence found; output was very large and truncated |
| `git log --oneline -15` | 0 | Recent commits captured |
| `sh scripts/dev/doctor.sh` | 1 | 14 OK, 3 missing |
| Repository file/test count scan | 0 | Area file/test counts captured |
| `sh scripts/dev/quality-gate.sh frontend` | 0 | lint PASS with 20 warnings and 0 errors; typecheck PASS; unit tests PASS, 159 files and 1129 tests; build PASS |
| `sh scripts/dev/quality-gate.sh backend` | 1 | `manage.py check` PASS; migration check PASS; `pytest tests/` FAIL with 1 architecture failure and 245 pass; flake8 PASS; ruff PASS; app-level tests FAIL with 15 failed, 4421 passed, 1 xfailed in 1110.65s |
| `sh scripts/dev/quality-gate.sh mds` | 0 | migration check PASS; pytest PASS with 26 passed in 0.48s |
| `sh scripts/dev/quality-gate.sh mds-client` | 0 | runtests PASS with 34 tests OK |
| `cd backend && .venv/bin/python -m pytest apps/license/tests/test_sat_dec50_item_cif_adjustment.py::Dec50AutomaticAuditTests::test_new_boe_row_records_transfer_once_per_transaction apps/license/tests/test_sat_dec50_item_cif_adjustment.py -q` | 0 | 13 passed in 37.93s |
| `cd backend && .venv/bin/python -m pytest apps/license/tests/test_signals.py::TestLicenseSignalHelpers::test_update_all_import_items_available_value_updates_open_percent_and_marker_items -q` | 1 | 1 failed; open item available value was 0.00 instead of 250.00 |
| `cd backend && .venv/bin/python -m pytest apps/license/tests/test_central_mapping_workspace.py::MappingWorkspaceTests::test_pending_exact_propagation_future_matching_and_unchanged_retry apps/license/tests/test_import_item_mapping_approval.py::ApprovalApiTests::test_workspace_source_reapproval_preserves_other_records_and_history apps/license/tests/test_import_item_mapping_approval.py::ApprovalApiTests::test_report_opt_in_saves_multiple_names_and_rejects_stale_changes -q` | 0 | 3 passed in 34.81s |
| `cd backend && .venv/bin/python -m pytest apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_split_plan_without_an_item_name_never_takes_rows_mapped_to_another_target apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_usage_without_a_planning_target_is_shown_once_as_not_attributed_and_reconciles apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_each_split_target_keeps_its_own_share_and_the_source_is_never_multiplied -q` | 0 | 3 passed in 31.97s |
| `cd backend && .venv/bin/python -m pytest apps/license/tests/test_sion_planning_rules.py::test_mixed_legacy_and_strategy_rules_share_one_available_quantity_waterfall -q` | 1 | 1 failed; first planned quantity was 10.000 instead of 8.000, tied to stored/live quantity policy |
| `cd backend && .venv/bin/python -m pytest apps/license/tests/test_bl_ledger_03_cif_attribution.py -q` | 0 | 6 passed in 33.26s |
| `cd backend && ruff check <changed backend files>` | 0 | All checks passed |
| `cd backend && .venv/bin/python -m flake8 <changed backend files> --select=F821,F822,F823` | 0 | No undefined-name errors |
| `npm run test:e2e` | 1 | Full Playwright suite FAIL before responsive test-harness remediation: 406 collected, 128 passed, 216 skipped, 62 failed in 29.8m |
| `cd frontend && npx playwright test e2e/responsive.spec.ts -g "Dashboard - 1440×900 - Screenshot" --project=chromium --reporter=line` | 1 | RED reproduction: failed with `TypeError: Cannot read properties of undefined (reading 'replace')` at `responsive.spec.ts:82` |
| `cd frontend && npx playwright test e2e/responsive.spec.ts -g "Dashboard - 1440×900 - Screenshot" --project=chromium --reporter=line` | 0 | GREEN focused rerun: 1 passed in 2.4s |
| `cd frontend && npx playwright test e2e/responsive.spec.ts -g "Dashboard - Mobile: No overflow on filter section" --project=chromium --reporter=line` | 0 | Focused mobile dashboard responsive rerun: 1 passed in 1.1s |
| `cd frontend && npx playwright test e2e/responsive.spec.ts --project=chromium --reporter=line` | 0 | Responsive Playwright spec PASS with 106 passed in 2.9m after test harness fixes |
| `cd frontend && npm run test:e2e` | 1 | Full Playwright rerun after responsive remediation: 181 passed, 216 skipped, 9 failed in 3.3m |
| `cd frontend && npx playwright test e2e/reports-menu.spec.ts -g "both Item Report tabs render a sticky licence-wise list on mobile" --project=chromium --reporter=line` | 1 | Focused Item Report rerun after date/quantity assertion alignment still failed on stale manual edit button expectation |

## Current Blockers

| Blocker | Type | Impact | Next action |
|---|---|---|---|
| Backend full-gate status | Verification | Latest full backend gate is stale after focused fixes; targeted approved-decision checks passed | Rerun full backend gate only with user approval under targeted-testing policy |
| Pre-existing dirty worktree | Git safety | Must avoid overwriting user work | Track files changed by this audit separately |
| Integrated split-planning implementation | Technical | Owner resolved quantity split, USD 2.30 flexible rate, and immediate allotment consumption. Durable persistence, API workflow, Item Pivot synchronization, and lifecycle integration remain to implement safely. | Continue in dependency order with targeted tests |
| CA policy items | External policy | Blocks statutory accounting defaults | Record as limitations |

## Files Changed By This Audit Run

- `docs/audit/SYSTEM_AUDIT_MASTER.md`
- `docs/audit/SYSTEM_FINDINGS_REGISTER.md`
- `docs/audit/SYSTEM_OWNER_DECISIONS.md`
- `docs/audit/SYSTEM_IMPLEMENTATION_PLAN.md`
- `docs/audit/SYSTEM_REMEDIATION_STATUS.md`
- `docs/audit/SYSTEM_FINAL_ACCEPTANCE.md`

## Not Yet Done

- Full Playwright suite rerun after remaining non-responsive failures are triaged. Responsive spec now verified separately.
- Backend full-gate rerun and any remaining failure root-cause analysis after targeted approved-decision checks, if the user approves a broader release gate run.
- Full backend gate rerun after remaining P1 clusters are fixed or decision-blocked items are resolved.
- Protected rule code-path tracing.
- Safe remediation implementation.
- Independent code review of implementation batches.
- Final acceptance.
- 2026-12-02 combined focused regression: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_sat_dec50_item_cif_adjustment.py apps/license/tests/test_central_mapping_workspace.py::MappingWorkspaceTests::test_pending_exact_propagation_future_matching_and_unchanged_retry apps/license/tests/test_import_item_mapping_approval.py::ApprovalApiTests::test_workspace_source_reapproval_preserves_other_records_and_history apps/license/tests/test_import_item_mapping_approval.py::ApprovalApiTests::test_report_opt_in_saves_multiple_names_and_rejects_stale_changes apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_split_plan_without_an_item_name_never_takes_rows_mapped_to_another_target apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_usage_without_a_planning_target_is_shown_once_as_not_attributed_and_reconciles apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_each_split_target_keeps_its_own_share_and_the_source_is_never_multiplied apps/license/tests/test_bl_ledger_03_cif_attribution.py -q` exited 0 with 24 passed in 43.48s.
- 2026-12-02 backend gate: `sh scripts/dev/quality-gate.sh backend` exited 1. manage.py check PASS; migrations check PASS; `pytest tests/` failed 1 architecture guard with 245 passed; flake8 PASS; ruff PASS; app-level tests failed 13, passed 4423, xfailed 1 in 1054.70s. New regressions from the mapping/identity batch were then repaired and focused rerun showed only the 8 SYS-OD-001 stored-available-quantity failures remain from that app-level failure list.
- 2026-12-02 regression repair focused rerun: `cd backend && .venv/bin/python -m pytest ...` for 10 mapping and item-pivot identity tests exited 0 with 10 passed in 37.30s.
- 2026-12-02 focused failure rerun: 13 app-level failure tests exited 1 with 5 passed and 8 failed. Passing tests cleared legacy multi-name auto-apply and item-pivot identity regressions. Remaining failures: inventory balance report quantity, signal available value, SION planning waterfall, and five stored-available-quantity hidden BOE tests, all tracked under SYS-OD-001.
- 2026-12-02 changed-file static checks: `cd backend && ruff check <changed files> && .venv/bin/python -m flake8 <changed files> --select=F821,F822,F823` exited 0 with ruff “All checks passed!” and no flake8 output.

- 2026-12-02 Playwright full suite baseline: `npm run test:e2e` from `frontend` exited 1 with 406 collected, 128 passed, 216 skipped, and 62 failed in 29.8m. A broad responsive screenshot failure cluster was traced to test-code variable shadowing in `frontend/e2e/responsive.spec.ts`.
- 2026-12-02 responsive Playwright remediation: the focused screenshot RED case failed with the expected `page.path.replace` error, then passed after the test-only variable rename. The full responsive spec then passed with 106 tests in 2.9m after adding a semantic `main`/body overflow fallback for unauthenticated mobile dashboard rendering.

- 2026-12-02 Playwright full rerun after responsive remediation: `cd frontend && npm run test:e2e` exited 1 with 181 passed, 216 skipped, and 9 failed in 3.3m. The full responsive suite passed within this run. Those nine failures were historical at that point. Subsequent focused remediation addressed the reproduced allotment workspace, BOE endpoint expectation, item-pivot sticky/auth fixture, licence overview accessibility, navigation, norm mapping, and Item Report contract failures; a full Playwright rerun has not been performed after those focused fixes by targeted-testing policy.
- 2026-12-02 Item Report Playwright assertion alignment: stale Excel expectations for date format and quantity precision were aligned to DD-MM-YYYY and 3-decimal quantity behavior. Focused rerun still failed later because the current UI exposes an auto-save combobox rather than the old manual Edit/Save controls.

## 2026-12-02 targeted Playwright remediation update

- Item Report mobile sticky list contract was updated to the current auto-save combobox workflow, DD-MM-YYYY export dates, and numeric 3-decimal Excel quantity format. Verification: `cd frontend && npx playwright test e2e/reports-menu.spec.ts -g "both Item Report tabs render a sticky licence-wise list on mobile" --project=chromium --reporter=line` exited 0 with 1 passed in 12.4s.
- BOE workspace endpoint isolation failure was classified as a test fixture defect. The mocked BOE list rows now include `approved_item_names`, matching the Import Items tab contract that fetches detail only when list rows lack approved item-name metadata. Verification: `cd frontend && npx playwright test e2e/boe-workflow.spec.ts -g "row expands into the shared workspace; each tab calls only its own endpoint" --project=chromium --reporter=line` exited 0 with 1 passed in 2.3s; `cd frontend && npm run test -- src/features/bill-of-entry/__tests__/BoeRecordWorkspace.test.tsx` exited 0 with 1 file and 6 tests passed.
- Allotment workspace visual failures were classified as stale E2E expectations. The current component contract uses `Allotted Licences` for allocation rows and exposes linked BOEs from Overview through `View linked BOEs`; the E2E was aligned to that contract. Verification: focused allotment visual tests exited 0 with 1 passed each; `cd frontend && npm run test -- src/features/allotment/__tests__/AllotmentRecordWorkspace.test.tsx` exited 0 with 1 file and 11 tests passed.
- Norm item mapping direct licence URL regression was classified as a product regression from the licence detail route migration. The inline Import Items tab now restores `NormMappingPanel` with the existing licence write gate, preserving the old `/licenses/:id/overview?tab=items` workflow after redirect into the licence register. Verification: `cd frontend && npx playwright test e2e/norm-item-mapping.spec.ts -g "confirm an explicit SION parent and open its Planning products" --project=chromium --reporter=line` exited 0 with 1 passed in 1.8s; `cd frontend && npm run test -- src/features/licenses/LicenceRegister.test.tsx` exited 0 with 1 file and 15 tests passed.
- A parallel Playwright reproduction attempt for two allotment tests failed to start one worker because the configured Vite port was already in use. That command was a scheduling error, not a product/test failure; the same tests were rerun serially and passed.
- A related Vitest command was first run with unsupported Jest flag `--runInBand` and exited 1 before tests executed. It was rerun with the project Vitest syntax and passed.


## 2026-12-02 targeted remaining Playwright remediation

- Owner decisions SYS-OD-001, SYS-OD-002, SYS-OD-003, and V5-02B were re-presented from repository source documents and approved by the owner on 2026-12-02. Focused implementation/verification evidence is recorded above.
- Licence overview accessibility failure was reproduced with `cd frontend && npx playwright test e2e/license-overview.accessibility.spec.ts -g "register card keeps its tab navigation keyboard-accessible and contained at required viewports" --project=chromium --reporter=line`; initial exit 1 showed axe `target-size` on the active-filter Clear All button at the mobile viewport. Remediation kept the product touch target larger in `ActiveFilters` and aligned the E2E to evaluate each viewport from page top after SPA viewport changes. Focused rerun exited 0 with 1 passed in 8.1s.
- Navigation failure was reproduced with `cd frontend && npx playwright test e2e/navigation.spec.ts -g "every menu item navigates to its existing route and highlights it" --project=chromium --reporter=line`; initial exit 1 showed timeout hovering Reports after `/reports/item-report` crashed into the app error boundary. Root cause was a nav-shell E2E fixture returning a generic results/count envelope for Item Report product endpoints. The fixture now returns the real empty Item Report payload shape. Focused rerun exited 0 with 1 passed in 11.5s.
- Item Pivot sticky failure was reproduced with `cd frontend && npx playwright test e2e/item-pivot.sticky.spec.ts -g "Item Pivot keeps its measured sticky stack aligned while scrolling and horizontally scrolling" --project=chromium --reporter=line`; initial exit 1 timed out waiting for login navigation to `/dashboard`. Root cause was a local layout spec depending on real-backend credentials and data. The spec now uses deterministic local auth/API fixtures for the sticky layout contract. Focused rerun exited 0 with 1 passed in 3.1s.
- Directly affected component tests: `cd frontend && npm run test -- src/pages/masters/MasterList.licenses.filters.test.tsx -u` exited 0 with 13 passed and 2 snapshots updated; `cd frontend && npm run test -- src/pages/reports/ItemPivotReport.render.test.tsx src/pages/reports/ItemPivotReport.requests.test.tsx src/pages/reports/ItemPivotLicenseNumbers.test.tsx` exited 0 with 27 passed; `cd frontend && npm run test -- src/features/licenses/LicenseRecordWorkspace.reconciliation.test.tsx src/features/licenses/LicenseRecordWorkspace.planning.test.tsx src/features/licenses/LicenceRegister.test.tsx` exited 0 with 19 passed and existing React act warnings.
- No full Playwright suite or full backend suite was run in this batch under the targeted-testing instruction.

## 2026-12-02 split planning optimizer foundation

- Added a pure Decimal split-planning optimizer foundation in `backend/apps/license/services/split_planning_optimizer.py` with no database writes, no migrations, and no integration into existing operational workflows yet.
- The service preserves original split-bucket quantities, protects fixed rates, proposes bounded flexible rates without silently applying them, floors display residuals, flags overutilization, and explains residual CIF when constraints make zero balance impossible.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` exited 0 with 18 passed.
- Static verification: `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` exited 0.
- Scope limitation: this batch is calculation-only. Persistence, API integration, Item Pivot synchronization, allotment/BOE lifecycle hooks, and frontend planning workspace remain pending because they require schema/API design and additional business-policy decisions.


## 2026-12-02 consolidated split planning decisions implemented in calculation foundation

- Updated `backend/apps/license/services/split_planning_optimizer.py` to follow the consolidated approved quantity-based split policy.
- Mandatory fixture now uses 1,000 kg and USD 2,000, with Item 1 fixed at USD 1.70 and Item 2 flexible proposed at USD 2.30.
- Partial utilization fixture now reconciles Item 1 remaining CIF USD 170, Item 2 remaining CIF USD 920, utilized CIF USD 910, and remaining CIF USD 1,090.
- Allotment immediate planning consumption is represented in the calculation foundation. A linked BOE quantity does not double-deduct the same planning consumption.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` exited 0 with 18 passed.
- Static verification: `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` exited 0.

## 2026-12-02 split planning optimizer independent review fixes

- Independent review by Ptolemy found no Critical issues and three Important issues in the calculation-only split optimizer: original quantity could silently diverge from quantity-based percentage, BOE/allotment overlap was modeled too coarsely, and capped flexible buckets did not redistribute remaining CIF to uncapped flexible buckets.
- Added regression coverage for percentage/quantity mismatch, linked BOE overlap, unlinked direct BOE consumption, mixed direct usage plus allotment, flexible-rate redistribution after max-rate caps, and Decimal enforcement across split input fields.
- Updated `backend/apps/license/services/split_planning_optimizer.py` so quantity targets are validated against `total_quantity * split_percentage / 100`, linked BOE quantity is explicit, direct BOE consumption is counted once, and flexible CIF budget is redistributed across still-adjustable flexible buckets.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` exited 0 with 18 passed.
- Static verification: `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py apps/license/services/plan_enforcement.py apps/allotment/tests/test_allocate_items_plan_line_balance.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py apps/license/services/plan_enforcement.py apps/allotment/tests/test_allocate_items_plan_line_balance.py --select=F821,F822,F823` exited 0.

## 2026-12-02 plan-line linked BOE planning consumption

- Added a focused characterization for a confirmed PLAN allotment linked to a BOE. The RED run showed `plan_line_status_for()` reported `used_quantity=0.000` because plan-line residuals reused the legacy available-CIF allotment filter that excludes BOE-linked allotments.
- Introduced a separate plan-consumption filter in `backend/apps/license/services/plan_enforcement.py` so split-planning residuals continue to count confirmed allotment consumption after BOE linkage, while the legacy CIF availability filter remains unchanged for customs/financial balance netting.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_allocate_items_plan_line_balance.py -q` exited 0 with 16 passed.
- Targeted bulk-path verification: `cd backend && .venv/bin/python -m pytest apps/allotment/tests/test_available_licenses_plan_mode.py -q` exited 0 with 15 passed.

## 2026-12-03 value-optimization planning foundation

- Extended the pure Decimal planning optimizer in `backend/apps/license/services/split_planning_optimizer.py` with generic `VALUE_OPTIMIZATION` support for planning groups. The service keeps product identity separate from the commercial group and does not hardcode WPC, SWP, vegetable-oil products, HSNs, or SION codes.
- Added regression coverage for the mandatory USD 1,000 / 500 kg value-optimization fixture using two configurable products at USD 13/kg and USD 1/kg. The optimizer allocates 41.667 kg to the high-rate product and 458.333 kg to the low-rate product, with displayed CIF values 541.67 and 458.33 and total CIF 1,000.00.
- Added focused tests for insufficient high-rate entitlement residual explanation, blocked/ineligible product visibility with `SION_E5_DESCRIPTION_DOES_NOT_COVER_REQUIRED_ITEM`, and Decimal-only API inputs.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` exited 0 with 22 passed.
- Static verification: `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` exited 0.
- Scope note: this is a calculation foundation only. Database planning-group persistence, API integration, Item Pivot group view, Excel export, and automatic replan integration remain pending implementation work.

## 2026-12-03 value-optimization independent review fixes

- Independent review by Heisenberg found no Critical issues and two Important issues in the value-optimization foundation: duplicate product keys could collapse distinct products in dict-backed allocations, and negative quantity/CIF inputs were not rejected at the optimizer boundary.
- Added RED→GREEN tests for duplicate `ValueOptimizationInput.key` values and negative `total_quantity`, `total_cif`, and product `max_quantity`.
- Updated `backend/apps/license/services/split_planning_optimizer.py` to reject duplicate value-optimization keys and negative value-optimization financial/quantity inputs before allocation.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_split_planning_optimizer.py -q` exited 0 with 26 passed.
- Static verification: `cd backend && ruff check apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py && .venv/bin/python -m flake8 apps/license/services/split_planning_optimizer.py apps/license/tests/test_split_planning_optimizer.py --select=F821,F822,F823` exited 0.
- Deferred minor review notes: consolidate style around appended tests where useful, and pin equal-rate tie-break behavior when priority semantics are integrated into persisted planning groups.

## 2026-12-03 completion matrix refresh

| Module | Existing implementation | Missing work | Tests | Status |
|---|---|---|---|---|
| Licence import | Existing licence header/import-item models, upload/report paths and Item Pivot consumers are present. | End-to-end portfolio import acceptance not rerun in this slice. | Not rerun in this slice. | IMPLEMENTED_UNVERIFIED |
| HSN mapping | `HSCodeModel` stores HSN as string; mapping approval uses Description + HSN, preserving source HSN. | Mapping quality dashboard totals and bulk preview coverage still pending. | Existing mapping tests not rerun in this slice. | PARTIALLY_IMPLEMENTED |
| Canonical item master | `ItemNameModel` is the canonical item master with norm memberships and child memberships. | Initial owner canonical classification seed/approval workflow still needs product-owner data review. | Not rerun in this slice. | PARTIALLY_IMPLEMENTED |
| Mapping propagation | `ImportItemMappingApproval`, versions, and operational confirmations preserve approved Description + HSN propagation and history. | Full 2,000-licence coverage dashboard and conflict metrics pending. | Not rerun in this slice. | PARTIALLY_IMPLEMENTED |
| SION eligibility | Existing SION rule/resolver/planning profile services exist. | One consolidated eligibility service with explicit ELIGIBLE/BLOCKED/PENDING_REVIEW/PARTIALLY_ELIGIBLE/EXCEPTION contract still pending. | Not rerun in this slice. | PARTIALLY_IMPLEMENTED |
| Item Pivot | Existing Item Pivot services and frontend reports exist, including item-group projections. | Planning-group pivot view and full reconciliation to new PlanningGroup model pending. | Not rerun in this slice. | PARTIALLY_IMPLEMENTED |
| Planning groups | Added additive `PlanningGroup`, `PlanningGroupItem`, and `PlanningGroupVersion` models and migration. | API, UI, optimizer persistence integration, and pivot aggregation pending. | `test_planning_groups.py` 4 passed. | PARTIALLY_IMPLEMENTED |
| Quantity split | Pure split optimizer and existing SION percentage planning support quantity-based split rules. | Persistence integration with new PlanningGroup model pending. | Optimizer 26-test file passed earlier; not rerun with planning-group tests. | PARTIALLY_IMPLEMENTED |
| Value optimization | Pure `optimize_value_plan` supports generic value optimization and mandatory WPC/SWP-style fixture. | Persisted planning-group/API/Item Pivot integration pending. | `test_split_planning_optimizer.py` 26 passed after review fixes. | PARTIALLY_IMPLEMENTED |
| Fixed/flexible rates | Pure optimizer protects fixed rates and supports flexible proposals below USD 3. PlanningGroup models store group/member rate policy. | Confirmation/audit workflow for applied rate changes pending. | Optimizer and planning-group model tests passed. | PARTIALLY_IMPLEMENTED |
| Allotment | Plan-line residuals count confirmed allotment consumption immediately after linked BOE fix. | PlanningGroup allocation references on allotment lifecycle pending. | Allotment focused tests previously passed 16 and 15. | PARTIALLY_IMPLEMENTED |
| BOE utilization | BOE serialization and linked allotment no-double-deduction plan behavior covered in focused tests. | PlanningGroup allocation references and variance reconciliation view pending. | BOE serializer tests previously passed 4; plan-linked tests passed 16/15. | PARTIALLY_IMPLEMENTED |
| CIF reconciliation | Existing balance calculator and attribution services are canonical for CIF. | PlanningGroup rollups and recovery reconciliation process pending. | Focused approved-decision checks previously passed. | PARTIALLY_IMPLEMENTED |
| Quantity reconciliation | Stored available quantity policy verified under SYS-OD-001. | PlanningGroup and product pivot quantity rollups pending. | SYS-OD-001 focused 10-test run previously passed. | PARTIALLY_IMPLEMENTED |
| Excel exports | Existing Item Pivot Excel export exists. | Mapping register, planning-group pivot, split optimization and reconciliation exports pending. | Not rerun in this slice. | PARTIALLY_IMPLEMENTED |
| Audit trail | Mapping approvals, planning-group versions, operational confirmations and audit docs exist. | End-to-end transaction audit across new PlanningGroup allocations pending. | PlanningGroupVersion model test passed. | PARTIALLY_IMPLEMENTED |

## 2026-12-03 planning-group persistence foundation

- Added additive backend planning-group persistence in `backend/apps/license/models/planning.py`: `PlanningGroup`, `PlanningGroupItem`, and `PlanningGroupVersion`.
- Added migration `backend/apps/license/migrations/0076_planning_groups.py`. This migration was generated and checked locally but not applied to any production or shared database.
- The model separates commercial planning groups from canonical item identity. Group membership is normalized through `PlanningGroupItem`, so WPC/SWP and Olive/Sunflower can be planned together without merging canonical products.
- Added focused tests for multi-product group membership, duplicate active membership prevention, mode/rate validation, and append-only history snapshots.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py -q` exited 0 with 4 passed.
- Migration/static verification: `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py && .venv/bin/python -m flake8 apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py --select=F821,F822,F823` exited 0.
- Scope note: API, frontend workspace, optimizer persistence integration, Item Pivot group aggregation, and allotment/BOE group allocation references are still pending.

## 2026-12-03 planning-group independent review fixes

- Independent review by Ramanujan found no Critical issues and three Important items. The product-scope integration gap remains recorded as pending. The model/schema findings for mode/rate validation and append-only history were fixed.
- Added RED→GREEN tests for mode-specific validation, invalid enum validation, item-level rate policy validation, and append-only `PlanningGroupVersion` update/delete behavior.
- Added model validation for quantity-split percentage requirements, fixed-rate group requirements, flexible-rate group requirements, item fixed/flexible rate requirements, positive item rates, and effective date order.
- Added database check constraints for planning-group mode, group rate mode, and item rate mode through additive migration `backend/apps/license/migrations/0077_planning_group_review_fixes.py`.
- Added append-only guards on `PlanningGroupVersion.save()` and `PlanningGroupVersion.delete()`.
- Targeted verification: `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py -q` exited 0 with 8 passed.
- Migration/static verification: `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run && ruff check apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py && .venv/bin/python -m flake8 apps/license/models/planning.py apps/license/models/__init__.py apps/license/tests/test_planning_groups.py apps/license/migrations/0076_planning_groups.py apps/license/migrations/0077_planning_group_review_fixes.py --select=F821,F822,F823` exited 0.
- Deferred minor review notes: inactive duplicate membership rows remain allowed for historical flexibility until a configuration service owns revision snapshots; broader unchanged-behavior tests for existing SION/plan paths remain pending integration-gate work.


## 2026-12-03 planning-group API milestone

Planning-group CRUD API was added on top of the verified persistence foundation. The API exposes owner-configurable planning groups with normalized canonical-item memberships, nested membership writes, duplicate-membership validation, filters, search by group and canonical item, read-only append-only history, and LicensePermission enforcement. This is additive and does not change existing SION planning execution.

| Module | Existing implementation | Missing work | Tests | Status |
|---|---|---|---|---|
| Planning groups | Models, migrations, validation, append-only version history, and DRF CRUD/history API now exist. | Integration with LicenseItemPlan provenance, optimizer adapter, allotment/BOE references, frontend workspace, group pivot and Excel exports. | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py -q` exited 0 with 13 passed. `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exited 0 with no changes detected. Targeted `ruff check` and `flake8 --select=F821,F822,F823` exited 0. | PARTIALLY_IMPLEMENTED |


## 2026-12-03 planning-group API review fixes and plan provenance

The PlanningGroup API review reported four Important issues: inactive memberships were exposed and searchable, duplicate checks did not account for normalized canonical names, DELETE could remove planning groups, and version sequencing was not locked. All four were reproduced with focused tests and fixed. A nullable provenance link from `LicenseItemPlan` to `PlanningGroup` and `PlanningGroupItem` was also added so future generated plan rows can retain commercial group and canonical membership identity without breaking historical plans.

| Module | Existing implementation | Missing work | Tests | Status |
|---|---|---|---|---|
| Safe integration with plan records | `LicenseItemPlan` now has nullable `planning_group` and `planning_group_item` FKs exposed by `LicenseItemPlanSerializer`; list queryset selects related group fields. | Optimizer-generated plan creation still must populate these fields; allotment and BOE provenance still pending. | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py -q` exited 0 with 19 passed. Static/migration checks exited 0 after unused import removal. | PARTIALLY_IMPLEMENTED |
| Planning groups | API now returns active memberships only, searches active memberships only, rejects duplicate normalized canonical names, disallows DELETE, and locks group while creating history versions. | Lifecycle action labelling for ACTIVATE/DEACTIVATE remains a minor deferred review item; frontend and downstream workflow integration pending. | Review regressions RED: 4 failed before fixes. GREEN: included in 19-test focused run. | PARTIALLY_IMPLEMENTED |


## 2026-12-03 planning-group optimizer adapter milestone

A generic backend adapter now translates persisted `PlanningGroup` and active `PlanningGroupItem` rows into the pure `optimize_value_plan` calculation without hardcoded product names. The adapter accepts externally validated entitlement rows keyed by canonical item ID, passes eligibility and ineligibility reasons through to the optimizer, returns provenance by allocation key, and can persist a `LicenseItemPlan` row with `planning_group` and `planning_group_item` references plus allocation provenance.

| Module | Existing implementation | Missing work | Tests | Status |
|---|---|---|---|---|
| Value optimization | Pure Decimal optimizer exists and now has a persisted PlanningGroup adapter for VALUE_OPTIMIZATION previews and plan-line provenance. | Live entitlement selection, SION eligibility service integration, plan preview API, confirmation workflow, group pivot, allotment/BOE consumption and frontend integration remain pending. | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py -q` exited 0 with 48 passed. Migration/static checks exited 0. | PARTIALLY_IMPLEMENTED |

## 2026-12-03 live entitlement and PlanningGroup optimizer integration

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| Live planning entitlement service | Verified focused backend slice | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 5 passed | Added `apps/license/services/planning_entitlement.py`; preserves full HSN and original description, uses canonical item identity, applies SYS-OD-001 quantity formula, exposes blocking reasons and warnings |
| PlanningGroup live entitlement adapter | Verified focused backend slice | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_group_optimizer_adapter.py::test_value_optimization_adapter_can_use_live_entitlement_service -q` exit 0 with 1 passed | Added `PlanningGroupOptimizer.preview_live_value_optimization()` and live entitlement provenance |
| Focused planning regression set | Verified | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 54 passed | Extends previous 48-test milestone with 6 new entitlement/live-adapter tests |
| Targeted static checks | Verified | `cd backend && ruff check apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/tests/test_planning_entitlement_service.py apps/license/tests/test_planning_group_optimizer_adapter.py && .venv/bin/python -m flake8 apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/tests/test_planning_entitlement_service.py apps/license/tests/test_planning_group_optimizer_adapter.py --select=F821,F822,F823` exit 0 | `.venv/bin/python -m ruff` was unavailable and exited 1 before checks executed; rerun with `ruff check` passed |

Next dependency: expose backend plan preview using the live entitlement service and `PlanningGroupOptimizer.preview_live_value_optimization()`, then add transactional confirmation that persists `LicenseItemPlan` rows with planning group, membership, import-item, SION and calculation provenance.

## 2026-12-03 live plan preview and confirmation API foundation

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| PlanningGroup preview API | Verified focused backend slice | RED: missing route; GREEN included in `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 56 passed | `POST /api/planning-groups/{id}/preview/` returns live VALUE_OPTIMIZATION allocations and provenance without creating plan rows |
| PlanningGroup confirmation API foundation | Verified focused backend slice | RED: missing route; GREEN included in the same 56-test focused run | `POST /api/planning-groups/{id}/confirm/` revalidates live preview, locks referenced import items and creates `LicenseItemPlan` rows with group/member/import-item provenance |
| Static checks | Verified | `ruff check apps/license/api/views/planning_group.py apps/license/services/planning_entitlement.py apps/license/services/planning_group_optimizer.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_entitlement_service.py apps/license/tests/test_planning_group_optimizer_adapter.py && .venv/bin/python -m flake8 ... --select=F821,F822,F823` exit 0 | All checks passed |

Next dependency: add idempotency/stale-confirmation protection and extend confirmation provenance into allotment generation, then BOE reconciliation and Item Pivot group/product reconciliation.

## 2026-12-03 idempotent and stale-safe PlanningGroup confirmation

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| Idempotency persistence | Verified focused backend slice | RED: duplicate retry and same-key/different-payload tests failed; GREEN included in 59-test focused planning run | Added additive `PlanningGroupConfirmation` model and migration `0079_planning_group_confirmation.py` with DB uniqueness on `(group, idempotency_key)` |
| Stale preview fingerprint | Verified focused backend slice | RED: stale preview test failed because preview had no fingerprint; GREEN included in 59-test focused planning run | Preview returns `input_fingerprint`; confirmation rejects stale supplied fingerprint with 409 `STALE_PREVIEW` and no persisted plans |
| Focused regression | Verified | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 59 passed | Previous 56-test set plus three idempotency/stale tests |
| Migration/static checks | Verified | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exit 0 with no changes detected; `ruff check ...` and `flake8 --select=F821,F822,F823 ...` exit 0 | A first hand-written migration shape caused a dry-run migration diff; it was corrected before this verified result |

Next dependency: trace and integrate real direct-sale consumption into `PlanningEntitlementService`, then add allotment consumption propagation from confirmed plan rows.

## 2026-12-03 direct-sale entitlement integration

| Batch | Status | Evidence | Notes |
|---|---|---|---|
| Direct-sale source tracing | Verified focused backend slice | Search and source inspection identified `billed_no_boe_qty_bulk_map` and `billed_no_boe_bulk_map` as existing SALE-trade-without-BOE helpers | These helpers are already used by allotment available-licence views |
| Direct-sale entitlement calculation | Verified focused backend slice | RED: direct-sale test failed with zero direct sale; GREEN included in 60-test focused planning run | `PlanningEntitlementService` now subtracts SALE trade quantities/CIF without BOE and warns when stored debited caches include the same direct-sale rows |
| Focused regression | Verified | `cd backend && .venv/bin/python -m pytest apps/license/tests/test_planning_groups.py apps/license/tests/test_planning_group_api.py apps/license/tests/test_planning_group_optimizer_adapter.py apps/license/tests/test_split_planning_optimizer.py apps/license/tests/test_planning_entitlement_service.py -q` exit 0 with 60 passed | Previous 59-test set plus direct-sale entitlement test |
| Migration/static checks | Verified | `cd backend && .venv/bin/python manage.py makemigrations --check --dry-run` exit 0 with no changes detected; targeted `ruff check` and `flake8 --select=F821,F822,F823` exit 0 | No schema change for direct-sale integration |

Next dependency: connect confirmed `LicenseItemPlan` rows from PlanningGroup confirmation into the existing allotment allocation workflow, preserving `planning_group`, `planning_group_item`, canonical item and import-item provenance and preventing allocation beyond confirmed plan capacity.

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

## 2026-12-03 — SYS-OD-001 direct-sale source completeness slice

Status: PARTIALLY IMPLEMENTED, FOCUSED BACKEND VERIFIED.

Implemented explicit planning entitlement direct-sale source status and traceable source refs. Missing source coverage is now reported as `INCOMPLETE` when cached stored availability implies untraced consumption while canonical direct-sale evidence has no source rows. Verified zero is represented separately as `VERIFIED_ZERO`.

Verification: focused RED→GREEN tests passed, related direct-sale/planning/quantity regression passed with 37 tests, Ruff and Flake8 F821/F822/F823 passed, and migration dry-run reported no changes.

Remaining remediation: API/UI exception surfacing outside the planning entitlement facade, duplicate-source exception workspace, stale-cache reconciliation process, and reversal/correction audit coverage remain incomplete.

## 2026-12-03 — Allotment allocation idempotency

Status: PARTIALLY IMPLEMENTED, FOCUSED BACKEND VERIFIED.

Implemented durable idempotency for allotment allocation requests using `AllotmentActionRequest` and migration `allotment/0017`. Identical retries with the same key now return the stored response without double-reserving quantity or CIF. Focused and module-level allotment allocation regressions passed, static checks passed, and migration dry-run reported no changes.

Remaining remediation: idempotency conflict-key tests, concurrent same-key retry tests, cancellation/reversal lifecycle, and full planned/allotted/BOE reconciliation remain incomplete.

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

Status: FOCUSED FRONTEND SLICE VERIFIED. SYSTEM NOT READY.

Implemented the ReconciliationPanel missing-direct-sale-source workspace against the actual backend contract. The tab now validates response rows, preserves Decimal display precision, preserves HSN strings including leading zeroes, distinguishes `INCOMPLETE`, `VERIFIED_ZERO`, and `VERIFIED_SOURCE_ROWS`, avoids fabricating differences when source values are unknown, exposes warnings/reasons/source references, and shows retryable permission/error handling. No fake resolution action or client-only full-dataset filter was added.

Verification:
- RED: `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx` exited 1 with 4 failed and 1 passed.
- GREEN focused: same command exited 0 with 5 passed.
- Related frontend regression: `cd frontend && npm test -- --run src/pages/ReconciliationPanel.smoke.test.tsx src/pages/planning-groups/PlanningGroupWorkspace.test.tsx` exited 0 with 8 passed.
- Backend contract regression: `cd backend && .venv/bin/python -m pytest apps/reconciliation/tests/test_reconciliation.py::MissingDirectSaleSourceQueryTests apps/reconciliation/tests/test_reconciliation.py::SummaryQueryTests -q` exited 0 with 4 passed.
- Typecheck: `cd frontend && npm run typecheck` exited 0.
- ESLint: `cd frontend && npm run lint -- src/pages/ReconciliationPanel.tsx src/pages/ReconciliationPanel.smoke.test.tsx src/pages/reconciliation/MissingDirectSaleSourceTab.tsx src/pages/reconciliation/useReconTabQuery.ts` exited 0 with 20 existing warnings and 0 errors.

Remaining remediation: duplicate-source exception reporting, stale cached balance reconciliation, direct-sale lifecycle coverage, full backend/frontend regression, critical Playwright journeys, independent review closure, and final acceptance remain incomplete.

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

## 2026-12-04 Item Pivot / Mapping / Optimization checkpoint

Status: In progress. Audit/design checkpoint completed without product code changes.

Evidence: `docs/superpowers/specs/2026-12-04-item-pivot-mapping-optimization-audit.md` records current architecture/data flow, gaps, unresolved split-policy questions, phased implementation plan, and independent safe tasks.

Tests: Not run for this checkpoint because no product code was changed and the latest directive restricts this phase to targeted tests.

Next: approve or answer the split-by-percentage and split-by-rate decision register, then begin Phase 1 RED tests for item-centric pivot projection.

## 2026-12-04 Item Pivot canonical projection update

Status: Focused backend slice verified and independent review finding fixed.

Implementation: `project_item_summary()` now keeps canonical Item Name rows separate per normalized SION in reporting identity mode.

Evidence: RED/GREEN canonical-SION test, RED/GREEN unresolved-identity review-fix test, 56-test related pivot/mapping regression, Ruff, Flake8 undefined-name checks and migration dry-run all exited 0.

Remaining: Frontend item-centric workspace, export parity and optimizer policy work.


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
