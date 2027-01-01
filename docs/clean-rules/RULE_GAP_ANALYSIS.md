# Rule Gap Analysis

_Merged from `audit-parts/` on 2027-01-01 (branch feature/fix-to-production). Code-read only: no tests run, no DB queried; line numbers as of audit._

Missing tests, policy, float/rounding/currency gaps.

## License / DFIA / CIF-FOB-FX (LIC)

| # | Gap | Location |
|---|---|---|
| G-1 | Float arithmetic on qty/money: core/scripts/calculate_balance.py:32-70,110-160,195-230 (`float`, `round`, `to_float`); FE parseFloat/Math.round/toFixed on CIF in TradeForm.tsx:473-490, PlanningEditor.tsx:62-64,774-778, AllotmentAction.tsx:587-589, allocationMath.ts:19-66, TransferLetterForm.tsx:76,341; `balance_calculator.py` `_ALLOCATION_DECIMAL_FIELD` only at DB layer |
| G-2 | No rounding policy document: mixed 2dp HALF_UP (balance, BOE), 3dp (qty, unit price), 0dp (LicensePurchase), ROUND_UP on allotment unit value (allotment/models/core.py:153), round-down to integer for stored qty, un-quantized Opening Balance (balance_calculator.py:1487-1533) |
| G-3 | Exchange rate: no tests for `ExchangeRateModel.get_active_rate/get_rate_for_date`, `fetch_exchange_rates` normalization, BOE rate recompute; no validation that `fob_exchange_rate`, `cif_inr`, `cif_fc` are mutually consistent on export items (models/core.py:901-909); no single policy for which rate (DGFT import vs export) applies to export FOB (fetch stores only `importval`, fetch_exchange_rates.py:165) |
| G-4 | Write-path null handling: `_license_write.py:246-248,377` turns '' into None for NOT NULL decimal columns (`fob_fc`, `fob_inr`, `cif_fc`...) - potential IntegrityError/500 on blank form; not verified at runtime |
| G-5 | No test: `use_balance_cif`, `required_cif` threshold, `cif_value_balance_*`, `_recalculate_boe_exchange_rate`, core/scripts clamp (LIC-021), MV SQL, expiry grace windows (LIC-012), `update_all_license_balances` flag divergence |
| G-6 | Expiry is date-only, no timezone note: `timezone.now().date()` (signals.py:302) vs `date.today()` (filtersets.py:166) vs `datetime.today()` (item_report.py:104); also `datetime.now()` at core/scripts/license_script.py:89 - may differ around midnight UTC/IST |
| G-7 | Threshold 100 USD has no named constant/setting; "null DFIA" applied to both FC balance and (in MV) INR-mixed balance |
| G-8 | Hard-coded product rules in code (biscuit/glass/juice/milk thresholds, 250/50/500, `required_cif` 100): not data-driven, overlap with SION planning engine (docs/sion-unification/) |
| G-9 | Cache `LicenseBalance.balance_cif` has no signal on reconciliation allocation changes (acknowledged BL-LEDGER-02); consumers that still read `.balance_cif` property (models/core.py:201) can be stale vs `get_balance_cif` |
| G-10 | `is_active` ownership unclear: no single writer; expiry command (LIC-036) does not refresh flags explicitly |

## BOE / Allotment / Reconciliation / Trade (BAR)

| ID | Gap | Detail |
|---|---|---|
| G-01 | Float on money/qty (backend) | `boe_service.py:134-158` (floats for cif/qty/rate), `bill_of_entry/serializers.py:273-279` (`round(float)`), `allotment/views.py:23` (USD rate as float), `views_actions.py:602,1011` (`float(required_value)+20` into string), `trade/serializers.py:232` (`computed_amount` float), `update_exchange_rate.py:19` (`type=float` argument then `Decimal(str())`), BOE export `views_export.py:536-590,674-692,778` (`round()` on possibly Decimal/float, `int(total_quantity)` truncates at `:778`) |
| G-02 | Float on money/qty (frontend) | `useMasterFormCalculations.ts:142-193`, `allocationMath.ts:19,40-72,92-93`, `TradeForm.tsx:425-515,527-532`, `AllotmentSummaryCard.tsx:6-13`, `AvailableLicenseCard.tsx:77-85`. Only `tradeFormHelpers.ts:79-102` and `allocationHelpers.ts:10-25` use exact math |
| G-03 | Missing rounding policy | No shared policy: HALF_UP (most), HALF_EVEN (`quantize` default in BOE models `:263,330,519`, command), ROUND_UP (unit price, canonical CIF), ROUND_DOWN (qty step). Quantum scattered (`0.01`, `0.001`, `0.0001`) |
| G-04 | Hardcoded business values backend | 20 (USD buffer, x7), 0.99 (fully allocated), 0.01 pair tolerance, 89.5 default FX (export + command), HSN `49070000`, 1.00/1.000/10.00 tolerances (two from settings, one literal), BOE `exchange_rate` refresh threshold `>1` |
| G-05 | No BOE quantity ceiling | BOE-06: qty only quantized, no check vs item availability (CIF ceiling only for INDIVIDUAL_ITEM) |
| G-06 | Rules with no tests | `AllotmentValidationService` (all), `AllocationService` (legacy), BOE-02/03 exchange-rate derivation, BOE-11 resolve_dispute, BOE-12 update_invoice_no, BOE-13 fetch_allotment_item_details, `update_exchange_rate` command, ALT-19/20, TRD-05 `company_prefix`/`indian_fy_label` (FY boundary 31 Mar / 1 Apr), BOE-07 frozen silent no-op, BOE-09 clearing is_boe on empty list, near-duplicate BOEs (REC-06) partially |
| G-07 | Silent failure | Frozen `RowDetails.save()` returns silently (`models.py:436-445`); allotment `destroy` catches all exceptions -> 500 with `str(e)` (`views.py:394-399`); `_update_balance_sync` swallows errors (logged) |
| G-08 | Currency mixing | cif_fc is USD (no currency field on allotment/BOE); `required_value_with_buffer` `$20` applies to FC only; `cif_inr` INR; trade lines hold `cif_fc` USD + `exc_rate` + INR `amount_inr` in one row; recon `_validate_fits` compares cif_fc and cif_inr independently (a row can fit in USD yet fail INR because of per-row rate differences); FE export fallback mixes `exchange_rate` default 89.5 when missing (`views_export.py:739`) so INR can be fabricated; Incentive trade lines (`license_value` INR) share `LicenseTrade` totals with DFIA lines |
| G-09 | Architectural | Reconciliation invoice vs allotment tracks are intentionally independent (documented); `is_boe` cache flag known stale (`balance_calculator.py:740+`), still written in `bill_of_entry/serializers.py`; `accounting` app directory is orphaned bytecode |
| G-10 | Ignored scope | Shipping bills: no code (decision). UDIN: no rules. Accounting: no rules |

## SION / Planning / Pivot / Item Report (SPP)

| # | Gap |
|---|---|
| G1 | No rule named "confidence" anywhere (backend or frontend). Mapping is binary (unique/ambiguous/none, Applied-Not verified); there is no score or tie-break priority on ItemName matching (`item_matcher.py` filters are unordered sets, all matches linked). |
| G2 | Decision docs referenced by memory (`docs/decisions/2026-11-18-...`, `2026-11-20-...D1-D4`, `...D-A..D-F`) are absent from `docs/decisions/` (only 2 files). Rules rest on code comments. |
| G3 | Float arithmetic on money/qty: `views/item_report.py:71-73,372-373,390-432` (planned/available qty, CIF, unit price); `views/item_pivot_report.py:120-123,147-190,297-357,1475-1478`; frontend `itemPivotReportUtils.ts:67,74,120,140-146`, `ItemPivotReport.tsx:195-247,1206-1394`, `PlanningEditor.tsx:62-65,776,805,1120`, `AllocationStrategyEditor.tsx:295,383-388`. Service layer (`item_pivot_service.py`) is Decimal; JSON uses strings. |
| G4 | No rounding/precision policy doc: qty 3dp DOWN (execution, solver), 3dp HALF_UP (canonical, v1 solver target), 0dp FLOOR (declarative planner, E132 profile), 2dp HALF_UP (capacity); unit price ROUND_DOWN only in CIF-constrained canonical branch; pivot unit price 2dp HALF_UP. |
| G5 | Untested (grep for direct references): `apply_operational_cif_ceiling`, `resolve_targets_for_source`/`apply_deterministic_target_mapping`/`validate_explicit_target`, `_validate_cif_restriction`, `check_cif_restriction`, `_merge_report_items_by_group`, `solve_percentage_group`, `use_global_split` branch, frontend `summaryUnitPrice` (test file exists for utils but no ref). |
| G6 | Dead/placeholder code that can mislead: `solve_percentage_group` (no caller), `split_by_percentage_planner` 85% simulation (`:375-400`), ~500 unreachable lines in `item_pivot_report.py` after `:793`, `e132_plan` used only for item seeding. |
| G7 | Currency: CIF FC is USD across planning (`e132_plan.py:70` "USD"), pivot, Item Report; INR conversion only at allotment (`cif_inr = cif_fc x rate`). No field/label states currency on plan or pivot cells; Item Report `available_balance` and `license_running_balance` carry no currency marker. No mixing found in this scope, but nothing enforces it. |
| G8 | Hard-coded business values in backend: 200/500/100/10 tolerances, 0.99 already-planned threshold (`canonical_planning_service.py:116`), min_balance default 200 (`views/item_report.py:140`), E132/E126 prices in code and in legacy config (duplicated with DB). |
| G9 | `0030_populate_rule_types.py` references removed `rule.output_item` (noted in sion-unification audit); do not reuse. |
| G10 | E132 priority layout in DB (CHEESE p4, split p5, RBD p6, PKO p7) differs from legacy profile (explicit cheese p3, RBD p4, split p5, PKO p6, strict cheese p7); no test pins DB ordering (C4). |

## Dashboard / Reports / MVs / Celery / Backfills (RDH)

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

## Frontend (FE)

- Float arithmetic on money/qty (no Decimal lib): FE-01,02,03,07(b),08,09(b),10,12,16,19,21,24, PlanningEditor sums.
- No central rounding policy in frontend: at least 4 different round helpers (toFixed, Math.round+EPSILON, Math.round, Math.ceil, BigInt half-up).
- Currency mixing: CIF FC (USD) and INR share component state in allotment form (useMasterFormCalculations.ts:134-176) and trade (cif_inr/fob_inr); LedgerTab.tsx:523 `cif_fc ?? fob_fc` mixes FOB and CIF in one sum; PlanningEditor fmtUsd hardcodes "$" (67) while ledger uses "₹" (LicenseLedger.tsx:140); currency symbol is decided by component, not data.
- Rules with no tests found: FE-01..06, FE-08, FE-10, FE-12 (AllotmentAction.test.tsx not verified for rounding), FE-16, FE-18, FE-20, FE-21, FE-29, FE-31, role map beyond masterRoles.test.ts. Tested: tradeFormHelpers amount, numberFormatter, license-balance helpers, Dashboard/contract, ledgerDisplayRows.
- Dead code: constants.js values (FE-27).
- Timezone risk: toISOString().split('T')[0] and Math.ceil((date - Date.now())/86400000).

