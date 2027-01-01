# 03 Business rule inventory - Part A: licence balance, BOE, allotment, trade, reconciliation, core

Branch `feature/fix-to-production`, read-only, 2027-01-01. No tests run, no DB queried, no source edited.
Part B (SION / planning / pivot) is `03_BUSINESS_RULE_INVENTORY_B_SION_PIVOT.md`. Paths are under `backend/apps/` unless prefixed.
Line numbers are the working tree (several `license/*` files carry uncommitted edits from other sessions; lines may drift).

Built on, not recopied: `docs/MASTER_BUSINESS_RULES.md` (planning/norm rules only, dated 2026-08-10, says "no conflicting rules" -
stale, contradicted by `docs/clean-rules/CONFLICTING_RULES.md`), `docs/MASTER_CALCULATION_REGISTER.md` (PLAN-xxx/BAL-001..005),
`docs/clean-rules/*` (LIC/BAR/RDH rule IDs, C-n / D-n), `docs/master-transformation/defect-register.md` (DEF-n),
`docs/decisions/LEDGER_*`. Owner decisions applied, not re-decided: CIF FC is USD-based; DEF-007 negative balances are reported
(new-allotment availability clamped at 0); D-A..D-F (item avail capped at licence balance, qty 3dp, %-pool at allocation).
Rule IDs below are `A-nn` (this part). "Doc" column points to the prior doc that already covers it.

## 0. Module map (where logic actually lives)

| Module | Reality |
|---|---|
| `license` (non-SION) | All balance math: `services/balance_calculator.py` (2000+ lines; `LicenseBalanceCalculator`, `ItemBalanceCalculator`), `models/core.py` (properties that delegate), `services/condition_pool.py`, `services/effective_cif_mode.py`, `services/license_balance_ledger_builder.py`, `services/canonical_ledger_service.py` |
| `core` | Stored-column writer `core/scripts/calculate_balance.py`; policy constants `core/business_rules/policy.py`; Decimal helpers `core/utils/decimal_utils.py`; legacy SQL MVs `core/materialized_views.py` (no live readers) |
| `bill_of_entry` | `RowDetails` = debit/credit rows; `serializers.py`, `models.py`, `services/boe_service.py`, `views/parse_pdf.py` |
| `allotment` | `AllotmentModel`/`AllotmentItems`; live rules in `views_actions.py` (1851 lines) + `services/paired_allocation_max.py`, `allocation_availability.py`; `services/allocation_service.py`, `validation_service.py` are legacy (zero callers outside `services/__init__.py`) |
| `trade` | `models.py` (amounts, totals, invoice numbers), `serializers.py` (gates), `services/trade_service.py` |
| `reconciliation` | `services/allocation_service.py` (invoice<->BOE, BOE<->allotment allocation), `services/queries.py`, tolerances in `lmanagement/settings.py:584-585` |
| `accounting`, `incentives` | No source: only `__pycache__` / migrations / tests. Incentive rules live in `license/serializers/incentive.py`, `license/views_incentive.py`, `trade/models.py:580-645` |

## 1. Licence-level balance (CIF, USD)

| ID | Rule (plain English) | Implemented at | Doc |
|---|---|---|---|
| A-01 | Licence credit = SUM(export item `cif_fc`), coalesced to 0. Currency is USD by convention (`CURRENCY_CHOICES` only has `usd`, `core/constants.py:48-52`). | `license/services/balance_calculator.py:92` (`calculate_credit`), batched `:616`; model `license/models/core.py:293,314`; preloaded `_preloaded_credit` | LIC-001 |
| A-02 | **"Balance CIF" (authoritative business figure)** = Opening (hidden-BOE-aware) + Purchase CIF - Sale CIF - unmatched BOE debit - outstanding allotments, quantized 2dp HALF_UP, **not floored** (may be negative). | `balance_calculator.py:1573-1650` (`calculate_financial_balance` + memo), batch `:1655`; entry point `license/models/core.py:333` (`get_balance_cif`, honours `_preloaded_balance_cif`) | LIC-002, DEF-007 |
| A-03 | "Customs balance" = credit - (ALL BOE debit incl. hidden + outstanding allotments); must equal Customs Ledger running total. | `balance_calculator.py:1407` (`calculate_customs_balance`), batch `:1435` | LIC-004 |
| A-04 | "Raw balance" = credit - (non-hidden BOE debit + outstanding allotments); trades ignored. Still used by overview cards (`calculate_all_components` `:1459`, `license_overview_summary.py:11`). | `balance_calculator.py:1350` (`calculate_balance`) | LIC-005, C-1 |
| A-05 | Opening balance: if hidden (previous-owner) BOEs exist, credit - hidden debit - purchase credit; otherwise credit (3-way gate). | `balance_calculator.py:1487`, batch `:1535` | LIC-003 |
| A-06 | Hidden BOE = `invoice_no == 'OTH'` marker AND audit trail confirms hide; excluded from live debit. One shared definition. | `balance_calculator.py:44` (`exclude_hidden`) -> `bill_of_entry/models.py` `annotate_and_exclude_hidden` | LIC-006 |
| A-07 | BOE debit netted against invoice allocation: per DEBIT row `cif_fc - min(cif_fc, allocated)` (floored 0); the allocated part is counted via the matching SALE trade line instead, so one physical import debits once. | `balance_calculator.py:369` (`get_debit_rows`), `:459` (`calculate_debit`), `:1064` (`calculate_trade`) | BAL-002 |
| A-08 | Outstanding allotment = allotment items NOT yet realised by a linked BOE (`Exists()` on BOE<->allotment M2M), less partial `BOEAllotmentAllocation` netting; ARO-type counted as debited, AT-type as allotted. | `balance_calculator.py:712,846,896,971` | BAL-003 |
| A-09 | Null licence: live balance `< 100` USD -> `is_null`. Report surfaces (licence list, Active DFIA, licence report, item pivot default) use `>= 200`. | `core/business_rules/policy.py:5,8` (`NULL_BALANCE_THRESHOLD`, `REPORT_NULL_BALANCE_THRESHOLD`); users: `signals.py:318`, `tasks.py:617`, `sync_licenses.py:195`, `calculate_balance.py:211`, `dashboard.py:143,263`, `license_report.py:125`, `active_dfia_report.py:121`, `license.py:701` | C1 (RDH) |
| A-10 | Expired = expiry strictly before today; "expiring soon" window 30 days. Other windows (0/15/30/60) are separate rules per surface. | `policy.py:17-25`; `settings.EXPIRY_DAY`; `item_report.py:29,101` | C-3 |
| A-11 | `LicenseBalance.balance_cif` is a denormalised cache; 5 writers, all now call the financial formula, but the list filter `balance_cif_min/max` reads the cached column. | writers `signals.py:311`, `tasks.py:633`, `sync_licenses.py:168`, `update_balance_cif.py:132`; filter `core/filtersets.py:137-138`; live variants `filtersets.py:182` (`filter_has_balance`), `license.py:730-741` | D-8 |
| A-12 | Balance output shape: overdraft stays negative; only `-0.00` collapses to `0.00`. | `license/serializers/license.py:947-971` | DEF-007 |
| A-13 | Clamp-at-0 sites (consumers that must not offer negative availability): glass/biscuit/per-CIF blocks, item available, plan cap, item report, allotment candidates. | `license/models/core.py:563,657,808,1113,1122`; `license/views/item_plan.py:93`; `item_report.py:312`; `allotment/views_actions.py:663,1497`; `allocation_availability.py:31-32`; `LicenseDetailsModel.use_balance_cif` `models/core.py:276` (floors remaining at 0) | DEF-007 |

## 2. Item-level (import item) availability

| ID | Rule | Implemented at | Doc |
|---|---|---|---|
| A-20 | Item available CIF (`available_value_calculated`): marker `cif == 0.01` -> 0.01; `condition_type` ending `%` -> min(pool remaining, max(licence balance,0)); positive own CIF -> min(item attributed balance, licence balance); otherwise licence balance (>=0). | `license/models/core.py:1059-1126`; `balance_cif_fc` alias `:1045`; bulk twin `license/services/condition_pool.py` (`available_value_bulk_map`, `_resolve_available_value`) | C-5, D-4 |
| A-21 | %-pool = N% x licence credit, shared by all items with the same `condition_type`; remaining pool nets debits/allotments/SALE. | `condition_pool.py:87,230,247,284` | D-D |
| A-22 | Item attributed balance = item CIF - non-hidden debits - outstanding allotments (only when item CIF > 0 / INDIVIDUAL mode). | `balance_calculator.py:1712` (`has_item_attributed_cif`), `:1749,1769` (single/batch); mode: `effective_cif_mode.py` (`resolve_effective_cif_mode`) | C-5 |
| A-23 | Stored item available qty = `floor(quantity - (debited + ARO) - allotted - direct_sale_qty)` to a **whole number**, then floored at 0; computed in float. | `core/scripts/calculate_balance.py:73-99` | C-6 |
| A-24 | Service item available qty (3dp, Decimal) used by trade SALE gate and legacy allotment service. | `balance_calculator.py` `ItemBalanceCalculator.calculate_available_quantity`; callers `trade/serializers.py:493`, `allotment/services/allocation_service.py:62` | - |
| A-25 | Stored `available_value` = `available_value_calculated`, except serial 1 takes the live licence balance when every other item has zero CIF; then capped at `balance_cif_fc`. | `calculate_balance.py:126-162`, `:186-191` | C-5 |
| A-26 | Stored item columns refresh on every `RowDetails` save/delete and on `LicenseImportItemsModel` save (skipped when only balance fields changed). | `bill_of_entry/models.py:454-490`; `license/models/core.py:1980-2005`; `allotment/models/core.py:445-490`; `license/signals.py:207,335` | - |
| A-27 | Hard-coded product blocks (glass: borax 0.7, soda ash 0.3, rutile 3.5, titanium 1.8 USD/kg; biscuits: juice/milk optimiser with 50/100/200 thresholds) drive report columns. Biscuit unit prices read `items__unit_price`, which the grouped queries no longer select -> 0. | `license/models/core.py:562-650` (glass), `653-760` (biscuits), `:395-405`; consumer `license/tables.py:253-262` (django-tables2; no view under `license/views*` imports it - likely legacy, verify) | NEW-A1 (05) |

## 3. Bill of Entry

| ID | Rule | Implemented at |
|---|---|---|
| A-30 | A BOE line debits a licence import item: `RowDetails` with `transaction_type` DEBIT (CREDIT rows exist too). Debit = full raw `cif_fc`. | `bill_of_entry/models.py` (RowDetails); `balance_calculator.py:512` (`calculate_boe_debit_total`) |
| A-31 | Line validation: `cif_fc`, `cif_inr`, `qty` >= 0 (DEF-006); rounded `cif_*` 2dp, `qty` 3dp HALF_UP. | `bill_of_entry/serializers.py:26-42,125-141` |
| A-32 | CIF ceiling on create/edit applies ONLY when the licence resolves to `INDIVIDUAL_ITEM` CIF mode; edit adds back its own persisted debit; legacy licences have no server-side CIF or qty ceiling. | `serializers.py:147-173`, `effective_cif_mode.py` |
| A-33 | Read-only `authoritative_available_cif` per row (batched per page, PERF-001). | `serializers.py:70-122` |
| A-34 | BOE exchange rate = SUM(cif_inr)/SUM(cif_fc); stored 4dp, refreshed only if it moves by more than 1 (or forced on ledger upload); property shows 3dp; serializer fallback float 4dp. | `bill_of_entry/models.py:253-268,328-336,504-530`; `serializers.py:271-277` |
| A-35 | BOE totals / unit price derived from rows (prefetch-aware Decimal sum). | `models.py:300-326` |
| A-36 | Allotment -> BOE prefill: qty/CIF from allotment items, `cif_inr = cif_fc x allotment rate`, falls back to licence-item `unit_price x quantity`. Computed in float. | `bill_of_entry/services/boe_service.py:134-175` |
| A-37 | PDF import converts INR debit to USD using BOE/master rate; non-USD BOE gets the USD master rate. | `bill_of_entry/views/parse_pdf.py:74-96,172,253` |

## 4. Allotment

| ID | Rule | Implemented at |
|---|---|---|
| A-40 | On save: `cif_fc = unit_value x required_qty` (2dp HALF_UP) has priority; else `unit_value = cif_fc / qty` (3dp **ROUND_UP**); `cif_inr = cif_fc x rate` (2dp HALF_UP). | `allotment/models/core.py:135-160` |
| A-41 | `required_value = required_qty x unit_value` (2dp); `balanced_quantity = max(required_qty - SUM(item qty), 0)`. | `models/core.py:163,175` |
| A-42 | Availability chain: effective = min(licence actual, allotment requirement); plan-basis additionally min with plan remaining; all clamped >= 0. | `allotment/services/allocation_availability.py:24-57` |
| A-43 | Paired max: qty stepped DOWN to step (API uses `1.000`), qty also limited by CIF/unit_price, CIF = qty x price rounded **UP** to cent, stepped back until <= ceiling. Final-settlement exception up to $20. | `services/paired_allocation_max.py:28-73`; API `views_actions.py:93`; legacy `allocation_service.py:84` uses `0.001` |
| A-44 | Save-time gate: qty <= remaining requirement; CIF <= remaining requirement unless final settlement (qty == remaining and CIF <= remaining + $20); canonical CIF = qty x unit price ROUND_UP; |CIF - canonical| <= 0.01 unless final settlement. | `views_actions.py:1265-1290,1405-1425` |
| A-45 | `required_value_with_buffer = required_value + 20` for candidate lists (computed via float). | `views_actions.py:599-602,1011` |
| A-46 | Allotted CIF/qty only counts `AllotmentItems.is_boe=False` for "outstanding". | `validation_service.py` (dead), `balance_calculator.py:846` |
| A-47 | Concurrency: allocation runs in one transaction with `select_for_update` on the licence item. | `views_actions.py:~1290` |

## 5. Trade / purchase / incentive billing

| ID | Rule | Implemented at |
|---|---|---|
| A-50 | Line amount is always server-derived (DEF-009): QTY = q4(qty) x rate(3dp); CIF_INR = cif_inr x pct/100; FOB_INR = fob_inr x pct/100; 2dp HALF_UP. | `trade/models.py:558-577`; incentive `:632-645` |
| A-51 | Trade total: subtotal = SUM(line amounts); roundoff to nearest rupee; total = subtotal + roundoff. | `trade/models.py:365-391` |
| A-52 | Due = total - payments. | `trade/models.py:351-363` |
| A-53 | SALE without BOEs: requested qty per item <= `ItemBalanceCalculator.calculate_available_quantity` under `select_for_update`; create only. | `trade/serializers.py:482-500` |
| A-54 | Line CIF ceiling (INDIVIDUAL mode only) skipped if `_force_save` or the trade has a counterpart or `auto_create_paired`. | `trade/serializers.py:179-221` |
| A-55 | Purchase amount (`LicensePurchase`): AMOUNT mode `source x markup%/100` rounded to **0dp**; QTY mode `kg x rate` 0dp. | `license/models/core.py:2309-2325` |
| A-56 | FINAL sale requires a final purchaser + provenance; non-SALE trades cannot carry final-party data. | `trade/models.py:333-347` |
| A-57 | Invoice numbering: two generators (see 04). | `trade/models.py:74,431` |

## 6. Reconciliation

| ID | Rule | Implemented at |
|---|---|---|
| A-60 | Invoice<->BOE and BOE<->allotment allocations are explicit rows with qty/cif_fc/cif_inr >= 0 and must fit the remaining on BOTH sides (`_floor0`, `_validate_fits`). | `reconciliation/services/allocation_service.py:50-222` |
| A-61 | Mismatch flags beyond tolerance: CIF $1.00, qty 1.000 (env-overridable Decimals). | `lmanagement/settings.py:584-585`; `reconciliation/services/queries.py:273-400`; `boe_link_reconciler.py:102` |
| A-62 | Ledger tie-out tolerance $10.00 (separate constant). | `license/services/license_balance_ledger_builder.py:28` |

## 7. Currency, Decimal, rounding (cross-cutting)

- Money = 2dp HALF_UP is policy (`policy.py:12-22`, RND-001). Exceptions found: allotment unit price `ROUND_UP` 3dp (`allotment/models/core.py:153`), allocation CIF `ROUND_UP` (`paired_allocation_max.py:63`), `update_exchange_rate` command HALF_EVEN (C-03), purchase amount 0dp (A-55), stored item qty integer floor (A-23), BOE rate 3dp/4dp (A-34).
- Quantity = 3dp (D-F) except A-23 and FE `round2` qty (C-09).
- FX: `ExchangeRateModel.get_active_rate()` (`core/models.py:760`) is the single rate source; literal fallbacks `89.5` at `allotment/views_export.py:35`, `allotment/management/commands/update_exchange_rate.py:19`.
- Float in money paths (excluding pivot/SION, tests): `license/views/*` ~100 `float(` sites (e.g. `dashboard.py:283`, `license_report.py:147-180`, `item_report.py:432`), `license/serializers/*` 20, `bill_of_entry/*` 18 (`boe_service.py:134-158`, `serializers.py:274-276`), `core/scripts/calculate_balance.py` 16 (whole stored-item writer), `core/utils` 18 (`to_float`), `allotment` 5 (`views_actions.py:602,1011`, `views.py:23`), `trade/serializers.py:232`. Decimal services (`balance_calculator.py`, ledger builders, `reconciliation/*`) have zero.
- Frontend-side calculations: see `04_DUPLICATE_LOGIC.md` section 3.

## 8. Dead / unreferenced code that still looks authoritative

- `core/materialized_views.py` `license_balance_mv`, `item_balance_mv`, `dashboard_stats_mv` (refreshed by signals/Celery; `get_license_balance`, `get_item_balance`, dashboard helper have no callers outside tests). Formula differs from A-02 (C-11, C2, C2b).
- `allotment/services/allocation_service.py`, `validation_service.py` (zero live callers).
- `core/cache_utils.py` `calculate_license_balance` is a docstring example only.
- `accounting/`, `incentives/` apps: no source.
