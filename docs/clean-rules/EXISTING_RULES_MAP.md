# Existing Rules Map: frontend-embedded rules

_Merged from `audit-parts/` on 2027-01-01 (branch feature/fix-to-production). Code-read only: no tests run, no DB queried; line numbers as of audit._

Rules in React that must consume a backend authority.

## License / DFIA / CIF-FOB-FX (LIC)

| # | Rule | File:line | Backend counterpart | Status |
|---|---|---|---|---|
| F-1 | Default CIF/FOB billing % = 7.9 | constants.js:80-81; pages/TradeForm.tsx:149,390 | trade/models.py:551 `pct` default 0; no backend default | Hard-coded business rate in React (and literal duplicated, constants unused there) |
| F-2 | CIF_INR <-> exchange rate auto-calc (2dp) | pages/TradeForm.tsx:473-483 | trade/models.py:560 (amount only); rate stored 4dp | Float, 2dp, conflicts with C-8 |
| F-3 | Expiry banding 30/7/15 days; "expiring soon" link window 30d | pages/Dashboard.tsx:86-88,173-174,276-281; constants.js:16 (30) | dashboard.py:105-150 (30d), expiring report | Hard-coded; two conflicting warning constants (D-11) |
| F-4 | Dashboard query uses `is_expired=False&is_null=False` for "active" | pages/Dashboard.tsx:281,426,480 | filtersets.py:165 (active = is_active AND NOT is_expired; no null exclusion) | "Active" card count (excludes null) vs list (same params) consistent only if is_active ignored |
| F-5 | Planned CIF = qty x unit price (2dp), reverse qty = min(cif/price, remaining) (3dp) | components/planning/PlanningEditor.tsx:62-64,770-778 | license/services/plan_* (planning) | Duplicate of backend planning math (float) |
| F-6 | Allotment CIF = round2(min(qty, max) x unit price) | pages/AllotmentAction.tsx:587-589 | allotment/models/core.py:138-158 (ROUND_HALF_UP, server) | FE preview; server authoritative (D-A cap) |
| F-7 | Invoice allocation split math (qty/CIF budgets, round2) | pages/license-balance/allocationMath.ts:19-66 | reconciliation (out of scope) | FE computes allocation amounts client-side |
| F-8 | Group total CIF (editable) in transfer letter | components/TransferLetterForm.tsx:76,332-341 | none | FE only, float sum |
| F-9 | Progress % `min(100, round(alloted/required x 100))` | pages/allotmentAction/AllotmentSummaryCard.tsx:13-14 | allotment balanced_quantity (allotment/models/core.py:175) | Display only |
| F-10 | Currency display: `$` prefix for CIF, INR for FOB/INR | PlanningEditor.tsx:63; utils/numberFormatter.js:67-82 | - | USD/INR assumed by label; no currency field check (`LicenseExportItemModel.currency` exists, models/core.py:904, unused in balance math) |

## BOE / Allotment / Reconciliation / Trade (BAR)

| FE file:line | Rule embedded | Mirrors backend? | Issue |
|---|---|---|---|
| `pages/masters/hooks/useMasterFormCalculations.ts:140-146` | cif_fc = unit x qty `toFixed(2)` | ALT-01 | float; `toFixed` is not HALF_UP on binary values (e.g. 1.005 -> "1.00") |
| `:150-156,172,187-193` | unit = ceil(cif/qty x 1000)/1000 | ALT-02 | float ceil; recomputed even when unit price exists, conflicts C-01 |
| `:160-175` | cif_fc = cif_inr / rate | **no backend rule** | backend has none, recalculates cif_inr from cif_fc; cif_inr input is not preserved |
| `:177-183` | cif_inr = cif_fc x rate | ALT-03 | float |
| `:79-103` | BOE rate taken from first allotment if BOE rate empty | BOE-03 | differs from BOE derived-from-rows rule |
| `pages/license-balance/allocationMath.ts:16-72` | EPS 0.005; qty and cif independent budgets; `round2` on qty | REC-01/02 | qty 2dp vs 3dp (C-09); server has no tolerance |
| `pages/tradeFormHelpers.ts:24`, `TradeForm.tsx:141,382,1356` | HSN hardcoded `49070000` | TRD-10 | hardcoded, read-only field |
| `TradeForm.tsx:474` | cif_inr = cif_fc x exc_rate `toFixed(2)` | none | float |
| `TradeForm.tsx:482` | exc_rate = round2(cif_inr/cif_fc) | none | 2dp vs model 4dp (C-11) |
| `TradeForm.tsx:447,503-515` | reverse-calc rate/pct 3dp | DEF-009 | C-10 |
| `TradeForm.tsx:527-532` | invoice total = float sum | TRD-02 | no roundoff (C-12) |
| `pages/tradeFormHelpers.ts:79-102` | amount by mode, exact BigInt half-up | TRD-01 | identical (good) |
| `pages/allotmentAction/AvailableLicenseCard.tsx:77-85,127-144` | average rate = actual_cif/actual_qty `toFixed(2)`; Max $ = `remainingRequirementCif || maxAllocation.value` | ALT-11 | display-side derivation; `||` treats 0 as missing so a genuine 0 remaining shows fallback max |
| `pages/allotmentAction/AllotmentSummaryCard.tsx:13` | progress = round(allotted/required x 100) capped 100 | none | display only; float |
| `pages/reconciliation/reconciliationHelpers.ts:41-46` | `fmtNum` 2dp default via `Number()` | - | qty shown 2dp though 3dp stored |
| `pages/reconciliation/reconciliationHelpers.ts:79-87` | action metadata labels (LINK, IGNORE, MARK_PENDING, MERGE_BOE, RECALCULATE) | backend `ReconciliationLog.ACTION_*` | backend also has ALLOCATE, HIDE_BOE, RESTORE_BOE, WARNING_*; only fallback chip shown |

Unchecked in FE: `pages/boe/BoeWorkspace.tsx`, `BoeMergeModal`, `TransferLetter*`, `TradesWorkspace` (no numeric rules found by grep).

## SION / Planning / Pivot / Item Report (SPP)

| # | Rule | File:line | Mirrors backend? |
|---|---|---|---|
| F1 | CIF restriction options 2/3/5/10 % hardcoded | `AllocationStrategyEditor.tsx:251-254,361-366`; `LicensePlanningWorkspace.tsx:376` | Yes (`serializers/incentive.py:426`); duplicated |
| F2 | Percentages must total 100, tolerance 0.001, `parseFloat` sum | `AllocationStrategyEditor.tsx:295,384` | Backend exact 100 (C11) |
| F3 | Price format regex `^\d+(\.\d{1,2})?$`, non-negative | `pages/planning/ruleFormValidation.ts:48-52` | Backend DecimalField(15,2) |
| F4 | Unit-value band validation (string compare, min<max, overlap) | `ruleFormValidation.ts:14-28,80+` | Backend `serializers/incentive.py:560-585` |
| F5 | Item Summary unit price = planned CIF / balance qty; subtotal = weighted on sums | `itemPivotReportUtils.ts:67,117-125` | Excel yes; JSON no (C7) |
| F6 | Item Summary row merge/split by category bucket, summing client-side in JS Number | `itemPivotReportUtils.ts:74-146` | Backend `item_pivot_item_summary.py` aggregates separately; two aggregators |
| F7 | Pivot min_balance default 200 | `itemPivotReportUtils.ts:17` | Backend default 200 (`views/item_report.py:140`); pivot default in `item_pivot_report.py` |
| F8 | Planner row qty cap `max = available - other splits`, tolerance 1e-6; qty from CIF `min(c/p, max)` | `PlanningEditor.tsx:335-336,772-776` | Backend `_group_capacity`/`normalize_requested_plan`; float epsilon vs exact Decimal |
| F9 | CIF = qty x price rounded to 2dp via `Math.round(x+EPSILON)`; unit price display = plannedCif/planned | `PlanningEditor.tsx:63-65,1120` | Backend half-up Decimal; JS may differ on .xx5 edges |
| F10 | Legacy pivot rendering computes `toFixed` on float totals, 3dp qty / 2dp CIF / 4dp unit price | `ItemPivotReport.tsx:1206-1346,1421-1450` | Display only; 4dp vs 2dp unit price inconsistent |
| F11 | Restriction percentage parsed from `condition_type` ("NN%") | backend `item_pivot_report.py:1646` (dead path) | Condition-sheet rule |

## Dashboard / Reports / MVs / Celery / Backfills (RDH)

| Rule | Location | Note |
|---|---|---|
| Expiry window 30 / critical 7 days | FE/pages/Dashboard.tsx:86-87 | Duplicates backend 30-day window; 7 has no backend counterpart |
| Critical count from top-5 list | Dashboard.tsx:397-412 | Bug (C5) |
| Days-to-expiry fallback `Math.ceil((d - now)/86400000)` | Dashboard.tsx:162-167 | Local-time based; diverges from backend `days_to_expiry` around midnight |
| Item Pivot `min_balance` default 200 | FE/pages/reports/itemPivotReportUtils.ts:17 | Must match backend item_pivot_report.py:586 |
| Copy text "Excludes licenses with balance < 100" | FE/pages/reports/ExpiringLicenses.tsx:20, ActiveLicenses.tsx:20-21 | Hardcoded description of backend rule |
| Expiring "30 days or less" option | FE/pages/reports/ItemPivotFilters.tsx:118 | Backend value `expiring_soon` |
| Totals via `Number()` sums | itemPivotReportUtils.ts:120,140,146; C969EntitlementTable.tsx:175 | Float addition of CIF/qty on the client; no rounding policy; display may differ from backend Decimal totals |
| Summary unit price `plannedCif/balanceQty` | itemPivotReportUtils.ts:67 | Client-side price derivation |
| Date/`toLocaleString("en-US", 2dp)` money format | Dashboard.tsx:142-160 | Display only |

## Frontend (FE)

| Rule | FE location | Backend authority to consume |
|---|---|---|
| Allotment cif/unit/INR derivation | useMasterFormCalculations.ts:115-176 | allotment/models/core.py:149-158 (expose a preview endpoint or return derived fields) |
| Trade amount (two float copies) | NestedFieldArray.tsx:143-158; TradeForm.tsx:495-515 | trade/models.py:558,632 (keep only tradeFormHelpers BigInt, or call a calc endpoint) |
| Trade total | TradeForm.tsx:528-533 | trade/models.py:372-374 (recompute_totals) |
| DFIA +1y expiry, registration number | useMasterFormCalculations.ts:22-41 | license model/serializer (needs owner-confirmed rule) |
| Incentive +2y | useMasterFormCalculations.ts:44-53 | license/models/core.py:2192 |
| Expiry severity 7/15/30 | Dashboard.tsx:86-90 | dashboard.py:131-150 (return severity/days_to_expiry already partly returned) |
| Plan status fallback + epsilons | PlanningEditor.tsx:213-285 | backend presentation_status/operational_status |
| %-pool sum to 100 | AllocationStrategyEditor.tsx:295,384 | BE enforcement (owner decision: at allocation) |
| Allocation distribution across BOEs | license-balance/allocationMath.ts | BE allocation service (single authority) |
| Common-balance licence detection | LedgerTab.tsx:494-520 | ledger balance convention (docs/decisions/LEDGER_BALANCE_CONVENTION_DECISION.md) |
| Ledger/item-report totals | LedgerTab.tsx; ItemReportTotalsBar.tsx; ItemReportTable.tsx; licenseLedgerData.ts:185 | API summary fields (total_*), no client re-sum |
| Item-pivot summary unit price, RUTILE column | itemPivotReportUtils.ts:26-64 | pivot engine (planned_cif / balance_qty computed server-side) |
| HSN 49070000 | tradeFormHelpers.ts:25, TradeForm.tsx:141,382,1356, constants.js:37 | trade/models.py:532 |
| Role->entity write map | MasterList.tsx:151-166; roleConstants.js | backend permission classes / roles endpoint |
| Field validators | utils/formValidation.js | DRF serializer errors |
| Session timers | AuthContext.tsx:24-26 | JWT settings |

