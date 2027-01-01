# Business-rule audit: BOE, allotment, reconciliation, trade (read-only)

Scope: `apps/allotment`, `apps/bill_of_entry`, `apps/reconciliation`, `apps/trade`, related frontend. Paths relative to `backend/apps/` unless prefixed `FE:` (= `frontend/src/`).
Respected (not re-litigated): production-fix decisions Dec 2026 (BOE-linked allotment delete = 400, licence balance signed/negative, trade `amount_inr` server-recomputed, %-pool at allocation, single-org, allotment `cif_inr` 2dp half-up, `required_quantity` floor), D-A..D-F, no shipping-bill scope.
Licence-balance engine itself (`license/services/balance_calculator.py:1573` `calculate_financial_balance`) is another auditor's scope; referenced only as a dependency.

Scope gaps found first:
- **Accounting**: `apps/accounting/` contains only stale `__pycache__` (no `.py`, not in `INSTALLED_APPS`, no git files). No accounting rules exist in code.
- **UDIN registry**: no model/service/route. `UDIN` appears only as text stripped from DFIA PDFs (`license/parsers/dfia_pdf.py:317`). No rules.
- **Shipping bills**: no code (owner dropped scope 2026-12-20).
- **"Ledger"** here = the licence ledger / frozen BOE rows (`RowDetails.is_frozen`) and the ledger builder tolerance; ledger math lives in `license/`.

## 1) Rules table

Precision legend: D = Decimal, F = float/JS number.

| ID | Name | Domain | Description | Inputs -> outputs | Implementation (file:line) | Tests |
|---|---|---|---|---|---|---|
| ALT-01 | Allotment cif_fc from unit x qty | Allotment | If unit price >0 and qty >0: `cif_fc = unit*qty` 2dp HALF_UP (overrides any supplied cif_fc) | unit_value_per_unit, required_quantity -> cif_fc | `allotment/models/core.py:147-150`; FE `pages/masters/hooks/useMasterFormCalculations.ts:140-146` (F, `toFixed(2)`) | partial (`test_a1_domain_models`) |
| ALT-02 | Allotment unit price from cif_fc / qty | Allotment | Only if unit price is 0: `unit = cif_fc/qty` 3dp ROUND_UP | cif_fc, qty -> unit | `core.py:151-153`; FE `useMasterFormCalculations.ts:150-156,172,193` (F `Math.ceil(x*1000)/1000`) | no direct |
| ALT-03 | Allotment cif_inr | Allotment / FX | `cif_inr = cif_fc * exchange_rate` 2dp HALF_UP (approved) | cif_fc, exchange_rate | `core.py:156-158`; `views_actions.py:1263-1265` (per-item); FE `useMasterFormCalculations.ts:177-183` (F); `management/commands/update_exchange_rate.py:69,88,109,116` (D, default HALF_EVEN) | defects test only |
| ALT-04 | Allotment default exchange rate | Allotment / FX | On create with no rate: latest `ExchangeRateModel.usd` by date | -> exchange_rate | `allotment/serializers.py:372-382`; `views.py:18-27` (returns float); export fallback `views_export.py:35,258,273,530,739` (hardcoded 89.5); command default 89.5 (`update_exchange_rate.py:20`) | no |
| ALT-05 | Required value | Allotment | `required_value = required_quantity*unit` 2dp HALF_UP (cached_property) | -> required_value | `core.py:162-166` | indirect |
| ALT-06 | Allotment balanced qty | Allotment | `max(required_qty - SUM(details.qty), 0)`, 3dp, all detail rows | -> balanced_quantity | `core.py:174-187`; duplicated list annotation `views.py:209-216`; serializer projection `serializers.py:39-42`; locked re-read `views_actions.py:1153-1160` | yes |
| ALT-07 | Allotted value / qty | Allotment | SUM(cif_fc), SUM(qty) of detail rows (all rows) | -> allotted_value | `core.py:190-209`; `views.py:209-210`; `serializers.py:39-41` | yes |
| ALT-08 | Requirement-exhausted gate | Allotment | Reject when remaining qty <=0, or required_value>0 and remaining CIF <=0 | -> 400 `ALLOTMENT_REQUIREMENT_EXHAUSTED` | `views_actions.py:1161-1167` (D, locked) | yes |
| ALT-09 | $20 final-settlement buffer | Allotment | A closing row may exceed remaining allotment CIF by up to $20 when qty equals remaining qty | -> allow/deny | `services/paired_allocation_max.py:7,46-58`; `views_actions.py:1267-1270,1414-1420`; `services/allocation_service.py:64-65`; `services/validation_service.py:119,219`; display `views_actions.py:602,1011` (`float(...)+20`) | partial (module3 scenarios) |
| ALT-10 | Canonical pair rule (CIF = qty x unit) | Allotment | `canonical_cif = qty*unit` 2dp ROUND_UP; submitted cif must match within $0.01 unless final settlement | qty, cif_fc, unit -> ok / `ALLOCATION_PAIR_MISMATCH` | `views_actions.py:1285,1404-1435`; `paired_allocation_max.py:62-68` | yes |
| ALT-11 | Paired max allocation | Allotment | `qty = min(floor_step(qty_ceiling), floor_step(cif_ceiling/unit))`; `cif = ceil2(qty*unit)`; step down while cif>ceiling. Step 1.000 in API, 0.001 in legacy service | ceilings, unit, step -> qty, cif | `paired_allocation_max.py:24-68`; `allocation_availability.py:28-57`; `views_actions.py:93`; legacy `allocation_service.py:80-85` | yes (2 files) |
| ALT-12 | Item availability ceilings | Allotment | actual = min(item avail, allotment remaining); plan = min(actual, plan remaining) | -> paired max | `allocation_availability.py:28-57` | yes |
| ALT-13 | Live qty availability gate | Allotment | `live ledger qty < qty` -> `ALLOTMENT_QTY_EXCEEDS_ACTUAL`/`INSUFFICIENT_AVAILABLE_QTY` | -> 400 | `views_actions.py:1383-1399` | yes |
| ALT-14 | Live licence-balance CIF gate (floored at 0) | Allotment | `max(live financial balance,0) < cif_fc` -> reject; per D-A/D-B capped item value | -> 400 | `views_actions.py:1480-1500+` (`live_balance_by_license`, `_LBC.calculate_financial_balance_for_licenses`) | yes |
| ALT-15 | %-pool hard ceiling | Allotment | When `is_restricted` truthy, cap by pooled available CIF (approved D-C/D-D) | -> 400 | `views_actions.py:~1515-1530` (`available_value_bulk_map`, `apply_pool=True`) | yes (`test_allocate_items_pool`) |
| ALT-16 | Plan-basis cap | Allotment | PLAN mode requires planning target; qty/cif <= remaining plan line | -> 400 codes `NO_PLANNED_*`, `ALLOTMENT_*_EXCEEDS_PLAN` | `views_actions.py:1310-1385` | yes |
| ALT-17 | Expiry / identity checks on allocate | Allotment | see `test_allocate_items_expiry_check` (not re-verified here) | - | `views_actions.py` allocate path | yes |
| ALT-18 | BOE-linked allotment cannot be deleted / item deleted | Allotment | 400 if `bill_of_entry.exists()` | -> 400 | `allotment/views.py:375-392`; item delete `views_actions.py:1739-1810`; legacy `allocation_service.py:195-197,235-237` | partial |
| ALT-19 | Allotment "fully allocated" within 1% | Allotment (legacy) | `current >= 0.99*required` | -> bool | `services/validation_service.py:189` | none, 0 callers |
| ALT-20 | Allotment within-limits check (legacy) | Allotment (legacy) | see Conflicts C-05 | - | `validation_service.py:84-125` | none, 0 callers |
| BOE-01 | BOE totals | BOE | get_total_fc / inr / quantity = SUM of row details, quantized to row precision | rows -> totals | `bill_of_entry/models.py:284-307` | indirect |
| BOE-02 | BOE unit price | BOE | `total_fc/total_qty` 3dp HALF_UP | -> unit price | `models.py:317-325` | none |
| BOE-03 | BOE exchange rate derivation | BOE / FX | Stored rate 4dp = `total_inr/total_fc` (HALF_EVEN), persisted only if differs from stored by >1; derived display 3dp HALF_UP; serializer fallback float 4dp; export fallback raw Decimal | rows -> rate | `models.py:252-270,328-336,504-531`; `bill_of_entry/serializers.py:273-279` (F); `views_export.py:865-875`; FE prefill `useMasterFormCalculations.ts:79-103` | none |
| BOE-04 | RowDetails rounding | BOE | cif_inr/cif_fc 2dp, qty 3dp, HALF_UP | -> stored | `serializers.py:~131-151` | `test_row_details_non_negative` |
| BOE-05 | Individual-item CIF ceiling on BOE row | BOE | Only when licence effective mode = INDIVIDUAL_ITEM: `cif_fc <= effective_source_row_cif_available (+ own persisted value on edit)`. Other modes: NO ceiling (matches signed-balance decision) | -> 400 | `serializers.py:~153-176`; `authoritative_available_cif` `:110` | partial |
| BOE-06 | No BOE quantity ceiling | BOE | RowDetails qty only quantized; no check vs availability | - | `serializers.py:validate_qty` | none (gap G-05) |
| BOE-07 | Frozen rows immutable | Ledger / BOE | `save()` on frozen row silently no-ops; ledger upload bypasses via bulk ops | -> silent skip | `models.py:436-445`; `serializers.py:~450,~478` | none |
| BOE-08 | Hidden BOE (previous owner) | BOE | `invoice_no == "OTH"` + latest HIDE/RESTORE log decides "genuinely hidden"; excluded from balances/matching; audited | -> flag | `models.py:144-183`; `services/boe_service.py:377-470,487-640`; `boe_link_reconciler.py:find_boe_allocation_candidates` | yes (`test_boe_hide_service`) |
| BOE-09 | BOE is_boe flag on allotment | BOE / Allotment | set True on link; cleared on unlink only if no other BOE AND only when new allotment list is non-empty | -> cache flag | `bill_of_entry/serializers.py:~346-360,~380-407` | 6 files mention, none on clear-all |
| BOE-10 | BOE merge | BOE | Move rows not duplicating (sr, txn type); refuse if skipped duplicate has recon links; union allotments; target takes SOURCE port; delete source | -> merged BOE | `boe_service.py:203-318` | 1 file |
| BOE-11 | Resolve dispute | BOE | bulk clear `is_dispute` on rows, no audit log | -> count | `boe_service.py:179-200` | none |
| BOE-12 | Update invoice_no | BOE | trim and set; no hidden guard, accepts "OTH" | -> saved | `boe_service.py:321-340` | none |
| BOE-13 | Allotment item pull into BOE form | BOE | qty/cif from allotment item; cif_inr fallback `cif_fc*rate`; fallback to licence unit_price x qty | -> prefill | `boe_service.py:99-176` (F) | none |
| TRD-01 | Line amount by mode | Trade | QTY: `q4(qty)*q3(rate)`; CIF_INR: `q2(cif_inr)*pct/100`; FOB_INR likewise; 2dp HALF_UP | -> amount_inr | `trade/models.py:558-566,568-570`; IncentiveTradeLine `:~623-626`; FE `pages/tradeFormHelpers.ts:79-102` (BigInt, exact mirror) | yes (`test_trade_line_amount_recompute`) |
| TRD-02 | Totals and rupee round-off | Trade | subtotal = SUM(amount_inr); roundoff = nearest rupee - subtotal; total = nearest rupee | -> 3 fields | `models.py:365-391`; FE total `TradeForm.tsx:527-532` (F, no roundoff) | indirect |
| TRD-03 | Due amount | Trade | `total - SUM(payments)` 2dp | -> due | `models.py:351-362`; `serializers.py:18-46` | yes |
| TRD-04 | Invoice numbering | Trade | `[P-|COM-|COM-P-]PREFIX/FY/NNNN`, FY Apr-Mar, restart each FY | -> number | A: `models.py:74-135` `get_next_invoice_number` (used by API/copy); B: `models.py:431-465` `next_invoice_number` (locked, per seller) | 1 file, no FY unit tests |
| TRD-05 | Company prefix | Trade | 1 word: first 3 letters; else initials | -> prefix | `models.py:50-71` | none |
| TRD-06 | SALE qty gate (no BOE) | Trade | When SALE created without BOEs, SUM(line qty) per item <= live available qty | -> 400 | `trade/serializers.py:~483-500` (create only) | partial |
| TRD-07 | Source-row CIF ceiling on trade line | Trade | INDIVIDUAL_ITEM only; skipped for paired create and for `_force_save` or any counterpart | -> 400 | `serializers.py:179-221,~597` | partial |
| TRD-08 | BOE invoice stamping | Trade / BOE | trade invoice_no/date copied to linked BOEs; hidden BOEs untouched (update path); cleared on unlink/delete | -> BOE fields | `trade/services/trade_service.py:457-492`; `trade/serializers.py:~531-537,~652-664`; `trade/models.py:~780-790` | partial |
| TRD-09 | Paired transfer (copy/sync/unpair) | Trade | Counterpart created/synced atomically; one-sided delete blocked | - | `trade_service.py:127-450`; `models.py:~795-800` | yes |
| TRD-10 | HSN forced | Trade | line HSN always "49070000" | - | `models.py:532` default; FE `tradeFormHelpers.ts:24`, `TradeForm.tsx:141,382,1356` | none |
| REC-01 | Remaining-balance helpers | Reconciliation | remaining = own total - SUM(active, current allocations), each component floored 0; invoice side also subtracts external links; allotment side is independent track | -> (qty, cif_fc, cif_inr) | `reconciliation/services/allocation_service.py:50-200` | yes |
| REC-02 | Allocation fit + licence match | Reconciliation | non-negative; same licence; fit in both sides; no duplicate active pair; **no tolerance** (strict `>`) | -> ValidationError | `allocation_service.py:201-310,437-521` | yes |
| REC-03 | Versioned edit / reverse | Reconciliation | supersede with version+1; reverse with reason; all logged | - | `allocation_service.py:311-655` | yes |
| REC-04 | Auto-link trade.boes | Reconciliation | unambiguous 1:1 candidate within CIF $1.00 and qty 1.000 tolerance; allocates min of the three remainders | -> `auto_migrated / ambiguous / mismatch / no_match` | `boe_link_reconciler.py:98-186`; `lmanagement/settings.py:584-585` | yes |
| REC-05 | CIF/qty comparison report | Reconciliation | flag `abs(diff) > tolerance` (1.00 / 1.000) | - | `reconciliation/services/queries.py:327-400` | yes |
| REC-06 | Near-duplicate BOEs | Reconciliation | same company+port+date, different number, total-FC diff <= $1.00 | - | `queries.py:265-325` (tolerance bound at call) | partial |
| REC-07 | Ledger tie-out tolerance | Ledger | computed vs stored balance mismatch if diff > $10.00 | - | `license/services/license_balance_ledger_builder.py:28,674,954,1259` | partial |
| REC-08 | Ignore/restore warnings | Reconciliation | bookkeeping only, audited | - | `reconciliation/services/warning_service.py` | partial |
| REC-09 | Pending allotment excluded when BOE-linked | Pending utilisation | allotment with a linked BOE, or with active BOE-allotment allocation, is netted out of "outstanding allotment" to avoid double debit; `is_boe` deliberately not trusted | -> allotment debit | `license/services/balance_calculator.py:740-800` (dependency) | yes |

## 2) Duplicates

| Dup ID | Rule | Locations | Identical? |
|---|---|---|---|
| D-01 | $20 buffer (ALT-09) | `paired_allocation_max.py:7`, `views_actions.py:1270,1420`, `allocation_service.py:65`, `validation_service.py:119,219`, `views_actions.py:602,1011` | Value same (20); logic not shared, 7 literals. Display ones use `float()+20` |
| D-02 | Final-settlement logic | `paired_allocation_max.py:46-58` vs `views_actions.py:1267-1270,1414-1420` | Re-implemented, slightly different (see C-02) |
| D-03 | cif_inr = cif_fc*rate | model `core.py:158`, view `views_actions.py:1265`, command `update_exchange_rate.py:69,88,109,116`, FE `useMasterFormCalculations.ts:182`, `TradeForm.tsx:474` | Backend model/view identical (HALF_UP); command differs (HALF_EVEN); FE float |
| D-04 | allotted qty/value/balance | `core.py:174-209`, `views.py:209-216`, `serializers.py:39-42`, `views_actions.py:1153-1160,1651-1660` | Same formula, four code paths (perf projections) |
| D-05 | Exchange-rate from BOE totals | `models.py:263,330,519`, `serializers.py:279`, `views_export.py:875` | Different precision/rounding (C-04) |
| D-06 | Unit price ceil 3dp | `core.py:153`, FE `useMasterFormCalculations.ts:155,172,193` | Same intent; FE float (C-01) |
| D-07 | Invoice numbering | `models.py:74` vs `models.py:431` | Different algorithms (C-07) |
| D-08 | Trade line amount | `models.py:558-566` vs FE `tradeFormHelpers.ts:94-102` | Identical by design (DEF-009), exact math; only exact mirror in scope |
| D-09 | Remaining balances | `reconciliation/allocation_service.py:68-200` (4 near-copies) | Same pattern; parameterised differences intentional |
| D-10 | BOE invoice stamping | `trade_service.py:457` vs `trade/serializers.py:531-537` | Not identical, see C-06 |
| D-11 | Allotment service layer | `allotment/services/allocation_service.py`, `validation_service.py` vs views_actions | Legacy; zero callers outside `services/__init__.py`; parallel formulas |
| D-12 | Tolerances | `settings.py:584-585` (1.00 / 1.000), `license_balance_ledger_builder.py:28` (10.00), `paired_allocation_max.py` (0.01 / 20), FE `allocationMath.ts:16` (0.005) | Four different tolerance schemes |

## 3) Conflicts

| ID | Conflict | Concrete example | Business impact |
|---|---|---|---|
| C-01 | FE allotment form recomputes unit price from edited `cif_fc` (ceil 3dp); backend Priority-1 then overwrites `cif_fc = unit*qty` | qty 3000, entered cif_fc 1000.01 -> FE unit 0.334 (ceil of 0.333337) -> backend cif_fc = 0.334*3000 = **1002.00** (entered 1000.01) | Required value silently inflated by up to `0.001*qty`; breaks allotment requirement / $20 buffer arithmetic; user-entered CIF lost |
| C-02 | Final-settlement semantic differs between paired-max and the view | `paired_allocation_max` returns `nominal` (`qty*unit` ceil2) or `target_cif`; view accepts cif == remaining (within 0.01) OR cif == canonical <= remaining+20; outer gate at `:1267` only checks qty and `<= remaining+20`, not pair | Candidate API "Max" may differ from what save accepts by up to $0.01-$20; a qty==remaining row can commit CIF above required by <=$20, thereafter `remaining_requirement_cif` floors to 0 (cap not a hard total) |
| C-03 | FX rounding mode: model/view HALF_UP vs `update_exchange_rate` command `quantize(0.01)` = HALF_EVEN | cif_fc 0.15 x rate 89.5 = 13.425 -> model/view **13.43**, command **13.42** | INR drift of 0.01 on each exact tie between the bulk re-rate command and a normal save; a later save flips the value again |
| C-04 | BOE exchange rate: stored 4dp HALF_EVEN, only refreshed if diff >1; derived 3dp HALF_UP; serializer fallback float 4dp; export uses raw Decimal | BOE total_fc 1000, total_inr 88,123.456: stored stays old rate unless it moved >1; API shows stored; export shows stored; only when 0 the serializer shows 88.1235 while `get_exchange_rate` returns 88.123 | Same BOE shows different rates across API/export/model; stale stored rate after row edits up to 1.0 INR/USD (about 1.1% of CIF INR) |
| C-05 | `validate_allocation_within_limits` double-counts: `current + added > balanced_quantity` where `balanced_quantity` is already `required - allocated` (`core.py:175`) | required 100, allocated 60 (balanced 40), add 30: new=90 > 40 -> rejected although only 10 left is needed... and add 41 when 40 remain: new=101>40 rejected correctly but add 30 wrongly rejected | Dead code (0 callers) but contradicts live rule ALT-08; a re-wire would block valid allocations. Also filters `is_boe=False` whereas live rule counts all rows |
| C-06 | Hidden-BOE protection bypassed: `stamp_boe_invoice_from_trade` skips hidden BOEs, but trade **create** (`trade/serializers.py:531-537`), BOE `update_invoice_no` (`boe_service.py:333`), unlink/delete clears (`serializers.py:655-659`, `models.py:783-788`) overwrite `invoice_no` directly | Hidden BOE (`invoice_no="OTH"`) attached to a new trade with invoice `LM/2025-26/0005` -> invoice_no overwritten, BOE silently un-hidden, no HIDE/RESTORE log, licence balance not refreshed | Previous-owner utilisation re-enters balance (overstates debit); no audit trail. Conversely `update_invoice_no("OTH")` hides without log or recompute |
| C-07 | Two invoice-number generators: A not locked, global across companies, max over all; B locked per seller, string `order_by('-invoice_number')` | Two concurrent requests via A both return `LM/2025-26/0012`; B with seq >9999 sorts "9999" > "10000" | Duplicate invoice numbers (tax-compliance risk); A used by API/copy; B unused by API |
| C-08 | Tolerance inconsistency across the same BOE-vs-invoice concept | Reconciliation $1.00 / 1.000 kg; allotment pair $0.01; ledger tie-out $10.00; FE allocation EPS 0.005 | A trade-vs-BOE difference of $5 is "mismatch" in REC-04/05 but "matched" in the ledger; strict REC-02 has no tolerance so an auto-match within tolerance may fail to allocate exact amounts |
| C-09 | FE `distributeAllocation` rounds **qty to 2dp** (`round2`) while qty is 3dp everywhere (D-F) | remaining qty 1.235 -> FE allocates 1.24 (`Math.round(123.5)`=124) or 1.23; server then sees over-allocation/under-allocation (`_validate_fits` strict) | Reconciliation drawer proposes qty that fails server validation by 0.005 kg or leaves 0.005 unallocated; EPS (0.005) masks on client only |
| C-10 | FE trade form reverse-calcs rate/pct from typed `amount_inr` (3dp rounding) then server recomputes amount from rate (DEF-009) | qty 3000, amount 1000.01 -> rate 0.333 -> server amount **999.00** | User-typed amount differs from stored by up to `0.0005*qty` (INR 1.5 at qty 3000); approved behaviour but UI does not show recomputed value before save |
| C-11 | FE trade `exc_rate` = 2dp (`TradeForm.tsx:482`); model field 4dp; BOE 4dp | cif_inr 88,123.46 / cif_fc 1000 -> FE 88.12 (stored line exc_rate 88.12) vs BOE 88.1235 | Line-level rate not reproducible from INR/FC; CIF INR recomputed by FE as 1000 x 88.12 = 88,120.00 (INR 3.46 lower) |
| C-12 | FE trade total (float sum, no roundoff) vs server total (nearest rupee) | lines 100.40 + 200.30 -> FE 300.70, server subtotal 300.70, roundoff +0.30, total **301.00** | Displayed total differs from invoice/PDF total until save |
| C-13 | SALE qty gate only on create; update path has no equivalent; CIF ceiling only for INDIVIDUAL_ITEM and bypassable by any client sending `_force_save` (`serializers.py:183`) | PATCH trade raising qty_kg beyond availability: accepted | Over-consumption through edit; single-org role-gated so limited to authorised users, but a hidden API flag bypasses a business check |

## 4) Gaps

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

## 5) Frontend-embedded rules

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

## Summary
1. Core allotment pair/settlement math is consolidated in `paired_allocation_max.py` and well tested, but the $20 buffer and final-settlement rule are re-implemented in 7+ places (D-01/D-02, C-02).
2. Highest-risk conflicts: FE unit-price ceil overwriting entered cif_fc (C-01, up to $2 on 3000 kg), hidden-BOE bypass via trade create/`update_invoice_no` (C-06), duplicate and unlocked invoice numbering (C-07).
3. Rounding is inconsistent (HALF_UP / HALF_EVEN / ROUND_UP) and four unrelated tolerance schemes exist ($0.01 / $1.00 / $10.00 / 0.005); FE uses float for all form math except the trade amount mirror.
4. Accounting, UDIN registry and shipping bills have no code in this repo (accounting is orphaned `__pycache__`); the legacy `allotment/services/{allocation,validation}_service.py` is unused, untested and contains a double-count bug (C-05).
5. Untested: exchange-rate derivation, resolve_dispute, update_invoice_no, allotment item pull, FX update command, FY/prefix logic; no BOE quantity ceiling (G-05); USD/INR are mixed without currency fields (G-08).
