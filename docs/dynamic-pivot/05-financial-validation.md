# Item Pivot - Financial Validation (Phase-1 audit)

Status: PHASE 1 AUDIT, read-only. No code, migration or DB change was made.
Scope: working-tree state of `feature/fix-to-production` (uncommitted edits included).
Method: rules were derived from the models and the canonical balance engine
(`balance_calculator.py`, `core/scripts/calculate_balance.py`, `item_usage.py`), then compared with what
the pivot does. Existing pivot code and docs were not trusted. Nothing was executed (no DB reads, no tests);
every "verdict" is from static reading, so "verified" means "matches the canonical rule on reading",
and anything runtime-dependent is marked unverified.

## 0. Approval gate

**NOT APPROVED - no new calculation may be published.** (Third pass: gate still NOT APPROVED; the doc-only additions below do not change it.)
No pivot figure in this document is certified. The pivot may keep serving its current figures, but no new
or changed formula (and no new column, total or export that relies on one) may ship until the
P0/P1 items in section 4 are resolved or explicitly accepted by the owner and the section 6 fixture matrix passes.

## 1. Data flow (what feeds the pivot)

```mermaid
flowchart LR
  V[item_pivot_report.py:786-793 licence filter min_balance on FINANCIAL balance] --> S[ItemPivotService.build]
  P[(LicenseItemPlan active, not deleted, not cancelled)] --> S
  U[item_usage.get_item_usage_for_items] --> S
  BN[billed_no_boe_*_bulk_map SALE lines with no BOE] --> S
  U -->|RowDetails DEBIT, BOE not null, not hidden| S
  U -->|AllotmentItems whose Allotment has no linked BOE| S
  S --> C[cells per licence, key = product_category:SION]
  C --> T[group totals + licence rows]
  C --> PI[project_item_summary: bucket canonical_item_id + SION]
```

Dead code: `item_pivot_aggregation.py` (`ItemPivotAggregationService`) has no caller in the app
(grep: only its own definition). It uses floats and joins `ItemNameModel` M2M per import item (an import
item mapped to two names is counted under both). Not in the live path, but it must not be revived.

## 2. Canonical rules derived from the models (reference for comparison)

| Quantity | Canonical rule | Source |
|---|---|---|
| Licence CIF credit | SUM(`LicenseExportItemModel.cif_fc`), 0 if none | `balance_calculator.py:92` |
| Import item qty / CIF | `LicenseImportItemsModel.quantity` (3dp) / `cif_fc`, `cif_inr` (2dp) | `license/models/core.py:912-917` |
| BOE debit | `RowDetails` with `transaction_type='D'`, BOE not null, BOE not genuinely hidden. Unique per (BOE, import item, type) | `bill_of_entry/models.py:429`, `annotate_and_exclude_hidden:58` |
| BOE reversal | NOT modelled: CREDIT (`'C'`) rows exist as a type but no balance code reads them (all sums filter `DEBIT`) | `core/constants.py:11`, `calculate_balance.py` |
| Allotment (outstanding) | `AllotmentItems.contributed`: 0 if parent Allotment has any linked BOE (M2M `BillOfEntryModel.allotment`), else `cif_fc - min(cif_fc, SUM active BOEAllotmentAllocation)`; qty same rule | `balance_calculator.py:712-800` |
| AT vs ARO | stored item "allotted" = AT only; ARO is folded into "debited". Licence `calculate_allotment` sums all types | `balance_calculator.py:896`, `calculate_balance.py:100-135` |
| Direct sale qty | SALE lines, excluding paired transfers (counterpart/linked_trade), minus InvoiceBOEAllocation qty, 0 if a linked BOE debits the same item | `balance_calculator.py:1874-1940` |
| Item available qty | `quantity - debited - allotted - direct_sale`, floored at 0 | `calculate_balance.py:calculate_available_quantity` |
| Licence balance (Customs) | `credit - raw BOE debit - allotment`, floor 0 | `balance_calculator.py:1350` |
| Licence balance (Financial, the displayed/used figure) | `opening + purchase credit - SALE trade CIF - unmatched BOE debit - allotment`, floor 0 | `balance_calculator.py:1583`, `get_balance_cif` |

Two balance engines exist and legitimately differ. The pivot filters on one and displays the other (finding F-01).

## 3. Line-by-line audit

Legend: grain = row granularity the figure is computed at; DC = double-count risk; verdict V (verified), D (discrepancy), U (unverified).
Line refs are `item_pivot_service.py` (IPS), `item_pivot_item_summary.py` (IPIS), `item_usage.py` (IU).

| # | Figure | Formula in pivot (file:line) | Grain | Double-count risk | Null/zero | Rounding | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | Licence CIF FC (`total_cif`) | SUM export `cif_fc` (IPS:258). Matches canonical credit | licence | none (single FK list, no join) | no export -> 0 | Decimal exact, str | V |
| 2 | CIF INR | Never read anywhere in IPS/IPIS (grep `cif_inr` = 0 hits). Pivot is FC only | n/a | n/a | n/a | n/a | V as scope; see section 5 currency |
| 3 | Licence qty (`total_qty`) | Non-% plan: `provenance.total_quantity`, else SUM source `item.quantity` (IPS:318-322); % plan: target qty or base*pct/100; unplanned: `item.quantity` (IPS:452) | plan line / source item | Several plan rows for the same target+source are merged once (`_merge_plan_cell`, IPS:98-137) - ok. Two targets sharing one source each carry the source qty (by design for splits; see F-05) | missing -> 0 | exact | U (depends on persisted provenance; not re-derivable from models) |
| 4 | Allotment qty / CIF FC | `AllotmentItems` where `allotment__bill_of_entry__isnull=True` (IU:103,146); summed with `row.qty/row.cif_fc` (IPS:190-191) | AllotmentItems row | No join multiplication (anti-join on reverse M2M returns one row per item). No type filter, no BOEAllotmentAllocation netting | `or 0` | exact | D (F-04) |
| 5 | Allotment CIF INR | not used | - | - | - | - | n/a |
| 6 | BOE qty | SUM `RowDetails.qty` DEBIT, non-hidden (IU:132-142; IPS:188) | RowDetails row | `unique_together(boe, item, type)` prevents duplicate row; query has only FK `select_related`, no one-to-many join before SUM | `qty` default 0, non-null | exact | V |
| 7 | BOE debit CIF FC / INR | SUM `cif_fc` (same rows). `cif_inr` unused | RowDetails row | none | non-null default 0 | exact | V (FC), INR n/a |
| 8 | Debit by mapped target | `mapped_usage[(source_item, bill_of_entry.planning_target_item_id)]` (IPS:168-179) | RowDetails -> target | A row maps to one target only if `planning_target_item_id` set | unmapped rows skipped here | exact | see F-05 |
| 9 | Fallback usage when no mapped usage | If cell has no mapped BOE and no mapped allotment qty and not %, use FULL source-item usage (IPS:323-327) | source item | **HIGH**: every plan target sharing a source and lacking mapped usage receives the whole source usage | - | exact | D (F-05) |
| 10 | Billed (SALE, no BOE) qty/CIF | SUM `LicenseTradeLine.qty_kg/cif_fc` where SALE and `trade__boes__isnull=True` (IU:187-235) | trade line | Anti-join, no multiplication. But no exclusion of paired transfers (`counterpart`/`linked_trade`) and no InvoiceBOEAllocation netting, unlike canonical direct-sale rule | Coalesce 0 | exact | D (F-03) |
| 11 | Item balance qty (non-%) | `audit_remaining_quantity` from provenance; if it equals `plan.planned_quantity` then `total - boe - allot - billed` (IPS:345-348) | cell | Billed deducted only when the equality branch fires | floor 0 on output (IPS:404) | exact | D (F-06) |
| 12 | Item balance qty (%) | `adjusted_total - boe - allot - billed` (IPS:344) | cell | - | floor 0 | exact | V vs stated rule; floors hide negatives |
| 13 | Unplanned item balance qty | `max(qty - boe - allot - billed, 0)` (IPS:454) | import item | merged into category cell by `_merge_plan_cell` | - | exact | V |
| 14 | Merge of cells in same category | Sums qty/CIF fields but NOT `billed_qty`/`billed_cif` or `item_cif_cap` (IPS:123-136 field list) | cell | Under-count of billed for merged distinct sources; `_add_balance_fields` then overstates balance CIF | - | - | D (F-07) |
| 15 | Item balance CIF | `max(canonical_item_cif_capacity - (boe_cif+allot_cif+billed_cif), 0)` (IPS:32-43); capacity = `source_cif * adjusted_qty / source_qty` (IPS:373) | cell | Proportional capacity is a display allocation, not a stored fact | source_qty 0 -> capacity 0 | capacity not quantized (long decimal string), balance `str(Decimal)` | D (F-08), U |
| 16 | Item "available CIF" | Only if `provenance.item_cif_cap` present, else None (IPS:370-375); consistent with decision D-A..D-F "no item CIF unless explicit cap" | cell | - | None kept as None through summary | 2dp HALF_UP in summary | V |
| 17 | Licence debited / allotted CIF | SUM of usage over all import items (IPS:259-260) | licence | Counts each import item once | - | exact | V |
| 18 | Licence balance CIF | `max(total_cif - debited_cif - allotted_cif, 0)` (IPS:589) = Customs-style, no purchase credit, no SALE trade, no previous-owner (hidden) utilisation | licence | - | floor 0 | exact | D (F-01) |
| 19 | Licence-level billed | Not subtracted at licence level but subtracted at cell level | licence vs cell | Sum of cell balance CIF will not equal licence balance when billed exists | - | - | D (F-02) |
| 20 | Group totals | Sum of licence rows; per-item totals sum applicable cells (IPS:617-632) | group | Summed after per-cell floor `max(...,0)` so negatives never offset | - | `_text` of exact Decimal | V (by design); note floors |
| 21 | Summary projection actual used | `actual = debited + allotted` ONLY (billed omitted) (IPIS:85-87); available taken from cell (`available_qty` already net of billed) | bucket | `total - actual_used != available` whenever billed > 0; over-utilised qty ignores billed (IPIS:96) while service's own check includes it (IPS:548-557) | floors | 0.001 / 0.01 HALF_UP on bucket sums | D (F-09) |
| 22 | Summary opening CIF | `licence_cif` dict keyed by licence id, counted once per licence per bucket; grand total de-duplicated (IPIS:69,166) | licence | A licence holding two items is counted once overall but once in EACH item row (row total_cif values do not sum to the grand total - by design, documented in code) | - | 0.01 | V |
| 23 | Item identity | Cell key `product_category:SION` (IPS:303); `canonical_item_id` = first plan's `item_name_id`; unplanned = first attached `ItemNameModel` with no ordering (IPS:442-445) | cell | Different `ItemNameModel`s of the same category merge into one cell attributed to the first; unmapped lines all collapse into `(None, SION)` in the summary bucket | - | - | D (F-10) |
| 24 | Unit price | `balance_cif / balance_qty` 2dp HALF_UP, only if qty>0 (IPS:46, IPIS:42); RUTILE-only in summary | cell/bucket | summary sums clamp positives per cell first | None if qty 0 | HALF_UP 0.01 | V |
| 25 | Planned qty/CIF | Persisted `LicenseItemPlan` (active, not deleted, not cancelled) summed per cell (IPS:147-156) | plan row | Plans are filtered for cancel/delete: V. Duplicate plan rows are intentionally summed - a duplicate persisted plan would double the plan | - | - | U (needs data check for duplicate plans per import item) |
| 26 | Cancelled / reversed | Plan cancel handled. BOE has no cancel flag in the model; "hidden" BOEs excluded only if `invoice_no='OTH'` AND latest ReconciliationLog is HIDE (`models.py:58-120`); CREDIT RowDetails ignored | - | - | - | - | D (F-11) / U |
| 27 | Missing records | No debit -> 0; no allotment -> 0; no CIF -> capacity 0 and unit price `0.00` when qty>0 (IPS:46 shows it computes `0/qty`); missing HSN/description handled by category fallbacks | - | - | - | - | V with note |
| 28 | Currency | FC (USD) only; INR columns never shown; no exchange rate read; no per-row currency field consulted | - | - | - | - | U (see section 5) |

### Shared definitions of "used" and "balance" (identical table in 01, 02, 05; verified against source 2026-12-31, read only)

| Level | "Used" | "Balance" | Billed (SALE, no BOE)? | Source |
|---|---|---|---|---|
| Cell (per licence x column key) | qty = debited + allotted + billed; CIF = boe_cif + allot_cif + billed_cif | qty = see 01 s5.2 (percentage / `audit_remaining_quantity` / `total - boe - allot - billed`); CIF = `max0(canonical_item_cif_capacity - used CIF)` | included | svc:548, svc:32-43 |
| Licence total (row columns) | `debited_cif` (all BOE debit rows) + `allotted_cif` (open allotments) | `balance_cif = max0(total_cif - debited_cif - allotted_cif)`; group total = sum of these floored values | **omitted** | svc:259-260, 589, 623 |
| Item summary projection | `actual = boe + allot` only | `available` is taken from the cell (already net of billed), so `total - actual != available` when billed exists | **omitted** | item_pivot_item_summary.py:85-87 |
| Top-level `items[]` (per bucket, across licences) | qty = SUM(cell.debited_qty) + SUM(cell.allotted_qty) + SUM(cell.billed_qty), no per-cell floor; CIF = max0(SUM boe_used_cif + allotted_cif + billed_cif) | `available_qty = max0(SUM total_qty - used)`; `balance_qty_after_plan = max0(available - SUM plan_qty)`; `available_cif_before_plan` / `balance_cif_after_plan` always None | **included** | svc:673-693 |
| Financial (authoritative; min-balance filter) | opening + purchase credit - sale debit - BOE debit - allotments | `max0(...)`, 2 dp | n/a (uses trades directly) | balance_calculator.py:1690-1700; view:731-735; models/core.py:330 |

The service therefore holds FOUR "used" definitions (cell, licence, item-summary projection, top-level `items[]`); the pivot shows three different "used" figures and a non-authoritative licence balance next to the Financial balance used for filtering. Not reconciled by any test.


## 4. Findings (ranked)

Severity: P0 = wrong money shown with no signal; P1 = wrong under common data; P2 = edge case / consistency.

**P0**

- **F-05 (reasoned, not reproduced) Shared-source fallback double count (IPS:323-327).** If a source import item feeds two plan targets
  (split or alias mapping) and a target has no `planning_target_item`-mapped usage, that target receives the
  source item's ENTIRE BOE and allotment usage. Two targets -> usage counted twice across cells while the
  licence row counts it once. A mixed case is worse: usage mapped to target T (no plan cell for T/source)
  is also re-attributed to the other target by the fallback. Needs a runtime confirmation fixture (F9); status is reasoned from code, not reproduced.
- **F-01 Licence balance is not the engine's displayed balance (IPS:589 vs `balance_calculator.py:1583`).**
  The licence filter (`item_pivot_report.py:731`) uses the Financial balance; the row shows `total_cif - debited - allotted`
  (Customs-style). For licences with purchase credit, SALE trades, or previous-owner hidden BOEs the figure can differ
  materially from License List/Ledger. `docs/architecture/CALCULATION_OWNERSHIP.md:26` says the pivot reads the financial balance "verbatim"; the live code does not.
- **F-05b Billed is always whole-source (reasoned, not reproduced; IPS:328-329).** `billed_qty/billed_cif` sum `usage_totals` of all source items regardless of mapped usage, outside the fallback guard at IPS:323. Two targets sharing a source each carry the full billed amount, so billed double counts across cells even when BOE/allotment are correctly mapped. Needs fixture F9 extended with a SALE no-BOE line.

**P1**

- **F-02 Cell vs licence billed inconsistency.** Cells subtract billed (SALE, no BOE) qty/CIF; licence totals do not. Sum of item balance CIF != licence balance CIF whenever billed exists.
- **F-03 Billed rule diverges from canonical direct-sale rule.** Pivot counts every SALE line whose trade has no `boes`. Canonical excludes paired transfers (`counterpart`, `linked_trade`), nets `InvoiceBOEAllocation` qty, and ignores sales whose BOE debits the same item. Pivot billed qty therefore overstates consumption for transfer pairs and allocated sales.
- **F-04 Allotment rule diverges.** No `BOEAllotmentAllocation` partial netting; ARO counted as allotted (canonical: debited; sum is equal at licence level but the split Allotted/Debited columns differ from stored item fields). Allotment fully linked to a BOE is excluded in both (consistent).
- **F-06 Balance qty depends on a coincidence.** For non-% plans, billed is subtracted only if `audit_remaining_quantity` equals `planned_quantity` (IPS:346-348); otherwise the persisted audit value is shown with no billed deduction.
- **F-07 Merge drops billed and cap fields** (`_merge_plan_cell`), so merged category cells under-report billed and overstate balance CIF.
- **F-09 Summary projection omits billed** from actual used/over-utilised and cannot reconcile `total = actual + available`.
- **F-10 Item identity.** Category-keyed cells can merge several `ItemNameModel`s and attribute them to the first; unplanned `canonical_item_id` is nondeterministic for multi-name import items and `None` for unmapped. This conflicts with the "ItemNameModel identity" decision.
- **F-11 Reversals.** CREDIT `RowDetails` are ignored by the pivot and by the canonical engine; there is no BOE cancellation flag. Any BOE reversal must be modelled as a deleted/changed debit row. Owner must confirm that is the intended rule before publishing "reversed debit" behaviour.

**P2**

- **F-12 (reasoned, not reproduced) Top-level `items[].status` and excess fields never fire (svc:550-551, 564, 673-697).** `actual_contributing` tests `cell["available_qty"] < 0` and `contributing` tests `cell["balance_qty_after_plan"] < 0`, but both cell values were already floored with `max(..., ZERO_QTY)` (svc:550-551), so neither list is ever non-empty: `items[].status` can never become `over_utilized`/`over_planned` and `items[].actual_excess_qty`/`planned_excess_qty` are always 0. Cell-level `over_utilized_*`/`is_over_*`/`issues` (svc:552-569) are unaffected. Needs fixture FX7.
- F-08 Proportional `canonical_item_cif_capacity` is unquantized (long decimals) and balance CIF = capacity minus usage can show a non-zero balance for an item with no explicit cap; labelled a display allocation in code comments only.
- Floors (`max(x,0)`) on every cell and aggregate hide over-use except through the separate `over_utilized_*` fields.
- Rounding: cells are exact Decimal strings; summary rounds HALF_UP per bucket, totals sum rounded rows; cent drift versus sum-of-cells is possible.
- Duplicate BOE numbers: `unique_together(bill_of_entry_number, bill_of_entry_date)` allows the same number on different dates; those are separate real BOEs to the pivot (no dedupe by number).
- `0.01` CIF marker items and `%` condition pools are handled in `available_value_calculated`, not by the pivot, which uses its own capacity formula, so marker/pool items can diverge from the stored item available value.
- Dead `ItemPivotAggregationService` (float math, M2M join double count) - delete or keep unreferenced.

Reconciliation anchors that should hold (and which currently should not, per F-01/F-02/F-05):
(a) per licence: sum of cell debit CIF = licence debited CIF; (b) per licence: sum of item balance CIF = licence balance CIF when item CIF sums to export CIF and nothing is billed; (c) group totals = sum of licence rows.

## 5. Currency, precision and null handling summary

- All pivot money is FC (USD). `cif_inr` and exchange rates are never read; INR is outside the pivot. `GATE3_UNIT_AND_CURRENCY_RULES.md` agrees ("USD, no conversion").
- Model precision: BOE `cif_*`/`qty` 3dp; Allotment `cif_*` 2dp; import item `cif_*` 2dp, qty 3dp. Pivot keeps Decimal and emits `str(Decimal)`; summary rounds to 3dp qty / 2dp CIF HALF_UP. Stored item fields (`calculate_balance.py`) round via float `round(...,2)` and floor available qty to whole units (`round_down(...,0)`), so stored `available_quantity` is a different number from the pivot's 3dp balance.
- Null: `_decimal` maps None to 0; zero qty -> unit price None in summary, `0.00` risk at cell level; no CIF -> capacity 0.
- Units: qty is norm unit (usually KG); `qty_kg` is used for billed, `qty` for BOE/allotment; mixed non-KG units are not converted anywhere in the pivot (unverified).

## 6. Independent reconciliation fixture matrix (design only, not implemented)

Common base: licence L1, export CIF FC 10,000.00 (single export item), rate 83 (INR 830,000), purchase status active,
no trades unless stated. Import items: I1 SUGAR qty 1000.000 KG cif_fc 4,000.00 (cif_inr 332,000.00),
I2 OIL qty 500.000 KG cif_fc 6,000.00. Expected values are worked by hand from the canonical rules in section 2
(not from pivot output). "Pivot-risk" shows where the current code is predicted to differ.

| # | Fixture | Data | Hand-worked expected | Pivot-risk |
|---|---|---|---|---|
| F1 | One licence, one item | Only I1 (4,000). BOE B1 debit I1 200.000 / 800.00. Allotment A1 (AT, no BOE) 100.000 / 400.00 | I1: debited 200/800, allotted 100/400, balance qty 700.000, item balance CIF 4000-800-400=2,800.00, unit price 2800/700=4.00. Licence (Customs) 10000-800-400=8,800.00 (10,000 CIF credit includes the 6,000 not carried by I2 since I2 absent) | none expected: baseline |
| F2 | Multi item | I1 and I2. B1 debits I1 200/800 and I2 50/600 | I1 bal qty 800.000, CIF 3,200.00; I2 bal qty 450.000, CIF 5,400.00; licence debited 1,400.00, balance 8,600.00; sum item CIF 8,600 = licence | none |
| F3 | Multiple allotments | I1: A1 AT 100/400, A2 AT 50/200, A3 AT linked to BOE 30/120, A4 ARO 20/80 | Canonical allotted (AT, unlinked) 150/600; ARO 20/80 goes to debited; A3 excluded. Licence allotment CIF (all types, unlinked) 680. Balance qty (item) 1000-150-20=830 | pivot shows allotted 170/680 (ARO included), debited unchanged: split differs |
| F3b | Partial allocation | A2 has active BOEAllotmentAllocation 20 qty / 80 CIF | A2 contributes 30/120 | pivot uses 50/200 (no netting) |
| F4 | Multiple BOEs | B1 200/800, B2 100/400 on I1; B3 same BOE number as B1 but a different date, 50/200 | Debit 350/1,400; B3 counts as a separate BOE | none |
| F4b | Duplicate debit | attempt second D row same (BOE, I1) | Rejected by `unique_together`; if inserted through raw SQL, expected stays single | none (DB guard) |
| F5 | Multiple invoices | T1 SALE with BOE linked, line I1 100/400; T2 SALE no BOE line I1 60/240; T3 paired SALE (counterpart set) line I1 40/160 | Canonical direct sale qty = T2 only = 60 (T1 BOE-represented, T3 transfer). I1 balance qty 1000-200(B1)-60=740; item balance CIF 4000-800-240=2,960 | pivot billed = 60+40=100 -> balance qty 700 (F-03). Licence balance omits billed (F-02) |
| F6a | Partial debit | B1 200/800 of 1000/4000 | balance 800/3,200 | none |
| F6b | Full debit | B1 1000/4000 | balance 0/0, unit price None | none |
| F6c | Reversed debit | CREDIT row 200/800 on B1 against I1 | Rule undecided (owner): engine ignores credits, so expected = unchanged debit until a rule is approved | F-11 |
| F6d | Hidden BOE | B9 invoice 'OTH' with latest HIDE log, 300/1,200 | Excluded from item and licence debit; Financial balance subtracts it via Opening Balance (10000-1200=8800 start) | pivot licence balance ignores previous-owner utilisation (F-01) |
| F7 | Missing CIF | I1 cif_fc 0, B1 200/800 | Capacity 0; item balance CIF 0 (floored), qty 800; item over-utilised CIF not asserted without explicit cap; export CIF 0 case: total_cif 0, balance 0 | check unit price output ("0.00" vs None) |
| F8 | Currencies | B1 cif_fc 800 / cif_inr 66,000 (rate 82.5) vs I1 rate 83 | Pivot FC debit 800.00 regardless of INR; INR must not be summed into FC totals | none; assertion that INR never leaks |
| F9 | Multiple item mappings | I1 mapped to ItemNames N1 and N2 (same product category); plans N1 300, N2 200 on source I1; B1 (200/800) has `planning_target_item`=N1; A1 100/400 unmapped | Totals must conserve: cell debits N1 200/800 + N2 0 = licence 200/800; allotment 100/400 must appear once | predicted N2 receives fallback usage -> debit 400 total (F-05); same-category merge to one cell (F-10) |
| F9b | Unmapped item | I1 with no ItemName | Identity None; summary bucket `(None, SION)`; all unmapped lines group together | confirm no double count |
| F10 | Licence-level aggregation | Two licences L1 (F1) and L2 (F2) in one notification group | Group totals = L1+L2 for debited/allotted/balance CIF; opening CIF counted once per licence | none |
| F11 | Rounding | qty 333.333, CIF 1,000.01, 3 BOEs 0.005-rounding cases | Sum of exact Decimals; summary rounded HALF_UP 2dp | check totals vs sum of rounded rows |

### 6.1 Added fixtures FX1-FX7 (hand-worked from the section 2 rules; not run)

Same base as above (I3 = a second SUGAR-category import item, qty 200.000, cif_fc 800.00, only where stated). Expected values are NOT taken from pivot output. Where the engine is the system under test these are ENGINE-ONLY fixtures (fixed service output fed to the pipeline).

| # | Fixture | Data | Hand-worked expected | Pivot-risk |
|---|---|---|---|---|
| FX1 | Percentage plan (`SPLIT_BY_PERCENT`) | I1 1000/4000 split T1 60% / T2 40%; B1 debit 200/800 mapped to T1 only | T1 target 600.000, used 200.000, balance 400.000; T2 target 400.000, used 0, balance 400.000; targets sum 1000.000 = source qty; licence debit 200/800 counted once | confirm no `own_excess` (own actual 200 <= target 600); fallback F-05 must not apply to % cells |
| FX2 | Merge (F-07) | Same category cell from I1 and I3; SALE no-BOE I1 60/240 and I3 20/80; no BOE, no allotment | Merged cell: total qty 1,200.000; billed 80.000/320.00; balance qty 1,120.000; with an explicit cap 4,800.00 balance CIF 4,480.00 | `_merge_plan_cell` drops billed and cap: pivot shows billed 0, balance qty 1,200.000 and CIF 4,800.00 (F-07) |
| FX3 | `totals.items` vs group by `cell.key` | L1 (F1) and L2 (F2), same I1 key | Per key: qty 700 + 800 = 1,500.000; CIF 2,800.00 + 3,200.00 = 6,000.00; `safe_div` price 4.00; must equal `totals.items` at dp 2 | none expected (engine-owned reconciliation) |
| FX4 | `having` order | F2: group by `licence.number` + `cell.key`; `having sum(cell.balance_cif) > 4000` | Groups: I1 3,200.00 (removed), I2 5,400.00 (kept): N=2, M=1; grand total stays 8,600.00 (pre-having) and the label "Total of all 2 groups before HAVING (1 shown)" is printed in UI and Excel | none; asserts totals are NOT recomputed (OD-18 default) |
| FX5 | Excel rounding | Three cells CIF 0.005 each | Each cell quantized HALF_UP 0.01 -> displayed sum 0.03; total from unrounded 0.015 -> 0.02; difference 0.01 documented, not hidden | none; asserts numeric cells, no text |
| FX6 | `items[]` vs summary projection | F5 data without T1/T3: B1 200/800, T2 SALE no BOE I1 60/240 | Top-level `items[]`: used qty 260.000 (200+0+60), CIF 1,040.00 (800+0+240), available qty 740.000. Summary projection: actual 200.000, available 740.000, so total - actual = 800 != 740 (F-09) | items[] and summary differ by billed (the fourth vs third "used" row) |
| FX7 | Over-used bucket (F-12) | I1 1000.000/4000.00, B1 debit 1,100.000/4,400.00 (data-integrity case; engine fixture) | Hand: used 1,100, over-utilised qty 100.000, `items[].status = over_utilized`, `actual_excess_qty = 100.000` | predicted: cell `is_over_utilized` true (svc:552-560) but `items[].status` not over_utilized and `actual_excess_qty` 0 because the cell `available_qty` was floored (F-12); `xfail(strict)` asserting only status/excess |

Test harness requirement (when implemented in a later phase): fixtures built through models/factories only; expected values
hard-coded from this table; compare pivot JSON, Excel export and `calculate_financial_balance`/`calculate_balance`
outputs; fixtures F1-F11 and FX1-FX7 must also assert invariants (a)-(c) in section 4.

## 7. Required follow-ups before approval

1. Decide authoritative licence balance for the pivot (Financial vs Customs) and make filter and display agree (F-01).
2. Remove the shared-source fallback or constrain it to sources with a single plan target (F-05); confirm with fixture F9.
3. Align billed with the canonical direct-sale rule (or consume `ItemBalanceCalculator` output) and apply it at licence level and in the summary projection (F-02, F-03, F-09), and in `_merge_plan_cell` (F-07).
4. Owner decision on BOE reversal (CREDIT rows) and on ARO/AT presentation (F-04, F-11).
5. Decide item identity rule (ItemNameModel vs category-keyed cell) and make unplanned identity deterministic (F-10).
6. Run a read-only SQL sweep on real data: licences where sum(cell debit CIF) != licence debited CIF; duplicate plan rows per import item; SALE lines with `counterpart`/`linked_trade` and no BOE.


## 8. Third-pass conditions applied (gate-review-3 financial)

DOCS ONLY; claims checked against svc:340-343, 550-551, 564, 673-697 before editing. The approval gate (section 0) remains NOT APPROVED.
- Section 3 shared definitions: added the fourth "used" row, top-level `items[]` (svc:673-693: used = SUM debited + SUM allotted + SUM billed, no per-cell floor).
- Section 4: added **F-12** (reasoned, not reproduced): `items[].status` and `actual_excess_qty`/`planned_excess_qty` never fire because they test floored cell values with `< 0` (svc:550-551, 564, 696-697).
- Section 6.1: hand values for the added fixtures FX1-FX7 (percentage plan, merge, grouped vs `totals.items`, `having` order, Excel rounding, `items[]` vs summary, F-12 over-use).
- The F3b -> F-04 mapping and the strict-xfail rule (assert only diverging figures) are applied in 03 s16.1; 05 s4 already defines F-03/F-02 as the billed rules and F-04 as `BOEAllotmentAllocation` netting.
- Not applied: no owner decision was taken; F-12 and FX1-FX7 expected values are reasoned/static, not run.
