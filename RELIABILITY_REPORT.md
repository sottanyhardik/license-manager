# Reliability report (2026-12-28, feature/v5 @ 2e6220c7 + uncommitted test/lint fixes)
**Status: NOT production-ready by the brief's own definition: 2 open P1 security findings and 2 open P1 float-on-CIF findings need owner decisions.**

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
