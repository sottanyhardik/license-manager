# Phase 0 repository baseline

Initial branch `feature/v5`, HEAD `c13ca3c0634ad6206f7b8b899fcc36d0970bca87`.
Origin points to `sottanyhardik/license-manager`. Initial status contained 155 modified,
3 deleted and 100 untracked paths, with an empty index. The existing changes included
licence mapping, allocation, planning, reporting, migrations and deployment work. HEAD
advanced concurrently to `fa883c987e075b7f81bdb1ee3851ddc9c82c47d9` through the existing
mapping work. Baseline tests used the working tree during that transition.

## Architecture inventory

- React 19.2, TypeScript 5.9.3, Tailwind 4.3.1 and Rolldown-Vite 7.2.2. Routes in
  `frontend/src/routes/AppRoutes.tsx` call Django through `frontend/src/api/axios.js`.
  TanStack Query and Table support client fetching and table state.
- Django 6.0.4, DRF 3.17.1, SimpleJWT 5.5.1, psycopg 3.3.3, Celery 5.6.3 and Redis client
  7.4.0. The backend CI uses Python 3.14, PostgreSQL 16 and Redis 7.
- `backend/lmanagement/urls.py` wires accounts, core, licence, BOE, allotment, trade,
  reconciliation, tasks and accounting. Licence URLs fan out to plan, balance, ledger,
  import and report views. Accounting URLs cover entity books, posting, invoicing,
  payments, banking, reconciliation and accounting reports.
- `master-data-service/` is a separate Django service. `mds-client/` holds its Python
  client. CI covers both in separate jobs.
- The code index records 362 dependents of the licence models package, 316 of core
  models, and 96 of the licence balance calculator. These counts describe coupling.
  See the [existing architecture](../02-architecture.md) and
  [calculation ownership](../architecture/CALCULATION_OWNERSHIP.md) for service boundaries.
- Existing specialist roles, TDD and debugging skills, review commands, orchestration,
  database safeguards and checkpoints are catalogued under `.claude/` and `docs/claude/`.

## Baseline and confirmed defects

| Check | Observed result |
| --- | --- |
| Frontend lint | Exit 0, zero errors and 20 warnings. The historical ad-hoc browser helper is outside the frontend lint directory. |
| Frontend typecheck and build | Both passed. Vite reported 539 ms in this local build. The ExcelJS chunk was 942.99 kB raw and 272.75 kB gzip. These are build results, with page-load performance still unmeasured. |
| Backend system check and migration check | Both passed. |
| Backend canonical pytest | Exit 1, 246 total, 245 passed, one failed. All three historical ICEGATE CSV cases passed. The architecture ratchet rejected a private cross-app import of `condition_pool._parse_pct` by allotment. |
| Backend flake8 | Passed. |
| Backend Ruff | Exit 1, four F401 findings. Scoped unused import removals brought the full backend Ruff check to exit 0. |
| POSIX gate | `dash -n scripts/dev/quality-gate.sh` reproduced a syntax error, exit 2. Replacing Bash arrays with direct Ruff invocations brought Dash and ShellCheck to exit 0. |
| Clean CI SPA template | A Django filesystem loader probe masking the generated Vite entry reproduced `TemplateDoesNotExist`, exit 1. Existing local builds can hide this CI failure. The workflow now passes the real frontend build to the backend job. Hosted transfer remains unverified. |

CI currently covers frontend lint, typecheck, unit tests and build, backend migration state,
two pytest suites, flake8 and Ruff, MDS migrations/tests, and MDS client tests. Formatting,
dependency security checks and critical Playwright workflows are absent from this workflow.
The backend baseline exported `SECRET_KEY` while backend settings read `DJANGO_SECRET_KEY`.
Commit `328729e0` corrected the backend workflow and local gate. The settings probe
with the old variable exited 1 and the same probe with the corrected variable exited 0.
MDS uses `SECRET_KEY`.

The hosted backend job now waits for the frontend job to produce the SPA artifact.
A frontend failure therefore prevents hosted backend results from being generated in that
run. The local gate continues independent checks where the required tools are available.

## Additional local verification

- `cd frontend && npm test -- --reporter=dot` exited 0. It passed all 1,128 tests in
  159 files, with zero failures and zero skips. Output included React act, JSDOM CORS
  and Radix dialog accessibility warnings. Warning occurrences were not tallied.
- In the backend virtual environment with an isolated local test database,
  `python -m pytest -o addopts='' --import-mode=importlib -p no:cacheprovider -q tests/test_url_routing.py apps/license/tests/test_cross_surface_surfaces_de.py apps/license/tests/test_item_cap_characterisation_ws0.py`
  exited 0. All 31 tests passed in 21.60 seconds, with no reported warnings.
- `ruff check backend` exited 0 after commit `39c11229c2ea395bd82e7313ff9722adab48595c`.
- Commit `cfa6447ea780fbf03a6bf3f0e055ef6060e7584b` covers the portable gate and CI
  artifact handoff. `dash -n scripts/dev/quality-gate.sh`, ShellCheck, and scoped
  `git diff --check` exited 0. An independent reviewer also matched the workflow
  artifact names and paths and checked Django template lookup at that destination.

## 2026-12-02 local gate refresh

Branch `feature/v5`, HEAD `7cadaf38`. The working tree was already dirty before this
refresh: `.DS_Store`, these engineering docs, `SUPERPOWERS_INTEGRATION.md`,
`frontend/e2e/license-overview.accessibility.spec.ts`, and the untracked owner decision
register. No code was changed before the gate.

Command:

```bash
sh scripts/dev/quality-gate.sh all
```

Exit status: 1.

| Check | Result |
| --- | --- |
| Frontend lint | Passed. ESLint reported 20 warnings and zero errors. |
| Frontend typecheck | Passed. |
| Frontend unit tests | Passed, 159 files and 1,129 tests. |
| Frontend build | Passed. Largest raw chunks included `exceljs.min` 942.99 kB, `app-shell` 369.56 kB and `MasterList` 359.51 kB. |
| Backend `manage.py check` | Passed. |
| Backend migration check | Passed, no changes detected. |
| Backend root pytest | Failed, 246 total, 245 passed and 1 failed. Historical ICEGATE CSV fixture cases passed. |
| Backend flake8 | Passed. |
| Backend Ruff | Passed. |
| Backend app-level pytest | Failed, 4,437 total, 4,418 passed, 18 failed and 1 xfailed. |
| MDS migration check | Passed. |
| MDS pytest | Passed, 26 tests. |
| mds-client tests | Passed, 34 tests. |

Confirmed backend root-suite failure:

- `tests/architecture/test_architecture.py::test_no_new_cross_app_private_imports`
  rejects `('allotment', 'apps.license.services.condition_pool', '_parse_pct')`.
  This matches V5-02B and remains approval-scoped because it touches the condition
  parser interface used by allocation.

Confirmed app-level failures:

- `apps/license/tests/test_bl_ledger_03_cif_attribution.py` has four CIF attribution
  failures for positive item scoping, zero-item fallback and percent-pool separation.
- `apps/license/tests/test_central_mapping_workspace.py::MappingWorkspaceTests::test_pending_exact_propagation_future_matching_and_unchanged_retry`.
- `apps/license/tests/test_inventory_balance_report.py::test_json_response_matches_envelope_shape`.
- `apps/license/tests/test_item_pivot_split_target_reconciliation.py::SplitTargetReconciliationTests::test_split_plan_without_an_item_name_never_takes_rows_mapped_to_another_target`.
- `apps/license/tests/test_licence_workspace_query_budget.py::ListEndpointBudgets::test_boe_list_budget`.
- `apps/license/tests/test_licence_workspace_query_budget.py::ListEndpointBudgets::test_boe_list_default_filter_budget`.
- `apps/license/tests/test_license_overview_summary_view.py::LicenseOverviewSummaryViewTests::test_returns_header_fields_and_summary_cards`.
- `apps/license/tests/test_sat_dec50_item_cif_adjustment.py::Dec50AutomaticAuditTests::test_new_boe_row_records_transfer_once_per_transaction`.
- `apps/license/tests/test_signals.py::TestLicenseSignalHelpers::test_update_all_import_items_available_value_updates_open_percent_and_marker_items`.
- `apps/license/tests/test_sion_planning_rules.py::test_mixed_legacy_and_strategy_rules_share_one_available_quantity_waterfall`.
- `apps/license/tests/test_stored_available_quantity_hidden.py` has five stored available quantity failures around hidden BOEs and quantity flooring.

Initial failure clustering suggests live versus stored item balance recalculation,
hidden BOE exclusion, DEC-50 audit dispatch coalescing, query budgets and mapping
propagation need focused triage. These affect protected DFIA and financial behavior,
so fixes require characterization evidence and scoped regression tests before code
changes.


## 2026-12-02 Phase 2 safe repair checkpoint: BOE list query budget

Branch `feature/v5`, HEAD `7cadaf38` before the repair. The working tree already had
pre-existing dirty files listed in the gate refresh above. The implementation changed
`backend/apps/bill_of_entry/api/serializers.py` only.

Root cause: the BOE list serializer rendered `authoritative_available_cif` by calling the
single-row `effective_source_row_cif_available` path for every nested BOE row. That path
resolved licence balance and item-balance helpers per row, exceeding the list query-budget
contract.

Change: the BOE serializer now prepares `authoritative_available_cif_by_source` once for
the serialized documents on read requests. Nested rows read from that context map and keep
the original single-row selector as the fallback. Validation and write paths continue using
the existing single-row guard.

Verification:

| Command | Exit | Result |
| --- | --- | --- |
| `python3 -m py_compile backend/apps/bill_of_entry/api/serializers.py` | 0 | Syntax check passed. |
| `cd backend && TESTING=true DJANGO_SETTINGS_MODULE=lmanagement.settings DJANGO_SECRET_KEY=ci-not-a-secret-key-for-tests-only ../backend/.venv/bin/python -m pytest apps/license/tests/test_licence_workspace_query_budget.py::ListEndpointBudgets::test_boe_list_budget apps/license/tests/test_licence_workspace_query_budget.py::ListEndpointBudgets::test_boe_list_default_filter_budget -vv -p no:cacheprovider` | 0 | 2 passed in 1,072.10 seconds. |
| `cd backend && TESTING=true DJANGO_SETTINGS_MODULE=lmanagement.settings DJANGO_SECRET_KEY=ci-not-a-secret-key-for-tests-only ../backend/.venv/bin/python -m pytest apps/bill_of_entry/tests/test_boe_api_contract.py -q -p no:cacheprovider` | 0 | 31 passed in 266.33 seconds. |

Remaining unverified area: the full `scripts/dev/quality-gate.sh all` suite was not rerun
after this focused repair because the previous full gate took the baseline and still has
unrelated protected-domain failures recorded above.


## 2026-12-02 triage checkpoint: Inventory Balance stored quantity conflict

Command:

```bash
cd backend && TESTING=true DJANGO_SETTINGS_MODULE=lmanagement.settings DJANGO_SECRET_KEY=ci-not-a-secret-key-for-tests-only ../backend/.venv/bin/python -m pytest apps/license/tests/test_inventory_balance_report.py::test_json_response_matches_envelope_shape -vv -p no:cacheprovider
```

Exit status: 1. One test was collected and failed.

Failure: `available_quantity` was 1000.0 while the contract expected 700.0. The report
aggregates the persisted `LicenseImportItemsModel.available_quantity`; the fixture refreshes
after the post-save recalculation and therefore observes the recalculated stored value.
This overlaps the stored available-quantity owner-decision conflict. No implementation
change was made for this failure.


## 2026-12-02 Phase 2 safe repair checkpoint: License Overview snapshot query budget

Branch `feature/v5`, HEAD `7cadaf38` before the repair. Implementation files changed:
`backend/apps/license/services/balance_calculator.py`,
`backend/apps/license/services/balance_snapshot.py`, and
`backend/apps/license/tests/test_license_overview_summary_view.py`.

Root cause: `balance_snapshot.get_snapshot_bulk()` already computed purchase-credit and
opening-balance maps, then called `LicenseBalanceCalculator.calculate_financial_balance_for_licenses()`
which recomputed purchase credit. The snapshot also issued a separate sale-debit aggregate
after the financial helper had already computed the same map for the financial balance.

Change: `calculate_financial_balance_for_licenses()` now accepts an optional precomputed
`purchase_credit_map`. The snapshot passes its existing purchase-credit map and reads the
sale-debit map from the helper's existing `components` output. The overview query-budget
test now enforces the existing 48-query ceiling with `<= 48`, because the optimized path may
execute 47 queries when suite setup has already warmed unrelated setup state.

Verification:

| Command | Exit | Result |
| --- | --- | --- |
| `python3 -m py_compile backend/apps/license/services/balance_calculator.py backend/apps/license/services/balance_snapshot.py` | 0 | Syntax check passed. |
| `python3 -m py_compile backend/apps/license/tests/test_license_overview_summary_view.py` | 0 | Syntax check passed. |
| `cd backend && TESTING=true DJANGO_SETTINGS_MODULE=lmanagement.settings DJANGO_SECRET_KEY=ci-not-a-secret-key-for-tests-only ../backend/.venv/bin/python -m pytest apps/license/tests/test_license_overview_summary_view.py::LicenseOverviewSummaryViewTests::test_returns_header_fields_and_summary_cards -vv -p no:cacheprovider` | 0 | 1 passed in 30.26 seconds. |
| `cd backend && TESTING=true DJANGO_SETTINGS_MODULE=lmanagement.settings DJANGO_SECRET_KEY=ci-not-a-secret-key-for-tests-only ../backend/.venv/bin/python -m pytest apps/license/tests/test_license_overview_summary_view.py apps/license/tests/test_cross_surface_engine_da_df.py -q -p no:cacheprovider` | 0 | 17 passed in 38.10 seconds. |

Remaining unverified area: the full quality gate was not rerun after this focused repair.
The Phase 0 baseline still contains unrelated protected-domain failures.
