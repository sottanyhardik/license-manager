# Item Pivot - Phase 1 Baseline Security and Performance Audit

Status: READ-ONLY static audit of the EXISTING Item Pivot. Nothing was run, no source, migration or DB was touched.
Branch `feature/fix-to-production`, read 2026-12-31. Paths relative to `backend/` unless stated.
Related: `02-data-architecture.md`, `05-financial-validation.md`.

## 1. Surface mapped

| Surface | Evidence |
|---|---|
| `GET /api/licenses/reports/item-pivot/` (JSON + `?format=excel`) | `apps/license/urls.py:58`, `ItemPivotReportView` `apps/license/views/item_pivot_report.py:560` |
| `GET /api/licenses/item-pivot/` (ViewSet list delegates to the same view), `available-norms`, `task-status/<id>`, `POST update-balance` | `urls.py:37`, `item_pivot_report.py:2328-2453` |
| AuthN | `JWTAuthenticationFromQueryParam` then `SessionAuthentication` (`lmanagement/settings.py:270-277`) |
| AuthZ | `ReportPermission` (`apps/accounts/permissions.py:115-118`): read roles REPORT_VIEWER, LICENSE_MANAGER, TRADE_MANAGER, ALLOTMENT_MANAGER, BOE_MANAGER, INCENTIVE_LICENSE_MANAGER; write roles `[]` (so POST is superuser only, `permissions.py:7-27`) |
| Throttle | global `BurstRateThrottle` 180/min + `UserRateThrottle` 3000/h (`settings.py:295-305`); no view-level override |
| Cache | Redis, key `view:item_pivot:{registry_version()}:{sha256(repr(all GET params))}`, TTL 300 s (`item_pivot_report.py:618-635`) |
| Audit | `ActivityLogMiddleware` (`apps/core/middleware.py:138-155`) -> `ActivityLog` (`apps/core/models.py:832-885`) |

## 2. Findings

No P0 (no unauthenticated access, injection, or cross-user data leak found). Counts: P1 = 1, P2 = 7, P3 = 7.

| # | Sev | Finding | Evidence | Exploit / failure scenario | Fix |
|---|---|---|---|---|---|
| F1 | P1 | No query budget: a single request recomputes the whole portfolio synchronously with no cap, no timeout, no concurrency limit, no stampede lock. Excel path is un-cached, not on the `export` throttle, and runs `generate_report` in the web worker. | `item_pivot_report.py:606-635` (no lock on miss), `:1846-1870` (Excel -> full `generate_report`), `:731-737` (all candidate ids loaded and re-fed as `id__in=[...]`), `settings.py:295-305` (180/min allows many parallel heavy calls); no `statement_timeout`/gunicorn limit visible in settings (unverified at infra level) | Any one of 6 roles (incl. low-value INCENTIVE_LICENSE_MANAGER) opens 20 tabs or loops `?format=excel`: each request does O(licences) work, workers and DB connections saturate, the app is unavailable to everyone. Same after any cache invalidation: N users miss at once (thundering herd). | Apply `ExportRateThrottle` (`core/throttling.py`) to Excel; single-flight lock (`cache.add` key per query hash) on miss; DB `statement_timeout` for report connections; cap licence count per request or move Excel to Celery (`CeleryTaskTracker` already exists). |
| F2 | P2 | Cache key built from the RAW query string (every key/value), not a normalised/whitelisted filter set. Comment says "normalized" but it is not. | `item_pivot_report.py:618-621` | Authenticated user appends `&x=<random>` per call: every call is a guaranteed miss, full recompute, plus a new large Redis entry for 300 s (memory pressure, eviction of other cached views). Also `access_token`/unused params fragment the cache. | Build key from the parsed, validated, sorted filter tuple only; ignore unknown params (or 400 them). |
| F3 | P2 | N+1 per licence in the hot loop: `reconcile_license_plans` and `planning_operational_snapshots` called once per licence. | `item_pivot_report.py` loop at ~`:880-890` (`for _lo in valid_licenses`) | Cost grows linearly in queries with licence count; with `license_status=all` and `min_balance=0` this is the worst case. Docs claim "fixed number of queries" (`:724-728`) only for balance. | Batch both services by licence id list (they already accept one id); measure with `assertNumQueries` on N=10/100. |
| F4 | P2 | Cache invalidation misses inputs the pivot reads: no signal for `LicenseItemPlan`, `SionPlanningRule`, trade lines (billed-no-BOE) or reconciliation allocations. Registered senders: License, ImportItems, ExportItems, BOE, RowDetails, Allotment(+Items), Company, ItemName, HSCode, PurchaseStatus. | `core/cache_signals.py:33,65,95,131,157,191,209,243,267,287,305` (grep of `sender=`) ; pivot reads plans `item_pivot_report.py:891-898` | After a plan/rule/trade edit the pivot shows stale planned/available/billed numbers for up to 5 minutes (financial figures, see `05-financial-validation.md`). Possibly covered by m2m/other hooks at `:428` for ImportItem items only (unverified for the others). | Add post_save/post_delete for the missing models, or drop TTL for financial fields, or include a data-version counter in the key. |
| F5 | P2 | Audit gap: pivot reads and the Excel export are logged as a bare `VIEW`; filters, row counts and export are not recorded. Excel is not tagged DOWNLOAD because the keyword rules look at the PATH, and `?format=excel` is in the query string. | `middleware.py:114-135` (stores path only, `extra` unused), `:59-76` (`_infer_action`), `models.py:872-880` | A user bulk-exports all licence financials (CIF, balances, exporters) and the log shows an indistinguishable `VIEW /api/licenses/reports/item-pivot/ 200`. No forensic record of what was taken. | Log `format`, filter set (minus tokens), result row count in `extra`; tag `EXPORT` when `format=excel`. |
| F6 | P2 | Audit integrity weaknesses: fire-and-forget daemon thread per request, exceptions swallowed, writes disabled when `TESTING` env var is truthy or `"test"` is in `sys.argv`, no tamper evidence. Unauthenticated/401 attempts are not logged at all. | `middleware.py:91-111,114-135,138-155` | Process kill/restart drops queued entries; a mis-set `TESTING=true` in prod silently disables all auditing; a DB-level user can edit rows undetected (no admin registration found, but no hash chain or DB trigger either). Thread-per-request also amplifies load under F1. | Queue/batch writer or Celery task; fail loudly (alert) on write errors; guard the test switch with `DEBUG`/settings module; append-only table (REVOKE UPDATE/DELETE) with optional hash chain. |
| F7 | P2 | Raw exception text returned to clients on 500. | `item_pivot_report.py:606-612`, `:629-633`, `:2368-2372` (`str(e)`), task failure `str(task.info)` `:2413` | ORM/DB errors can disclose table/column names or values to any report viewer. | Generic message plus correlation id; log server-side. |
| F8 | P2 | `task-status/<task_id>` returns any Celery task's state/result to any `ReportPermission` user, with no ownership check. | `item_pivot_report.py:2372-2420` | A REPORT_VIEWER who obtains or guesses a task id (uuid, low guessability, but ids appear in logs/URLs) reads results of ledger-upload or balance tasks. | Bind task to `CeleryTaskTracker.created_by`/user and check; or restrict to the task's owner or superuser. |
| F9 | P2 | Excel cells are written from DB/PDF-derived strings with only illegal-control-char stripping; no formula-injection neutralisation. | `item_pivot_report.py:407-429` (`_xlsx_safe_row`), sheet writer `:1846+` | A description/exporter name beginning `=`, `+`, `-`, `@` (imported from a crafted DGFT PDF, or typed by a data-entry user) executes as a formula or DDE when a manager opens the workbook. Needs a writer-role user or malicious source PDF. Not confirmed that every string cell passes `_xlsx_safe_row` (unverified). | Prefix `'` (or set data_type string) on any string starting with `= + - @ \t \r` in the exporter. |
| F10 | P3 | Cache key is NOT user- or permission-aware. Safe today: the report has no row- or field-level scoping (single-org tenancy, same payload for every allowed role). | `item_pivot_report.py:618-621` | Becomes a cross-user leak the moment any per-user/company/field filtering is added (see section 3). | Include a permission fingerprint (sorted role set, field-grant hash) in the key before any scoping exists. |
| F11 | P3 | Over-broad read audience: any of 6 roles, including INCENTIVE_LICENSE_MANAGER and ALLOTMENT_MANAGER, sees every licence's CIF/balance/exporter data. No object-level scoping. | `permissions.py:115-118` | Least-privilege violation inside a single-org deployment; low risk if the owner accepts it (owner memory: single-org tenancy). | Decide and document; if narrowing, use a dedicated REPORT_VIEWER-only gate for financial columns. |
| F12 | P3 | Query-param JWT: path-keyword match is by substring and GET/HEAD only. The pivot paths (`reports/item-pivot`, `item-pivot`) contain none of the keywords, so `?access_token=` is REJECTED here (good), but any future route named with `export`, `download`, `excel`, `pdf` etc. silently accepts a URL bearer token (logged in proxy access logs, Referer, history). Revocation list is checked (`authentication.py:70-79`). | `core/authentication.py:12-24,27-68`; `middleware.py:38-49` | A new engine export route named `.../export/` would inherit URL-token auth. | Replace with a short-lived single-use download ticket; or exact-path allow-list. Keep new engine routes off the keyword list. |
| F13 | P3 | `registry_version()` reads and hashes two source files from disk on every request, before the cache lookup. | `services/a3627_classifier.py:164-173`, call at `item_pivot_report.py:621` | Constant small I/O + SHA cost on every hit; also makes "cache hit" slower than needed. | `functools.lru_cache` per process (restart changes code anyway). |
| F14 | P3 | `delete_pattern('view:item_pivot*')` (Redis SCAN) runs on every save of ~11 models. | `cache_signals.py:82,105,120,277`; `cache_utils.py:276-301` | Bulk imports/ledger loads trigger a SCAN per row, slowing writes and Redis. | Versioned key (one counter INCR) instead of pattern scan. |
| F15 | P3 | Excel temp file leak: the unlink runs only after the generator is fully consumed. | `item_pivot_report.py:2302-2321` | Client disconnects mid-download leave full-report xlsx (sensitive) in the temp dir indefinitely. | `try/finally` in the generator, or a response `close()` hook; restrictive temp dir perms. |
| F16 | P3 | `update-balance` (superuser only) has no de-dup and passes unvalidated `license_status` into a priority-9 Celery task. | `item_pivot_report.py:2423-2453` | Repeated POSTs stack full-portfolio recomputes at highest priority. Superuser only, so low. | Validate against an enum; skip if a task is already running. |
| F17 | P3 | Unbounded inputs: `license_numbers` list, `days`, `min_balance` accept any size/value; no pagination of the JSON (one document holds all licences). | `item_pivot_report.py:580-591`, `:660-672` | Multi-MB responses; huge `IN (...)` lists. | Max list length, max licences per response or server-side paging. |

### Checked and found OK
- SQL injection: no raw SQL, `.extra()`, `RawSQL` or cursor use in `item_pivot_report.py`; filters use ORM with `int()`/`strptime` validated first (`:595-601`, `:714-720`). `sion_norm`, `purchase_status`, `license_numbers` are bound ORM parameters.
- Auth required on every route; `POST update-balance` is superuser-only because `required_roles_for_write=[]`.
- Cache payload is identical for all allowed users, so no cross-user leak now (see F10 for the caveat).
- Indexes: FK columns, `license_expiry_date`, `license_number` (unique + redundant index), `LicenseItemPlan(license)`/`(import_item)`, `ActivityLog(user|action|module|username, timestamp)` are indexed. Possible gap (unverified, needs `EXPLAIN`): no composite on `LicenseItemPlan(license, is_active, is_deleted, is_cancelled)` though the pivot filters on those flags; trade-line "billed no BOE" lookups (`license/services/item_usage.py:157,199`) were not index-checked.
- Access tokens are not written to `ActivityLog` (path only stored), though reverse-proxy access logs may capture query strings (unverified, infra).

## 3. Constraints the future dynamic engine must satisfy

1. SQL injection. Field, filter, group-by, sort and aggregate names come only from a server-side registry of allow-listed ORM paths; clients send registry keys, never paths or expressions. No raw SQL, `.extra()`, `RawSQL`, string-built `order_by`, or f-string JSON-key lookups. Values bound as parameters; operators from a closed enum; type-coerce each value per field type; cap list lengths and nesting depth. Stored config (JSON) is untrusted input and re-validated on load, not only on save.
2. Field-level permission. Each registry field declares required roles; enforcement is server-side at query build (column omitted from SELECT, filter and sort), not by hiding in the UI. A user must not infer a hidden field through filter, sort, group, count or error message. Excel/CSV/PDF exporters go through the same field resolver. Do not rely on the 6-role `ReportPermission` flat gate (F11).
3. Cache isolation. Key = engine version + registry/config version + permission fingerprint (role set + field-grant hash + any scope) + canonical filter hash of validated parameters only (F2, F10). Never cache before permission is resolved. Invalidate by version counter, not pattern scan (F4, F14). Single-flight on miss (F1). Cached payloads must not include per-user data.
4. Query limits and timeouts. Max rows, max group cardinality, max columns, max date range, max IN-list size; DB `statement_timeout` and a wall-clock budget per request; heavy/Excel runs async via Celery with owner-bound task status (F8); per-user concurrency cap plus the `export` throttle; deterministic fixed query count (no per-licence service calls, F3). Return 413/422 with a safe message, never raw exceptions (F7).
5. Concurrent config updates. Config rows carry a `version` (optimistic lock via `UPDATE ... WHERE version = n`, or `If-Match`); saves run in `transaction.atomic` with `select_for_update`; a published version is immutable and reports pin the version they ran with; the cache key includes the config version so an in-flight edit cannot serve a half-applied layout. Reject two simultaneous publishes with 409.
6. Audit integrity. Append-only audit for every config create/update/publish/delete and every report run/export: actor, role set, config version, validated filter set, row count, export flag, outcome, correlation id (F5). Written in the same transaction as the config change (not a daemon thread, F6), no UPDATE/DELETE grants on the table, optional hash chain, alert on write failure, and no test-mode switch that can disable it in production. Reuse the immutable-snapshot pattern (`AllocationVersion`, `AuditEvent`) noted in `02-data-architecture.md`.
7. Export hygiene (carry-over): formula-injection neutralisation (F9), temp-file cleanup (F15), no URL-token auth on new routes (F12).

## 4. Trust boundaries

```mermaid
flowchart LR
  subgraph Untrusted
    B[Browser / SPA<br/>client role checks are UX only]
    P[Reverse proxy logs<br/>may hold query strings]
  end
  subgraph App["Django/DRF (trust boundary 1: AuthN)"]
    A1[JWTAuthenticationFromQueryParam<br/>+ RevokedAccessToken deny-list]
    A2[Throttle: burst 180/min, user 3000/h<br/>no export throttle on pivot]
    A3[ReportPermission<br/>6 read roles, writes superuser]
    V[ItemPivotReportView<br/>param validation int/date only]
    MW[ActivityLogMiddleware<br/>async thread, path only]
  end
  subgraph Internal["Trusted internal (boundary 2)"]
    R[(Redis cache<br/>key not user-aware, TTL 300s)]
    S[Services: balance calc, reconcile_license_plans,<br/>ItemPivotService, classifier]
    D[(Postgres)]
    C[Celery: update_all_license_balances<br/>task-status: no ownership check]
  end
  AL[(ActivityLog<br/>mutable at DB level)]
  X[[Excel temp file<br/>unlinked after stream]]
  B -->|JWT header| A1 --> A2 --> A3 --> V
  B -. "?access_token only on download-keyword paths" .-> A1
  V <--> R
  V --> S --> D
  V -->|format=excel| X --> B
  V --> C
  MW --> AL
  V -.audit.-> MW
  P -. leak risk .- B
```

## 5. Unverified (static reading only)

- No runtime check: query counts, timings, EXPLAIN plans, Redis memory behaviour, actual cache hit rate.
- Gunicorn/nginx timeouts, proxy access-log format, DB `statement_timeout`, Redis eviction policy (infra not read).
- Whether the frontend sends Excel export with a header or a URL token (path keywords imply header).
- Whether every Excel string cell passes `_xlsx_safe_row` (only the helper was read, not all call sites).
- F3 line range is approximate (`~:880-890`); other cites exact as read.
- `ItemPivotService` internals (`license/services/item_pivot_service.py`) and `item_usage.py` were not re-audited for per-row queries here; see `02-data-architecture.md`.
- Whether additional invalidation exists for plan/rule/trade models outside `core/cache_signals.py` (grep covered only that file plus `:428` m2m).
