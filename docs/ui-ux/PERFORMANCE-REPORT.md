# Performance Report (baseline only; no before/after yet)

No timing, Lighthouse or profiler run was done in this pass. Items below are static observations, each with its evidence.

## Observations
| # | Finding | Evidence | Severity |
|---|---|---|---|
| P1 | Routes are lazily loaded (14 `lazy(` in AppRoutes); CommandPalette and react-query devtools are lazy | `AppRoutes.tsx`, `AppHeader.tsx:12`, `main.tsx:28` | good |
| P2 | `frontend/dist` is 563 MB with 26,836 files in `assets/js`; many hashed duplicates of `exceljs.min` at ~943 KB each. Old builds are never cleaned (`emptyOutDir` behaviour or comment "tabs may still request old chunks"). dist is git-ignored, so it costs disk/deploy time, not repo size | `du`, `ls -S dist/assets/js`; vite.config.js:35 | medium (deploy artefact size) |
| P3 | `exceljs` (~943 KB min) and `jspdf` + autotable are heavy; verify they load only on export click | package.json; not verified | to check |
| P4 | God components (1-2k lines) mean large re-render scope: MasterList, TradeForm, AllotmentAction, ItemPivotReport | ROUTE-INVENTORY §5 | medium, unmeasured |
| P5 | Request waterfalls and duplicate requests are not audited. 32 files use `useQuery`; the rest likely use `useApiCall` / raw axios | grep | to measure |
| P6 | Large tables: no virtualization (decision D9: only after measurement); server pagination exists in MasterList | DESIGN-DECISIONS | OK pending data |
| P7 | Fonts self-hosted via `@fontsource` (dist/woff2 present) | package.json, dist | good; confirm no remaining `@import` |
| P8 | Inline style objects in JSX: ItemPivotReport 90, ItemReportTable 49, TradeForm 22 | ROUTE-INVENTORY §5 | low |

## Measurement plan (before any optimisation)
1. `vite build` into an empty outDir; record entry chunk gzip size and the top 10 chunks.
2. Playwright trace per P0 route (dashboard, licenses, allotment allocate, trades create, item pivot) with **real dev data**: LCP, request count, duplicate requests.
3. React Profiler on filter typing in MasterList and TradeForm field entry.
4. Fix only proven hotspots; re-measure and fill a before/after table here. Correctness (calculations, query semantics) is out of scope for optimisation.
