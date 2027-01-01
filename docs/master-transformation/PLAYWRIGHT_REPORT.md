# PLAYWRIGHT REPORT
Not re-run on 2027-01-01. Last results (2026-12-31, disposable DB, one spec per harness run): money-flows 5, boe-flows 9, data-bearing 5, trade-flows 16, pivot-render 11 (2 declared expected-fail), role-ui, a11y-sweep 117 scans, a11y-critical, perf spec. Crawl: 42 routes pass.
Run: `scripts/test/run_data_bearing_browser_e2e.sh` (never against the shared local DB). Gap: mobile/tablet/dark for all routes, console/failed-API gate for every route, UDIN, reconciliation, exports. Tracked T-S01/T-S02.
