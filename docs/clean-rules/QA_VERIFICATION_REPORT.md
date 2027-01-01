# QA Verification Report (Increment 8)

Date 2027-01-01, branch feature/fix-to-production, HEAD fbc23afd plus other sessions' uncommitted work (SION/pivot/BOE-ceiling), so results describe the shared working tree.

| Gate | Result |
|---|---|
| Backend full suite (`pytest -n 4`, 3682 tests) | 3681 passed, 4 xfailed, 1 failed. The failure (`test_update_prelocks_all_licences_once_in_pk_order`) was another session's test edited mid-run; re-running `bill_of_entry` + `trade` against the current files: 123 passed |
| `makemigrations --check` / `manage.py check` | No changes / 0 issues |
| Frontend `tsc --noEmit` | Clean |
| ESLint (`src`) | 0 errors, 8 warnings (pre-existing unused-var style warnings) |
| Vitest | 128 files, 853 tests passed |
| `vite build` | Succeeded |
| Playwright real-backend: boe-flows (9), trade-flows (16), money-flows (5) | 30 / 30 passed on a disposable `test_*` DB, private Redis db 15, throwaway media dir; backend :8011, frontend :41732; DB and servers cleaned up afterwards |

## Not verified
- Playwright specs not run this increment: data-bearing, pivot-render, role-ui, a11y-sweep/critical, sion-workspace, responsive/visual, perf. Mobile/tablet/dark coverage and UDIN/reconciliation/exports remain gaps (T-S01/T-S02).
- The 4 xfails are pre-existing declared expected failures.
- Independent QA agent review and cross-module reconciliation of report totals against the backend authority were not performed.
- A first Playwright attempt failed for environmental reasons only (port 41731 already bound, connection refused); it is not counted.

## Harness notes
- `scripts/test/run_data_bearing_browser_e2e.sh` defaults to the repo-root `.venv` (no Django) and backend port 8000 (the developer's live backend). Run it with `PYTHON_BIN=backend/.venv/bin/python LM_E2E_BACKEND_PORT=<free port>`.
- `playwright.config.ts` still hard-codes 41731 for its own dev server, which collides when another session runs the harness.
