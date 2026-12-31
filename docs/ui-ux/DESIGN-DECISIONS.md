# Design Decisions (Phase B) — awaiting owner approval

## 1. Identity: "Ledger"
Warm paper canvas, ink-navy structure, a single brass accent used sparingly (primary call-to-action highlights, active marker, "attention" states), hairline ruled tables, monospaced tabular figures for identifiers and amounts. Page titles are the only expressive element; everything else is quiet. No gradients, glass, or icon-in-circle KPIs.

## 2. Typography
| Role | Family | Notes |
|---|---|---|
| UI / body | IBM Plex Sans 400/500/600 | replaces Inter (loaded twice today) |
| Numbers, IDs, licence/BOE/IEC numbers, table numerics | IBM Plex Mono 400/500 + `font-variant-numeric: tabular-nums` | right-aligned in tables |
Scale (OVERRIDDEN by owner directive 2026-12-31): exactly four sizes, tokens `--font-xs/sm/md/lg` = 12/14/16/20 px (line heights 16/20/24/28). XS labels/breadcrumb/meta; SM body/forms/tables; MD section headings/nav; LG page titles. Weights vary, sizes do not. Tailwind `text-*` is restricted to xs/sm/base(md)/lg in `@theme`; `src/tests/typographyScale.test.ts` fails the build on any other size. Global header: `AppHeader` (was TopNav), fixed 60 px (`--app-header-h`). No sidebar exists in the app (the unused `Sidebar.tsx` was deleted); navigation is the AppHeader menus + command palette.
Self-host via `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-mono` (needs approval; removes the render-blocking `@import`).

## 3. Colour (light / dark), contrast measured (WCAG ratio)
| Token | Light | Dark | Check |
|---|---|---|---|
| `--background` (paper) | `#F7F5F0` | `#14181D` | |
| `--surface` (cards, tables) | `#FFFFFF` | `#1A2027` | |
| `--foreground` | `#1B1F24` | `#E8E6E1` | 15.2 / 14.3 |
| `--muted-foreground` | `#5B6470` | `#9AA3AE` | 5.5 / 7.0 |
| `--primary` Ink Blue | `#0B4A6F` | `#6FB3DB` | white-on-primary 9.45; dark 7.8 |
| `--accent` Brass (text) | `#8A5A00` | derive | 5.44 on paper |
| `--accent` Brass (fill, white text) | `#9A6200` | derive | 5.1 |
| success fg/bg | `#1E6B3A` / `#E7F3EA` | derive | 5.72 |
| danger fg/bg | `#A32020` / `#FBEAEA` | derive | 6.48 |
| warning fg/bg | `#7A4B00` / `#FFF3DC` | derive | 6.74 |
| info fg/bg | `#0B4A6F` / `#E4F0F7` | derive | 8.14 |
| border / hairline | `#DDD8CE` / `#2A323B` | | decorative; focus ring below |
| focus ring | 2 px `--primary` + 2 px offset | | ≥3:1 against adjacent colours |
"derive" dark status pairs are computed and checked in Phase C before merge. Light values above were computed with a script; none below 5.1:1.

## 4. Shape, spacing, elevation, motion
- Spacing 4-pt: 4, 8, 12, 16, 24, 32, 48. Radius 4 (inputs, chips), 6 (buttons, cards), 10 (dialogs). Elevation: hairline border by default; one popover shadow; one dialog shadow.
- Density: `data-density="compact|comfortable"` on the table; default compact 36 px rows on fine pointers, 44 px on coarse.
- Motion: 120 ms (hover/press), 180 ms (menus/dialogs), ease-out; transform/opacity only; zero `transition: all`; one global reduced-motion rule (replaces 3 copies).
- Z-index scale: base 0, sticky 10, header 20, dropdown 30, drawer 40, dialog 50, toast 60.

## 5. Architecture decisions
| # | Decision | Reason | Risk handling |
|---|---|---|---|
| D1 | One token file (`styles/tailwind.css` `@theme`) using shadcn semantic names; `--tb-*` and ~42 legacy aliases kept as thin aliases during migration, deleted when grep shows 0 users | 4 competing namespaces | no big-bang; per-token grep gate |
| D2 | `tabler.css` shrinks to compat aliases, then removed | 2,457 lines, 94 `!important` | route-by-route, tests per route |
| D3 | Fix `ui/*` primitives to use semantic tokens (not `blue-600`/`white`) first; every page then inherits the new look | audit problem #2 | primitives have tests; build + typecheck gates |
| D4 | Table family: `DataTable` (extended: sticky head/first column, density, empty/error/loading slots, numeric column type, `scope`) + `ReportTable` thin wrapper for the 40 bespoke tables; no TanStack Table adoption now | B001 high risk | adopt table per page with its tests; calculations untouched, formatting only |
| D5 | Dialogs: all through Radix Dialog; `Sheet` for drawers; `ConfirmDialog` API unchanged but reimplemented | focus trap/restore | keep prop API, add tests |
| D6 | Keep react-select, restyle once centrally (`selectStyles(tokens)`), no replacement | behaviour risk in 22 files | visual check per form |
| D7 | Navigation: keep TopNav + cmdk palette; decide Sidebar fate after confirming it is dead (inventory says it may be) | unverified | grep importers first |
| D8 | Forms: no react-hook-form/zod migration (changes validation architecture); add unsaved-change guard and submit-lock as shared hooks | "preserve validations" rule | opt-in per form |
| D9 | No virtualization until measured (B010) | do not optimise early | Phase F with numbers |

## 6. Explicit non-goals (preservation)
No API, route, role, calculation, model or export changes. No new controls that imply functionality that doesn't exist. Any functional change gets raised separately.

## 7. Approvals required before Phase C
1. Brand change (§3). 2. Fonts + 2 dependencies (§2). 3. D4/D6/D8 scope limits. 4. Sidebar decision (D7).
