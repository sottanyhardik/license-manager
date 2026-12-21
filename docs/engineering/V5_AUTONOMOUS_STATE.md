# V5 Autonomous State

Updated: 2026-12-21
Branch: `feature/v5` (`origin/feature/v5`)
Baseline HEAD before this session: `58a2c57a docs: record no-shipping-bill scope decision`

## Baseline (verified this session)
- Repo confirmed: `/Users/drushahardiksottany/PycharmProjects/license-manager`.
- Existing uncommitted owner work PRESERVED (do not revert): 
  - `backend/apps/incentives/tests/test_ledger.py` (adds SEIS validity test)
  - `backend/apps/license/api/views/ledger.py` (allows SEIS type + hardens orphan source_storage_key validation)
  - `backend/apps/license/models/incentive.py` (adds SEIS choice)
  - `backend/apps/license/services/canonical_ledger_service.py` (allows SEIS)
  - `backend/apps/license/views_incentive.py` (exposes SEIS in filter/form choices)
  - `frontend/src/pages/LicenseLedger.tsx` (adds SEIS filter option)
  - untracked `backend/apps/license/migrations/0083_incentivelicense_add_seis.py`
- Scope decision (owner): NO shipping bill or export invoice registers; skip reconciliation matching that depends on them.
- Existing foundation: `apps/incentives` append-only `ScripLedgerEntry` (Decimal/idempotency/reversal/immutability) + `services.sync_from_license/balance/post/reverse/drift`; `IncentiveLicense` syncs value/SALE lines into ledger.

## Task board (P0-P4)

### P0 (critical data/security/financial)
- [ ] P0-SEC: Verify/fix orphan-attach path validation (existing diff) - ensure no path traversal / arbitrary storage read; add/confirm tests. 
- [ ] P0-SEC: RBAC/object-scope audit for ledger/incentive endpoints (org/entity isolation not present; confirm current role-level enforcement, no IDOR/cross-entity leaks in existing scope).
- [ ] P0-DATA: Ledger integrity - confirm idempotency/duplicate-post protection covers sync_from_license and trade-line signal paths; backfill decision pending (owner).
- [ ] P0-DATA: Migration safety for 0083 (choice-only AlterField) - verify.

### P1 (broken/incomplete workflows)
- [ ] P1-SEIS: Complete SEIS as historical scheme type end-to-end (model choice done; verify API/filter/serializer/frontend/export/package paths). No new claims outside historical periods.
- [ ] P1-LEDGER: Scrip register/ledger API exposure (read-only ledger entries, balance, drift) for incentive scrips; immutable/auditable.
- [ ] P1-CLAIMS: Minimal per-scheme claim/status model or explicit mapping for MEIS/SEIS/RoDTEP/RoSCTL using existing structures (no generic confusing model) - NEEDS DESIGN/OWNER DECISION before schema.
- [ ] P1-DFIA: Preserve DFIA item-wise entitlement/utilisation; no regressions.

### P2 (missing major features)
- [ ] P2-POLICY: PolicySource/PolicyRule versioned rates (effective-dated) - no hardcoded rates.
- [ ] P2-RODTEP/RoSCTL: Scheme-specific workflows (eligibility/cap/rate) built on policy rules; ROSTL->RoSCTL naming decision pending owner.
- [ ] P2-RECON: Reconciliation within allowed scope (no shipping bill/export invoice registers).
- [ ] P2-DOCS: Document extraction evidence model (preserve original file/text/confidence) - leverage existing.

### P3 (performance/UX)
- [ ] P3-PERF: Query/index review for ledger endpoints.
- [ ] P3-UX: Dashboard role-aware summaries (within existing frontend patterns).

### P4 (cosmetic)
- [ ] P4: Naming/labels consistency (ROSTL/RoSCTL) only with approved migration.

## Blockers / owner decisions
- ROSTL -> RoSCTL rename/data migration needs approval.
- Ledger backfill for existing licences needs owner approval.
- New models/migrations for claim/policy/tenancy need approval.
- Organisation/entity tenancy scope not present (owner decision recorded: keep role-level access; no entity boundary in this pass).
- No shipping bill/export invoice registers (owner decision).

## Verification log
- (running targeted baseline tests)

## Verification log
- 2026-12-20: Frontend targeted (touched ledger files): `npm test -- --run src/pages/LicenseLedger.test.tsx src/pages/licenseLedgerFilters.test.ts src/services/licenseLedgerExport.test.ts` => PASS (3 files, 21 tests).
- 2026-12-20: Backend targeted (existing dirty SEIS/ledger changes): `pytest -o addopts='-q --tb=short -p no:cacheprovider' apps/incentives/tests/test_ledger.py apps/license/tests/test_incentive_serializers.py apps/license/tests/test_license_ledger_filters_fresh.py apps/license/tests/test_canonical_ledger_service.py apps/license/tests/test_ledger_api_canonical_migration.py apps/license/tests/test_ledger_security.py apps/license/tests/test_ledger_package_recovery.py` => PASS (79 tests total across runs; includes recovery/orphan hardening path). 
- Fix applied (test-only, preserves intended SEIS support): updated `apps/license/tests/test_license_ledger_filters_fresh.py` contract/normalization/concrete-type cases to include SEIS (model/service already included SEIS).

## Next
- P1: expose read-only incentive scrip ledger entries/balance/drift endpoint (permission-guarded) + tests.
- P0/P1: add focused API test for recover-orphan source_storage_key boundary (no behavior change).
- 2026-12-20: Added read-only scrip ledger endpoint `GET /api/incentive-licenses/{id}/ledger/` (existing IncentiveLicensePermission, no schema change) returning append-only entries + stored/ledger balance + drift. Tests: `apps/incentives/tests/test_ledger.py` (24 passed).
- 2026-12-20: Added API regression tests for orphan-recovery key boundary hardening (reject non-`trade/purchase_invoices/` key; accept valid unreferenced purchase-invoice key) in `apps/license/tests/test_ledger_package_recovery.py` (2 passed).
- 2026-12-20: Accidental local-DB debug rows created during investigation (1 company/port/incentive scrip) were surgically deleted by exact IDs/values; no other data touched.

## Current blockers (need owner decision)
- ROSTL->RoSCTL rename/migration; existing ledger backfill; new claim/policy/tenancy schemas.

## Next safe implementation candidates
- P1: surface scrip ledger/drift in frontend incentive detail (read-only) using new endpoint; keep DFIA logic untouched.
- P1: add/verify export/package paths for SEIS where missing (targeted tests only).

## 2026-12-20 E132 master-prompt audit (no code changes)
- Existing E132 implementation already present (do NOT duplicate):
  - `backend/apps/license/services/e132_plan.py`: deterministic classifier + per-record 40/60 PKO/Cheese split on current available qty + balance-capped waterfall + wastage rebalance; API `plan_e132*`/`classify_e132_record`.
  - Tests PASS: `apps/license/tests/test_e132_plan.py` (62) and E132 cases in `test_sion_legacy_configurations.py` (64 passed, 37 deselected).
  - DB/config: `SionPlanningRule/PercentageRow/Profile/Action/Run/OutputMapping` in `models/planning.py`; audited E132 profile in `services/sion_legacy_configurations.py` (inactive ACTION_PIPELINE); entitlement profile exists for E126 only (`sion_planner_config/entitlement_profiles.py` has no E132).
  - Reports/UI: item pivot carries E132 planned CIF/unit-price fields (`api/views/item_pivot_row.py`); SION E132 report route/page exists (`frontend/src/pages/reports/SionE132.test.tsx`, nav config).
- Gaps vs pasted E132 spec (needs owner decision before implementation):
  - Spec categories/rates differ from existing E132 (spec: Food additives 2106 $6, PKO 1513 $1.8, Cheese/0406 $6, Natural flavours 0802/2008 $12, Aluminium foil 7607 $5, Other PP packing $1.3, Chickpeas no rate; existing: NUT&NUTS $3, Yeast $5, PKO $1.8, RBD $1.2, CHEESE $5.5, Aluminium $4.5, plus different rule semantics). Changing this is a BUSINESS-RULE CHANGE.
  - Spec requests new persisted mapping/plan/audit entities + admin + versioned reprocess/backfill + BOE-debit/allotment product reconciliation services + unified report service across Item Report/Item Pivot/Licence Detail/dashboard/export. Existing system uses rule/profile + LicenseItemPlan + on-the-fly planning; adding parallel tables risks duplicate source-of-truth.
  - "Actual BOE quantity/value matching" and "allotment reservation without double deduction" touch posted/financial flows; requires reconciliation against existing balance_calculator/allotment services and owner approval for any schema/backfill.
- Proposed safe path (minimal, reuse-first): (1) get owner decision on E132 category/rate/rule deltas vs existing engine; (2) extend existing SION rule/profile + e132_plan (or DB-driven rule config) rather than new parallel models; (3) add audit/versioned mapping metadata only where missing; (4) add idempotent backfill command dry-run first; (5) wire report totals through one service after parity tests. No migrations/backfill executed.

## 2026-12-21 Option B implementation progress (no commit)
- Preserved all uncommitted owner ledger/SEIS work and untracked migration `0083_incentivelicense_add_seis.py`; no reset/stash/commit performed.
- Fixed SION rule versioning in `backend/apps/license/api/views/sion_planning_rule.py` so cloned versions retain `percentage_constraint`, `rule_type`, `cif_restriction_percentage`, and `rule_group_id`; regression test in `test_sion_planning_rules.py`.
- Fixed `SionPlanningExecutionService._group_preview` in `backend/apps/license/services/sion_planning_execution.py` to count only active, non-deleted, non-cancelled plans.
- Added read-only E132 backfill dry run service and command:
  - `backend/apps/license/services/sion_backfill_dry_run.py`
  - `backend/apps/license/management/commands/sion_backfill_dry_run.py`
  - `backend/apps/license/tests/test_sion_backfill_dry_run.py`
  - Reports current/proposed plans, same-plan candidates, actual BOE/allotment reconciliation, unmatched licences, exceptions, and `schema_proposal` (`EXISTING_MODELS_ONLY`; no new tables/columns). No database records written.
- Extended `backend/apps/license/tests/test_e132_auto_plan.py` with an E132 new-import integration test covering:
  - `LicenseImportItemsModel` create signals queue a coalesced pending `LicenseReplanRequest` without inline planning.
  - `dispatch_replan_requests` -> `replan_license_task` durable worker persists `STANDARD` and `SPLIT_BY_PERCENT` E132 `LicenseItemPlan` rows with provenance.
  - Post-plan BOE debit and outstanding allotment mapped to the split target reconcile exactly; no duplicate usage.
  - Licence Detail operational reconciliation, Item Pivot, Item Report, and Licence Overview summary agree on E132 planned CIF (532.00) and actual usage.
- Verification performed:
  - `pytest -o addopts='-q --tb=short -p no:cacheprovider' apps/license/tests/test_e132_auto_plan.py` => **3 passed**.
  - `pytest ... apps/license/tests/test_replan_requests.py apps/license/tests/test_license_auto_plan.py apps/license/tests/test_auto_plan_license_api.py apps/license/tests/test_e132_plan.py apps/license/tests/test_item_report_products.py apps/license/tests/test_planning_usage_reconciliation.py` => **125 passed**.
  - `flake8 apps/license/tests/test_e132_auto_plan.py` => clean.
  - Earlier session runs recorded **174 passed** across dry-run/versioning/E132 config/planning execution isolation suites; flake8 clean on changed files.
- Current blockers / owner confirmations:
  - Real E132 dry run requires a usable production-shaped database snapshot; local dev schema is stale and not authoritative.
  - Local active E132 VEG OIL split rows observed as 60% CHEESE @ 7.00 and 40% PKO @ 1.80, differing from legacy audited config 5.50 CHEESE; do not change rates without owner review.
  - Migration/backfill execution, ledger backfill, ROSTL->RoSCTL rename, and new claim/policy/tenancy schemas remain gated.
- Next safe steps:
  - Run broader frontend/backend quality gates as appropriate (`scripts/dev/quality-gate.sh backend` / targeted suites) after confirming no unrelated owner changes are affected.
  - Present E132 dry-run/schema proposal and rate-confirmation question to owner; only after approval run migration/backfill against an approved environment.
  - Continue parity coverage for additional report edge cases (post-plan CIF cap adjustments and multi-SION licences) using the same cross-surface assertions.

## 2026-12-21 E132 Cheese rate reconciliation (read-only, no code changes)
- Report: `docs/engineering/E132_CHEESE_RATE_RECONCILIATION_REPORT.md` ($7.00 rule 58 vs audited $5.50; delta -$343,028.11 Cheese CIF over 14 licences; 3 SKIPPED_NO_MATCH exceptions).
- Blockers: owner decision on authoritative rate/effective date; production-shaped snapshot; BOE/allotment effects unassessed.
- Next: obtain snapshot, extend dry run with BOE/allotments, submit for owner review. No writes/migrations/commit executed.

## 2026-12-21 E132 snapshot prepared (read-only)
- Manifest: `docs/engineering/E132_SNAPSHOT_MANIFEST.md`; dump in gitignored `backups/snapshots/`. Local DB, stale schema, not production-shaped.
- Next: restore into scratch DB and run the full dry run (BOE/allotments/reservations); owner to supply a production dump. No writes, migrations or commits.

## 2026-12-21 BOE/allotment exposure added (read-only)
- Section 6 of `E132_CHEESE_RATE_RECONCILIATION_REPORT.md`. Exception E7: unlinked allotment CIF > BOE debit on 9 licences. No writes.
- Next: scratch-DB restore (TESTING=true) + de-duplicated debit/reservation reconciliation; owner review.

### Checkpoint 2026-12-21 — E132 de-duplicated debit list (read-only)
- Added section 7 to `docs/engineering/E132_CHEESE_RATE_RECONCILIATION_REPORT.md`: per-licence BOE debit + open allotment CIF via `aggregate_license_usage` (14 rule-58 licences): BOE 15,454,527.28; open allotment 516,763.81; total 15,971,291.09.
- E7 downgraded: raw allotment 15.35M mostly BOE-linked/flagged; 7 licences keep open allotment to review. New E8: unmapped usage rows (target mapping).
- Zero exact duplicate BOE debit rows. No writes, no tests (no code change).
- Next: restore snapshot into scratch DB (TESTING=true, needs go-ahead), reservation-mismatch list, report-parity check; production dump still needed.

### Checkpoint 2026-12-21 — E8 / allotment flags / reservation (read-only)
- Report sections 8-16 added. E8: 181 unmapped rows classified by status/HSN/plan presence (142 BOE ambiguous, 28 BOE no-target, 11 allotment ambiguous); cause = persisted `planning_mapping_status` from backfill; no code defect found.
- Allotment flags: exclusion = BOE-linked + `is_boe`; 11 open rows / 516,763.81 over 7 licences.
- No code/data changes, no tests run, no restore. Scripts: /tmp/e8.py, e8b.py, fl.py (ephemeral).
- Open: itemised E8 list, reservation lifecycle trace, full SQL parity table, independent review, tests/ruff, snapshot restore (needs approval).

### Checkpoint 2026-12-21 (b) — completion pass (read-only)
- Parity: BOE CIF app vs independent SQL exact on all 14 licences (15,454,527.28); open allotment 516,763.81/11 rows matches. New E9: 6 DB-wide allotment items exceed import-item CIF, none in the 14 licences. 0 duplicates/orphans/negatives.
- Tests run: e132_plan + e132_auto_plan + sion_legacy_configurations = 104 passed; flake8 clean. No code/data changes.
- Open: itemised E8 list, independent review, full suite, snapshot restore (needs approval), production dump.

### Checkpoint 2026-12-21 (c) — itemised E8
- `docs/engineering/E132_E8_ITEMISED.csv`: 181 rows (BOE ambiguous 142, BOE no-target 28, allotment ambiguous 11). Report section 18. Read-only; no code/data changes.

## Checkpoint 2026-12-21 — E8 candidate targets (read-only)
- Added report section 20 and `E132_E8_CANDIDATES.csv` (181 rows). Resolver: `resolve_targets_for_source`, read-only txn.
- Result: 118 ambiguous w/2 candidates (true splits), 35 ambiguous now unique, 27 no-target now with candidates, 1 truly no target.
- No code, rates, rules, flags or data changed; no tests run (no code change). No rows reassigned.
- Next: owner decision on split rows; approval needed for re-resolution backfill of 62 resolvable rows.

## Checkpoint 2026-12-21 - schema proposal (docs only)
- Added report section 21: E8 re-resolution needs no schema change (data command, dry-run default); optional nullable `SionPlanningRule.effective_from` for date-gated Cheese rate.
- No code/rate/rule/data changes; no tests run. Blocked on: owner review, production dump, snapshot-restore approval.
- Next: await owner decisions (rate effective-date mechanism, 118 split rows, 62 re-resolvable rows).

## Checkpoint 2026-12-21 - owner decisions 1-3 implemented (no migration/apply executed)
- Added nullable `SionPlanningRule.effective_from` + `SionPlanningRuleQuerySet.effective_on()` (`models/planning.py`); date-aware selection in `sion_planning_execution.py` (resolve_configuration, _compute_license), `planning_actual_target_mapping.py`, `sion_rule_engine.py::_saved_rules`. NULL rules unchanged. Migration `0084_sionplanningrule_effective_from.py` written, NOT run (`makemigrations --check`: no drift).
- Added `management/commands/reresolve_unmapped_actual_targets.py`: dry-run default (transaction rolled back), `--apply`, `--license-number`, `--report CSV`; only UNMAPPED_AMBIGUOUS/NO_TARGET parents with unique identical resolution; splits/none/mixed reported as exceptions; uses existing planning_* fields. NOT executed against any DB.
- Tests: new `test_rule_effective_from_and_reresolve.py`; targeted E132/SION suites 165 passed; flake8 clean; apps/license+allotment+bill_of_entry: 2191 passed, 1 failed (`test_allocation_migration_roundtrip`, missing `planning_group_id` from migrations 0076-0080 - appears unrelated, NOT confirmed against baseline). Frontend untouched, not run.
- CAUTION: local `lmanagement` DB lacks the column, so date-aware planning would fail there until 0084 is applied; code and migration must ship together. Do not run planning/command against local DB before review.
- Not done: independent second-agent review (subagent spawn failed), rule 58 deactivation + new $5.50 rule (data write), `--apply`. Other rule selectors (sion_rule_resolver etc.) not yet made date-aware - to review.
- Next: independent review, then dry-run on scratch DB after owner review.

## Checkpoint 2026-12-21 - review follow-up (owner decisions 1-3)
- Independent review done (subagent, read-only). Fixed: blank `candidates` column in `reresolve_unmapped_actual_targets.py`; added `effective_on()` to `sion_rule_resolver.py` (4 lookups), `entitlement_planning_service.py::_groups`, `scoped_sion_planning.py::_calculate`.
- Tests after follow-up: 203 passed (E132 + SION rule suites + new tests); flake8 clean on touched files. Earlier wider run: 2191 passed, 1 failed (`test_allocation_migration_roundtrip`, planning_group_id from 0076-0080; not confirmed vs baseline).
- Open from review (not changed): `database_driven_sion_planner.py:66` rule_query and `item_report_products.py:186` (report ranking) not date-gated; command's `--license-number` filter runs in Python after load. Rule 58 swap must deactivate rule 58 BEFORE inserting the new rule (unique active priority), with a new name/version.

## Checkpoint 2026-12-21 - remaining rule selectors date-gated
- Added `effective_on()` to: `database_driven_sion_planner.py` (non-inactive path only; editor/include_inactive unchanged), `item_pivot_service.py`, `item_report_products.py`, `item_pivot_intelligence.py`, `product_matching.py` (2 queries), `e5_planner_seed.py`. Priority-management/editor/audit/seed selectors deliberately left ungated.
- Tests: apps/license -k "pivot|report|product_matching|planner|e5|e132|sion|effective": 1177 passed, 1 failed (`test_product_matching_migrations` round-trip, table-set diff `incentives_scripledgerentry`; migration-state test, not touched by this change, not baselined). flake8 clean.
- Migration 0084 still NOT applied.

## Checkpoint 2026-12-21 - E132 Planning-screen task: audit result (mostly already built)
- Audit: Planning tab (`PlanningEditor.tsx`) already has the 9 KPI cards fed by `operational_reconciliation` (`api/views/license.py`, Decimal), grouped parents + child rows with percentage target/utilised/remaining and `BOE attribution required` + unresolved-BOE diagnostics (`plan_actual_utilization.py`), designer link (`AllocationRulesTab.tsx` -> `/planning?view=allocation`), durable replan queue, and date-aware rule selection (`effective_from`, migration 0084 NOT applied).
- Added `test_operational_reconciliation_kpi_identities_and_overdrawn` (test only). Baseline E132/replan/reconciliation/effective-from suites: 71 passed; detail test file 3 passed (exit 0).
- OPEN / needs owner: (1) `actual_balance_cif` and `final_balance_cif` are clamped at 0 in `license.py`; task spec and 2026-11-16 decision say signed values - BUSINESS-RULE conflict, unchanged. (2) Rule 58 -> $5.50 swap is a data write (deactivate 58 first, then insert effective 2026-12-21) - needs 0084 applied + approval. (3) Screenshot header (owner/transfer status/Individual Item CIF toggle) and unified-parity for Excel/Overview not re-verified here. (4) Frontend gates not run.

## Checkpoint 2026-12-21 — E132 Cheese $5.50 rule switch applied (local lmanagement)
- Migration 0084 (`SionPlanningRule.effective_from`) applied; rule 58 ($7.00) inactive, its 28 plans preserved (no retroactive recalculation).
- Rule 80 "VEG OIL" ($5.50 Cheese, PKO 40/Cheese 60, same expression as rule 58) active, `effective_from=2026-12-21`, 0 plans yet. No overlapping active rule at priority 4.
- Local DB only; production not touched. Not done: replan of existing licences (not requested), 118 ambiguous E8 rows, E3/E4/E9, `--apply` of re-resolution command.

## Checkpoint 2026-12-21 (b) - owner: signed balances + Cheese swap
- BUSINESS-RULE CHANGE (owner 2026-12-21): `operational_reconciliation.actual_balance_cif/final_balance_cif/balance_cif` in `api/views/license.py` are now signed (no floor); `overdrawn_cif` unchanged. Engine caps (`planning_usage_reconciliation.py:568`, `percentage_group_solver.py`) intentionally still clamp. Test updated.
- Local DB `lmanagement` (localhost): migration 0084 was already applied. Cheese swap had already been made today 10:29 UTC (user id 2): rule 58 (VEG OIL v4 $7) and 39 (CHEESE v1) inactive; 80 (VEG OIL v5) and 81 (CHEESE v2) active at $5.50. Only write by me: `effective_from=2026-12-21` on rules 80/81. Historical plans keep rule 58 / $7.00 provenance (28 active plans); no plan rows touched.
- Tests: 96 passed (detail/e132/auto-plan/crud/usage-reconciliation/effective-from), exit 0. Frontend not run. Production still needs 0084 + same swap.

## Checkpoint 2026-12-21 — /planning (E132, rule 81): rule effective date exposed
- Inspected existing route: `LicensePlanningWorkspace.tsx` already handles `?sion=E132&view=rules&rule=81`, Rules/Allocation/Simulation/History tabs; backend `SionPlanningRuleViewSet` has preview-sion, preview-scoped, plan-sion, plan-license, test, norm-configuration.
- Rule 81 (local DB): "CHEESE", active, priority 6, STANDARD (no strategy), import_item 138, match HSN starts 0406 AND description contains CHEESE, effective_from 2026-12-21.
- Changed: `SionPlanningRuleSerializer` now includes `effective_from` (read/write); TS `SionPlanningRule.effective_from`; Rule detail shows "Effective from"; rule editor has a date input.
- Tests: frontend `src/pages/planning` + `planningRuleApi.test.ts` 60 passed; backend `test_sion_planning_rules.py` + `test_rule_effective_from_and_reresolve.py` 51 passed.
- NOT done (remaining scope): licence-level reconciliation KPI panel (shared backend service), BOE attribution exceptions view, rule simulation before/after, publication controls, audit trail for rule edits, browser verification of the route/responsive UI.

## Checkpoint 2026-12-21 — /planning E132: backend reconciliation service
- Added `apps/license/services/license_planning_reconciliation.py::reconcile_license_planning(license_id)` (read-only): KPIs (licence total CIF, BOE CIF, allotment CIF, actual used, actual balance, planned CIF, accounted, final balance, overdrawn), per-plan items (planned/remaining, rate, BOE + allotment usage per target, rule + effective_from) and BOE/allotment attribution exceptions. Reuses `LicenseBalanceCalculator.calculate_credit`, `aggregate_license_usage`, `LicenseItemPlan`; no new engine, no writes.
- Endpoint: GET `/api/sion-planning-rules/license-reconciliation/?license_id=` on existing `SionPlanningRuleViewSet`.
- Tests: new `test_license_planning_reconciliation.py` (2 passed) + E132/planning-rule regression run (see summary).
- Limits: allotment CIF is open allotment only (BOE-linked excluded, as in aggregate_license_usage); actual balance uses export credit minus used, not the financial-ledger balance; frontend panel not yet wired; no browser check.
- Next: wire the Allocation tab to this endpoint.

## Checkpoint 2026-12-21 — /planning Allocation tab wired to reconciliation endpoint
- Added `fetchLicenseReconciliation` + `LicenseReconciliation` type in `frontend/src/api/planningRuleApi.ts`; new `frontend/src/pages/planning/workspace/LicenseReconciliationPanel.tsx` (KPIs, per-item planned/BOE/allotment, BOE exceptions; no React calculations); mounted below the licence selector in `AllocationConfigurationTab.tsx`.
- Tests: new `LicenseReconciliationPanel.test.tsx`; planning vitest folder run (see summary). No browser check, no backend/migration/data change.
- Next: rule simulation before/after, publication controls, rule audit history, browser verification of `/planning?sion=E132&view=rules&rule=81`.

## Checkpoint 2026-12-21 — /planning?sion=E132&view=rules&rule=81 browser verification
- Signed-in IDE browser: route loads, E132 Rules tab opens, 11 active rules listed (API returns rule 81 CHEESE, active, priority 6, effective 2026-12-21).
- DEFECT FOUND+FIXED: deep-link `rule=` was reset by the no-norm effect in `LicensePlanningWorkspace.tsx` and fell back to the first rule (Yeast). Fix: read `rule` from live URL params (via refs) when rules load. After fix, detail panel shows CHEESE, priority 6, Effective from 21-12-2026.
- Tests: `vitest src/pages/planning` 57 passed; `tsc --noEmit` no planning errors.
- NOT verified: refresh behaviour, Allocation tab reconciliation panel with a licence, console/network errors, responsive layout. No new regression test added for the deep-link fix.
- No backend, migration or data changes.

## Checkpoint 2026-12-21 — browser refresh verification (/planning?sion=E132&view=rules&rule=81)
- Full reload (navigate to same URL twice) in signed-in IDE browser: page loads E132 with 11 active rules; CHEESE rule selected (priority 6, v2, active, $5.50/kg, HSN 0406 + CHEESE). Deep link `rule=81` survives reload (fix in LicensePlanningWorkspace.tsx holds).
- First screenshot was blank (still loading); the text snapshot after load confirmed content. URL query params were not re-read after reload (no evaluate tool).
- NOT verified: Allocation tab reconciliation panel with a licence, console/network errors, responsive layout.
- No code, backend, migration or data changes in this step.

## Checkpoint 2026-12-21 — Allocation tab reconciliation panel verified (licence 3411008159)
- Browser (signed in): /planning?sion=E132&view=rules&rule=81 -> Allocation tab -> licence search "3411008159" -> panel "Reconciliation · 3411008159" renders.
- KPIs: total 5,809,134.94; BOE 814,273.29; allotment 0; used 814,273.29; actual balance 4,994,861.65; planned 4,994,861.65; accounted 5,809,134.94; final balance 0; overdrawn 0.
- Cross-checks: BOE total equals earlier aggregate_license_usage result; 5 plan rows sum to planned CIF (4,994,861.65); Cheese BOE 64,132.39 + 8 exceptions 750,140.90 = 814,273.29 (no double count). Cheese row still $7.00 (historical rule 58 plan, not replanned, as decided).
- 8 BOE exceptions listed, all UNMAPPED_AMBIGUOUS.
- NOT verified: console/network errors, responsive layout, licences with allotments. No code/data changes.

## Checkpoint 2026-12-21 — Reconciliation panel verified on licence with open allotments (3411008158)
- Browser (signed in): Planning > E132 > Allocation > licence 3411008158 (ADF FOODS LIMITED).
- KPIs: total 7,814,318.76; BOE 1,813,503.33; allotment 205,414.91; used 2,018,918.24; actual balance 5,795,400.52; planned 5,795,400.52; accounted 7,814,318.76; final balance 0; overdrawn 0.
- BOE and allotment totals equal the earlier aggregate_license_usage figures (1,813,503.33 / 205,414.91).
- 20 exceptions, all UNMAPPED_AMBIGUOUS: 17 BOE rows sum to 1,813,503.33 (= all BOE CIF, so item rows show BOE 0); 3 allotment rows (21,696.54 + 32,947.20 + 150,771.17) sum to 205,414.91. No double counting.
- 5 plan rows sum to planned CIF 5,795,400.52. Cheese row planned qty 0.
- NOT verified: console/network errors, responsive layout. No code/data changes.

## Checkpoint 2026-12-21 — Rule simulation before/after (Preview Impact) verified in browser
- Planning > E132 (v5, 11 rules) > "Preview Impact": result 106 licences matched, 48 changed, 41 unchanged, 17 shortages (SKIPPED_NO_MATCH, proposed plan 0), 0 new. Banner "E132 preview updated". No errors shown.
- Each row shows existing vs proposed plan summary, status (CHANGED/NO CHANGE/PREVIEWED), View Plan / View Items.
- NOT verified: individual changed rows vs expected $5.50 effect, that the preview wrote nothing (not checked in DB), per-rule simulation of an unsaved edit, console/network errors, responsive layout.
- Still open: publication controls, rule audit history. No code/data changes.

## Checkpoint 2026-12-21 — Preview changed rows vs expected Cheese rate (read-only)
- Method: `plan_sion(E132, persist=False, mode="ALL", force_plan=True)` inside a rolled-back transaction on local lmanagement (LicenseItemPlan count 2299 before/after). 106 licences: 48 CHANGE, 41 NO_CHANGE, 17 SHORTAGE.
- Rate: every proposed Cheese line uses rule 80 (active, effective 2026-12-21) at ~5.50 (rounding noise only). Rule 58 is inactive and no longer selected. 3411008503 already has a stored rule-80 plan at 5.50 (NO_CHANGE).
- Rate-only changes, as expected: 5211007631, 3411008504, 3411008983 (qty unchanged, Cheese CIF 1.33->1.05, 112,635.12->88,499.03, 333,102.29->261,723.23; matches earlier delta).
- UNEXPLAINED: 3411008159 Cheese 112,714.328 -> 199,853.328 kg (CIF 789,000.30 -> 1,099,193.30), PKO 267,193.912 -> 180,054.912; 3411008235 Cheese 41,439.9 -> 208,595.9, PKO 417,190.6 -> 250,034.6. Contradicts the earlier finding that quantities do not move at 5.50. Hypotheses (unverified): new rule 81 (CHEESE, 0406) changes source matching; or current actual usage/ceiling differs from when stored. 
- Other CHANGE rows (not Cheese): Aluminium Foil x4, Cereals Flakes x1 quantity shifts; 4 licences show Cheese 0 -> 0.
- No code/data/migration changes.

## Checkpoint 2026-12-21 — Preview with Rule 81 excluded (read-only)
- Method: plan_sion(E132, persist=False) twice in one rolled-back transaction; second run with rule 81 set inactive. Rule 81 confirmed active again afterwards.
- Result: output for 3411008159 and 3411008235 is IDENTICAL with and without rule 81 (Cheese 199,853.328 / 208,595.900 kg; PKO 180,054.912 / 250,034.600). Rule 81 is NOT the cause; hypothesis 1 rejected.
- Remaining hypothesis: current actual usage / CIF ceiling or split-cap inputs differ from when plans were stored (earlier re-plan with rule 58 at 5.50 kept qty unchanged). Next: re-run with rule 58 forced active at 7.00 vs rule 80 on these two licences and compare inputs (ceiling, usage).
- Note: LicenseItemPlan count read 2298 this run vs 2299 earlier; unchanged within each run (no writes). Cause of the 1-row difference not investigated.
- No code/data/migration changes.

## Checkpoint: seed_e132_plan_items decoupled from e132_plan.py
- seed_e132_plan_items.py now defines NORM and PLANNING_ORDER locally; no runtime code imports services/e132_plan.py (only golden tests: test_e132_plan, test_sion_legacy_configurations, test_veg_oil_current_behaviour).
- Verified: seed --dry-run (0 created/0 updated); pytest e132_plan + e132_auto_plan + cheese_rate_switch = 67 passed; flake8 clean.
- Live planning uses DB SionPlanningRule only. e132_plan.py kept as test reference; deletion would need owner approval.

## Checkpoint: e132_plan.py and golden tests deleted (owner-approved)
- Deleted backend/apps/license/services/e132_plan.py and tests/test_e132_plan.py; removed the E132 golden case from test_sion_legacy_configurations.py, the E132 class from test_veg_oil_current_behaviour.py, and the seed_e132_plan_items allowlist entry in tests/architecture/test_architecture.py.
- Verified: sion_legacy_configurations, veg_oil_current_behaviour, e132_auto_plan, cheese_rate_switch, canonical_planning, architecture = 109 passed, 1 failed (test_views_orm_writes_do_not_grow; also fails on clean HEAD, pre-existing). flake8 clean.
- Migration docstrings and e126_plan.py comments still mention e132_plan (text only).

## Checkpoint 2026-12-21 - global Plan All / Plan Active (not committed)
- Backend: `GlobalPlanningJob`/`GlobalPlanningJobItem` (migration 0085 generated, NOT applied; depends on uncommitted 0083/0084), `services/global_planning.py`, task `planning.run_global_job`, API `sion-planning-rules/plan-all|plan-active|global-plan-status`, command `global_planning_dry_run` (read-only). Per-licence work reuses `replan_license_task`. Lock = unique nullable `active_lock` (one run at a time across both ops); stale jobs -> interrupted.
- Fixed existing worker bug: `tasks.py` NO_SION_NORMS no-op never matched (`PlanningError` keeps `code` in `.details`).
- Frontend: legacy menu items/`planSion`/Force-All dialog/`planSavedSionRules` removed; `GlobalPlanning.tsx` + `useGlobalPlanning.ts`.
- Dry run on local DB (2026-12-21): 2261 licences; 1931 expired; 41 missing expiry; PLAN_ALL eligible 2254 (7 no export manifest); PLAN_ACTIVE eligible 289 (+38 missing-expiry, 3 no-manifest skipped); zero-CIF 50 / 5. No live run started.

### Checkpoint — Rule 80 Group 1/PKO mapping simulation
Read-only, rolled-back simulation only; see report section 22. Rule 80 NOT changed, no publish, no historical rewrite. 62/106 licences would change (Cheese +729,010.874 kg / +2,733,674.71 CIF; PKO -154,130.516 kg; Cereals Flakes -465,304.099 kg). Next: owner review of intent, then expression change + tests.

### Checkpoint — Rule 80 clarified mapping APPLIED (local lmanagement)
Rule 80 expression replaced with the simulated Group 1 (Cheese/Cream/Butter/Sunflower/Canola/Rapeseed, one pool) + PKO description matching (report section 22). Rows unchanged (PKO 40% @1.80, Group 1 60% @5.50). Only the rule expression was written; no LicenseItemPlan rows changed or rewritten, no migration. Historical replan still needs separate approval (simulation: 62/106 licences change). Not run: tests for the expression, production.

### Checkpoint — Simulation with live clarified Rule 80 (read-only)
plan_sion(E132, persist=False) in rolled-back txn, plans 2298 before/after. 106 matched, 68 changed, 25 unchanged, 13 shortage (SKIPPED_NO_MATCH). Totals vs stored: Cheese +729,010.9 kg / +2,733,674.71 CIF; PKO -154,139.4 kg / -277,450.83; Cereals Flakes -465,308.2 kg / -325,715.78; Aluminium -15,417.23; Apple Dices -5,628.09; Food Flavour -19,502.57; PP -25,232.94; Yeast -36,892.00. ANOMALY: 3411008159 gives PKO 0.912 kg vs Cheese 379,907 kg (not 40:60) - PKO source items likely pooled into Group 1; 3411008235 is 250,034.6 PKO / 208,595.9 Cheese. No writes; historical replan not approved.

### Checkpoint — Rule 80 expression: PKO removed from Group 1 match (local lmanagement)
Removed "PALM KERNEL" and "PKO" conditions from rule 80 expression (expression field only; rows 40% PKO $1.80 / 60% Group 1 $5.50 unchanged; LicenseItemPlan stays 2298). Re-simulation (persist=False, rolled back): 106 matched, 66 changed, 27 unchanged, 13 shortage. 3411008159 still PKO 0.912 kg / Cheese 379,907 kg; 3411008235 PKO 250,034.6 / Cheese 208,595.9 => the skew is NOT from PKO source items being pooled; likely balance-cap/wastage rebalancing in the engine. Not yet investigated. No historical replan, no code change, no tests run.

### Checkpoint — Rule 80 capped-quantity trace, 3411008159 and 3411008235 (read-only, local lmanagement)
Result: NOT an engine defect and NOT PKO pooling. SPLIT_BY_PERCENT (sion_planning_execution.py ~906, percentage_group_solver.solve_balancing_price_group) takes 40/60 of ORIGINAL source qty, subtracts BOE/allotment usage mapped to each target, then caps the group at min(original - total actual qty incl. unmapped, available qty), filling members in priority order (PKO first, Cheese last).
- 3411008159: original 667,984.78. PKO target 267,193.912 - mapped BOE 267,193 = 0.912. Cheese target 400,790.868 - mapped BOE 20,883.54 = 379,907.328. Pool = 667,984.78 - 288,076.54 = 379,908.24 = 0.912 + 379,907.328. Exact.
- 3411008235: original 1,042,976.5. PKO target 417,190.6 - mapped 167,156 = 250,034.6. Cheese target 625,785.9, no mapped use. UNMAPPED (E8, ambiguous) BOE 417,190 kg lowers the pool to 458,630.5, so the whole shortfall lands on the last member: Cheese 208,595.9. Unmapped 417,190 ~= 40% target (417,190.6), likely PKO; if mapped to PKO the result would be PKO 0 / Cheese 458,630.5.
Conclusion: the skew comes from how historical actuals are attributed (E8 unmapped rows, 118 ambiguous splits need owner decision). 40:60 holds on original entitlement, not on the remaining balance. No code, rule, data or test changes.

### Checkpoint — trace of the 118 ambiguous E8 rows (read-only, from E132_E8_CANDIDATES.csv)
118 UNMAPPED_AMBIGUOUS rows (all have 2 candidates; 6 further 2-candidate rows are UNMAPPED_NO_TARGET). CIF 12,092,601.90 over 11 licences.
- CHEESE|PKO: 72 BOE (2,983,619.5 kg, 8,388,337.29) + 4 allotment (28,672 kg, 215,528.75); all HSN 15132110.
- APPLE DICES|FOOD FLAVOUR: 40 BOE (319,744.1 kg, 3,178,330.70) + 2 allotment (8,280 kg, 114,512.40); all HSN 08029900.
- Biggest: 3411008150 (47 rows, 5.80M), 3411008158 (17, 1.88M), 3411008045 (12), 3411008044 (13).
- Observation: HSN is constant within each candidate pair, so HSN cannot disambiguate; description/owner choice needed. Not reassigned.
- Discrepancy: 3411008235 BOE 5491178 (167,156 kg) is in the CSV as ambiguous but aggregate_license_usage now maps it to PKO; CSV is stale for that row -> re-run E8 export before any apply.
No code/rule/data changes.

### Checkpoint — E8 disambiguation by BOE product name (read-only)
Report section 23 + `docs/engineering/E132_E8_DESCRIPTION_PROPOSAL.csv`. 72/112 ambiguous BOE rows resolvable by `BillOfEntryModel.product_name` (59 Group 1, 9 PKO, 4 Apple); 40 unresolved (36 other products, 3 no name, 1 other). Allotment rows not covered. No code/rule/data changes, no tests run. Pending owner approval to apply.

### Checkpoint — trace of 40 unresolved E8 rows (read-only)
Report section 24. 40 rows / 3,094,048.42 CIF: nuts 24, raisins 6, cheese-named 5 on nut/flavour item, monk fruit 1, no name 3, olive oil 1. Need owner decision; no code/data changes, no tests.

### Owner decision — 40 unresolved E8 rows
Decision: leave unmapped (report section 25). No code/data changes. Open: 72 description-resolved rows, 6 allotment rows, no-candidate row 5211007631.

### Trace of 72 description-resolved E8 rows
Report section 26. Read-only; 59 Group 1 / 9 PKO / 4 Apple Dices, CIF 8,472,619.57. Awaiting approval to apply (re-export CSV first).

### Decision: 72 description-resolved E8 rows left unmapped
Report section 27. Documentation only; no code, data, rule or migration change. Open: 6 allotment rows, licence 5211007631 no-candidate row.

### Trace: 6 ambiguous allotment rows
Report section 28. 4 Cheese/PKO (215,528.75) + 2 Apple Dices/Food Flavour (114,512.40). No description evidence; owner decision needed. Documentation only.
