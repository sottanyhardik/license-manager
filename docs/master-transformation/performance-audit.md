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
