# Component Inventory

Full per-component blast-radius table (importer counts, lines, serving routes) is **ROUTE-INVENTORY.md §7**; this file adds the classification and the target composition. Counts re-checked 2026-12-31 where noted.

## Layers (current)
| Layer | Files | Notes |
|---|---|---|
| Primitives `components/ui/` | 17 shadcn/Radix files (button, card, dialog, dropdown-menu, input, select, tabs, tooltip, badge, checkbox, switch, skeleton, alert, label, separator, sonner, textarea) | no `sheet`/drawer, `table`, `popover` wrapper (popover, scroll-area dependencies installed but unwrapped) |
| Shell | `AppHeader`, `AdminLayout`, `CommandPalette`, `TaskFAB`, `TaskDrawer`, `PageHeader` (64, 29 importers) | `PageHeader` is the page-title slot |
| Data | `DataTable` (342, 8 importers), `DataPagination`, `AccordionTable`, plus ~40 bespoke report tables | no shared numeric/currency/date formatters verified |
| Filters | `ActiveFilters` (13 importers), `AdvancedFilter`, `DateRangeFilter`, `DataFilter` (dead), `filters/FilterPanel`, `DebouncedSearchInput` | |
| Selects | `AsyncSelectField`, `HybridSelect`, `DebouncedAsyncSelect`, `item-async-select` + `react-select` in 25 files, plus Radix `ui/select` | three select systems |
| Dialogs | Radix `ui/dialog`, `ConfirmDialog`, `useConfirmDialog`; custom `role=dialog` in BoeMergeModal, LinkTradeModal, TaskDrawer, CommandPalette | |
| Feedback | `EmptyState` (7), `ErrorScreen`, `ErrorBoundary`, `GlobalErrorBoundary`, `LoadingFallback`, `Skeleton`, `sonner` | `window.confirm` still in 6 files |
| Domain | `LicenseBalanceModal` (1059), `PlanningEditor` (1265), `TransferLetterForm` (432), `OwnershipDetailsModal`, `LicenseExportPanel`, `StatCard`, `EntityCard`, `DetailTable`, `ConditionBadge`, `AlertCard`, `Timeline` (dead) | |
| Icons | lucide-react + `Icon.tsx` (Bootstrap-name to icon map) | two vocabularies, one library |

## God components (restyling in place is the wrong tool)
ItemPivotReport 1956, AllotmentAction 1854, MasterList 1763, TradeForm 1644, LicensesTable 1441, PlanningEditor 1265, LedgerTab 1159, MasterForm 1137, LicenseLedger 1078, LicenseBalanceModal 1059. Plan: extract sections behind the existing props; **no calculation code is moved without a characterization test first**.

## Missing shared pieces (only what at least two screens need)
1. `Sheet` (Radix dialog as side drawer): C2, C4, C5, C9 in ROUTE-CONSOLIDATION.
2. One `Table` primitive with `scope`, sticky header, numeric column; `DataTable` extended, not replaced.
3. One role manifest (`authorizationRoles`) feeding routes, header, palette, MasterList.
4. `useUnsavedChanges` and submit-lock hooks, opt-in per form.
Not proposed: new chart/widget components, a form library, TanStack Table.

## Dead code (confirm zero importers, then delete)
`AllotmentFormModal` 524, `BalanceTab` 528, `FormField` 203 (0 importers re-checked), `DataFilter` 68, `Timeline` 48, `ServerError` page, `routes/config.js` `routes[]`. `Sidebar` already deleted in the working tree.
