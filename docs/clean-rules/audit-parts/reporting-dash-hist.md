# Audit: Dashboard, Reports/Exports, Materialized Views, Celery, Signals, Backfills, DB Constraints

Scope: read-only. Paths are relative to repo root. `BE`=backend/apps, `FE`=frontend/src. Proposed IDs use prefix `RDH-`.
Existing docs consulted: docs/MASTER_CALCULATION_REGISTER.md (BAL-001..005), docs/decisions/LEDGER_*.md. Approved decisions (HSN/SION Not-verified, Item Pivot D1-D4, D-A..D-F, single-org tenancy) not re-litigated.

## 1) Rules table

| ID | Name | Domain | Description | Inputs -> Outputs | Implementation locations | Identical? |
|---|---|---|---|---|---|---|
| RDH-001 | Null-DFIA threshold | Licence flags | `is_null = balance_cif < 100` (USD) | live balance -> LicenseFlags.is_null | BE/license/signals.py:316; BE/license/tasks.py:615,653; BE/core/scripts/calculate_balance.py:210; BE/license/management/commands/sync_licenses.py:37,194; reports: BE/license/views/active_licenses_report.py:119, expiring_licenses_report.py:106; dashboard BE/license/views/dashboard.py:142,262 (`Decimal('100.00')`); FE/pages/reports/ExpiringLicenses.tsx:20, ActiveLicenses.tsx:20 (text "< 100") | Same value, 9 copies, no shared constant (sync_licenses alone has a named one) |
| RDH-002 | Alt "null" threshold 200 | Reports | Active-DFIA and licence report treat balance `>=200` as non-null | live balance, `is_null` query param -> filtered list | BE/license/views/active_dfia_report.py:113-129; BE/license/views/license_report.py:124,129; BE/license/models/core.py:431 (`tenRestriction <= 200`); item pivot `min_balance` default 200: BE/license/views/item_pivot_report.py:586,640; FE/pages/reports/itemPivotReportUtils.ts:17 | DIFFERS from RDH-001 (see Conflicts C1) |
| RDH-003 | Expired flag | Licence flags | `is_expired = expiry_date < today` | expiry date -> is_expired | signals.py:303 (`timezone.now().date()`); tasks.py:650 (`timezone.now().date()`); sync_licenses.py:206 (`date.today()`); MV SQL `CURRENT_DATE` core/materialized_views.py:204-208 | Same rule, 3 different "today" sources (UTC settings make them equal today; TIME_ZONE=UTC settings.py:235) |
| RDH-004 | is_active = not expired | Licence flags | Nightly/twice-daily task sets `is_active = !is_expired`; signal path never touches is_active | expiry -> is_active | BE/license/tasks.py:651 only | Single place; signals.py `update_license_flags` does not maintain it |
| RDH-005 | Dashboard licence counts | Dashboard | active = !expired & !null; expired = expired & !null; null_dfia = is_null; `total` = SUM of the three (not a table count) | flags -> counts | BE/license/views/dashboard.py:108-120; MV alt definition core/materialized_views.py:196-209 (active = is_active flag; expired = expiry<today; no null category) | DIFFERS (C4) |
| RDH-006 | Expiring-soon window | Dashboard/Reports | Active licence, expiry in [today, today+30], live balance >= 100; top 5 by expiry | expiry, live balance -> count + list | dashboard.py:131-142,218-262; MV core/materialized_views.py:205-208 (no balance filter, `BETWEEN CURRENT_DATE AND +30d`); report BE/license/views/expiring_licenses_report.py:80-110 (user `days`, + purchase_status in GE/MI/IP/SM); FE/pages/Dashboard.tsx:86 (`EXPIRY_WINDOW_DAYS=30`) | DIFFERS (C3, C5) |
| RDH-007 | Critical/warning expiry bands | Dashboard UI | <=7 days red, <=30 amber, else neutral | days_to_expiry -> badge/count | FE/pages/Dashboard.tsx:87,162-175,397-412 | FE only |
| RDH-008 | Live (financial) balance | Balance | `Opening + Purchase CIF - Sale CIF - unallocated BOE debit - outstanding allotments` | licence -> USD Decimal | BE/license/services/balance_calculator.py:1573-1610 (canonical); used by dashboard, reports, tasks | Canonical; MV and dashboard_stats_mv do NOT use it (C2) |
| RDH-009 | Dashboard BOE stats/trend | Dashboard | total BOE, pending invoices (`invoice_no` null/blank), last 5, 6-month trend with zero-filled buckets; hidden BOEs deliberately NOT excluded | BOE rows -> counts | dashboard.py:166-200,289-338 | MV: `boe_last_30_days` (different metric) |
| RDH-010 | Dashboard allotment stats | Dashboard | total = allotments with `bill_of_entry` NULL; recent 5 = `is_boe=False OR bill_of_entry NULL` | allotments -> count/list | dashboard.py:147-164 | Two different predicates for "pending" in one view (C6); MV counts `created_on >= now-30d` |
| RDH-011 | Dashboard cache | Dashboard | Per-role-set cache key `view:dashboard:v2:<roles>`, TTL `CACHE_TIMEOUT_MEDIUM` | role codes -> payload | dashboard.py:61-72,94 | Invalidated via core/cache_signals.py (pattern `view:dashboard*`) |
| RDH-012 | Mat. view: license_balance_mv | MV/raw SQL | total_cif = SUM(export cif_fc); utilized = SUM(DEBIT rd.cif_inr); allotted = SUM(ai.cif_fc); balance = total - utilized - allotted | tables -> view | BE/core/materialized_views.py:36-100 (created by migration core/0003:18) | Unused by any view (only helpers + tests) |
| RDH-013 | Mat. view: item_balance_mv | MV/raw SQL | per import item: utilized qty/cif from DEBIT rows, allotted qty/cif; available = total - utilized - allotted | -> view | core/materialized_views.py:114-180 | Unused by consumers; differs from import-item `available_*` fields (signals `_update_all_import_items_available_value`) |
| RDH-014 | Mat. view: dashboard_stats_mv | MV/raw SQL | counts + sums over license_balance_mv WHERE is_active | -> view | core/materialized_views.py:193-240; read by `get_dashboard_stats` :468 | Unused by Dashboard API (which recomputes live) |
| RDH-015 | MV refresh policy | Celery/signals | Tasks exist; auto-refresh signals off (`AUTO_REFRESH_ENABLED=False`); NOT in beat schedule | -> refresh | BE/core/tasks_materialized_views.py:19-91; core/signals_materialized_views.py:25,28-42; lmanagement/celery.py:43-110 (absent) | MV data is stale unless an operator runs `refresh_materialized_views` |
| RDH-016 | Balance batch task | Celery | Twice daily (04:30/14:30 UTC = 10:00/20:00 IST): recompute balance (quantize 0.01), pool-aware item available_value, flags, enqueue replan if changed | licences -> balance, flags | BE/license/tasks.py:594-674; schedule lmanagement/celery.py:57-68 | Overlaps with signal path RDH-017, `sync_licenses` cmd, `update_balance_cif` cmd |
| RDH-017 | Signal-driven flag/balance refresh | Signals | post_save/delete of import/export items, allotment items, BOE rows, trade lines -> `update_license_flags` (balance, is_null, is_expired, item available_value, replan) | -> flags/balance | BE/license/signals.py:280-335,387-570; suspended in bulk via `suspend_license_flag_recalc` :50 | Rounding differs from RDH-016 (C7) |
| RDH-018 | Item available_value cap | Signals | `available_value = min(pool, max(licence_balance,0))`; `0.01` sentinel preserved; AU/empty = licence balance | -> LicenseImportItemsModel.available_value | signals.py:205-270 (`SPECIAL_AVAILABLE_VALUE=0.01`, DEF-007); core/scripts/calculate_balance.py:190-196 | Approved D-A/D-B; cited only |
| RDH-019 | Exchange-rate fetch | Celery/cmd | DGFT rates -> ExchangeRateModel; task NOT scheduled (WAF blocks server IPs; local cron pushes) | DGFT -> rate rows | BE/core/tasks.py:14-27; core/management/commands/fetch_exchange_rates.py; celery.py:70-75 (comment) | Task docstring says "scheduled daily" - false |
| RDH-020 | Active / per-date rate | Exports | active rate = latest `date`; per-date = latest <= date | -> rate | BE/core/models.py:760-773; BOE PDF parse BE/bill_of_entry/views/parse_pdf.py:74-98 | Single source |
| RDH-021 | Hardcoded fallback rate 89.5 | Exports/cmd | Missing allotment rate -> 89.5 INR/USD | -> INR values | BE/allotment/views_export.py:35,258,720-740 (`_decimal_or_default(..., DEFAULT_EXCHANGE_RATE)`); update_exchange_rate.py:19 (`default=89.5`, `type=float`) | Same literal 2 places |
| RDH-022 | Allotment CIF INR | Calc | `cif_inr = cif_fc * rate`, quantize 0.01 | fc, rate -> inr | BE/allotment/models/core.py:155-158 (ROUND_HALF_UP); update_exchange_rate.py:69,88,109,116 (`quantize(Decimal('0.01'))` default rounding = HALF_EVEN) | Rounding mode differs (C8) |
| RDH-023 | BOE export exchange rate | Exports | rate = boe.exchange_rate if >0 else total_inr/total_fc else 0; unit price = total_fc/qty | BOE -> rows | BE/bill_of_entry/views_export.py:860-880 (`_group_boe`), :527 | One place (xlsx+pdf share `_group_boe`) |
| RDH-024 | Grouped allotment/BOE export totals | Exports | Sum of values per company/item/DFIA; INR = value x rate; PDF + XLSX parallel implementations | -> totals | BE/allotment/views_export.py:97-400,401-720; BE/bill_of_entry/views_export.py:107-420,419-734 | PDF/XLSX are copy-paste duplicates per module; allotment vs BOE modules near-duplicate (`_text_response`, `_decimal_or_default`, `shorten_exporter` x2) |
| RDH-025 | Wastage CIF = 10% of balance | Reports | `wastage_cif = float(live_balance) * 0.10` | balance -> wastage | BE/license/views/active_dfia_report.py:342 | Only here; no constant; float |
| RDH-026 | Report purchase-status filter | Reports | only GE, MI, IP, SM licences | codes -> queryset | active_licenses_report.py:86; expiring_licenses_report.py:80; constants core/constants.py:79-86 (`MI = "NP"`) | See C9 |
| RDH-027 | Profit report quantize-once | Reports | Raw Decimal sums, single `ROUND_HALF_UP` 2dp at end, then `float()` for JSON | -> profit | BE/license/services/purchase_profit_report.py:164-196,433-474; license_profit.py:77,336,413 | Consistent internal policy; the only documented rounding policy in scope |
| RDH-028 | Exporter report item aggregations | Reports | total/debited/allotted/available qty and CIF to `float()` | -> JSON | active_licenses_report.py:137,194-203; expiring_licenses_report.py:124,185-194; inventory_balance_report.py:128-133,195+; active_dfia_report.py:162-199 | Duplicate `_build_license_data` in active/expiring reports (~identical) |
| RDH-029 | Allocation integrity backfill | Mgmt cmd | Trade.boes legacy -> InvoiceBOEAllocation only for exact 1:1 within `RECONCILIATION_CIF/QTY_TOLERANCE`; dry-run default | -> allocations | BE/reconciliation/management/commands/backfill_boe_allocations.py; services/boe_link_reconciler.py:102-140; health: check_allocation_health.py:82-101 (strict `>`, no tolerance) | Tolerance in backfill vs none in health check (C10) |
| RDH-030 | is_boe sync | Mgmt cmd | `is_boe = EXISTS(BOE)`, both directions | -> allotment.is_boe | BE/allotment/management/commands/update_is_boe.py | One place; no test |
| RDH-031 | Allotment item status default | Mgmt cmd | null/'' -> 'CREATED' | -> status | BE/allotment/management/commands/backfill_allocation_status.py:12-14 | One place; no test |
| RDH-032 | Licence expiry CSV import | Mgmt cmd | two-digit-year fix: year < 2000 -> +100; formats list | CSV -> expiry | BE/license/management/commands/update_license_expiry.py:34-70 | Sets expiry but does not refresh is_expired/is_active flags (C11) |
| RDH-033 | NP->MI purchase-status consolidation | Mgmt cmd | rename/merge NP row into MI | -> PurchaseStatus | BE/license/management/commands/migrate_purchase_status_np_to_mi.py:36-37 | See C9 |
| RDH-034 | Planning-target / baseline backfills | Migrations/cmds | Existing plans reset baseline to live allotted; remaining = planned; deterministic actual-target mapping | -> plan rows | license/migrations/0014,0016,0037,0038,0041,0042; cmds backfill_planning_actual_targets.py, backfill_parent_actual_targets.py | Approximation acknowledged in 0014 docstring; irreversible 0016 |
| RDH-035 | DB constraints encoding rules | Migrations | Invoice totals >= 0 (license/0012); alloc ledger amounts >= 0 (reconciliation/0002:48,73); one plan line/stable identity per allotment item (allotment/0014,0015); plan row not active & (deleted or cancelled) (license/0044); unit-value preferred price >= 0 (license/0035); final-party vocabulary + provenance (trade/0008) | -> DB | as listed | DB-enforced; Python mirror elsewhere |
| RDH-036 | Licence-deletion guard / exporter snapshot | Signals | flag during deletion; snapshot exporter name on Company delete | -> | license/signals.py:77-110,596 | Single |

## 2) Duplicates

| Rule | Copies | Note |
|---|---|---|
| Null threshold 100 | signals.py:316, tasks.py:615, calculate_balance.py:210, sync_licenses.py:37, 2 reports, 2 dashboard lines, 2 FE strings | Extract one constant (e.g. `NULL_DFIA_THRESHOLD_USD`) |
| `_build_license_data` | active_licenses_report.py:~190-260 / expiring_licenses_report.py:~180-250 | Near byte-identical |
| Grouped XLSX/PDF export helpers | allotment/views_export.py vs bill_of_entry/views_export.py (`_text_response`, `_decimal_or_default`, `shorten_exporter`, `add_grouped_export_action`) | Copy-paste modules |
| Balance refresh | signals `update_license_flags`, tasks `update_all_license_balances`, cmd `sync_licenses`, cmd `update_balance_cif`, `calculate_balance.update_balance_values` also mutates is_null (:204-214) | 5 writers of balance_cif/is_null |
| Expiring windows | dashboard.py (count + list), MV, expiring report | Dashboard already shares one context (good) |
| 89.5 default | allotment/views_export.py:35, update_exchange_rate.py:19 | |

## 3) Conflicts

| # | Conflict | Concrete example | Impact |
|---|---|---|---|
| C1 | Null threshold 100 vs 200 | Licence with live balance 150: `is_null=False` (signals) and listed in Active Licences/Expiring reports (>=100); but Active DFIA report and licence report `is_null=False` filter (>=200) exclude it and `is_null=True` includes it; Item Pivot default `min_balance=200` hides it | Same licence appears "active" on dashboard and "null" in DFIA report; pivot under-reports |
| C2 | MV balance formula vs canonical | MV `balance_cif = SUM(export cif_fc) - SUM(DEBIT rd.cif_inr) - SUM(ai.cif_fc)`: subtracts INR (`cif_inr`) from USD; ignores Credit rows, trades, hidden BOEs, opening balance | If MV is ever consumed, USD/INR mixing: a debit of 10,000 INR (~$112) is subtracted as $10,000 |
| C2b | MV join fan-out | Licence with 3 import items x 2 BOE rows x 2 allotment items: the same rd/ai rows are repeated per cross-join, so `utilized_cif`/`allotted_cif` are multiplied (e.g. one $100 allotment counted once per BOE row and per other-item join) | Inflated utilisation -> understated balance; also item_balance_mv (`SUM(ai.qty)` with rd join, :126-153) multiplied by BOE-row count |
| C3 | Expiring-soon definitions | Dashboard: active + live balance >= 100; MV `expiring_soon_count`: active, no balance filter; Expiring report: user days, balance >= 100, AND purchase_status in GE/MI/IP/SM; Dashboard has no purchase_status filter | Dashboard card count can exceed report rows for same 30 days |
| C4 | License count semantics | Dashboard partitions by is_null first (null licences never counted active/expired); MV counts `active_licenses_count` by `is_active` only (includes null) | Different "active" totals |
| C5 | FE "Critical (<7 days)" count computed on the top-5 list | Dashboard.tsx:397-412 filters `expiringLicenses` (max 5 rows) | If 12 licences expire in <7 days, card shows <=5 |
| C6 | "Pending allotments" predicate | Total: `bill_of_entry IS NULL`; recent list: `is_boe=False OR bill_of_entry IS NULL` (dashboard.py:150-155) | Total and list can disagree when `is_boe` and FK diverge (update_is_boe cmd exists precisely because they drift) |
| C7 | Balance rounding | tasks.py:637 quantizes to 0.01 before compare/store; signals.py:309-316 stores `get_balance_cif` unquantized | Spurious "changed" on alternating writers -> extra replan enqueues |
| C8 | Rounding mode | Model uses ROUND_HALF_UP (allotment/models/core.py:158); update_exchange_rate `quantize(Decimal('0.01'))` = context default HALF_EVEN; BOE exports `round(Decimal,2)` (bill_of_entry/views_export.py:536-549,589-590) = HALF_EVEN | 0.125 -> 0.13 in model, 0.12 in export/cmd; cents differences between screen and Excel |
| C9 | `MI = "NP"` constant vs production code `MI` | core/constants.py:82 `MI = "NP"`; migrate_purchase_status_np_to_mi.py docstring says production rows are keyed `MI` | Reports filtering `code__in=[GE, MI, IP, SM]` (active/expiring reports :86/:80) drop every MI licence unless data was renamed to NP; the command renames the other way (NP->MI) so even after running it the constant does not match. VERIFY against live PurchaseStatus rows before relying |
| C10 | Reconciliation tolerance | backfill allows `RECONCILIATION_*_TOLERANCE`; health check flags any `allocated > row CIF` with zero tolerance (:84,96) | Backfilled allocations within tolerance can be reported "over-allocated" |
| C11 | Expiry import leaves flags stale | update_license_expiry.py:241 saves date via update_fields; flag refresh depends on signals (post_save LicenseDetails) - with `update_fields` limited signal may skip | Licence shown active until next 04:30 UTC batch |
| C12 | "Today" source | `date.today()` (dashboard, sync_licenses) vs `timezone.now().date()` (signals, tasks) vs SQL `CURRENT_DATE` | Equal only while server TZ=UTC; business day is IST (UTC+5:30): licence expiring "today" IST is flagged expired up to 5.5h early/late |
| C13 | Exchange-rate fallback | Export header shows `ExchangeRateModel.get_active_rate()` while rows use the allotment's own stored rate, else 89.5 | Header rate and row INR can be inconsistent; stale 89.5 silently used |
| C14 | Parsed BOE in non-USD currency | parse_pdf.py:74-98 returns INR-per-USD for any currency when not USD | A EUR/JPY BOE amount could be treated as USD (currency mixing); verify downstream use |

## 4) Gaps

| Gap | Location |
|---|---|
| Float on money/qty in JSON exports | active_licenses_report.py:137,194-203; expiring_licenses_report.py:124-194; inventory_balance_report.py:128-196; active_dfia_report.py:162-250; purchase_profit_report.py:470-474 (after quantize - acceptable); dashboard.py:~260 `float(balance)` |
| Float arithmetic on money | active_dfia_report.py:342 `float(live_balance) * 0.10`; update_exchange_rate.py:18 `type=float` (then Decimal(str()) - OK) |
| No rounding policy doc | BOE export `round()` on Decimal; `item_total_qty = 0` int/Decimal mix in allotment export (:250-262) |
| Rules with no tests (no test file referencing) | `update_exchange_rate`, `update_is_boe`, `backfill_allocation_status`, `fetch_exchange_rates` cmd, `AUTO_REFRESH`/MV signal path, MV fan-out correctness |
| Thin tests (1 file) | dashboard, sync_licenses, update_balance_cif, update_license_expiry, migrate_purchase_status, grouped export, wastage_cif, MV, check_allocation_health |
| MVs not scheduled | celery.py has no refresh entry; `refresh_*_task`/`check_materialized_view_health` dead; migration core/0003:18 builds views from the live module, so the migration is not reproducible if SQL changes; license/0005:192 drops them |
| Dead code | MV helpers `get_license_balance_from_mv`, `get_dashboard_stats` have no non-test callers |
| Non-idempotent migrations | license/0016 `noop_reverse`; license/0014 one-time approximation |
| Hardcoded values in Python | 100, 200, 30 days, 5 rows, 6 months, 0.10, 89.5 (see RDH rows) |
| Task docstring inaccuracy | core/tasks.py:18 "Scheduled daily" but not scheduled |
| Currency | MV mixes `cif_inr` with `cif_fc` (C2); `sale_usd`/`purchase_usd` columns in profit report rely on CIF FC = USD (documented assumption) |

## 5) Frontend-embedded rules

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

## Summary
1. The null-DFIA rule is implemented in 9+ places; two reports and the Item Pivot default use 200 instead of 100 (C1), so the same licence is "active" and "null" on different screens.
2. The three materialized views are unscheduled, unused by any API, and contain formula errors (USD-INR mixing, join fan-out, no credits/trades); treat as dead or fix before use (C2/C2b).
3. `MI = "NP"` in core/constants.py contradicts the production `MI` code and may silently drop licences from the Active/Expiring reports (C9, verify in data).
4. Rounding is inconsistent (HALF_UP in models, HALF_EVEN in BOE export/update_exchange_rate), money is cast to float in all JSON report views, and the wastage 10% is float arithmetic.
5. Dashboard "Critical (<7 days)" counts only the top-5 list; several management commands (`update_is_boe`, `update_exchange_rate`, `backfill_allocation_status`) have no tests.
