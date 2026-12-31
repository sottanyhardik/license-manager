# Existing Design Audit (Phase A)

Branch `feature/fix-to-production`. Read-only audit of `frontend/src` (173 non-test `.tsx` files). Counts exclude test files unless noted. Static analysis only; nothing here was verified on a running server.

## 1. Stack and architecture

- React 19, Vite, Tailwind v4 (CSS-first, `@theme inline`), shadcn/Radix `new-york`, lucide-react, framer-motion (4 files), recharts, react-select (22 files), react-datepicker (3), cmdk, sonner.
- Three styling layers are loaded in `main.tsx` order: `index.css` (128 lines), `theme/tabler.css` (2,457 lines), `styles/tailwind.css` (449 lines). `App.css` (299 lines) is imported separately from `App.tsx`. Total 4 `.css` files in `src` plus `pages/masters/TradesListView.css` (18 lines) = 5 files, 3,351 lines. The project guideline says "only 4 exist"; it is 5.
- The Tabler theme is now a custom hand-rolled "premium enterprise theme", not upstream Tabler. It still defines ~99 Bootstrap-style class selectors (`.btn`, `.btn-primary`, `.card`, `.table`, `.badge`, `.form-control`) at `tabler.css:422` onward.
- Docs in `docs/ui-modernization/` track a migration from Bootstrap to Tailwind/shadcn. `tailwind.css:3-17` still says preflight is "intentionally NOT imported" while line 22 imports it and line 29 says it is "now fully enabled". The header is stale.
- `index.html:14` points at `/src/main.jsx`; the file is `src/main.tsx`. The build passes, so Vite or a plugin resolves it, but this needs confirming.
- Largest files: ItemPivotReport 1,956 lines, AllotmentAction 1,854, MasterList 1,763, TradeForm 1,644, LicensesTable 1,441, PlanningEditor 1,265, LedgerTab 1,159.

## 2. Tokens

Existing:
- `--tb-*` in `theme/tabler.css` `:root` (line 14 onward): brand 50/100/200/base/hover/active, neutrals, status (success/danger/warning/info with soft/text/border), type scale (11, 12, 13.5, 14.5, 16, 20, 26 px), spacing 4-32, control heights (32/36/40), table row 36, radii (6/8/10/14/pill), 5 shadow levels, focus rings, easing and 3 durations.
- Dark mode block `[data-theme="dark"]` at `tabler.css:259`.
- shadcn semantic vars (`--background`, `--primary`, etc.) in `tailwind.css:~38` alias `--tb-*`. Tailwind `dark:` variant is rewired to `[data-theme="dark"]` (`tailwind.css:27`).
- `theme/tokens.js`: `TONE_MAP`, `CHIP_TONE_MAP` (an alias of `TONE_MAP`), `ACTION_TONE_MAP`, `ACCENT_MAP`, `TEXT_TONE_MAP`, plus categorical palettes. Plain JS, not typed.

Conflicts:
- Four token namespaces coexist: `--tb-*`, shadcn semantic, Tailwind default palette, and ~42 legacy aliases (`--primary-color`, `--indigo-*`, `--text-primary`, `--border-default`, `--surface-*`, `--elevation-*`).
- Brand comment says "Deep Navy" but `--tb-brand` is `#0066CC` (bright blue). Focus ring `--tb-ring` is `rgba(26,58,82,.2)` (navy), not the brand blue. `--tb-overlay` is navy too.
- `components/ui/button.tsx:13-24` uses raw Tailwind palette (`bg-blue-600`, `border-slate-300`, `bg-white`, `bg-emerald-600`) rather than `--primary`. These do not flip in dark mode and do not match `--tb-brand` (`blue-600` is `#2563EB`, brand is `#0066CC`). Also in `switch.tsx` (2), `alert.tsx`, `dialog.tsx`, `select.tsx`.
- Tailwind raw palette classes in pages: 145 occurrences. Semantic token classes: 1,935.
- `tokens.js` falls back to hard-coded hex (`#B7E2BE`, `#FAC9A8`, `#F0B8B8`, `#BBD4ED`) for border vars that do exist in the dark and light blocks, so the fallbacks are dead and misleading.
- Two font loads: `index.html:10` (Inter 400-700) and `tabler.css:12` `@import` (Inter 300-700). The `@import` sits after other content and blocks render.
- Spacing tokens `--tb-sp-*` are used 0 times in TSX; the `--tb-*` variables overall appear 140 times in TSX.
- Radius: `--radius: 10px` (tailwind.css), `rounded-lg` in Button, token radii 6/8/10/14 in CSS. Button heights are 36/40/44 px (`h-9/h-10/h-11`) but the control contract says 32/36/40.

## 3. Component inventory

| Area | Shared | Duplicated or competing |
|---|---|---|
| Buttons | `ui/button.tsx` (57 imports, 180 `<Button`) | 194 raw `<button`; `.btn*` CSS classes; legacy `primitives/Button` exported by `ui/index.js` but file does not exist |
| Cards | `ui/card.tsx` (80 `<Card`) | 105 hand-rolled `rounded-* border` cards; `EntityCard.tsx` (254 lines); `.card` CSS |
| Badges | `ui/badge.tsx` (54) + `ConditionBadge` + `TONE_MAP` (7 files) | `ConditionBadge.tsx:7` and `TransferLetterForm.tsx:198-203` use their own hex maps |
| Tables | `DataTable.tsx` (11 importers) | 79 raw `<table` in 40 files; `AccordionTable`, `DetailTable`, `LicenseLedger`, `ItemReportTable` |
| Selects | `ui/select.tsx` (3 importers) | 22 files use react-select (`HybridSelect`, `AsyncSelectField`, `DebouncedAsyncSelect`, `item-async-select`, `SionAsyncItemSelect`); 31 native `<select` |
| Dialogs | Radix `ui/dialog.tsx` (11 importers) | 5 files with `fixed inset-0`: `ConfirmDialog.tsx:124` (z-1060), `LinkTradeModal.tsx:19`, `BoeMergeModal.tsx:19`, `LoadingFallback.tsx:23` |
| Page chrome | `PageHeader`, `EmptyState`, `StatCard` (in `components/`) | Same names exist as legacy `primitives/*`, listed in `ui/index.js`; barrel has 0 importers and 11 of 13 re-exports point at missing files |

`components/primitives/` holds only `DetailTable.tsx` and `EntityCard.tsx`; 6 imports of `primitives/` remain.

## 4. Layout and shell

- `layout/AdminLayout.tsx` (90 lines): TopNav + main (`#main-content`, `tabIndex=-1`), ARIA live region (line 39), sticky quick-action footer (line 49-51, inline `minHeight: 44`).
- `layout/Sidebar.tsx` (155 lines) is a legacy-looking component: 9 inline `style`s, `navLinkStyle` objects (line 18-24), JS hover handlers mutating `style.backgroundColor` (lines 26-32), fixed `width: "260px"`, `minHeight: 100vh`, `color: '#fff'` on a `--tb-card-bg` (white in light mode) background (line 23, 36-40), hard-coded shadow. White text on a white surface in light theme unless overridden elsewhere. Needs visual check; also unclear whether it is rendered, since TopNav is the primary navigation.
- Skip link: 6 references to "skip" exist in layout/components; `main` has an id.
- Content max width token `--tb-content-max: 1600px`.

## 5. Tables

- `DataTable.tsx` (342 lines): has skeleton rows, `scope="col"`, sticky head support. No virtualization (BACKLOG B010), no TanStack Table (B001).
- 79 native `<table` in 40 files vs 11 `DataTable` importers: most data grids are bespoke.
- Density: `--tb-table-row: 36px` defined; whether bespoke tables use it is not verified.
- `<th`: 407 total, 64 without `scope=` (16%). `scope=` appears 350 times.
- Heaviest inline-styled table code: `pages/reports/itemReport/ItemReportTable.tsx` (49 inline styles), `pages/reports/ItemPivotReport.tsx` (90).
- `overflow-x-auto` wrappers: 42.

## 6. Forms

- `FormField.tsx` (203 lines) is the shared wrapper; `htmlFor` used 72 times; `aria-live|invalid|describedby` 42 times total.
- No react-hook-form or zod (BACKLOG B002). `TradeForm.tsx` 1,644 lines, 22 inline styles; `AllotmentAction.tsx` holds 13+ filter fields in `useState` (B008).
- Selects: react-select styled via the JS `styles={{...}}` prop (`HybridSelect.tsx:123`, `SionAsyncItemSelect.tsx:140`) with its own theming, separate from shadcn `Select`. BACKLOG B005 notes Bootstrap-era class names.
- Filter system: `DataFilter.tsx` (68), `AdvancedFilter.tsx` (303), `filters/`, `ActiveFilters`, `DateRangeFilter`.
- Native `title=` tooltips: 234, vs the Radix `ui/tooltip.tsx` (53 lines).

## 7. Dialogs and drawers

- Radix `Dialog` (11 files) with `z-[1050]` overlay and `bg-black/50 backdrop-blur-[2px]` (`ui/dialog.tsx:20`).
- Custom overlays use z-[1060], z-[9999] (`LoadingFallback.tsx:23`), and own focus handling. A hand-rolled modal does not trap focus unless coded.
- `TaskDrawer.tsx` 772 lines with `TaskFAB` (inline styles using legacy tokens, BACKLOG B006). `ConfirmDialog.tsx` portals to body.
- Z-index scale: tokens 20/1000/1050 plus magic numbers 1060 and 9999.

## 8. Accessibility

| Metric | Count |
|---|---|
| `aria-label` | 202 in 66 files |
| `role=` | 92 |
| `sr-only` | 9 |
| `<th` without `scope` | 64 of 407 |
| `<div/span/tr onClick` (non-semantic click targets) | 4 |
| `outline-none` | 136; `focus-visible` 135 (roughly 1:1, needs per-site check) |
| `<img` | 2 |
| Skip link references | 6 |

- Muted text `--tb-text-muted: #A8B3BF` on white is about 2.1:1, `--tb-text-tertiary: #7A8899` about 3.7:1; both fail AA 4.5:1 for body text. Computed by hand from hex, unverified in render.
- Text below 12px: `text-[9|10|11px]` 51 uses, `--tb-fs-xs` is 11px.
- Hit targets: control contract min 32px, below the 44px guideline in ui-ux-pro-max.
- Dark mode status colors rely on `tabler.css:259` overrides; unverified contrast.

## 9. Responsive

- `sm:/md:/lg:/xl:` utility use: 303; responsive hide utilities: 40; `@media` in CSS: 12 (tabler) + 1 + 2 + 2.
- Tables use horizontal scroll (42 wrappers); no card-style mobile collapse found. Sidebar is fixed 260px with no breakpoint handling in `Sidebar.tsx`.
- Viewport meta present. No container queries observed.

## 10. Motion

- framer-motion in 4 files (`PageTransition`, `ErrorScreen`, `Login`, `PasswordReset`), all using `useReducedMotion`. Global `@media (prefers-reduced-motion: reduce)` in `App.css:297`, `tailwind.css:446`, `tabler.css:1907`: three copies. No `MotionConfig`.
- Motion tokens: `--tb-tx-fast/base/slow` (100/160/280ms) used in CSS; Button uses `transition-all` and `active:scale-95` (`button.tsx:7`), while `.btn:active` uses `scale(0.98)` (`tabler.css:438`).
- Sidebar uses an inline `transition: all 0.2s ease`.

## 11. Performance baseline (`npm run build`, built in 687 ms, pass)

Top 10 chunks (raw kB / gzip kB where known):

| # | File | kB | gzip |
|---|---|---|---|
| 1 | `css/index-S2PJfBfy.css` | 250.10 | 37.20 |
| 2 | `js/app-shell-dZq3Ogsk.js` | 354.81 | 117.80 |
| 3 | `js/vendor-react-gVyEQeHY.js` | 179.95 | 57.24 |
| 4 | `js/navigationUtils-BTXbUPwE.js` | 162.74 | 39.58 |
| 5 | `js/useStateManager-...esm.js` (react-select) | 83.04 | 29.14 |
| 6 | `js/MasterList-C20ImiGa.js` | ~34 gzip | 34.34 listed as gzip-ish |
| 7 | `js/LicensePlanningWorkspace` | | 24.75 |
| 8 | `js/MasterForm` | | 23.17 |
| 9 | `js/index-DiYQzbZZ.js` | | 20.93 |
| 10 | `js/ItemPivotReport` | | 19.98 |

Rows 6-10 figures are gzip (the raw column was not captured). 147 JS chunks; `navigationUtils` also ships a 28.69 kB CSS chunk. `dist` is 554 MB on disk (includes accumulated artifacts; not a transfer size). The 250 kB CSS bundle is dominated by `tabler.css`.
- `npm run typecheck`: pass (0 errors). `npm run lint`: pass, 0 errors, 9 warnings (unused vars).

## 12. Top 15 problems, ranked

1. Three competing styling systems (tabler.css 2,457 lines + tailwind + tokens.js) plus 42 legacy aliases; no single authority. `theme/tabler.css`, `styles/tailwind.css:38-60`.
2. `ui/button.tsx:13-24` and other primitives use raw Tailwind palette, bypassing `--tb-brand`; wrong brand blue and no dark flip.
3. 257 inline `style={{` in 41 files; worst `ItemPivotReport.tsx` (90), `ItemReportTable.tsx` (49), `TradeForm.tsx` (22).
4. 94 `!important` in `tabler.css` (e.g. line 798 font-family) show specificity wars with Tailwind.
5. 79 raw `<table` in 40 files vs 11 `DataTable` users; no shared table behaviour (sort, sticky, density, empty, scope).
6. 10 files over 1,000 lines and 23 over 500; page logic and presentation are fused.
7. Hard-coded hex in 7 TS files (26 hits): `ConditionBadge.tsx:7`, `TransferLetterForm.tsx:198-203`, `Sidebar.tsx:23`, react-select `styles` objects. Dark mode breaks there.
8. `Sidebar.tsx:18-40`: inline styles, JS hover mutation, `#fff` text on `--tb-card-bg`, fixed 260 px, no responsive handling.
9. Dead `components/ui/index.js` barrel exporting 11 missing primitives; two `PageHeader/EmptyState/StatCard` lineages.
10. Dialog fragmentation: Radix `Dialog` (11) vs 5 hand-rolled `fixed inset-0` overlays (`ConfirmDialog.tsx:124`, `LinkTradeModal.tsx:19`, `BoeMergeModal.tsx:19`); z-index 1050/1060/9999.
11. Two parallel select systems (react-select 22 files, 83 kB chunk, vs shadcn Select 3 files) plus 31 native selects.
12. 64 `<th>` without `scope`; 234 native `title=` tooltips (not keyboard or touch accessible); muted/tertiary text below AA contrast.
13. Duplicated tokens and CSS: reduced-motion block 3x, Inter loaded twice (`index.html:10`, `tabler.css:12`), 109 hex in `tabler.css`, 5 `.css` files vs the stated 4.
14. Sub-12 px text (51 uses of 9-11 px), 36-40 px controls, below the 44 px target; type scale has 7 steps with fractional sizes (13.5, 14.5) plus 287 arbitrary `[Npx]` values.
15. Stale/contradictory docs and config: `tailwind.css:3-17` preflight comment, `index.html:14` `main.jsx`, Bootstrap-era notes in BACKLOG B005/B018/B019; 140 `var(--tb-` uses in TSX vs 0 `--tb-sp-*`.

## Notes from installed skills relevant to an enterprise data app

- ui-ux-pro-max: contrast 4.5:1, 44x44 touch targets, no raw hex in components, semantic color tokens, no emoji icons, animate transform/opacity not width/height, dense dashboards use an 8-32 px spacing scale (`--density` flag), body text not under 12 px.
- impeccable: "operate" surfaces (apps, dashboards) prioritise scanability and consistency; brief wins over saturated-pattern warnings; sub-commands include audit, extract (tokens), typeset, adapt.
- Anthropic `frontend-design`: not installed. Only the ECC `frontend-design-direction` salvage exists (distinctive direction, avoid generic templates), which is lower priority than the product's data-density needs.

Not checked: runtime rendering, dark-mode screenshots, real contrast values, Lighthouse, per-route sizes beyond chunk list. Chunk rows 6-10 lack raw sizes.
