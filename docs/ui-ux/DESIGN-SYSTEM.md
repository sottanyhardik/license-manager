# Design System ("Ledger") — specification for Phase C

Source of truth: CSS variables in `frontend/src/styles/tailwind.css` (`:root`, `[data-theme="dark"]`), exposed to Tailwind through `@theme inline`. Values: see DESIGN-DECISIONS §2-§4. Components must use semantic classes (`bg-surface`, `text-muted-foreground`, `border-border`, `bg-primary`); raw palette classes and hex are lint-flagged outside the token file.

## Components (all in `components/ui/`, shadcn pattern, CVA variants)
| Component | Variants / contract |
|---|---|
| Button | primary, secondary, ghost, destructive, link; sizes sm 32 / md 36 / lg 44; `loading` disables + `aria-busy`; icon button requires `aria-label` |
| Input, Textarea, Select, Combobox (react-select restyled), DatePicker (react-datepicker restyled) | 36 px, 44 on coarse pointers; label, hint, error slots; `aria-invalid`/`aria-describedby` wired by `FormField` |
| Checkbox, Radio group, Switch | 24 px hit area minimum |
| Tabs | underline style, arrow-key nav (Radix) |
| Badge/StatusChip | tones: neutral, info, success, warning, danger, brass; text + icon, never colour alone |
| Tooltip | Radix, 400 ms delay, not for essential info |
| Dropdown, Popover, Command | Radix / cmdk |
| Pagination | page size, range text "1-50 of 1,204", keyboard operable |
| Table family | `DataTable`, `ReportTable`; sticky header, optional sticky first column, `numeric` column (right, mono, tabular), density, skeleton/empty/error slots, `scope` automatic, row actions in a labelled menu |
| Card | surface + hairline, header/body/footer slots; KPI `StatCard` (label, value mono, delta) |
| Dialog / Sheet / ConfirmDialog | Radix, focus trap + restore, Esc, outside-click closes only non-destructive; bottom-sheet on ≤640 px |
| Toast | sonner, `role=status`/`alert` by severity |
| EmptyState / ErrorState / Skeleton | one each; reuse across all routes |
| Breadcrumbs | in `PageHeader`, collapses to parent link on mobile |

## Layout
- **Shell:** TopNav (permission-filtered modules, cmdk search, notifications, user menu) + `main#main-content`; skip link first. ≥1024 px horizontal module nav with grouped menus; <1024 px a Sheet menu.
- **PageHeader:** breadcrumbs, title (24/32), description, primary action slot, secondary actions menu.
- **Content container:** max 1600 px, 24 px gutters (16 on mobile). **Toolbar:** search + filters + density + export on one row, wraps under 768 px.
- **Forms:** two-column grid ≥1024 px grouped in fieldset/legend sections, single column below; sticky action bar with Save/Cancel, dirty-state guard, submit lock.

## Responsive rules
Breakpoints 360/390/430 (mobile), 768, 1024, 1366, 1440, 1920. Tables scroll horizontally inside a labelled region with sticky first column; ≤640 px report tables keep scroll (no card reflow for numeric ledgers, where comparison matters); list/master screens may use stacked rows.

## Accessibility contract
WCAG 2.2 AA: visible 2 px focus ring; ≥4.5:1 text, ≥3:1 UI; 24 px minimum target (44 on coarse pointers); labels on every control; one `h1` per page, no skipped levels; status via text+icon; `aria-live` for async results; reduced-motion honoured globally.

## Migration order (Phase C)
1. Tokens + fonts (aliases keep old names working). 2. Fix `ui/*` primitives. 3. Table family, dialogs, select skin, StatCard/PageHeader/EmptyState (delete duplicate lineage and dead `ui/index.js`). 4. Shell. 5. Pages (Phase D), shared `MasterList`/`MasterForm` last. Gate for each step: typecheck, lint, vitest, build, Playwright screenshot diff.
