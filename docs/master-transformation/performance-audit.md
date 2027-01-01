# Performance audit (read-only, 2026-12-31)

Method: index + code reading, plus SELECT-only catalog queries on the local `lmanagement` DB. No source or data changed. No request-level timings were taken (no profiled server run). Findings are code and plan evidence, not measured latencies.

Data scale (local): rowdetails 170k, activitylog 430k, import items 28k, BoE 15k, licences 2.3k.

## Ranked findings

| # | Sev | Where | Finding | Fix |
|---|-----|-------|---------|-----|
| P1 | High | `backend/apps/license/views/active_dfia_report.py:48-260` (helpers at 163/183) | Report loads every licence with `list(queryset)`, then calls `get_item_data` / `get_item_head_data` / `get_biscuit_juice` / `get_per_cif` / `export_license.aggregate` per licence (`license/models/core.py:591-800`). Each is an aggregate query, so roughly 15-30 queries per licence, N+1 over ~2.2k licences. Only the final balance is batched. | Batch per-licence item sums in one grouped query keyed by licence id (the way `LicenseBalanceCalculator.calculate_financial_balance_for_licenses` does), or compute from the already prefetched `import_license__items`. Cache the result like Item Pivot. |
| P2 | High | `backend/apps/license/views/license_report.py:62-135` | Same pattern. Loads all licences into Python, then filters on live balance in Python. Results are not paginated and not cached. | Cache keyed by params plus signal invalidation (see the Item Pivot cache). Move the 200 threshold filter into the batched balance query. |
| P3 | Med | `backend/apps/license/views/item_pivot_report.py` (2453 lines; loops at 976, 1050, 1331) | Cached 5 min (line 618-635), good. A cold miss runs per-item ORM loops, and the cache key is whole-params, so each filter combination misses. The 300s TTL gives no cross-user warm-up. | Hoist the `_AllotmentItems` / `_AI` loops to one `values()` aggregate. Pre-warm common params after balance recalcs. |
| P4 | Med | `backend/apps/core/views/activity_log.py:27-67` | `pagination_class=None` with a hand-rolled `limit` capped at 1000. `username/module/description icontains` leaves `%x%` seq scans on a 430k-row, 203 MB table. `timestamp__date__gte/lte` wraps the column in a cast, so the plain `timestamp` index is skipped. | Filter `timestamp__gte=start, timestamp__lt=end+1d`. Add `pg_trgm` GIN on `description`/`module` or drop contains in favour of prefix. Use `StandardPagination`. |
| P5 | Med | `backend/apps/allotment/serializers.py:228-330` | Well mitigated by `_list_*` annotations and prefetch in `allotment/views.py:195-297`. The fallbacks (`obj.allotment_details.count()`, `.values_list(...)`, `obj.is_boe`, `obj.balanced_quantity`) are N+1 on any code path that skips `custom_get_queryset_with_defaults` (action endpoints, exports). | Make the list annotations mandatory or assert in tests (`assertNumQueries`) for list and export. |
| P6 | Med | `backend/apps/license/views/license.py:569-645` | List view is correctly optimised (select_related, Exists annotations, license_documents prefetch). The three correlated `Exists` subqueries run on every list row, and on every `count()` for pagination. | Cheap today (2.3k rows). If the list grows, annotate only on the page slice. |
| P7 | Low | `backend/apps/core/cached_views.py:36,73,114,129` | Several `Model.objects.all()` cached views. Cache invalidation lives in `core/cache_signals.py`. Confirm every writer path (bulk_update/queryset.update bypass signals) invalidates. | Audit bulk writes against invalidation. |
| P8 | Info | pg_stat_user_tables | `bill_of_entry_rowdetails`: 2,320 seq scans reading 392M tuples. `allotment_allotmentitems`: 14.3k seq scans, 177M tuples. All are unfiltered aggregates or tiny-table plans, the indexes exist, and idx_scan is much higher. Likely MV refresh and whole-table reports (P1, P2) rather than missing indexes. | Re-check after P1/P2. Use `pg_stat_statements` for attribution. |

## Materialized views
See database-audit.md D1. They are not wired in, so there is no request-path cost today. Refresh is manual only.

## Frontend

| # | Sev | Where | Finding | Fix |
|---|-----|-------|---------|-----|
| F1 | Med | `frontend/package.json` | `exceljs`, `jspdf`, `jspdf-autotable`, `recharts` and `bootstrap-icons` have zero imports in `frontend/src` (recharts only mocked in `pages/Dashboard.test.tsx`). Exports are server-side. These are dead deps: install weight, and a bundling risk if anyone imports them. | `npm rm` the five after a build and lint pass. |
| F2 | Med | `frontend/src/routes/AppRoutes.tsx` | Route-level `lazy()` is in place (14 lazy at AppRoutes, 43 routes). Large pages are the weight: `pages/reports/ItemPivotReport.tsx` 1951 lines, `masters/MasterList.tsx` 1836, `pages/TradeForm.tsx` 1645, `masters/tables/LicensesTable.tsx` 1438. | Split by tab and lazy the heavy tabs/editors. Check each is a separate chunk. |
| F3 | Med | whole `src` | No list virtualization (`react-window`/`@tanstack/react-virtual` absent). `React.memo` appears in 1 file, `useMemo` in 36. Server page size is 25 (max 200) so MasterList is fine. Item Pivot, ledger and planning grids render whole result sets. | Virtualize Item Pivot / ledger tables, or at least memoize row components. |
| F4 | Low | hooks, `pages/planning/LicensePlanningWorkspace.tsx:130` | Reference lists fetch `page_size` 200-500 on mount (`useMasterOptions.ts:68,91`). They are fine if cached via React Query. Planning workspace uses raw `useEffect` + `api.get`, so there is no dedupe or cache. | Move to `useQuery` with a long `staleTime`. |
| F5 | Low | `frontend/dist/assets/js` | Local `dist` has 27k files / 553 MB from accumulated builds (gitignored). It is not a runtime issue, but a deploy that copies `dist` without cleaning would ship it. | `emptyOutDir` or `rm -rf dist` before build. Confirm the deploy script does this. |

## Not checked
No bundle analysis run (`vite build` not executed). No profiler run. Excel/PDF export streaming not reviewed. Celery task fan-out not reviewed.

## Measured run (2026-12-31)
Supersedes the "not measured" caveat above. Three measurements; all GET-only.

**1. Backend at real scale** (`scripts/qa/api_perf.py`, in-process, local DB: 2.3k licences, 170k BOE rows; raw `api-perf-results.json`). `q=0` on a row means the response came from the shared cache (so "cold" is not truly cold there; the cache is shared with the running dev app, so I did not clear it).

| Endpoint | Time | SQL queries | Size | Verdict |
|---|---|---|---|---|
| `bill-of-entries/?page_size=25` | 1.3 s (cold and warm) | **1,120** (about 45 per row) | 43 KB | N+1 on the list |
| `reports/active-licenses/` | **6.6 s** | **6,071** | 3.5 MB | N+1, unpaginated (audit P2) |
| `reports/item-report/?min_balance=200` | 1.7 s (cached) | 0 | **55 MB** | unpaginated payload |
| `reports/item-pivot/` all norms | 1.2 s cold, 47 ms warm | cached | **14 MB** (E1 only: 6.9 MB) | cache works; payload large |
| `reconciliation/duplicate-boes/` | 2.9 s (cold and warm) | not captured | 9 KB | slow, uncached |
| `licenses/?page_size=25` | 0.19 s | 135 (5.4 per row) | 42 KB | acceptable |
| `allotments/?page_size=25` | 0.19 s | 55 | 71 KB | acceptable |
| `dashboard/` | 0.41 s cold, 2 ms warm | 19 | 2 KB | good |
| `licenses/active-dfia-report/` | 72 ms | cached | 15 KB | good (peer's DEF-002/004 work) |
| masters, users, trades, incentive, ledger summary | 2-35 ms | 0-2 | <30 KB | good |
`reports/license-purchase-profit/` returned 400 without parameters (expected, not timed).

**2. Production build** (`vite build` to a temp dir): initial load 925 kB raw / **255 kB gzip** (index + app-shell + vendor-react + css); 137 JS files, 2.08 MB raw / 633 kB gzip in total; largest chunk app-shell 143 kB gzip; route splitting works (ItemPivotReport 20 kB gzip, MasterList 35 kB). No bundle problem.

**3. Real-scale UI timings** (`frontend/perf/ui-perf.spec.ts`, production build via `vite preview`, Chromium 1440x900, unthrottled; raw `ui-perf-results.json`, `ui-perf-payloads.json`):

| Route | Ready (network idle) | LCP | CLS | Notes |
|---|---|---|---|---|
| /dashboard | 1.0 s | 0.58 s | 0 | good |
| /licenses | 1.5 s | 0.98 s | **0.206** | CLS over the 0.1 "good" limit |
| /allotments | 1.5 s | 1.05 s | 0 | 102 KB list response |
| /bill-of-entries | **4.5 s** | **4.08 s** | 0 | LCP over the 2.5 s limit; matches the 1,120-query list |
| /trades, /license-ledger, /masters/hs-codes | 0.9-1.5 s | 0.5-0.7 s | <=0.075 | good |
| /admin/activity-log | 1.0 s | 0.56 s | 0 | 200 rows, 3,649 DOM nodes (no pagination or virtualization) |
| /reports/item-pivot (norm E1) | **5.1 s** | 0.6 s | 0 | 8.3 MB payload |
| /reports/active-licenses, /reports/item-report | 0.9-1.4 s | <0.6 s | <=0.009 | shells only: data loads after a user action |
Main-thread long tasks: 0 ms on every page; no failed API calls.
Payload cost in the browser: item-report 53.7 MB downloaded in 3.6 s locally (parse 126 ms); full pivot 13.7 MB in 16.4 s; active-licenses 3.4 MB in 9.8 s. Parse time is negligible; the cost is server compute plus transfer, and would be far worse over a real network. One `planned-report` call returned a 502 from the preview proxy while the shared backend was likely reloading; not reproduced, not counted.

Not measured: slow-network or CPU-throttled runs, memory over a long session, Excel/PDF export generation, Celery task throughput, concurrent users, and the item-report / active-licenses pages after the user triggers their data load (only the raw payloads were timed).

## PERF-001 fixed: BOE list (2026-12-31)
`GET /api/bill-of-entries/`: the list ran about 45 queries per BOE. Causes, each verified: three `.aggregate()` calls per BOE (they ignore the prefetch cache), an unprefetched `sr_number -> license -> purchase_status / hs_code` walk, lazy `planning_target_item` and `allotment.company`, and a ledger calculation per item row for `authoritative_available_cif`.
Fix: totals are summed from the prefetched rows when `item_details` is prefetched (else the original aggregate is kept); the list prefetches what the serializer reads; `authoritative_available_cif` is computed from batched licence balances and effective CIF modes, using the helper's own `effective_mode` / `_effective_cif_license_balance` / `individual_item_balance` hooks. The informational legacy balance, which never affects the returned ceiling, is no longer evaluated per row. Individual-mode rows with their own CIF use the batched attributed balance; zero or NULL-CIF rows keep the exact per-row path.

| Real data (local DB) | Before | After |
|---|---|---|
| 25 BOEs | 1,120 queries, 1.3 s | **24 queries, 65 ms** |
| 100 BOEs | not measured | 24 queries, 111 ms |
| Parity with the per-row reference | n/a | 60 real BOEs, 118 item rows, **0 mismatches** |
Tests: `apps/bill_of_entry/tests/test_boe_list_query_budget.py` (5): parity against the per-row reference on a hard fixture (outstanding and BOE-linked allotments, a hidden BOE, a zero-CIF row, default and individual modes), query count constant as BOEs grow, an absolute budget for a full page, and list/detail agreement. Suites touched: bill_of_entry, allotment, trade, reconciliation pass except two allotment tests that are stale against the peer's replan commit (OBS-003).
Not done: PERF-002 (active-licenses report, 6,071 queries), PERF-003 (unpaginated item-report/pivot payloads), PERF-004 (duplicate-boes 2.9 s, `/licenses` CLS 0.206, activity-log virtualization).

## PERF-002 fixed (uncommitted)
`/api/reports/active-licenses/`: 6,492 queries / 6.6 s -> 15 queries / 0.44 s on the local DB (152 licences, 1,429 item rows); JSON output byte-identical to the old code. Test: `test_active_licenses_report.py::test_query_count_does_not_grow...`. Still unpaginated (3.5 MB).

## PERF-004 partly fixed (uncommitted)
`reconciliation_queries.duplicate_boes`: per-BOE total aggregate replaced by a prefetch: 6,573 -> 3 queries, 3.0 s -> 0.96 s, output identical (2,905 pairs). No cache added: invalidation after BOE edit/merge would risk stale reconciliation results. Activity log: 50 rows in the DOM at a time (fetch still up to the 200 limit). Not done: `/licenses` CLS 0.206.

## PERF-004 `/licenses` CLS fixed (uncommitted)
Layout-shift sources (PerformanceObserver, production build, real data): the filter panel mounted after the first response and pushed the table down ~410px, then the Purchase Status multi-select resolved its default chips (labels fetched by id) and grew the panel another 147px. Fix: `MasterList` holds the panel's space until the list response and licence defaults are in; `DebouncedAsyncSelect` gained `maxVisibleChips` (used by the filter selects) so the control stays one row. CLS 0.206 -> 0.008 at 1440px; LCP 0.84 s. Not re-measured at 390px or on other list pages (allotments, BOE, trades use the same panel but no placeholder).

## Filter-panel layout shift on allotments, BOE, trades (uncommitted)
Measured CLS (production build, real data, 1440/800/390px): before, allotments 0.078 @1440 and 0.122 @390, BOE 0.219 @390 (intermittent, 1 run in 4), licenses 0.108 @390; trades 0. After: every page/width 0.000-0.013. Fix: `MasterList` FILTER_SPACE placeholder heights (measured per breakpoint) now cover licenses, allotments, BOE and trades. Incentive licenses added afterwards: 0.088 at 1440px in 1 of 3 runs (same race), now 0.000 in 6 runs at 1440px and 0.000 at 800/390px. Heights are measured constants: if filters are added or removed, re-measure.
