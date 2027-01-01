# 04 Duplicate logic - Part A: licence balance, BOE, allotment, trade, reconciliation, core, frontend money math

Branch `feature/fix-to-production`, read-only, 2027-01-01. Part B: `04_DUPLICATE_LOGIC_B_SION_PIVOT.md`.
Paths under `backend/apps/` (backend) or `frontend/src/` (FE). Rule IDs `A-nn` = `03_BUSINESS_RULE_INVENTORY.md`.
Prior catalogue: `docs/clean-rules/DUPLICATE_RULES.md` (D-n / D-nn). Column "Status" says whether that prior entry still holds at HEAD
or changed; rows marked **NEW** were not in the prior catalogue. No code was changed; "consolidate" = candidate, not decided.

## 1. Backend duplicates

| # | Rule duplicated | Copies (file:line) | Identical? | Status / risk | Prior |
|---|---|---|---|---|---|
| 1 | Licence balance formula | financial `license/services/balance_calculator.py:1573`; customs `:1407`; raw `:1350`; legacy SQL `core/materialized_views.py:37-80` | No, 4 formulas (by design for 3; MV is a defect) | Labels do not distinguish raw vs financial on overview cards. MV unreferenced by readers but still refreshed. | C-1, C-11 |
| 2 | Item available **quantity** | stored writer `core/scripts/calculate_balance.py:73`; service `ItemBalanceCalculator.calculate_available_quantity`; model fallback `license/models/core.py:999-1015` (`quantity - debited - allotted(un-BOE)`); trade gate `trade/serializers.py:493`; legacy `allotment/services/allocation_service.py:62` | No (integer floor + float + no hidden exclusion vs 3dp Decimal vs unlinked-only filter) | Highest-value duplicate: stored column feeds listings/pivot; service feeds trade gate. | C-6, D-6 |
| 3 | Item available **value (CIF)** | single `license/models/core.py:1059`; bulk `license/services/condition_pool.py` (`_resolve_available_value`); stored writer `calculate_balance.py:126` (serial-1 carve-out) + `license/signals.py:207`; BOE batch `bill_of_entry/serializers.py:70-122`; allotment batch `allotment/views_actions.py:635-663,1497-1526` | Near (docstring says "kept in lock-step"; no contract test) | Any rule change needs 5 edits. | D-4, D-5, C-5 |
| 4 | Item debit total | `license/models/core.py:1017` (`_calculate_item_debit`, hidden-excluded); service `ItemBalanceCalculator.calculate_item_credit_debit`; writer `calculate_balance.py:32-45` (NOT hidden-excluded, float) | No | Stored `debited_value` can include previous-owner rows the service excludes. | C-6 |
| 5 | Outstanding allotment filter | engine `balance_calculator.py:896`; raw `allotment__bill_of_entry__isnull=True` at `license/models/core.py:1008,1032`, `condition_pool.py:107`, `license/models/core.py` `sorted_allotment_list` | No (raw ignores partial netting and M2M) | %-pool remaining and item value can disagree with licence balance. | C-4, D-7 |
| 6 | Hidden-BOE exclusion | helper `balance_calculator.py:44`; direct `annotate_and_exclude_hidden` at `models/core.py:1020`, `condition_pool.py:103`; absent in `calculate_balance.py:32` | Mostly | Same as row 4. | D-6 |
| 7 | `LicenseBalance.balance_cif` writers | `signals.py:311`, `tasks.py:633`, `sync_licenses.py:168`, `update_balance_cif.py:132`, flag-only `calculate_balance.py:205` | Formula identical now (all financial) | Five writers; only one trigger path is event-driven. Filter `core/filtersets.py:137` reads the cache while `filtersets.py:182` reads live. | D-8 |
| 8 | Null threshold | now one constant `core/business_rules/policy.py:5` (100) and `:8` (200) | Centralised | Prior D-1 (six literals) is **fixed**; the 100 vs 200 split remains (05 / C1). Stale comment `calculate_balance.py:205` only. | D-1 |
| 9 | $20 settlement buffer | `allotment/services/paired_allocation_max.py:7`; `views_actions.py:599-602,1011,1269,1420`; `allocation_service.py:65`; `validation_service.py:119,219` | Value same; logic not shared | `required_value_with_buffer` attribute does not exist on the model, so `getattr(..., None) or +20` always falls to the literal. | D-01 |
| 10 | Final-settlement logic | `paired_allocation_max.py:46-58` vs `views_actions.py:1265-1290,1405-1425` | Re-implemented, differs by up to $0.01-$20 | Candidate "Max" can differ from what save accepts. | D-02, C-02 |
| 11 | `cif_inr = cif_fc x rate` | `allotment/models/core.py:158`; `views_actions.py:1265`; `update_exchange_rate.py` (HALF_EVEN); FE (section 3); float in `boe_service.py:145` | Backend model/view identical; command and boe_service differ | Tie-rounding drift. | D-03, C-03 |
| 12 | BOE exchange rate from totals | `bill_of_entry/models.py:263`, `:330` (3dp), `:519` (signal 4dp), `serializers.py:274-277` (float), `views_export.py:875` | No | Same BOE shows different rates per surface. | D-05, C-04 |
| 13 | FX rate lookup | `ExchangeRateModel.get_active_rate` (`core/models.py:760`, 6 callers) vs private `allotment/views.py:17` `_get_active_usd_rate` (returns **float**) vs `bill_of_entry/views/parse_pdf.py:74-96` | Same table, 3 accessors; only one returns float | **NEW** (float FX default fed to the allotment form `views.py:309`). | - |
| 14 | Hard-coded default FX 89.5 | `allotment/views_export.py:35`; `update_exchange_rate.py:19` (float default) | Yes (literals) | **NEW**: silent fallback rate in exports when an allotment has none. | C13 (RDH) partial |
| 15 | allotted qty/value/balance | `allotment/models/core.py:174-209`, `allotment/views.py:209-216`, `allotment/serializers.py:39-42`, `views_actions.py:285-292,1153-1160,1651-1660` | Same formula, 4+ paths (perf projections) | Clamp/`balanced_quantity` semantics repeated. | D-04 |
| 16 | "Remaining" for reconciliation | `reconciliation/services/allocation_service.py:68,97,147,173` | Parameterised near-copies | Intentional. | D-09 |
| 17 | Allotment service layer | `allotment/services/allocation_service.py`, `validation_service.py` vs `views_actions.py` | No (step 0.001 vs 1.000; `validate_allocation_within_limits` double-counts) | Dead code that documents a different rule; risk if revived. | D-11, C-05 |
| 18 | Trade line amount | `trade/models.py:558-566` (Decimal); `trade/serializers.py:232` (`float(obj.compute_amount())`); incentive `:632` | Same rule, float at the API edge | Output float loses nothing at 2dp but breaks "no float in money" rule. | D-08 |
| 19 | Invoice numbering | `trade/models.py:74` (unlocked, global) vs `:431` (locked per seller, string sort) | No | Duplicate invoice numbers possible. | D-07, C-07 |
| 20 | Hidden-BOE invoice stamping | `trade/services/trade_service.py:457` vs `trade/serializers.py:531-537`, `boe_service.py:333`, `trade/models.py:783-788` | No | Hidden BOE overwritten. | D-10, C-06 |
| 21 | Tolerances | `settings.py:584-585` (1.00 / 1.000), `license_balance_ledger_builder.py:28` (10.00), `paired_allocation_max.py` (0.01 / 20), FE `license-balance/allocationMath.ts:16` (0.005) | No, 4 schemes | One "matched" concept, four answers. | D-12, C-08 |
| 22 | Trade save exception swallowing | `trade/serializers.py:610-612,624-626,638-640`: `except Exception: if not force_save: raise` (no log) for nested lines/incentive/payments | n/a | **NEW**: for paired trades (counterpart forces `force_save=True`, `:597-599`) a failed line/incentive/payment sync is silently dropped while the header saves. Potential silent data loss. Logged as NEW-A3 in 05. | - |
| 23 | Balance floor at 0 helper | `LicenseDetailsModel.use_balance_cif` `license/models/core.py:276-284` floors remaining at 0; clamp repeated inline at `models/core.py:563,657,808,1113,1122`, `item_plan.py:93`, `views_actions.py:663,1497` | Same intent, 10+ inline copies | Each site re-encodes DEF-007 "offer 0 when overdrawn". | DEF-007 |
| 24 | Hard-coded product constants | glass 0.7/0.3/3.5/1.8 + 100 threshold `license/models/core.py:571-590`; biscuit 50/100/200 thresholds `:660-700`; SION-specific unit prices elsewhere (Part B) | n/a | Business constants in a model; biscuit prices now resolve to 0 (NEW-A1). | - |

## 2. Float usage in money / quantity paths (non-pivot)

| Where | What | Severity |
|---|---|---|
| `core/scripts/calculate_balance.py:32-130` | whole stored-item writer in float (`to_float`, `round`, `float(getattr) != float(value)` in `update_balance_values`); feeds stored columns | High: C-6 (integer floor plus float) |
| `bill_of_entry/services/boe_service.py:134-158` | allotment->BOE prefill: `float(cif_fc)`, `cif_fc * exchange_rate` | Medium: rounding differs from Decimal HALF_UP; result posted back into a Decimal form |
| `bill_of_entry/serializers.py:274-277` | exchange rate fallback `round(float/float, 4)` | Low (C-04) |
| `allotment/views_actions.py:602,1011` | `str(float(required_value) + 20)` | Low: 2dp value, but float string (e.g. `1000.1+20`) can print with binary noise |
| `allotment/views.py:17-23` | FX default returned as float | Low |
| `trade/serializers.py:232` | `float(compute_amount())` | Low |
| `license/views/dashboard.py:283`, `license_report.py:147-180`, `item_report.py:432`, ~100 sites in `license/views/*` | JSON floats for balances/CIF | Medium for accumulating totals (consumers that add them); exact when displayed |
| `license/models/core.py:701-726` | `float(unit_price)` into `optimize_milk_distribution` (`core/scripts/calculation.py:123`) | Low, report only |

## 3. Frontend-side calculations (duplicates of backend rules)

| FE location | Calculation | Backend twin | Same? |
|---|---|---|---|
| `pages/masters/hooks/useMasterFormCalculations.ts:141-195` | Allotment form: `cif_fc = unit x qty`, `unit = ceil(cif_fc/qty*1000)/1000`, `cif_fc = cif_inr/rate`, `cif_inr = cif_fc x rate` (`toFixed`, JS float) | `allotment/models/core.py:135-160` | No: FE re-derives `unit` from an edited `cif_fc`, backend then overwrites `cif_fc` (C-01). `toFixed` is not HALF_UP. |
| `pages/TradeForm.tsx:436-520` | Line `cif_inr = cif_fc x exc_rate` (`toFixed(2)`), `exc_rate = round(cifInr/cifFc, 2)`, reverse rate/pct from typed amount (3dp) | `trade/models.py:558-566` (amount only); rate stored 4dp | No: C-08, C-10, C-11 |
| `pages/tradeFormHelpers.ts:94-102` | `computeLineAmount` / `computeIncentiveAmount` with BigInt scaled math | `trade/models.py:558-566` | **Yes, exact mirror** (only good one) |
| `pages/masters/NestedFieldArray.tsx:146-150` | `amount_inr = (qty*rate).toFixed(2)`, `cif*pct/100` (float) | same | **NEW**: second, float-based implementation beside the BigInt helper; rate is 3dp, qty 4dp on server. Differs on ties/long decimals until server recompute (DEF-009 makes server authoritative). |
| `pages/TradeForm.tsx:149,390`; `constants.js:80-81` | default billing 7.9% (CIF/FOB) | backend default 0 (`trade/models.py`) | Literal duplicates (D-10) |
| `pages/license-balance/allocationMath.ts:16-19,51-66` | `round2` qty to 2dp, EPS 0.005, `distributeAllocation` | `reconciliation/services/allocation_service.py` strict `_validate_fits`, qty 3dp | No: C-09 |
| `pages/masters/tables/LedgerTab.tsx:140-148,505-523,647` | Re-detects "common CIF balance" licences, sums per-item `balance_cif_fc`, falls back to export CIF for "License Value", computes % used | backend `resolve_effective_cif_mode`, `get_balance_cif` | **NEW/partial**: business mode detection and totals in the client; risk of drift from `effective_cif_mode.py`. |
| `pages/masters/MasterForm.tsx:335-356` | Ledger-upload rows aggregated per item (float sums, `toFixed(2/3)`) into BOE `item_details` | BOE serializer quantizes (HALF_UP) on save | **NEW**: client pre-aggregation in float; server re-quantizes but cannot fix float drift in the sum. |
| `components/planning/PlanningEditor.tsx:438,691,1042,1241` | Planned-CIF / qty totals | Part B | see Part B |
| `pages/allotmentAction/AvailableLicenseCard.tsx:84-144` | display-only `toFixed` of server values; "average" = cif/qty | server `_position_payload` | Display only. The code comment at `views_actions.py:66-70` states the UI must not recreate eligibility; this holds for caps. |

## 4. Suggested consolidation order (candidates only)

1. Retire or rewire the stored item writer (rows 2-4) so it calls `ItemBalanceCalculator` (blocked on owner decision, see 05 / NEW-A2).
2. Drop or fix the MV (row 1) - no readers.
3. One `settlement_buffer()` / `remaining_requirement_cif()` helper for the $20 rule (rows 9-10).
4. Delete `allotment/services/allocation_service.py` + `validation_service.py` after confirming no external importers (row 17).
5. Replace `NestedFieldArray` float math with `tradeFormHelpers.ts` (section 3).
