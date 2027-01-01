# Performance report (Agent 14, branch wt3/integration)

Baseline = commit 3fdc33a9 built in a temporary detached worktree; after = this branch. Both clean `npm run build` (dist removed first).

| Metric | 3fdc33a9 | after | delta |
|---|---|---|---|
| JS files | 141 | 141 | 0 |
| dist/assets/js (du -k) | 2480 | 2476 | -4 KB |
| dist/assets/css (du -k) | 284 | 260 | -24 KB (mostly earlier merges, not this branch) |
| app-shell (entry) | 450.60 kB | 450.10 kB | -0.5 kB |
| index.css | 255.70 kB | 230.68 kB | -25 kB |
| MasterList chunk | 140.93 kB | 141.72 kB | +0.8 kB |
| ItemPivotReport | 82.95 kB | 83.97 kB | +1 kB |

Largest chunks now: app-shell 450, index.css 231, vendor-react 180, navigationUtils 163 (lucide icon set, shared), MasterList 142, react-select 84, ItemPivotReport 84, MasterForm 82, ItemsTab 76.
No eager import of exceljs/jspdf in app-shell or navigationUtils (grep = 0). No clear lazy-loading win found; nothing changed.

## Request counts (Playwright `page.on`/`page.route`, 1440px, API fully mocked; no backend, no dev DB)
| Route | API requests | duplicates |
|---|---|---|
| /dashboard | 2 (auth/me + dashboard) | 0 |
| /licenses | 3 | 0 |
| /bill-of-entries | 2 | 0 |
| /reports | 1 | 0 |

No data-fetch code was touched, so before = after. Caveat: mocked responses are empty, so list-driven refetch/re-render behaviour with real data was NOT measured.

## Changes that affect render cost
FilterPanel keeps children mounted when collapsed on phones (CSS hide only): no extra mounts/requests.
