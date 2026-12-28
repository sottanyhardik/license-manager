# Reliability tasks (single source of truth)
Branch feature/v5 @ 2e6220c7 (clean at start, 2026-12-28). Logs: /tmp/lm_base/.

| ID | Task | Pri | Owner | Status | Depends |
|---|---|---|---|---|---|
| T1 | Baseline frontend gate (lint/typecheck/vitest/build) | - | lead | DONE exit 0 | |
| T2 | Baseline backend gate | - | lead | DONE: check+migrations+flake8 pass; tests/ 243 pass 1 fail; apps 4795 pass 3 fail; ruff 7 errors | |
| T3 | Audits: security, backend, frontend (read-only) | - | agents | ALL DONE | |
| T4 | Celery: fetch_exchange_rates / MV refresh swallow errors, no time limits (F-B8, F-B9) | P2 | backend | DONE: FX re-raises; MV + sync tasks time-limited; MV retries OperationalError (16 new tests pass) | T2 |
| T5 | Frontend: Settings.tsx empty catch, clipboard .catch (F-F5, F-F14) | P3 | frontend | TODO | |
| T6 | Float on CIF/balance paths (F-B1..B5) | P1 | lead | F-B1/B2 DONE (calculate_balance.py); F-B3 DONE (BOE prefill); F-B4/B5 (item report, header unit prices) OPEN: change API number types | |
| T7 | Request-ID middleware / structured logging (F-B18) | P3 | sre | RECOMMENDATION (new feature) | |
| T8 | Fix 3 stale app tests + 7 ruff F401 (test-only) | P3 | lead | DONE, verified (5 + 57 tests pass, ruff clean) | T2 |
| T9 | architecture test test_views_orm_writes_do_not_grow FAILS (ORM writes in views grew: allotment/views_actions 6->9, license/universal_allocation 0->6, sion_planning_rule 13->16, planning_group 0->2, accounts/auth 0->1) | P2 | OWNER | OPEN: move writes to services or accept new baseline | |
| T10 | Security P1s: (a) TRADE_VIEWER ledger package upload: DONE; (b) literal DB passwords in tracked files | P1 | OWNER | (a) fixed + tests; (b) BLOCKED: credential rotation needs owner | |
