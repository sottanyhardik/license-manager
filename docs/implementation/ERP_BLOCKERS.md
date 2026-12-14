# ERP blockers and open acceptance

| Area | Condition | Next action |
|---|---|---|
| BR-07 cross-surface acceptance | Item Report Excel now preserves original source-item rows and aligns with JSON; Item Pivot, PDF, browser and golden-reference parity were not verified in this scoped change | Complete and verify the shared report dataset and all export surfaces before marking BR-07 complete |
| Backend architecture ratchet | `sh scripts/dev/quality-gate.sh backend` exits 1 because `tests/architecture/test_architecture.py::test_views_orm_writes_do_not_grow` reports `allotment/views_actions` 6→9, `license/planning_group` 0→2 and `license/universal_allocation` 0→6; 248 other `tests/` tests and all 4,693 app tests passed | Move the newly counted ORM writes to services in their owning workstream; do not lower the ratchet |
| Local ERP audit/plan copies | `ERP_GAP_AUDIT.md` and `ERP_IMPLEMENTATION_PLAN.md` are absent on local `feature/v5`; both exist in open PR #3 on `erp/business-requirements-continuation` | Keep PR content read-only until its approved integration; do not merge remote documentation into the dirty checkout implicitly |
| Genericity browser A-D | Nested export Item Name FK, allocation API/engine, BOE/utilisation and allotment/reconciliation backend regressions are verified locally | Rerun real browser A-D against isolated data |
| BOE authorised exception | BR-10 permits authorised excess debit exceptions, while ordinary over-debit remains strict | Implement exception model/API/UI and permission/audit tests if not already present |
| Allotment reversal | BR-11 requires cancellation before downstream consumption and explicit reversal after linking/consumption | Verify or implement reversal transaction workflow and audit trail |
| TDS activation | BR-17 requires configured statutory sections, rates and thresholds before activation | Keep rules configurable and mark statutory dataset configuration as activation prerequisite |
| Historical payment migration | BR-23 requires sanitised real-data rehearsal, synthetic edge cases and accountant reconciliation | Prepare local-only migration rehearsal evidence using controlled snapshot |
| Local release gates | Earlier backend and Playwright runs were interrupted or incomplete | Preserve fresh summaries and triage failures |
| Deployment | BR-24 authorises local MacBook integration only, with no staging server or production deployment | Verify local Docker/build/health checks and backup/restore rehearsal only |
