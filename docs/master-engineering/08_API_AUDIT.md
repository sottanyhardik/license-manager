# 08 API Audit (read-only, 2027-01-01, branch feature/fix-to-production)

Method: static read of `backend/apps/*/urls.py`, view classes and `lmanagement/settings.py`. No tests run, no DB touched.
Builds on `docs/04-api.md` (endpoint reference) and `docs/master-transformation/API_INVENTORY.md` (3-line stub: it says the per-endpoint audit T-Q01 is NOT_STARTED; this file is a first static pass, not a runtime audit). Not re-listed here: the full path catalogue in 04-api.md.

## 1. Global defaults (`backend/lmanagement/settings.py:273-326`)
- Auth: JWT (`apps.core.authentication.JWTAuthenticationFromQueryParam`) then Session (`:274-280`). Note the class name: JWT is accepted from a **query parameter** (used for file downloads). Tokens in URLs leak to logs/Referer; see `backend/tests/test_authentication_query_param.py` for the pinned scope.
- Default permission `IsAuthenticated` (`:284`), pagination `StandardPagination` 25/page (`:287`), filter backend django-filter (`:281`), JSON renderer only (`:294`).
- Throttles: `BurstRateThrottle` 180/min + `UserRateThrottle` 3000/h default (`:298-302`); named scopes upload 2000/h, export 100/h, login 10/min, strict 30/h, password_reset 5/h (`:318-325`). No custom `EXCEPTION_HANDLER` is set (grep of settings: none).
- Root router: `lmanagement/urls.py:28-58`. Unmatched `/api/*` returns JSON 404 (`urls.py:22-26`, `:56`); SPA catch-all last.

## 2. Route map (by include)
| Mount | Registered resources (file:line) |
|---|---|
| `/api/auth/` | `accounts/urls.py:18-31`: users (ModelViewSet), login, logout, me, refresh (stock simplejwt `TokenRefreshView`, `:24`), change-password, password-reset(+confirm) |
| `/api/` license | `license/urls.py:30-66`: 16 routers (licenses, license-actions, license-items, license-item-plans, sion-planning-rules, sion-rules, pivot-category-rules, pivot-column-orders, license-ledger, inventory-balance, expiring-licenses, active-licenses, item-pivot, item-report, planned-report, incentive-licenses) + 12 function paths (dashboard, parse-pdf, replan-status, upload-ledger, ledger-task-status, 7 `reports/*`) |
| `/api/` allotment / BOE / trade / recon / tasks | `allotment/urls.py:10-11` (allotments, allotment-actions); `bill_of_entry/urls.py:10-13` (+parse-pdf); `trade/urls.py:11-16` (trades, lines, payments, public `invoice-documents/view/<token>/`); `reconciliation/urls.py:10`; `tasks/urls.py:9` |
| `/api/masters/` | `core/urls.py:21-45`: 14 master viewsets, activity-logs, 5 throttle-status/reset/stats/health views |
| `/api/sync/` | `core/sync/urls.py:16-21`: push, pull, delete-check, status, media/download, conflicts |
| Other | `/api/health/`, `/api/mds/status/`, `/api/schema|docs|redoc/` (gated unless DEBUG, `urls.py:22`), `/api/media/<path>` (`core/views/media.py:109`) |

## 3. Permission matrix (class per endpoint family)
Role classes live in `accounts/permissions.py`: `BaseRolePermission` (`:5-29`, superuser passes; empty write-role list means writes denied); License `:32` (read: LICENSE_MANAGER/VIEWER + TRADE_VIEWER/MANAGER, write: LICENSE_MANAGER); Allotment `:54`; BOE `:60`; Trade `:66`; Reconciliation `:72`; Incentive `:103`; UserManagement `:109`; Report `:115`; LedgerUpload `:121`; LicenseLedgerView `:132`; Company `:188`; LicenseBalanceLedger `:240`.
| Endpoint | Permission | Evidence |
|---|---|---|
| licenses / license-actions / items / plans / sion-* / pivot-category-rules / pivot-column-orders / replan-status | `LicensePermission` | `license/views/license.py:222`, `views_actions.py:22`, `license_items.py:47`, `item_plan.py:111`, `sion_planning_rule.py:222`, `sion_rules.py:12`, `pivot_category_rule.py:78,235`, `replan_status.py:38` |
| all `reports/*`, item-pivot, item-report, planned-report, active/expiring/inventory | `ReportPermission` | e.g. `item_pivot_report.py:568,2334`, `inventory_balance_viewset.py:30` |
| parse-pdf (licence, BOE) | `IsAuthenticated + role` | `license/views/parse_pdf.py:179`, `bill_of_entry/views/parse_pdf.py:199` |
| upload-ledger / task-status | `LedgerUploadPermission` | `ledger_upload.py:30,257` |
| allotments, BOE, trades/lines/payments, reconciliation | role classes | `allotment/views.py:162`, `views_actions.py:55`, `boe.py:113`, `trade/views.py:273,691,728`, `reconciliation/views.py:76` |
| masters | `MasterDataPermission` (`master_view.py:97`), Company overrides (`views.py:195`) | |
| users, activity-logs, mds/status | `UserManagementPermission` | `user_management.py:36`, `activity_log.py:26`, `mds_status.py:41` |
| throttle-status, scope | `IsAuthenticated`; reset/stats/health `IsAdminUser` | `throttle_status.py:56,81,129,175,220` |
| dashboard, import-item-suggestion, tasks, media, me, logout, change-password | plain `IsAuthenticated` (no role) | `dashboard.py:40`, `import_item_suggestion.py:21`, `tasks/views.py:21`, `media.py:120`, `auth.py:47,76`, `password.py:128` |
| sync/* | peer-token auth only (`PeerTokenAuthentication`, `core/sync/views.py:56-59`; 401 if peer unknown/inactive, `authentication.py:55-64`) | no user permission class; relies on DRF default `IsAuthenticated` satisfying the synthetic principal |
| Anonymous | health (`health.py:20`), login (`auth.py:20`), password reset + confirm (`password.py:32,80`), invoice-document token view (`trade/views_invoice_documents.py:41`), refresh (stock) | |

## 4. Findings (ranked)
**A1 Medium, audit log is unpaginated.** `activity_log.py:27` sets `pagination_class = None` with a comment claiming "use DRF default". That disables pagination entirely, so `GET /api/masters/activity-logs/` returns every row of a table that only grows. Fix: delete the line (default 25) or set `LargePagination`.
**A2 Medium, N+1 in `inventory-balance` list.** `inventory_balance_viewset.py:32-60` loops over every norm and runs a `LicenseImportItemsModel ... .distinct().count()` per norm (1+N queries) and the list is unpaginated. Fix: one annotated `values('license__export_license__norm_class').annotate(Count('items', distinct=True))`.
**A3 Medium, report viewsets are unpaginated and delegate to APIViews by hand.** `active_licenses_report.py:641-650` (and the same pattern for expiring, planned, item-report, item-pivot) instantiates `ActiveLicensesReportView()` and calls `.get(request)`; this skips `initial()` (per-view throttles, schema, renderer negotiation) and returns whole reports in one response. Acceptable for bounded reports; unbounded ones (planned, pivot, inventory) have no `page_size` cap. Cited perf figures: `docs/master-transformation/api-perf-results.json`; defects PERF-001..003.
**A4 Medium, three pagination dialects.** DRF standard `{count,next,previous,results}` (`core/pagination.py:22-40`) versus hand-rolled `{count,page,page_size,results}` (`license/views/ledger.py:73`) versus `{available_items,count,page,page_size,total_pages}` (`allotment/views_actions.py:730-738,1098-1106`). Clients need per-endpoint parsing. The hand-rolled ones use `int(request.query_params...)` with no guard at `ledger.py:71,89` (non-numeric `page_size` raises ValueError, 500) whereas allotment uses `_safe_int` (`views_actions.py:537`). Fix: `ledger.py` should use `_safe_int`.
**A5 Medium, error envelope is inconsistent and there is no exception handler.** About 149 `{"error": ...}` responses versus 25 `{"detail": ...}` (grep of `apps/**/views*`, excluding tests/services). Examples: `{'error': 'item_id and type parameters are required'}` at `license/views/license.py:841`; `{"detail": ...}` at `reconciliation/views.py:157,208,220`; success bodies with `message` at `license.py:989`; `JsonResponse` (not DRF `Response`) in `inventory_balance_report.py:53-74`. DRF's own validation errors are field-keyed dicts, a third shape. Fix: a single `EXCEPTION_HANDLER` plus a `error_response()` helper; migrate incrementally, pin with `test_api_*` contract tests.
**A6 Low-Med, public token view lacks view-level throttle.** `InvoiceDocumentView` (`views_invoice_documents.py:41`) is AllowAny and inherits only the default anon throttle (300/h). Tokens are hashed, short-lived, and have a view cap (`:50-54`), and 404/410 do not leak state, which is good; a dedicated strict scope would cap brute-force.
**A7 Low, polling endpoint has throttling disabled.** `ledger_upload.py:258` `throttle_classes = []` on task-status. It does require `LedgerUploadPermission`, but any holder can query any `task_id` (no ownership check in the view, not verified in the task backend); Celery task ids are UUIDs so risk is low.
**A8 Low, sync endpoints skip the role layer.** They are peer-only by design; confirm `SyncPeerPrincipal` cannot authenticate against non-sync endpoints (different auth class lists, so it cannot) and that the peer-side rate limit is the default burst (no sync scope in settings).
**A9 Low, JWT in query string.** `authentication.py` (`JWTAuthenticationFromQueryParam`) is in the default chain, so any endpoint accepts `?token=` (log exposure). Scope it to download endpoints only.
**A10 Low, router shape quirks.** `allotment-actions`, `license-actions`, `sion-rules` are plain `ViewSet`s, so they get no pagination or filter backend; fine, but OpenAPI generation (`core/tests/test_openapi_schema.py`) is the only guard on their request shapes.

## 5. N+1 posture (positive)
- Licence list batches live balances per page (`license/views/license.py:293-316`, fixed 4 queries) with `select_related` at `:607`. Query-budget tests exist: `bill_of_entry/tests/test_boe_list_query_budget.py`, `trade/tests/test_trade_list_query_budget.py`.
- Risk areas by `SerializerMethodField` count: `license/serializers/incentive.py` (54), `license/serializers/license.py` (26), `allotment/serializers.py` (18), `trade/serializers.py` (7). Incentive list has no query-budget test.
- `allotment/views_actions.py` (available-items queue, `:537-738`) does its own batch maps; slicing is applied before count, which is correct for cost.

## 6. Throttle coverage
Defaults cover everything (burst+user). Scoped throttles exist for login (`auth.py:21`), password reset (`password.py:33,81`), uploads (`ledger_upload.py:35`). Declared scopes `export` (100/h) and `strict` (30/h) have **no view users**: grep for `ExportRateThrottle`, `StrictRateThrottle` or `throttle_scope` in `backend/apps` (non-test) finds only definitions and docstrings in `core/throttling.py:15,175,218,245`. So Excel/PDF exports and delete/bulk ops are capped only by the 180/min + 3000/h defaults (finding A11, Medium: wire them on export/bulk actions).

## 7. Recommended order
1. A1 (one-line), A4 ledger `_safe_int`, A2 (single query). 2. A5 handler + helper with contract tests. 3. A9 scoping and A6 scope. 4. Run T-Q01 at runtime: iterate `get_resolver()` patterns, assert unauthenticated 401/403 and each role's read/write matrix (extend `accounts/tests/test_role_permission_matrix.py`).
