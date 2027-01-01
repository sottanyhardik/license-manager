# Session resume state (reconciled 2027-01-01)

**Current truth (supersedes the 2026-12-31 notes below, which are kept as history):**
- Branch `feature/fix-to-production` @ `054f4d4c`, 0 ahead / 0 behind origin. No source changes are uncommitted; everything the older notes call "uncommitted" is in HEAD (see `defect-register.md` reconciliation table and `integration-register.md`).
- Current test baseline: `baseline-2027-01-01.md` (backend 3,578 pass / 5 fail / 5 xfail; vitest 834 pass / 1 fail; tsc 0 errors; lint 0 errors, 12 warnings; build OK).
- Peer session(s) still active in this tree (unattributed edits to an allotment test, an a11y JSON, new `.claude/skills/`). Re-check `git status` before any commit; never stage their files.
- Owner-approved scope for this pass: documentation reconciliation and baseline only. Blocked on owner: DEF-013, 016, 018, 019.
- Demo superuser: none exists locally (deleted during an earlier DB re-sync); none created this pass.
- Uncommitted (mine): NEW-001 tie-break (`license/models/core.py`, `services/report_preload.py`), NEW-002 test wait, DEF-021 (`ItemPivotReport.tsx`, `itemPivotReportUtils.ts` + new test, `e2e/pivot-render.real.spec.ts`), docs. Peer changes in the same tree: `tests/test_all_conditions.py`, allotment replan test, `e2e/boe-flows.real.spec.ts`, a11y JSONs, ~14 new upper-case docs. Commit only my own paths.
- Next: (1) plan for DEF-018, DEF-021, workspace consolidation, dynamic pivot, command centre (separate doc, no implementation); (2) stabilise NEW-001/NEW-002; (3) update the 2 stale `test_all_conditions.py` tests once the owner confirms the negative-balance expectation; (4) browser/a11y re-run on a disposable DB.

---
## Historical notes (2026-12-31)

- Branch `feature/fix-to-production`. Do not switch branches. Nothing committed this session (owner commits).
- Env: Postgres/Django :8000/Vite :5173 running. Demo superuser `demo_superuser` (id 27) created in the LOCAL `lmanagement` DB; credentials in gitignored `backend/.demo_credentials.env` (0600). Never print. Delete user before any DB sync to shared envs.
- Done: baseline (regression-report.md); 42-route crawl, all pass after DEF-001 fix; registers written.
- Uncommitted source changes: license/models/core.py, license/item_report.py, license/tests/test_active_dfia_report_view.py.
- Next: (1) owner decision DEF-003; (2) DEF-002 N+1; (3) per-control testing of money flows (BOE create/edit, allotment allocate, trade) on a `test_*` seeded DB via `scripts/test/run_data_bearing_browser_e2e.sh`, NOT the shared local DB; (4) restricted-role permission checks (create non-superuser accounts); (5) parametrised routes, 390px, dark mode, a11y; (6) remaining docs: agent-task-register, production-readiness.
- Branch merge request in the master prompt still needs an explicit owner override (policy forbids).

## Update: money-flow testing
- Added `frontend/e2e/money-flows.real.spec.ts` (uncommitted); 10/10 real specs pass on disposable DB (`--workers=1`). Results in financial-validation.md.
- Next: BOE create/edit/delete debit tests, trade create (CIF INR / exchange rate), partial BOE reversal; role-permission matrix.

## Update: BOE debit testing
- Added `frontend/e2e/boe-flows.real.spec.ts`, `frontend/e2e/realApi.ts`; fixed DEF-006 (`bill_of_entry/serializers.py`). Uncommitted.
- Run one real spec per harness run (rate limits). Each: money-flows 5, boe-flows 9, data-bearing 5 pass.
- Open: DEF-003 and DEF-007 owner decisions; DEF-004/005 (peer session) pending. Next: trade create (CIF INR / exchange rate), credit rows, multi-row BOE, role-permission matrix.

## Update: trade create testing
- Added `frontend/e2e/trade-flows.real.spec.ts` (16 pass) and hardened `realApi.ts` (retry reads on destroyed context, wait for networkidle). Uncommitted. No product code changed for trades (the peer session owns the uncommitted `apps/trade` edits).
- New owner decision: DEF-009 (manual amount_inr).
- Next: role-permission matrix (non-superuser accounts), CIF FC/INR/exc_rate consistency, FOB_INR, incentive trades, concurrency on trades.

## Update: role-permission matrix
- Added `backend/apps/accounts/tests/test_role_permission_matrix.py` and `frontend/e2e/role-ui.real.spec.ts`; seed command `seed_browser_2509` now creates the role Groups (test infra only). All uncommitted.
- Open owner decisions: DEF-003 (item price source), DEF-007 (over-balance BOE), DEF-009 (manual trade amount), DEF-010 (BOE roles on licence overview), DEF-011 (reject unknown roles).
- Next: protected-media access per role, FOB_INR/CIF FC-INR consistency on trades, incentive-licence flows, Item Pivot/report totals vs trusted calculation, a11y/perf runs, 390px/dark-mode crawl.

## Update: Item Pivot / report totals
- Added `backend/apps/license/tests/test_pivot_trusted_totals.py` (10 pass + 5 strict xfail; no product code changed). Item Report matches the hand ledger everywhere; the pivot matches on cells, group totals, BOE/allotment CIF and Excel, and diverges on licence balance (DEF-012), paired sales (DEF-013), item_summary (DEF-014), stale source_items (DEF-015).
- Dynamic saved pivot (saved reports, versions, restore, calculated fields) was NOT tested: docs/dynamic-pivot is design only; confirm whether any such API exists before testing.
- Next: pivot ARO/partial-allocation/hidden-BOE/percentage-pool cases (F3, F3b, F6d, F9), browser check of totals on /reports/item-pivot, accessibility and performance runs, 390px + dark-mode crawl, protected-media per role.

## Update: pivot ARO / partial-allocation / hidden-BOE
- `test_pivot_trusted_totals.py` now 47 pass (with neighbours) + 8 strict xfail. Hidden-BOE handling is correct in the pivot and the engine. New defects: DEF-016 (ARO ignored in item qty: `'ARO'` vs stored `'AR'`), DEF-017 (pivot double counts partial allocations).
- Owner decisions pending: DEF-003, 007, 009, 010, 011, 012, 013/014 (fix?), 016, 017.
- Next: percentage pools / mapped targets (F9), reversal credits, browser rendering of pivot totals, accessibility + performance runs, 390px/dark-mode crawl, protected-media per role.

## Update: percentage pools and mapped targets
- `test_pivot_trusted_totals.py`: 59 pass + 13 strict xfail with neighbours. Pools verified (maths, sharing, floor, allocation enforcement). New: DEF-018 (P1, pivot drops usage mapped to the second target), DEF-019, OBS-002.
- IMPORTANT: owner-approved D1-D4 attribution exists only on `feature/v5`, not on `feature/fix-to-production`. Production-readiness is blocked on an owner decision to port it (or fix DEF-018 here).
- Owner decisions pending: DEF-003, 007, 009, 010, 011, 012, 013/014, 016, 017, 018 (port v5 vs local fix), 019, OBS-002.
- Next: browser rendering of pivot totals, accessibility + performance runs, 390px/dark-mode crawl, protected-media per role, reversal credits.

## Update: pivot rendering in the browser
- Added `frontend/e2e/pivot-render.real.spec.ts` (11 pass incl. 2 declared expected-fail). Rendered totals equal raw oracle, Item Report and exact operation deltas; layout and Excel fine. New: DEF-021 (three items shown as one row), DEF-014b (BALANCE QTY means two things).
- WARNING: shared tree. A peer session has uncommitted edits to the pivot/usage/balance code and my pivot test markers (see defect-register STATUS row). Re-run `test_pivot_trusted_totals.py` and the pivot spec before trusting any status; do not commit their files as mine.
- Next: accessibility + performance runs, 390px/dark-mode crawl, protected-media per role, reversal credits, pivot on pool/mapped fixtures in the browser, final independent QA review of all new tests.

## Update: accessibility and performance runs
- New: `frontend/e2e/a11y-sweep.real.spec.ts` (117 page scans), `frontend/perf/ui-perf.spec.ts` + `frontend/playwright.perf.config.ts`, `scripts/qa/api_perf.py`; results in `a11y-results-*.json`, `api-perf-results.json`, `ui-perf-*.json`; write-ups in `accessibility-audit.md` and `performance-audit.md` (measured run). All uncommitted.
- The demo superuser no longer exists in the local DB (it was re-synced) and `backend/.demo_credentials.env` was deleted as stale. Perf runs used in-process force_authenticate and a short-lived access token for an existing superuser (never written or printed). Recreate a demo user only if needed.
- I left ~70 stale `test_*` databases from other sessions untouched; only my own harness DB was dropped after an aborted run.
- Typecheck note: `npm run typecheck` covers `src` only. e2e and perf files are linted and were strict-typechecked with a temp tsconfig plus Node stubs (`@types/node` is not installed).
- Next: fix the blocking a11y items (DEF-022..025), BOE list N+1 (PERF-001), active-licenses (PERF-002); then keyboard/screen-reader walkthrough, empty/error states, non-superuser role views in axe, protected-media per role, final independent QA.

## Update: critical a11y + BOE list fixes
- Fixed DEF-022..026 and PERF-001 (uncommitted). Files: frontend `components/{selectA11y.ts,AdvancedFilter,AsyncSelectField,DebouncedAsyncSelect,HybridSelect,DateRangeFilter,TransferLetterForm,reactSelectSkin}`, `components/workspace/WorkspaceShell`, `pages/{TradeForm,AllotmentFilters,masters/MasterForm,masters/tables/LedgerTab,reports/itemReport/ItemReportTable,planning/SionAsyncItemSelect,allotmentAction/AllotmentSummaryCard,admin/UserForm}`; backend `bill_of_entry/{models,serializers,views/boe}.py`. New tests: 4 frontend unit files, `e2e/a11y-critical.real.spec.ts`, `bill_of_entry/tests/test_boe_list_query_budget.py`.
- Verification: vitest 792 pass (113 files); lint 0 errors; tsc clean (src, and e2e/perf via temp config); production build OK; full axe sweep 117 scans no regressions; gate passes; BOE suites pass.
- Peer-owned failures noticed: two allotment replan tests (OBS-003). Not touched.
- Next: DEF-027 (titles/main/h1), PERF-002 (active-licenses N+1) and PERF-003 (payload pagination, needs approval), then a manual keyboard/screen-reader pass; independent QA review of all new tests and a clean full-suite run before any commit.
