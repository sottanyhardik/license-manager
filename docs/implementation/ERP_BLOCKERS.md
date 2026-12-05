# ERP blockers and open acceptance

| Area | Condition | Next action |
|---|---|---|
| Genericity browser A-D | Nested export Item Name FK, allocation API/engine, BOE/utilisation and allotment/reconciliation backend regressions are verified locally | Rerun real browser A-D against isolated data |
| BOE authorised exception | BR-10 permits authorised excess debit exceptions, while ordinary over-debit remains strict | Implement exception model/API/UI and permission/audit tests if not already present |
| Allotment reversal | BR-11 requires cancellation before downstream consumption and explicit reversal after linking/consumption | Verify or implement reversal transaction workflow and audit trail |
| TDS activation | BR-17 requires configured statutory sections, rates and thresholds before activation | Keep rules configurable and mark statutory dataset configuration as activation prerequisite |
| Historical payment migration | BR-23 requires sanitised real-data rehearsal, synthetic edge cases and accountant reconciliation | Prepare local-only migration rehearsal evidence using controlled snapshot |
| Local release gates | Earlier backend and Playwright runs were interrupted or incomplete | Preserve fresh summaries and triage failures |
| Deployment | BR-24 authorises local MacBook integration only, with no staging server or production deployment | Verify local Docker/build/health checks and backup/restore rehearsal only |
