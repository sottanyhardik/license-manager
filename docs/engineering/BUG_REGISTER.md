# License Manager Bug and Risk Register

**Last updated:** 2026-12-19  
**Status:** Initial register; source-level reproduction is pending.

This register deliberately separates confirmed repository configuration facts from unverified defect hypotheses. A risk is not a confirmed bug until it has been reproduced or demonstrated by code inspection.

## Priority definitions

- **P0 — Critical:** security breach, data loss, or incorrect posted financial/customs result.
- **P1 — High:** broken core workflow, cross-entity exposure, or unrecoverable processing failure.
- **P2 — Medium:** incorrect mapping/reconciliation, duplicate processing, or material operational defect.
- **P3 — Low:** performance, maintainability, usability or observability issue.

## Findings

| ID | Priority | Finding | Evidence / status | Required action |
|---|---|---|---|---|
| RISK-001 | P2 | TypeScript strict mode is disabled | Confirmed in `frontend/tsconfig.json`; risk, not a proven runtime bug | Measure baseline errors; tighten by module without hiding errors |
| RISK-002 | P3 | CI lint permits warnings | Confirmed: CI calls `npm run lint`; package script does not use `--max-warnings=0` | Review warning volume; adopt zero-warning gate when clean |
| RISK-003 | P3 | Frontend E2E tests are not in inspected CI job | Playwright script/dependency exist; CI job does not invoke it | Add a stable smoke suite after environment and test data are documented |
| RISK-004 | P1 | Tenant/entity isolation is not yet verified | No source-level authorization audit in this baseline | Trace all sensitive querysets, API permissions and background tasks; add cross-tenant tests |
| RISK-005 | P0 | Licence debit, CIF and available-balance invariants are not yet verified | No calculation code or runtime tests inspected in this baseline | Trace calculation paths; add transaction and regression tests before refactoring |
| RISK-006 | P1 | PDF fetch/parse idempotency and retry behavior are not yet verified | Task implementation not inspected in this baseline | Verify one-active-fetch constraint, duplicate prevention, FIFO semantics and retry policy |
| RISK-007 | P2 | AI/HSN/SION mapping accuracy and provenance are not yet verified | Mapping implementation not inspected in this baseline | Build labelled evaluation set and evidence-backed approval workflow |

## Required bug-hunting loop

For each confirmed defect:

1. Record affected module, endpoint/job and user impact.
2. Reproduce on a safe development/test dataset.
3. Capture expected versus actual behavior.
4. Add a failing regression test before the fix.
5. Identify root cause, not just the visible symptom.
6. Implement the smallest safe correction.
7. Run targeted tests and the full relevant suite.
8. Check migrations, API compatibility and data invariants.
9. Record commit, test evidence and residual risk.

## Non-negotiable controls

- Never change a test solely to make an incorrect implementation pass.
- Never auto-correct posted or approved licence, customs or financial records based only on AI output.
- Never delete or silently overwrite source documents or mapping history.
- Preserve failed records and actionable error context.
- Use transactions and idempotency keys for debit, reconciliation and task operations.
- Treat mapping confidence as a prioritization signal, not proof of customs correctness.

## Exit criteria

A finding can be marked **Fixed** only when its regression test passes and the relevant quality gates pass. A finding can be marked **Not reproducible** only with the test conditions and evidence recorded. Untested risks remain open.
