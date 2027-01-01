# QA Report: UI modernization 3fdc33a9..HEAD (6a5193f3)

Agent 13, independent, read-only. Scope: `git diff 3fdc33a9..HEAD -- frontend/src` (65 files, +648/-1244, 24 non-merge commits).
Method: read the full diff (plus word-level diff for long one-line JSX), checked dependents, compared against 3fdc33a9 and against backend code.

## Gates (working tree = HEAD + 2 uncommitted peer edits: reactSelectSkin.ts, LicensePlanningWorkspace.tsx, untracked reactSelectSkin.test.ts)
| Command (cwd frontend/) | Result |
|---|---|
| `npm run typecheck` | 0 errors |
| `npx vitest run` | 126 files / 839 tests passed, 0 failed |
| `npm run build` | built OK, no errors |
| Playwright route suite | NOT RUN: nothing listens on :8000 (curl 000) and LM_USERNAME/LM_PASSWORD are unset |

## Verdicts
| Module | Verdict | Evidence / not verified |
|---|---|---|
| Login / reset | APPROVE WITH NOTES | Login.tsx:57-68 adds client validation only (form has `noValidate`, so it is reachable); POST `/auth/login/` body, token handling and redirect untouched. Note: a whitespace-only username is now blocked client-side (before: sent to API, rejected). PasswordReset.tsx: adds inline error, keeps old toast. Dark-mode panel via `text-current`. Not verified: rendered contrast (no browser run). |
| Dashboard | APPROVE | Dashboard.tsx:632-672: Days column removed, but the Status Badge already renders `Expired` / `${days} days` from the same `getExpiryDays`; no info lost. Heading-style changes only. |
| License (overview, ledger, download requests) | APPROVE WITH NOTES | LicenseDetailsHeader.tsx: `showExporter = !!exporterName && exporterName !== summary.importer` (strict string equality; hides only when identical, latestTransfer block still shown). R-1 below (ledger total-row colour). Empty-state copy changed "No trades found" -> "No licenses found ... Try clearing the purchase date range" (LicenseLedger.tsx): hint assumes the date filter is the cause. |
| BOE | APPROVE | BOETransferLetter: skeleton + Retry (refetch via `attempt`), "Total Items" detail kept (line 85). MasterList: `kpis` "Total <entity>" tile removed (MasterList.tsx, diff line ~1021) but the same count stays in the header description (`{totalRecords} records`, line ~966). `is_invoice` chip hidden only when `hideViewTabFilter` (entity bill-of-entries), the view tabs own that filter. Not verified: that tabs visibly show the active filter in every state (no browser). |
| Allotment | APPROVE | AllotmentPageHeader: raw `<button>` -> `Button` (props/handlers unchanged; both render `<button>` without forced type). AllottedItemsTable: only min-width and `bg-warning/10` token changes, no column removed. `<small>` -> `<p>` is outside the `<h1>`. |
| Trade | APPROVE | TradeForm.tsx: h6->h2 and label/wrap classes only. TradeConfigCard/TradeTransferLetter class-only. |
| Planning | APPROVE | SionAsyncItemSelect, SplitAllocationPreview, LicensePlanningWorkspace diffs are class/token only. Note LicensePlanningWorkspace.tsx and reactSelectSkin.ts currently have UNCOMMITTED peer edits outside this diff; I did not review them. |
| Reporting / Pivot | APPROVE WITH NOTES | See "Claim checks" 1 and 2. N-1 (non-presentational DEF-021 logic) and R-3 (shadow/border colour vs DESIGN.md). Word-diff of ItemPivotReport.tsx shows everything else is class/heading/token. |
| Reconciliation | APPROVE WITH NOTES | New `ReconQueryError` (role=alert + Retry) replaces a bare error paragraph in 6 tabs; grid 7-up at xl. Queries, mutations, endpoints untouched. Pre-existing bug P-1 found (not caused by this diff). |
| Masters | APPROVE WITH NOTES | GenericMasterCards now a `<Table>`: every `metadata.list_display` column is still rendered (`columns.map`), Details/Edit/Delete handlers identical (onEdit/saveFilterState/navigate/onDelete preserved), loading->skeleton, empty state kept. Notes: cells are `max-w-[28ch] truncate` with a `title` tooltip only for >28 chars (touch devices cannot hover; long JSON/object values are clipped visually); `humanizeSearchFields` limits the search placeholder to 4 fields (placeholder copy only, AdvancedFilter.tsx:296 is its sole use). |
| Admin | APPROVE WITH NOTES | AdminLayout: see R-2. UserList role badges now all `secondary` (colour-coding by role removed, label text kept via ROLE_LABELS); unused ROLE_BADGE_* imports dropped. |
| Design System | APPROVE WITH NOTES | ui/*: Input h-10->h-9 (h-11 on coarse pointer), Select/Tabs/Card/Dialog re-skinned; Tabs is now underline style (all `Tabs` consumers change look, API unchanged). Button gained `loading` (R-4). `ErrorState` new, ErrorScreen delegates to it (same props). tabler.css -770 lines: I extracted all 99 class names that vanished and grepped src for usage as class tokens: none in use (the earlier `.entity-card.tone-*` loss was already fixed by a83c90e7). Dead rules remain (`.app-shell__quick-actions`, `.footer-action-label`, tabler.css:1631/1071), harmless. Not verified: visual dark/light pixel review (no browser run). |

## Claim checks
1. Dashboard "Expiring soon" Days column: confirmed no information loss (Badge carries the same value; see above).
2. Pivot header counts (ItemPivotReport.tsx:657-670): for the grouped response (`reportData.groups` is an array) licence count = `(global_summary||summary).license_count ?? grand_total.license_count` and notifications = `groups.length`. The Total Summary tab reads the same object (`summary={reportData.global_summary || reportData.summary}`, line 856), so header and tile agree by construction. The legacy `licenses_by_norm_notification` branch is retained as fallback (backend still emits it, item_pivot_report.py:1290). Before 3fdc33a9 the header only summed the legacy key, which the grouped shape does not carry. Singular/plural handled. I could not compare against a live response (backend down).
3. Master tables expose all previously shown fields (see Masters). Caveat above on truncation.
4. BOE "Total" tile and "Is Invoice False" chip: removals are duplicative as described under BOE.
5. Exporter hidden when equal to importer: confirmed, strict equality (so case/whitespace variants still show).

## Data-mismatch investigation: Missing BOE tab "No unmatched BOEs" vs tile "Unmatched BOE = 152"
Conclusion: PRE-EXISTING, NOT introduced by these changes, and the counts are not contradictory; the tile is wired to the wrong tab.
- backend/apps/reconciliation/services/queries.py:472-474: `unmatched_invoice = distinct trades in missing_boe()` (SALE trades with no BOE) and `unmatched_boe = len(missing_invoice())` (BOEs with no invoice number). So "Unmatched BOE" counts what the **Missing Invoice** tab lists, and "Unmatched Invoice" counts what the **Missing BOE** tab lists.
- frontend/src/pages/ReconciliationPanel.tsx:160-161: "Unmatched BOE" tile `onClick` -> `setActiveTab("missing-boe")`, "Unmatched Invoice" -> `"missing-invoice"`. Crossed. Clicking the 152 tile therefore opens the tab that queries `reconciliation/missing-boe/` (0 rows -> "No unmatched BOEs", MissingBoeTab.tsx:72).
- Identical lines exist at 3fdc33a9 (`git show 3fdc33a9:frontend/src/pages/ReconciliationPanel.tsx` lines 160-161; MissingBoeTab emptyMessage line 72); backend queries.py untouched since 0ab5a29b/b82a7c2c. The diff only changed error handling and grid classes in these files.
- Fix (not applied, read-only): swap the two `setActiveTab` targets (or swap the summary keys), and reword the empty message on MissingBoeTab ("No trades without a BOE"). Not verified live: the 152 figure itself (backend not running), so the value is inferred from code.

## Regressions and notes
| ID | Severity | Where | Finding |
|---|---|---|---|
| P-1 | Medium (pre-existing) | ReconciliationPanel.tsx:160-161 | Summary tiles route to the wrong tabs (above). |
| R-1 | Low | LicenseLedger.tsx:338-352 | Company total row: emerald-300 / red-300 cues replaced by `text-primary-foreground` everywhere; line 350 is now a dead ternary (`>= 0 ? "text-primary-foreground" : "text-primary-foreground"`). Profit vs loss is distinguished only by the `+` sign and the minus in `fmt`; purchase vs sale column colour lost. Colour-only cue dropped deliberately for contrast, but clean up the ternary. |
| R-2 | Low | layout/AdminLayout.tsx | Footer quick actions (New License / New Allotment / New BOE / Reports) removed; footer now only renders while `parsingStatus` is set. Create actions remain in MasterList `primaryAction` (role-gated) and CommandPalette.tsx:41-43; Reports in reportCatalog.ts:15. Functionality moved, not lost, but an always-visible mobile create shortcut is gone. TaskFAB `bottomOffset` now 16 or 64 (was 44). |
| R-3 | Low | ItemPivotFilters wrapper `shadow-sm`; ItemPivotReport `border-l-red-600`; Card-like shadow in ItemPivotFilters | DESIGN.md:16 says shadows only on overlays, raw palette colour remains. Cosmetic. |
| R-4 | Low (latent) | components/ui/button.tsx:43-60 | `disabled` is destructured and, when `asChild`, no longer forwarded. No current asChild caller passes `disabled` (checked all 8 asChild uses), so no live break, but `<Button asChild disabled>` silently loses it. |
| N-1 | Note | itemPivotReportUtils.ts:89-106, 119-140 (DEF-021, c34cd8cd) | Not presentational: `itemSummaryDisplayRows` changes which rows are shown, sets per-item `balance_cif: null` (blank) and computes `unit_price = summaryUnitPrice(planned_cif, available_qty)`, and `sumItemSummaryGroups` now carries separate subtotal rows. This is display-side reshaping of backend data that breaks the "no calculation changes" rule in letter, though it is covered by a new unit test (itemPivotReportUtils.test.ts, 2 cases) and leaves SUBTOTAL unchanged. Needs explicit owner sign-off as a DEF fix, not a UI restyle. |
| N-2 | Note | Login.tsx:57-68 | Whitespace-only username short-circuits before the API (behaviour change, benign). Password reset inline error text says "Check the address", which is unrelated to user enumeration because the old toast already fired on any failure. |
| N-3 | Note | GenericMasterCards.tsx | 28ch truncation; numeric right-align only for decimal or grouped numbers (zero-padded IDs stay left). |

No change found to: API calls (no request path/payload diffs outside the new Retry re-fetch of the same endpoints), auth/session logic (`AuthContext`, `api/axios.js`, routes untouched), validation beyond the login client-side check, or balance/allotment calculation code other than N-1.

## Not verified
Live API responses (backend down, no credentials in env), Playwright route/responsive suite, rendered light/dark/mobile pixels and contrast (no screenshots taken by me; I relied on diffs and gates), the uncommitted peer edits to reactSelectSkin.ts and LicensePlanningWorkspace.tsx, accessibility scans.
