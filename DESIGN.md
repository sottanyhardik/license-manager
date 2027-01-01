# DESIGN.md — License Manager (single source of truth)

All agents and contributors MUST follow this file. Tokens live in `frontend/src/theme/tabler.css` (`--tb-*`, light + dark), aliased to shadcn names in `frontend/src/styles/tailwind.css`; this file states the rules. Detail/rationale: `docs/ui-ux/DESIGN-DECISIONS.md`, `docs/ui-ux/DESIGN-SYSTEM.md`. Reference systems (read-only inspiration): `docs/transformation/reference/{linear.app,stripe,retool}/DESIGN.md`.

## Philosophy — "Ledger"
Premium enterprise back-office. Warm paper canvas, ink-blue structure, ONE brass accent used sparingly (active marker, attention). Dense, calm, scannable. No decoration without function; no gradient hero cards, no emoji, no nested cards, no duplicated data. Numbers are first-class: mono, tabular, right-aligned.

## Typography
- UI: IBM Plex Sans 400/500/600. Numbers/IDs (licence, BOE, IEC, amounts): IBM Plex Mono + `tabular-nums`.
- Exactly four sizes: `--font-xs/sm/md/lg` = 12/14/16/20 px (line-height 16/20/24/28). XS labels/meta; SM body/forms/tables; MD section headings/nav; LG page title. One `h1` per page, no skipped levels.

## Colour (semantic classes only — never raw hex/palette classes outside the token file)
`bg-background` (#F7F5F0 / #14181D), `bg-card`/surface (#FFF / #1A2027), `text-foreground`, `text-muted-foreground`, `bg-primary` ink blue (#0B4A6F / #6FB3DB), `brass` accent, `success/warning/danger/info` pairs, `border-border`. Status is always text + icon, never colour alone. Light and dark must both pass WCAG AA.

## Spacing, borders, shadows, radius
4 px base grid (4/8/12/16/24/32). Content container max 1600 px, gutters 24 (16 below 768 px). Hairline 1 px `border-border` for structure; shadows only on overlays (popover, dialog, sheet). Radius `--radius` 8 (sm 4, md 6, xl 12).

## Layout & navigation
Shell (`layout/AdminLayout.tsx`) = `AppHeader` (dark top bar: brand, command-palette search `⌘K`, theme toggle, user menu) + `AppSidebar` (permission-filtered grouped navigation, Dashboard first, collapsible 240/56 px, state kept in `sidebar-collapsed`) + `main#main-content`; skip link first. The sidebar shows at ≥901 px; at ≤900 px it is hidden and `AppHeader` shows a hamburger that opens a focus-trapped drawer with the same groups plus Search / Profile / theme / Sign out. Content container: `main > .container-fluid`, max 1600 px (`--tb-content-max`), gutters 16 px below 768 px and 24 px from 768 px up. `PageHeader`: breadcrumbs, title, description, primary action, secondary actions menu. Tabs: underline style, arrow-key nav; tabs for sibling views of ONE record only. Do not add navigation duplicating the shell.

## Tables
Use `DataTable`/`ReportTable` only. Sticky header, optional sticky first column, numeric column right/mono/tabular, density toggle, skeleton/empty/error slots, server pagination with "1–50 of 1,204", row actions in a labelled menu, horizontal scroll inside a labelled region on small screens.

## Forms
Label on every control; hint/error slots via `FormField` (`aria-invalid`, `aria-describedby`). Two columns ≥1024 px in fieldset/legend groups, one below. Sticky action bar (Save/Cancel), dirty-state guard, submit lock, inline validation + error summary. Input 36 px (44 on coarse pointers).

## Buttons
primary (one per view), secondary, ghost, destructive, link; sm 32 / md 36 / lg 44. `loading` => disabled + `aria-busy`. Icon-only needs `aria-label`.

## Modals / drawers
Radix Dialog/Sheet, focus trap + restore, Esc closes, outside-click closes only non-destructive; ConfirmDialog for destructive actions; `Dialog` renders as a bottom sheet (rounded top, full width, slide-up) at ≤640 px. Create/edit prefers drawer over list.

## Responsive
Test widths 390 / 768 / 1440. Shell switches sidebar <-> drawer at 901 px; gutters change at 768 px; dialogs become bottom sheets at 640 px. Numeric ledgers keep horizontal scroll (no card reflow). No horizontal page overflow at any width.

## Accessibility (WCAG 2.2 AA)
2 px visible focus ring; text ≥4.5:1, UI ≥3:1; targets ≥24 px (44 coarse); full keyboard operation; `aria-live` for async results; reduced-motion honoured.

## Loading / error / empty
Skeleton for loading (no layout shift), `ui/ErrorState` (title, message, Retry, `role=alert`) for API failure; `ErrorScreen` (401/403/404) wraps it (never a blank page), `EmptyState` with next action. Toasts via sonner; `role=alert` for errors.

## Interaction
Immediate feedback (<100 ms pressed state), optimistic UI only where reversible, URL-synced filters/tabs/pagination, debounced search.

## Hard rules for agents
1. Reuse `components/ui/*` and shared layouts; create new shared components only via the Design System owner.
2. Never edit business calculations, services, serializers' logic, migrations.
3. Only edit files you own (`docs/transformation/MODULE_OWNERSHIP.md`).
