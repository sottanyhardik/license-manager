# MASTER PROJECT STATUS — the authority for all sessions
Last updated 2027-01-01 · Branch `feature/fix-to-production` @ `3fdc33a9` (+ uncommitted peer edits) · Baseline: `baseline-2027-01-01.md`

## Rules for every agent/session (read first)
1. Read this file, then `MASTER_TODO.md`. Work only tasks not `VERIFIED`. Update the task row in the same change as the work.
2. Statuses: NOT_STARTED, IN_PROGRESS, BLOCKED, IN_REVIEW, FAILED, COMPLETED (implementation exists), VERIFIED (independent test passed; a different agent/reviewer than the implementer). Never mark VERIFIED on your own work.
3. Evidence column must name a test/command/doc. No evidence → not COMPLETED.
4. **Branch policy (CLAUDE.md):** only `feature/fix-to-production`. No new branches, **no git worktrees**, no merges from other branches, no force-push/reset --hard/clean, commit only when the owner asks. The master prompt's "isolated worktrees" is therefore NOT used; parallelism = separate agents on disjoint file sets, in the shared tree.
5. **Shared tree:** peer sessions edit this tree. Run `git status` before any commit; never stage files you did not change.
6. No DB writes by agents on the shared local DB; use disposable `test_*` DBs (unique `TEST_DB_NAME`).
7. Financial/business-rule changes need a recorded owner decision (see `defect-register.md`, memory decisions). CIF FC = USD only; approved E132 rules unchanged.
8. Single engine: mapping/planning/balances go through the existing authoritative services (Item Pivot canonical engine, `ItemNameModel` identity). Do not add a competing implementation.

## Current verified baseline (2027-01-01, measured)
| Gate | Result |
|---|---|
| Backend pytest | 3,578 pass / **5 fail** / 5 xfail (3,588) |
| Frontend vitest | 834 pass / **1 fail** (835) |
| tsc (src) | 0 errors |
| Lint | 0 errors, 12 warnings |
| Production build | OK |
| Playwright e2e / a11y / perf | **Not run in baseline** (last run 2026-12-31: 117 axe scans, real specs pass) |
| Migrations check | not re-run this pass |
| Independent QA | **Not approved** |

The roadmap's "481 tests / 2 failures / 6 lint errors" is obsolete.

## Completion targets (roadmap) — honest status
| Target | Status |
|---|---|
| 100% route coverage | 42-route crawl passed 2026-12-31; parametrised/390px/dark not complete. See `ROUTE_INVENTORY.md` |
| 100% module coverage | Not achieved (see MASTER_TODO) |
| 100% critical workflow tests | Partial (money flows, BOE, trade, roles, pivot) |
| 0 unresolved P0/P1 | **Not met:** DEF-018 (P1) open |

## Open blockers (owner decisions, from `revised-implementation-plan.md`)
DEF-018 (pivot usage attribution), DEF-013 (paired SALE billed CIF), DEF-016 (written approval of ARO rule), DEF-019 (%-pool in pivot cell), stale-test update once negative balance confirmed final, PERF-003 (pagination/response shape).

## This session
Created the tracker set from the repository's existing registers. No product code changed. Parallel agents were NOT launched: owner decisions block the P1 work, the tree is shared with active peer sessions, and worktrees are barred by branch policy.

## Update 2027-01-01 (re-verification, no product code changed)
Re-ran the six test files touched by uncommitted peer edits (allotment replan, pivot trusted totals, SION planning rules, all_conditions, seed_browser_2509, report_preload) on `TEST_DB_NAME=test_master_20270101`: **172 pass, 3 xfail, 1 fail**. The one failure is `test_seed_browser_2509_creates_idempotent_canonical_fixture` (planned qty 234.325 vs 234.000). It is caused by a peer's uncommitted `seed_browser_2509.py` change (rule field `DESCRIPTION` -> `description`) alongside the uncommitted `sion_planning_rule.py` change; not touched here. The two stale replan tests and `test_report_preload` pass in this run. Not run: full backend suite, Playwright, migrations check. Still NOT production ready; independent QA not done.
