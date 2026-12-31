# Session resume state (2026-12-31, updated)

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
