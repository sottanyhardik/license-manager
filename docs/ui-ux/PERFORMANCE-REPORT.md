# Performance Report (updated 2026-12-31)

Scope: build-output size, measured with `vite build --outDir /tmp/dist-perf --emptyOutDir` on the working tree (so the numbers include the other session's uncommitted work as well as mine). **No runtime measurement was done**: no Lighthouse, LCP, profiler or request-count run. Nothing here claims a speed-up. The original static observations are kept below as "Baseline observations".

## 1. Build size, before and after

Baseline = the build listed in EXISTING-DESIGN-AUDIT.md (done before any change). Chunk graphs differ between the two builds (the baseline build listed 147 JS chunks from a `dist` with accumulated artefacts; a clean build now emits 62), so only same-named files are compared directly.

| File | Baseline raw kB | Baseline gzip | Now raw kB | Now gzip | Change |
|---|---|---|---|---|---|
| CSS bundle (`index-*.css`) | 250.10 | 37.20 | 295.81 | 42.26 | +45.7 raw, +5.1 gzip |
| `app-shell` | 354.81 | 117.80 | 446.60 | 148.18 | +91.8 raw, +30.4 gzip |
| `vendor-react` | 179.95 | 57.24 | 179.95 | 57.24 | 0 |
| `ItemPivotReport` | n/a | 19.98 | 80.34 | 19.58 | gzip -0.4 |
| `LicensePlanningWorkspace` | n/a | 24.75 | 69.10 | 18.13 | gzip -6.6 |
| `TradeForm` | n/a | n/a | 52.44 | 10.82 | |
| new entry `index-*.js` | not in top 10 | 20.93 (a different `index` chunk) | 817.90 | 222.17 | not comparable, identity not checked |

Clean build total: 2.8 MB, 62 JS chunks, 35 woff2 files (394 KB on disk; fonts load by unicode-range, so a page fetches only the faces it uses, not measured).

**Reading it honestly:** CSS and `app-shell` both grew. Part of the CSS growth is attributable: 35 `@font-face` blocks for IBM Plex take 13.8 KB raw, and the dark-theme palette shim about 8.2 KB raw; the remaining ~24 KB is not attributed (tokens, Radix/Table/Sheet styling, the other session's work). The `app-shell` growth is not attributed either; it overlaps the other session's route-consolidation commit and my shared Radix Dialog / Table / react-select skin. Google Fonts requests were removed from `index.html` (two render-blocking external font requests gone); that is a network-path change I did not time.

## 2. Changes with a performance angle

| Change | Effect | Evidence |
|---|---|---|
| Fonts self-hosted via `@fontsource` (Google Fonts links removed, double Inter load gone) | removes external font fetches | `index.html`, `main.tsx`; not timed |
| `ConfirmDialog`: about 60 lines of manual focus/scroll-lock code replaced by Radix | less custom code; no size claim | commit aac66b55 |
| Table primitive used by about 40 files | shared code, no virtualization (decision D9: only after measurement) | |
| Dark shim and faint-text rule are plain CSS (no JS) | about 8 KB raw CSS | `dist` CSS inspection |
| react-select styling in one module | no runtime change expected | |

## 3. Quality gates at the time of writing

Typecheck: no errors in files I changed (the other session had in-flight type errors in `AllotmentAction` at times). ESLint: 0 errors. Vitest: 91 files / 629 tests passing on the last run (one earlier run in the same session failed 1 test while the other session was editing; the next run passed). `typographyScale.test.ts` fails the build on any fifth font size.

## 4. Not measured (needed before any performance claim)

1. Lighthouse / LCP / TBT for the P0 routes with seeded real-shaped data.
2. Request counts and duplicates per route (32 files use `useQuery`, the rest raw axios / `useApiCall`).
3. React Profiler on `MasterList` filter typing and `TradeForm` entry.
4. Why `app-shell` grew +91.8 KB raw (bundle analyzer diff against the baseline commit `a7b76908^`), and what the 817.9 KB `index-*.js` chunk is.
5. `exceljs` / `jspdf` load only on export click (P3 below is still unverified).
6. Impact of the CSS growth (+5.1 KB gzip) on first paint: probably small, not measured.

## Baseline observations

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
