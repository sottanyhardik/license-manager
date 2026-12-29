# Reliability report (updated 2026-12-29, feature/v5 @ 2a5e5ffc)
**Status: NOT production-ready yet. Open: tokens in localStorage (auth redesign), CSP still Report-Only, S-12/S-13 undecided, owner rotation of literal DB passwords, nothing deployed, no E2E/perf/restore runs.**

| Area | Result (real numbers) |
|---|---|
| Frontend gate | lint/typecheck/vitest/build PASS (exit 0) |
| Backend gate baseline | check, migrations --check, flake8 PASS; tests/ 243 pass / 1 fail (architecture ratchet); apps/ 4795 pass / 3 fail / 1 skip (22m28s); ruff 7 errors |
| After fixes | 3 stale tests + ruff fixed, re-verified in targeted runs only (5 + 57 pass, ruff clean, eslint/tsc clean). Full gate NOT re-run. |
| Security | static audit only; see FINDINGS S-1..S-18 |
| Performance | not measured; no 10x dataset test |
| E2E / failure / restore tests | NOT RUN (Playwright, Redis/worker failure, backup restore) |
| Not reviewed | deployment + server config folders (guard hook), .env*, dependency CVEs, MDS views |

Rollback: 10 uncommitted tracked files + 3 new docs; `git diff` to review. No DB, schema or business-rule change.


## Fixed since the baseline (commits on feature/v5; every fix has a test; full backend gate NOT re-run after the first run)
- Celery limits/retries (9ef7a81d, d4205bfd); ORM writes out of views, ratchet green (d2ec0fbf); TRADE_VIEWER write access (aac8c70b, PERMISSION)
- CIF float -> Decimal: calculate_balance, BOE prefill, item-report unit price (98466607, 25cfbe16, f0720d02; BUSINESS-RULE: rounding only)
- SECRET_KEY/ALLOWED_HOSTS fail-closed (c92720f3, needs env set before deploy); refresh-token revocation on password change/reset (e8217d12, SESSION)
- nginx: security headers kept on cached locations (74a69015), /admin/ rate limit (a77ac4f6), CSP Report-Only (0e311963)
- Uploads: licence PDF/doc/purchase-invoice size+type gates (6900e33c, 226c08c3); db-tools restore ON_ERROR_STOP + owner-only dumps (aaf7ab69, e4449a97)
- S-14/15/16 DGFT redirect hops, spoofable audit IP, proxy URL logging (09167a6d); S-17 generic 500s (013c27d0); observability: request ID, swallowed errors logged, activity-log offset
- S-18 update_all_license_balances restored (c0866414, 19ada89e, 3dae83a7; BUSINESS-RULE: null threshold 100 everywhere, is_active deactivate-only; owner decisions 2026-12-28; auditor re-review of the final state pending)
- Frontend: exact decimal form suggestions, axios dedupe key, per-route error boundary (bfd73625, 3abd301a, 2a5e5ffc)

## Deploy notes
- Servers need DJANGO_SECRET_KEY (backend), SECRET_KEY + ALLOWED_HOSTS (MDS) or the process refuses to start. Run `nginx -t` before reloading the changed configs. The first run of update_all_license_balances (beat 10:00/20:00 IST) will queue a replan burst.
- Not done / needs owner: rotate literal DB passwords in scripts/database/db-tools.sh and backend/setup/*; S-12 media default-allow; S-13 plain-HTTP configs; F-F1 tokens in localStorage; F-B13/14/16/17 ids missing from the tracker.
