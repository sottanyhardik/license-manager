# Revised implementation plan (2027-01-01) — PLAN ONLY, nothing started

Constraints: branch `feature/fix-to-production` only; no merges from other branches; no financial-rule change without owner approval. Baseline: `baseline-2027-01-01.md`.

## Approval dependencies (must be answered before the marked work)
| Decision | Blocks | Options | Recommendation |
|---|---|---|---|
| **DEF-018**: how to attribute usage when one source item maps to two plan targets | DEF-018 fix, dynamic-pivot data grain | (A) port the owner-approved D1-D4 attribution (proportional split, NOT ATTRIBUTED bucket, split %) from `feature/v5`; needs an explicit override of the no-merge rule, and the v5 pivot code is 105 commits diverged. (B) Re-implement D1-D4 locally in `_merge_plan_cell` on this branch, copying the rule, not the commits. (C) Minimal patch: sum usage across plan rows once per source item (fixes the dropped usage, does not implement D1-D4). | **B**, verified against the 4 existing strict xfails, which become passing tests. It keeps history clean and needs no branch override. C is a fallback if the owner wants a smaller change. |
| **DEF-013**: does a paired SALE reduce billed CIF in the pivot | pivot billed_cif only | Follow the Item Report (ignore transfers) or keep current CIF behaviour | Follow the canonical engine, as the quantity fix already does. |
| **DEF-016**: ARO deducted once from item availability | already landed; changes stored quantities at next balance refresh | Accept, or revert | Confirm approval in writing; landed without a recorded approval. |
| **DEF-019**: pivot cell balance ignores %-pools | pivot column semantics | Enforce pools in the cell, or label the column "capacity less usage" | Label first (no number changes), enforce later under the dynamic pivot's field registry. |
| Stale tests (`test_all_conditions` x2, allotment replan x2) | clean green baseline | update the assertions to the approved rules | Owner confirms negative balance is final; then update tests in a separate commit. |

## Sequence
1. **Stabilise the baseline** (no approval needed): diagnose NEW-001 (order-dependent preload test) and NEW-002 (flaky vitest); coordinate with whoever is editing the allotment replan test.
2. **DEF-018** (after decision): implement under the 4 strict xfails; keep `test_pivot_trusted_totals.py` as the oracle; reviewer `qa-test-engineer` + `data-scientist` check against the hand ledger. Acceptance: xfails flip to pass, licence row allotted equals the sum of its cells, Item Report and pivot agree on the fixture.
3. **DEF-021** (frontend, no financial effect, can start right after step 1): build the notification summary from `ItemNameModel` identity, not the first category cell. Acceptance: FOIL / QUEUE MATERIAL / REPORT MATERIAL render as three rows with 1 / 26 / 1 licences, totals unchanged; the `test.fail` in `pivot-render.real.spec.ts` becomes a normal pass.
4. **Workspace consolidation**: Licenses workspace is done (`0cc79055`), and masters open in a details drawer. Next BOE, Allotments, Trades using the same `WorkspaceShell` + drawer pattern and route aliases. One module per commit, each with the 15-step acceptance test from the master prompt. Precondition: the browser harness on a disposable DB (not the shared local DB).
5. **Dynamic Item Pivot**: start from `docs/dynamic-pivot/` design (01-09, gate reviews). First deliverable is the field registry plus per-field grain metadata, with the DEF-018 attribution in place, otherwise dynamic grouping would inherit the dropped-usage bug. Saved reports/versioning come after numbers reconcile to the existing pivot and Item Report. PERF-003 (53.7 MB payload) needs pagination approval.
6. **Superuser Command Centre**: last, as it needs the permission matrix and audit trail to be stable. Health (DB/Redis/Celery), feature flags and report governance as separate read-only-first slices.

Each step ends with: targeted tests, independent review by a second agent, full baseline re-run, register update.
