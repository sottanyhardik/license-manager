# 00 Project Inventory

Snapshot 2027-01-01, branch `feature/fix-to-production`. Method: static grep of source and `.claude/index/`; nothing was executed and no tests were run. Items marked **(unverified)** were not confirmed in code.
Existing docs are linked, not repeated: [../01-project-overview.md](../01-project-overview.md), [../02-architecture.md](../02-architecture.md), [../05-database.md](../05-database.md), [../09-integrations.md](../09-integrations.md), [../master-transformation/ROUTE_INVENTORY.md](../master-transformation/ROUTE_INVENTORY.md), [../master-transformation/API_INVENTORY.md](../master-transformation/API_INVENTORY.md), [../master-transformation/MODULE_OWNERSHIP.md](../master-transformation/MODULE_OWNERSHIP.md), [../master-transformation/integration-register.md](../master-transformation/integration-register.md).

## 1. Stack (verified: `frontend/package.json`, `backend/lmanagement/settings.py`, `.github/workflows/ci.yml`)

| Layer | Tech |
|---|---|
| Backend | Django 6 / Python 3.14 (per ci.yml header), DRF, simplejwt (+ token_blacklist), django-filter, drf-spectacular, corsheaders, whitenoise |
| Async | Celery, broker and result backend = Redis (`REDIS_URL`, db 0); Django cache = Redis db 1 (settings.py:349, :392) |
| DB | Postgres (CI service; `DATABASES` at settings.py:203) |
| Frontend | React 19, react-router-dom 7, TanStack Query 5, axios, Tailwind 4, shadcn/ui; Vite via `rolldown-vite` |
| Tests | pytest (+cov), vitest, Playwright (+axe) |

## 2. Django apps

Only 8 apps are in `INSTALLED_APPS` (settings.py:144-151). Counts are non-test, non-migration `.py` files and model classes found by grep (approximate; `class X(...Model)` regex).

| App | Role | src .py | Models | Migrations | Test files (`test_*.py`) |
|---|---|---|---|---|---|
| `accounts` | users, JWT auth, RBAC permissions (`permissions.py`) | 20 | 1 | 6 | 5 |
| `core` | masters, middleware, cache, MDS/peer sync, shared utils | 119 | 34 | 19 | 24 |
| `license` | DFIA licenses, ledger, SION planning, item pivot, reports | 172 | 35 | 60 | 203 |
| `allotment` | allotments, transfer letters/ARO | 29 | 5 | 16 | 17 |
| `bill_of_entry` | BOE, row details, parsers | 16 | 2 | 14 | 3 |
| `trade` | purchase/sale trades, invoices | 20 | 9 | 11 | 10 |
| `reconciliation` | reconciliation issues/panel | 14 | 6 | 5 | 6 |
| `tasks` | user task/remarks workflow | 10 | 2 | 1 | 0 (tests in `apps/tasks/tests`, file naming not verified) |

**Stale directories:** `backend/apps/{accounting,automation,dfia_parser,incentives}` exist on disk but contain zero files (not even `.py`), are not in `INSTALLED_APPS`, and are not referenced by root URLs. Treat as leftover empty dirs. `views_incentive.py` lives inside `license/`.

Root URLs (`lmanagement/urls.py:32-52`): `/api/auth/` (accounts), `/api/` (license, allotment, bill_of_entry, trade, reconciliation, tasks), `/api/masters/` (core), `/api/sync/` (core.sync), `/api/health/`, `/api/mds/status/`, `/api/schema|docs|redoc/`, `/api/media/<path>` (`ProtectedMediaView`), SPA catch-all template at the end.
Project-level (non-app) code in `backend/lmanagement/`: `settings.py`, `celery.py`, `tasks.py` (DGFT fetch tasks, see section 4), `urls.py`.

## 3. Frontend

Verified in `frontend/src`: `App.tsx`, `routes/AppRoutes.tsx` (35 `<Route` elements; 21 `lazy(` imports), `routes/ProtectedRoute.tsx`, `routes/authorizationRoles.ts`, `routes/navConfig.ts`, `routes/reportCatalog.ts`.

| Metric | Value | How |
|---|---|---|
| Route elements in AppRoutes | 35 | `grep -c "<Route"` |
| Page/feature `.tsx` (non-test) under `src/pages` | 132 | `find` |
| Frontend test files (`*.test.*` in src) | 127 | `find` |
| Playwright specs dir `frontend/e2e` | 31 files; plus `frontend/playwright/accessibility.spec.ts` | `ls` |
| Crawled routes (prior audit) | 42, all pass | cited from `docs/master-transformation/ROUTE_INVENTORY.md`, **not re-run** |
| Data layer | `src/api/axios.js` (124 dependents), `context/AuthContext.tsx` (61) | CODE_MAP |

Route-to-API mapping: [../master-transformation/route-api-mapping.md](../master-transformation/route-api-mapping.md); sitemap: [../master-transformation/sitemap-route-inventory.md](../master-transformation/sitemap-route-inventory.md).

## 4. Celery tasks

Task-bearing modules (grep `shared_task|app.task`, excluding tests): `apps/license/tasks.py` (11 decorators), `apps/core/tasks.py` (1), `apps/core/tasks_materialized_views.py` (5), `apps/core/sync/tasks.py` (3), `apps/core/cache_utils.py` (1, a `warm_dashboard_cache` nested inside `warm_cache`), `lmanagement/tasks.py` (5), `lmanagement/celery.py` (`debug_task`). Autodiscovery: `app.autodiscover_tasks(lambda: settings.INSTALLED_APPS)` (celery.py:40), so `lmanagement/tasks.py` is **not** under an installed app.

Explicit task names found: `license.update_all_license_balances`, `license.process_single_license`, `license.enqueue_license_ledger_package`, `license.build_license_ledger_package_item`, `license.finalize_license_ledger_package`, `license.recover_license_ledger_package_jobs`, `license.cleanup_expired_ledger_packages`, `planning.dispatch_replan_requests`, `planning.replan_sion_batch`, `planning.replan_license`, `planning.recover_pending_replan_requests`, `core.tasks.fetch_exchange_rates`, `sync.pull_from_peers`, `sync.push_changes`, `sync.process_media_tasks`.

Beat schedule (`lmanagement/celery.py:43-140`):

| Entry | Task | Cadence | Registered? |
|---|---|---|---|
| sync-licenses-daily-midnight-ist | `license.tasks.sync_all_licenses` | daily 18:30 UTC | **No definition found** by grep in `apps/` or `lmanagement/` (only the beat string) |
| update-balances-10am/8pm-ist | `license.update_all_license_balances` | 04:30 / 14:30 UTC | yes |
| cleanup-old-tasks-hourly | `cleanup_old_task_records` | hourly | **No definition found** (same grep) |
| recover-pending-license-replans | `planning.recover_pending_replan_requests` | */5 min | yes |
| cleanup-expired-license-ledger-packages-daily | `license.cleanup_expired_ledger_packages` | daily | yes |
| recover-license-ledger-package-jobs | `license.recover_license_ledger_package_jobs` | */5 min | yes |
| mds-sync-masters-every-5-min | `mds_client.sync_masters` | */5, only if `MDS_ENABLED` | external package **(unverified installed)** |
| sync-pull-peers / push-changes / process-media | `sync.*` | */5, only if `SYNC_ENABLED` | yes |

Queue routing/annotations: settings.py:357-375 (`celery` queue; `planning.replan_license` is `acks_late` with time limits). Exchange-rate fetch is intentionally not beat-scheduled (comment at celery.py:72). Whether the two unresolved beat entries are defined under a dynamic name or silently fail at runtime is **unverified**; at minimum they are dead or broken config.

## 5. Integrations (see [../09-integrations.md](../09-integrations.md))

| Integration | Where (verified by grep) | Control |
|---|---|---|
| DGFT (license fetch, captcha, exchange rates, ownership) | `lmanagement/tasks.py`, `apps/core/tasks.py`, `apps/license/services/dgft_ownership.py`, `apps/core/management/commands/{fetch_exchange_rates,update_dgft_descriptions}.py` | `DGFT_LIVE_DISPATCH_ENABLED` (settings.py:62, default false) |
| Master-Data Service (ADR-001) | `settings.py:606-623`, `apps/core/MDS_SYNC.md`, `apps/core/mds_payload.py`, `mds_write.py`, `mds_client` external pkg | `MDS_ENABLED`, `MDS_BASE_URL`, `MDS_TOKEN`; self-disables if package missing |
| Peer master sync (outbox) | `apps/core/sync/*` | `SYNC_ENABLED` |
| PDF parsing | `apps/license/parsers/dfia_pdf.py`, `apps/bill_of_entry/parsers`, `views/parse_pdf.py` | n/a |
| Redis, Postgres | see stack | env |
| Protected media | `apps/core/views/media.py`, `/api/media/` | owner decision: media gating ([../media-security-cutover.md](../media-security-cutover.md)) |

## 6. Test infrastructure

- Backend: `backend/pytest.ini` (`testpaths = tests apps`, cov on, strict markers, markers slow/integration/unit/api/database). 268 `test_*.py` files under `apps/` plus `backend/tests/` (canonical suite, with `tests/architecture/` present but containing only `__pycache__` - no architecture test sources found). `TEST_DB_NAME` env gives a unique test DB (settings.py:217; needed for parallel runs).
- CI (`.github/workflows/ci.yml`): frontend job = `npm run lint`, `typecheck`, `npm test`, `npm run build`; backend job = `makemigrations --check`, `pytest tests/`, then `pytest apps/license/tests apps/core/tests --import-mode=importlib`; plus a Master-Data Service pytest job. **Gap:** app-level tests for `allotment`, `bill_of_entry`, `trade`, `reconciliation`, `accounts`, `tasks` are not run by CI (from the two pytest lines above); Playwright e2e is not in CI (no step found) **(confirm no other workflow; only `ci.yml` exists)**.
- Frontend: vitest (`vitest.config.ts`; a legacy `jest.config.js` is also present, use unverified), Playwright configs `playwright.config.ts` + `playwright.perf.config.ts`, real-browser specs in `frontend/e2e`, axe a11y results in `docs/master-transformation/a11y-results-*.json`.
- Ad-hoc verification scripts sit in `backend/` root (`verify_*.py`, `trace_*.py`, `test_*.py` at backend root) and repo root (`parity_*.py`, `reconciliation_*.py`). Their status (maintained vs throwaway) is unverified; `pytest.ini` `python_files = test_*.py` with `testpaths = tests apps` means backend-root `test_*.py` are not collected.

## 6b. Index hot spots (CODE_MAP)

`license/models/__init__.py` 323 dependents, `core/models.py` 257, `frontend/src/api/axios.js` 124, `core/constants.py` 100, `trade/models.py` 85, `allotment/models/__init__.py` 78, `bill_of_entry/models.py` 76, `license/services/balance_calculator.py` 69, `accounts/permissions.py` 37, `license/services/canonical_ledger_service.py` 34. Detail in [02_MODULE_DEPENDENCIES.md](02_MODULE_DEPENDENCIES.md).
