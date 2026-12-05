# System Implementation Plan

Generated: 2026-12-02

This plan is the audit-level implementation plan. Product code changes still require the appropriate Superpowers design/plan gate, characterization tests, and owner approval when business behavior changes.

## Goal

Move License Manager toward a verified, production-ready state by reconciling audit evidence, running gates, fixing safe approved defects, and recording unresolved decisions or access blockers.

## Global Constraints

- Preserve all pre-existing modified and untracked work.
- Use `.claude/index/` before source inspection.
- Do not push, merge, deploy, reset, clean, stash, or touch production/remote data.
- Do not change CIF, BOE, allotment, invoice, mapping, permission, API, schema, or accounting behavior without source-of-truth review and required owner approval.
- Use characterization tests before protected behavior changes.
- Use TDD for bug fixes and behavior changes wherever practical.
- Run focused tests before area gates.
- Report exact command, exit status, counts, failures, warnings, skipped checks, and unverified areas.

## Batch 1 — Audit State and Decision Reconciliation

**Files:**

- Modify: `docs/audit/SYSTEM_AUDIT_MASTER.md`
- Modify: `docs/audit/SYSTEM_FINDINGS_REGISTER.md`
- Modify: `docs/audit/SYSTEM_OWNER_DECISIONS.md`
- Modify: `docs/audit/SYSTEM_REMEDIATION_STATUS.md`
- Modify: `docs/audit/SYSTEM_FINAL_ACCEPTANCE.md`
- Possibly modify: `docs/engineering/OWNER_DECISIONS_REQUIRED.md` after confirming stale entries

**Tasks:**

1. Record branch, dirty baseline, toolchain status, and index map.
2. Reconcile `docs/engineering/OWNER_DECISIONS_REQUIRED.md` with `docs/qa/SAT_USER_DECISION_REGISTER.md`.
3. Mark decisions as answered, open, CA-blocked, or implementation-gate-blocked.
4. Update findings with evidence and disposition.

**Acceptance criteria:**

- Six requested `SYSTEM_*` documents exist under `docs/audit/`.
- No application behavior changes.
- Stale decision conflicts are identified rather than silently resolved.

**Verification:**

- `git diff -- docs/audit docs/engineering`
- Markdown files readable and internally linked.

## Batch 2 — Current Quality Baseline

**Files:**

- Modify: `docs/audit/SYSTEM_REMEDIATION_STATUS.md`
- Modify: `docs/audit/SYSTEM_FINAL_ACCEPTANCE.md`
- Modify: `docs/audit/SYSTEM_FINDINGS_REGISTER.md`

**Tasks:**

1. Run `sh scripts/dev/quality-gate.sh frontend`.
2. Run `sh scripts/dev/quality-gate.sh backend`.
3. Run `sh scripts/dev/quality-gate.sh mds`.
4. Run `sh scripts/dev/quality-gate.sh mds-client`.
5. If any gate skips due to toolchain or DB safety, record the exact skip.
6. If gates fail, classify failures as pre-existing, introduced, environment-related, flaky, or genuine defects.

**Acceptance criteria:**

- Every gate has fresh evidence or a concrete blocker.
- No failure is hidden behind a broad success claim.

**Verification:**

- Gate logs and exit statuses recorded in remediation/final acceptance docs.

## Batch 3 — Protected Business Rule Implementation Audit

**Files:**

- Read: `.claude/rules/business-rules.md`
- Read: `docs/qa/SAT_USER_DECISION_REGISTER.md`
- Read: `docs/engineering/DOMAIN_REGRESSION_MATRIX.md`
- Inspect: DEC-50, SAT-DEF-140, SAT-DEF-150, invoice/BOE quantity, stored quantity paths
- Modify docs only unless a later code plan is approved

**Tasks:**

1. Trace DEC-50 current code path and tests.
2. Trace null-DFIA thresholds and tests.
3. Trace stored import item quantity writers/readers.
4. Trace linked invoice/BOE quantity consumption.
5. Trace allotment reservation conversion.
6. Record whether each is implemented, partially implemented, unimplemented, or blocked by owner decision.

**Acceptance criteria:**

- Each protected rule has source-of-truth, code path, tests, and status.
- No protected formula is changed during audit-only tracing.

**Verification:**

- Focused test commands identified for each rule.
- Findings register updated with exact files/functions.

## Batch 4 — Safe Remediation

**Precondition:** Batches 1-3 identify a safe defect that does not alter approved business policy, or the owner approves a required decision.

**Tasks:**

1. Reproduce or characterize the defect.
2. Write failing test.
3. Implement smallest fix.
4. Run focused tests.
5. Run related regression tests.
6. Run area quality gate.
7. Request review for important batches.
8. Update documentation and status.

**Acceptance criteria:**

- Every fixed finding has RED/GREEN evidence where practical.
- No unrelated refactor or contract change.
- Protected changes have business-rule and auditor notes.

## Batch 5 — Final Review and Acceptance

**Tasks:**

1. Review final diff and touched files.
2. Run final applicable quality gates.
3. Record remaining owner decisions, technical blockers, and skipped checks.
4. Use code review for major implementation batches.
5. Complete `SYSTEM_FINAL_ACCEPTANCE.md`.

**Acceptance criteria:**

- Final status is one of COMPLETE, COMPLETE WITH ACCEPTED LIMITATIONS, BLOCKED BY OWNER DECISIONS, BLOCKED BY TECHNICAL ACCESS, or NOT COMPLETE.
- The final report distinguishes actual verification from pending/skipped checks.

## 2026-12-02 Item Pivot + Split Planning Execution Plan Update

### Existing safe foundation completed

- Calculation-only optimizer foundation added under `backend/apps/license/services/split_planning_optimizer.py`.
- Focused tests added under `backend/apps/license/tests/test_split_planning_optimizer.py`.
- No database schema, API, frontend, or historical transaction behavior changed in this batch.

### Dependency-ordered remaining plan

1. Resolve split-planning owner policies that are not answered by SYS-OD-001 through SYS-OD-003 or V5-02B.
2. Design durable split-bucket persistence against existing `LicenseItemPlan` and planning-rule models, including migration safety and history/audit records.
3. Add repository-backed services that translate licence/import-item/canonical mapping state into optimizer inputs.
4. Add preview and confirmation APIs with stale-plan revalidation and transaction boundaries.
5. Integrate allotment confirmation/cancellation and BOE record/amend/cancel events into the same plan ledger.
6. Reconcile Item Pivot output with canonical ledger totals and split-bucket totals.
7. Add Excel/export support after backend aggregation semantics are stable.
8. Add frontend planning workspace and pivot drill-down against the confirmed API contract.
9. Run targeted backend, API, frontend, export, and E2E tests for each changed layer.
10. Request independent CIF/balance, BOE reconciliation, performance, and security review before acceptance.
