# 05 Conflicting rules - Part A: licence balance, BOE, allotment, trade, reconciliation, core, frontend

Branch `feature/fix-to-production`, read-only, 2027-01-01. Part B: SION/planning/pivot conflicts are in
`docs/clean-rules/CONFLICTING_RULES.md` (SPP section) and the `_B_` files in this folder.
Policy: this file **does not decide anything**. Every row ends in a question for the owner ("needs owner decision") or names the
approved rule it contradicts. Already-approved rules (memory / `docs/decisions`): CIF FC is USD-based; DEF-007 negative balance
reported, new availability clamped at 0; D-A item avail capped at licence balance; D-D %-pool at allocation; D-F qty 3dp; Item Pivot
canonical engine; CIF-short keeps qty.

Prior catalogue `docs/clean-rules/CONFLICTING_RULES.md` (C-n LIC, C-nn BAR, Cn RDH) is **not recopied**. Section 1 re-checks each prior
entry against the current tree; section 2 lists **new** conflicts (NEW-An) found in this pass. Note `docs/MASTER_BUSINESS_RULES.md`
states "CONFLICTING RULES: None identified" - true only for planning rules; it predates and ignores everything below.

## 1. Prior conflicts: status at HEAD (verified against current code)

| Prior ID | Still true? | Evidence now | Owner decision needed? |
|---|---|---|---|
| LIC C-1 three live balance formulas | Yes (by design) | `balance_calculator.py:1350,1407,1573`; overview cards still use raw (`license_overview_summary.py:11`) | Yes: which figure do the "Total - Debited - Allotted = Balance" cards show, and must UI labels name the formula? |
| LIC C-4 / D-7 unlinked-allotment filter | Yes | raw `allotment__bill_of_entry__isnull=True` at `license/models/core.py:1008,1032`, `condition_pool.py:107` | Yes: retire raw filter in favour of engine (changes %-pool numbers)? |
| LIC C-5 item value vs item balance | Yes | `models/core.py:1110-1126` vs `balance_calculator.py:1712+`; serial-1 carve-out `calculate_balance.py:135-150` | Yes: is the serial-1 carve-out still wanted given D-A? |
| LIC C-6 stored qty writer | **Yes, and contradicts D-F** | `calculate_balance.py:95-99` `round_down(x, 0)` + float + no hidden exclusion; DEF-016 added ARO deduction but kept integer floor | **Yes (approval pending per defect register DEF-016)**: stored qty integer vs approved 3dp? |
| LIC C-7 purchase amount 0dp / USD in INR field | Yes | `license/models/core.py:2309-2325` | Yes: rounding (0dp vs 2dp) and whether `CIF_USD` source may populate `amount_inr` |
| LIC C-9 / BAR C-04 BOE FX precision | Yes | `bill_of_entry/models.py:253-268,328-336,504-530`, `serializers.py:271-277` | Yes: one precision and one refresh threshold (currently ">1 delta") |
| LIC C-11 / RDH C2 MV formula | Yes, no readers | `core/materialized_views.py:53-80` subtracts INR `cif_inr` from USD credit; cross-join fan-out | Yes: drop MVs, or fix and wire? (CIF FC = USD decision makes the INR subtraction wrong by definition) |
| BAR C-01 FE unit price recompute | Yes | `useMasterFormCalculations.ts:150-195` vs `allotment/models/core.py:141-155` | Yes: which side owns unit price vs cif_fc |
| BAR C-02 final settlement | Yes | `paired_allocation_max.py:46-58` vs `views_actions.py:1265-1290,1405-1425` | Yes: is the $20 buffer a business rule or an FX/rounding patch? Make configurable? |
| BAR C-03 HALF_EVEN vs HALF_UP | Yes | `update_exchange_rate.py` vs `allotment/models/core.py:158` | Yes (low) |
| BAR C-05 double-count validator | Yes, dead code | `allotment/services/validation_service.py:~95-125` has zero callers | Delete? (owner/lead) |
| BAR C-08 / D-12 tolerances | Yes | `settings.py:584-585`, `license_balance_ledger_builder.py:28`, `paired_allocation_max.py`, `allocationMath.ts:16` | Yes: one tolerance policy for "BOE vs invoice matched" |
| BAR C-13 `_force_save` bypass | **Widened** | see NEW-A3: paired trades skip the CIF ceiling and swallow sync exceptions | Yes |
| RDH C1 null threshold 100 vs 200 | Yes; literals centralised (`policy.py:5,8`) | `policy.py` comment itself says "pending owner approval" | Yes: one threshold, or document two? |
| DEF-013 billed_cif vs quantity on paired SALE | Yes (defect register: BLOCKED, owner rule) | pivot; cross-refs A-07 (`calculate_debit` nets allocated CIF, SALE counted in `calculate_trade`) | Yes |
| DEF-009 old stored trade lines | Open question in defect register | trade lines recomputed on next save (`trade/models.py:568-577`) | Yes |

## 2. New conflicts found in this pass

### NEW-A1  Biscuit / glass product blocks use a price field that no longer exists
- `license/models/core.py:395-405,676-726` read `items__unit_price` from `import_license_grouped`, but that queryset (`:373-383`) selects
  only `hs_code`, `items__name`, `description` and two sums. Result: `juice_unit_price`, SWP/CHEESE/WPC prices are always 0, so the
  juice and milk allocation in `cif_value_balance_biscuits` (`:653-760`) never allocates. Glass block (`:562-600`) does not use it but
  hard-codes 0.7 / 0.3 / 3.5 / 1.8 USD per kg and a 100 kg threshold.
- Same root cause as DEF-001/DEF-003 (price removed from `ItemNameModel`; "planning will provide prices"). Only consumer found:
  `license/tables.py:253-262` (django-tables2; no view imports it) - probably dead.
- **Needs owner decision:** delete these blocks, or keep and source prices from planning? (No code touched.)

### NEW-A2  `boe_service.py` references a field that does not exist
- `bill_of_entry/services/boe_service.py:149` reads `license_item.unit_price` (and `:145-158` float math). `LicenseImportItemsModel`
  (`license/models/core.py:~915-990`) has no `unit_price`; the fallback raises `AttributeError` when an allotment item has zero CIF and the
  licence item has a quantity. Also contradicts the "planning will provide prices" decision (DEF-003).
- **Needs owner decision:** what should the BOE prefill do when the allotment item has no CIF (skip row, use planning price, or fail with a validation error)?

### NEW-A3  Trade save: paired trades bypass CIF ceiling and swallow nested-sync errors
- `trade/serializers.py:183-189`: any trade with a counterpart forces `force_save=True`, which skips the line CIF ceiling entirely
  (paired SALE can over-consume a source row). `:597-599,610-612,624-626,638-640`: with `force_save`, an exception in syncing lines,
  incentive lines or payments is swallowed with no log while the header saves.
- Contradicts: DEF-007 spirit (never silently exceed availability) and BAR C-13 (which only noted the bypass).
- **Needs owner decision:** (a) should a paired SALE respect source-row availability? (b) should nested-sync errors ever be swallowed?
  (This is correctness-risk, not only policy: silent loss of payment/line edits.)

### NEW-A4  BOE debit has no server-side ceiling outside INDIVIDUAL mode, and no qty ceiling at all
- `bill_of_entry/serializers.py:147-173` (CIF, individual mode only), no quantity comparison anywhere in `RowDetailsSerializer`.
  Compare trade SALE, which gates qty (`trade/serializers.py:482-500`), and allotment, which gates both.
- DEF-007 says overdrawn licences are allowed to report negative, which may explain the legacy path.
- **Needs owner decision:** may a BOE legitimately overdraw CIF or quantity in legacy mode, or should the same availability ceiling apply as in allotment/trade?

### NEW-A5  Item qty and item CIF are floored / clamped in different places with different semantics
- Quantity: stored writer floors to integer and clamps >= 0 (`calculate_balance.py:95-99`); service returns 3dp; allotment candidates clamp >= 0 (`allocation_availability.py:31`).
- CIF: licence balance negative (A-02) but item available clamped to >= 0 (A-13); `use_balance_cif` floors remaining at 0 (`models/core.py:276-284`).
- A licence at -50 USD shows balance -50 on the licence list, 0 available on every item, and stored `available_quantity` still positive. 
- **Needs owner decision:** should negative licence balance also zero out *quantity* availability, or is quantity independent of CIF overdraft?

### NEW-A6  Two FX sources and two defaults
- `ExchangeRateModel.get_active_rate()` (latest-dated row, `core/models.py:760`) vs a hard-coded `89.5` in `allotment/views_export.py:35`
  (used when an allotment has no rate) and as the `update_exchange_rate` default, vs `allotment/views.py:17` float lookup, vs parse_pdf
  using the BOE's own rate only for USD BOEs (`parse_pdf.py:74-96`).
- Conflicts with "CIF FC stays USD-based" only if a non-USD BOE reaches CIF FC with the wrong rate (prior C-10).
- **Needs owner decision:** is a literal fallback rate acceptable in exports, or must it fail / use the latest master rate?

### NEW-A7  Frontend re-implements business calculation (drift risk, not currently proven wrong)
- `NestedFieldArray.tsx:146-150` float amount vs `tradeFormHelpers.ts:94-102` BigInt vs server `trade/models.py:558-566`.
- `LedgerTab.tsx:140-148,505-523` decides "common CIF balance" licences and sums item balances in the browser, parallel to
  `effective_cif_mode.py`; `MasterForm.tsx:335-356` pre-aggregates ledger-upload rows in float.
- **Needs owner decision:** policy that the server is sole authority (as stated in `views_actions.py:66-70` for allotment) extended to trade form and ledger tab?

### NEW-A8  Stale master rule doc
- `docs/MASTER_BUSINESS_RULES.md:34-36` ("None identified") and its rule IDs cover planning only; it does not mention any rule in sections 1-7 of `03_BUSINESS_RULE_INVENTORY.md`. Not a code conflict; a documentation conflict.
- **Needs owner decision:** adopt `docs/clean-rules/` + this folder as the rule source of truth?

## 3. Hard-coded values that encode business rules (for owner review, none changed)

| Value | Where | Meaning |
|---|---|---|
| 100 / 200 USD | `core/business_rules/policy.py:5,8` | null licence thresholds |
| 30 / 15 / 60 days | `policy.py:25`, `item_report.py:29,101`, FE `Dashboard.tsx:86` | expiry windows |
| $20 | `paired_allocation_max.py:7`, `views_actions.py:599-602,1011,1269,1420`, `allocation_service.py:65`, `validation_service.py:119,219` | allotment CIF settlement buffer |
| 0.99 | `validation_service.py` (`check_allotment_fully_allocated`) | "fully allocated" at 99% (dead code) |
| 0.01 | `license/models/core.py:1107`, `core/scripts/calculate_balance.py` | CIF marker value |
| 1.0 (rate delta) | `bill_of_entry/models.py:265,526` | refresh BOE FX only if delta > 1 |
| $1.00 / 1.000 / $10.00 / 0.005 | see section 1 (tolerances) | match tolerances |
| 7.9 % | FE `constants.js:80-81`, `TradeForm.tsx:149,390` | default billing percent |
| 89.5 | `allotment/views_export.py:35`, `update_exchange_rate.py:19` | fallback USD/INR |
| 0.7 / 0.3 / 3.5 / 1.8, 100, 50, 200 | `license/models/core.py:571-700` | glass/biscuit product constants |
| 2 / 3 / 5 / 10 % | `license/serializers/incentive.py:426` (Part B) | allowed CIF restriction values |

## 4. Not verified in this pass

- Reconciliation allocation internals beyond validation shape (`reconciliation/services/allocation_service.py:224-750`), the ledger builders' row semantics (`license_balance_ledger_builder.py`, `canonical_ledger_service.py`), and `license/views_incentive.py` / `serializers/incentive.py` math were skimmed via the index and prior docs only.
- No runtime evidence (no tests run, no DB). "Dead" means no importer found by grep; external scripts under `scripts/` were not searched.
