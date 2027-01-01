# Financial validation audit (read-only, 2026-12-31)
Scope: CIF FC/INR, allotment, BOE debit, balance, locking, float use, report joins. Approved owner rates/decisions are NOT questioned. Line numbers from the working tree; verify before fixing.

## P0
None confirmed. Allocation write path is sound: `allotment/views_actions.py:1133-1160` (atomic + `select_for_update` on allotment, items, licences) and Decimal CIF derivation `:1252-1265` (ROUND_HALF_UP, 2dp). Live licence balance is re-read under lock (`:1490-1530`).

## P1
1. BOE create/update is not atomic and takes no locks - `backend/apps/bill_of_entry/serializers.py:267-340` (`create`/`update`). `update_or_create` + `allotment.set` + per-row `RowDetails.objects.create` run with no `transaction.atomic`; `ATOMIC_REQUESTS` is not set anywhere. A failure mid-loop leaves a BOE with partial debit rows; two concurrent saves can both pass the check. Only `parse_pdf.py:202` is atomic.
   Fix: wrap create/update in `transaction.atomic()` and `select_for_update` the licence rows (same order as `_allocate_items_atomic`). Test: force an exception on the 2nd row and assert no BOE/rows persist; two-thread debit test against one licence balance.
2. BOE debit ceiling only enforced for INDIVIDUAL_ITEM mode - `bill_of_entry/serializers.py:82-110`. Legacy-mode licences can be debited past balance (negative balance) via the API. This is deliberate per the comment; flag as a gap, not a bug. Fix: add a non-blocking warning/anomaly (negative live balance) rather than a block. Test: legacy licence BOE over balance returns a warning flag.
3. Unique key mismatch - `bill_of_entry/models.py:235` `unique_together = (number, date)` but `serializers.py:274-283` comment/`update_or_create` keys on (number, date, port). Same number+date at a different port silently overwrites the other BOE's header (defaults) and appends rows -> duplicate debit risk. Fix: align the constraint and lookup (needs owner confirmation of intended key). Test: create two BOEs with same number/date, different ports; assert second is rejected or distinct.

## P2
4. Float on money in BOE prefill - `bill_of_entry/services/boe_service.py:134-158` (`float(cif_fc)`, `cif_fc * exchange_rate`, `unit_price*quantity`). Result is a prefill returned to the UI, then re-quantized by the row serializer, so impact is a possible 0.01 drift. Fix: Decimal + `quantize(0.01, ROUND_HALF_UP)`. Test: 3dp rate x FC equals Decimal result to the paisa.
5. Float in Item Pivot aggregation - `license/services/item_pivot_aggregation.py:123-133,193-198` (`float(total_cif)`, `round(float(cif/qty),2)`); `planning_allocation.py:26-28` `quantize_money` returns float; `core/utils/transfer_letter.py:658-829` sums `float(cif_fc/cif_inr)` across licences (accumulated float error in printed letters); `core/management/commands/report_fetch.py` float of balances (export only). Fix: keep Decimal to the serializer boundary; transfer letter sum Decimal then quantize. Test: sum of 0.1+0.2-style values over 1000 rows equals Decimal total.
6. BOE `to_representation` derives exchange rate with float and 4dp round - `serializers.py:211-217`; model `save` only updates rate when diff > 1 (`models.py:262-266`), so stored rate can be stale up to 1.00 and derived CIF INR differs from row totals. Confirm intent with owner (rate is approved; this is a display fallback). Fix: Decimal math. Test: rate 0 BOE returns Decimal-exact `total_inr/total_fc`.
7. Pivot available qty multiplication - `item_pivot_aggregation.py:103-117`: an import item mapped to N ItemNames (M2M `items`) adds its full `available_quantity` to every name. Per-name rows are right for display, but any total summed across names double-counts. N+1 query per import item too. Fix: aggregate via one query; mark per-name totals as non-additive or apportion (owner rule D1 proportional). Test: one import item mapped to two names - total across names equals item qty once.
8. Final-settlement CIF tolerance hard-coded `+ Decimal('20.00')` - `views_actions.py:1269,1420`, separate from `planning_tolerances.py` constants (200/500/100). Tolerance is a rule, not a bug; centralise it and add a boundary test (exactly 20.00 allowed, 20.01 rejected). Existing: `test_module3_allocation_scenarios.py::test_final_settlement_buffer_never_bypasses_licence_cif_cap`.

## P3
9. `calculate_debit` vs `calculate_boe_debit_total` coexist (`balance_calculator.py:459-540`); balance uses the raw total, `calculate_debit` only the narrative ledger. Risk of a future caller using the wrong one; add a docstring pointer test asserting `calculate_balance` == opening - boe_debit_total - trade - allotment.
10. `get_debit_rows` duplicate-debit prevention is allocation-netted per row (`min(cif_fc, allocated)`); `RowDetails` unique (`bill_of_entry, sr_number, transaction_type`) at `models.py:429` blocks duplicate rows within one BOE. Gap: same physical import in two BOEs is only caught by reconciliation. Test exists in reconciliation app; add a balance-level regression.

## Reconciled / verified OK
- CIF INR = FC x exchange_rate, 2dp HALF_UP on Allotment items (`allotment/models/core.py:138-158`) and the allocate path.
- Locking on reconciliation allocate/edit/reverse (`reconciliation/services/allocation_service.py:257-726`), trade service, licence writes.
- Not executed: no DB queries or test runs were done (read-only, no data reconciliation to the paisa).

## Allotment money-flow browser verification (2026-12-31)
Spec: `frontend/e2e/money-flows.real.spec.ts`, run via `scripts/test/run_data_bearing_browser_e2e.sh` on a disposable `test_*` DB (backend :8010) with `PYTHON_BIN=backend/.venv/bin/python`. Expected values are derived from seed constants (licence credit 2066.75; allotment 2: qty 1000, unit 10, licence balance 1000), not read back from the code under test. Run with `--workers=1`; running alongside `data-bearing.real.spec.ts` in parallel makes them interfere on allotment 2.

| Rule | Result |
|---|---|
| Over-allocation (qty above requirement) -> 400 `ALLOTMENT_REQUIREMENT_EXHAUSTED`, no rows, balance unchanged | PASS (both allotments) |
| Valid allocation of 100 x 8.821 persists qty 100, CIF 882.10 | PASS (allotment 1) |
| Allotment linked to a BOE does not also debit the licence (BOE is the debit) | PASS - matches `calculate_allotment_for_licenses` `has_linked_boe` exclusion |
| Outstanding allotment debits licence by exactly qty x unit (1000 -> 0) | PASS |
| 6 concurrent allocations of 400 CIF against a 1000 balance: 2 succeed, 4 rejected, balance == opening - persisted CIF, never < 0 | PASS |
| Deleting allotted rows restores opening balance exactly | PASS |

Notes: same-item allocations merge into one row (sum is the invariant). API rate limit is 180/min per user; the suite backs off on 429.
Not covered: BOE create/edit/delete debits, trade create, currency conversion, partial BOE reversal, CIF INR.

## BOE debit browser verification (2026-12-31)
Spec: `frontend/e2e/boe-flows.real.spec.ts` (9 tests, pass). Run **one spec file per harness invocation** (`run_data_bearing_browser_e2e.sh e2e/<file> --workers=1`): login is throttled to 10/min and the API to 180/min per user, so combined runs hit 429 in the existing responsive test. Shared helpers: `e2e/realApi.ts` (session reused after first UI login).

| Rule (licence 2509, credit 2066.75, rate 83.5) | Result |
|---|---|
| Create BOE 500 FC / 50 qty: balance 2066.75 -> 1566.75; total_inr 41,750.00; item qty -50 | PASS |
| Duplicate number/date -> 400 unique error, one BOE, no double debit | PASS |
| Edit to 300 FC / 30 qty: balance 1766.75, qty -30 (difference returned) | PASS |
| >2dp CIF / >3dp qty rejected at field level, nothing persisted | PASS (serializer half-up rounding is dead code; reject is safe) |
| Negative CIF / negative qty rejected | FAIL before fix (201) -> PASS after DEF-006 fix |
| Delete BOE restores balance and item qty exactly | PASS |
| 5000 FC debit vs ~1766 balance | ACCEPTED (201); reported balance floored at 0 - see DEF-007 |
Not covered: credit-type rows, multi-row/multi-licence BOE, CIF INR vs exchange rate mismatch, individual-item-mode ceiling, hidden BOEs, PDF parse.

## Trade create/edit/delete browser verification (2026-12-31)
Spec: `frontend/e2e/trade-flows.real.spec.ts` (16 tests, pass). One spec file per harness run. Expected values hand-computed with half-up rounding (`q2`/`q4`).

| Rule | Result |
|---|---|
| QTY mode: 250.5 x 33.33 = 8349.165 -> 8349.17; rupee-rounded total 8349.00, roundoff -0.17 | PASS |
| CIF_INR mode: 100000.55 x 7.5% = 7500.04; total 7500.00, roundoff -0.04 | PASS |
| Multi-line: 8349.17 + 7500.04 = 15849.21 -> 15849.00 (rounded once, at the end) | PASS |
| Rupee rounding half-up: 100.50 -> 101.00, roundoff +0.50 | PASS |
| SALE line debits licence by exactly `cif_fc` (100); delete restores balance | PASS |
| SALE above available quantity with no BOE -> 400, nothing persisted | PASS |
| No lines -> 400; negative qty / rate / pct / sale cif_fc -> 400, balance unchanged | PASS |
| Duplicate (from_company, invoice_number, direction) -> 400 | PASS |
| Payments: due = total - paid (5000 - 1500.25) | PASS |
| Edit line qty 250.5 -> 100 recomputes totals (3333.00) when `amount_inr` is sent as 0 | PASS |
| `auto_create_paired` builds an opposite-direction counterpart with identical totals | PASS |
| Client `amount_inr` contradicting the formula is honoured (500 vs formula 100) | CHARACTERIZED - DEF-009 |
Not covered: CIF FC vs INR vs `exc_rate` consistency, FOB_INR mode, incentive-licence trades, overpayment, BOE-linked sales, concurrency, role permissions.

## Item Pivot and Item Report totals vs a hand-computed ledger (2026-12-31)
Test: `backend/apps/license/tests/test_pivot_trusted_totals.py` (10 pass, 5 strict xfail). Isolated pytest DB, no product code changed. Expected values are worked on paper from the canonical rules in `docs/dynamic-pivot/05-financial-validation.md` section 2, not read from the code.

Fixture (credit 1000/licence): L1 A1 FOIL q100/c500 (BOE 10/50, outstanding allotment 20/100); A2 PAPER q200/c400 (BOE 50/100 linked to an allotment 50/100, direct SALE q30/cif60); L2 B1 q300/c600 (BOE 100/200); L3 C1 q50/c100 untouched.

| Check | Hand value | Result |
|---|---|---|
| Item Report available qty A1/A2/B1/C1 | 70 / 120 / 200 / 50 | PASS |
| Item Report licence balance L1/L2/L3 | 690 / 800 / 1000 | PASS |
| Item Report item value never above licence balance (D-A) | - | PASS |
| Pivot L1 cell: total 300, debited 60, BOE CIF 150, allotted 20/100 (BOE-linked allotment not double counted), balance 190 | as listed | PASS |
| Pivot L2/L3 cells | debited 100 / BOE 200 / bal 200; untouched 50 | PASS |
| Pivot cell balance == Item Report available qty, per licence | 190 / 200 / 50 | PASS |
| Group total == sum of licence cells (balance 440) | 440 | PASS |
| Grand total CIF 3000, BOE CIF 350, allotment CIF 100 | as listed | PASS |
| Excel export contains the JSON grand totals | - | PASS |
| Pivot source_items == Item Report after the balance refresh task | 70 / 120, debited 10, allotted 20 | PASS |
| Pivot source_items BEFORE refresh | 70 | XFAIL: shows 100 (stored column stale, PIVOT-A) |
| `item_summary.balance_qty` == group total balance | 440 | XFAIL: 470 (F-09, ignores the 30 direct sale) |
| Pivot licence row `balance_cif` == Item Report licence balance | 690 | XFAIL: 750 (F-01/F-02, omits SALE cif 60) |
| Grand total `actual_balance_cif` == sum of licence balances | 2490 | XFAIL: 2550 (F-01) |
| Paired SALE (counterpart) leaves availability unchanged | 190 | XFAIL: pivot 150 (F-03, counts the transfer as billed) |

The five xfails reproduce audit findings F-01/F-02, F-03 and F-09 at runtime (the audit marked them reasoned only), plus the stale-column window PIVOT-A. Each failure was confirmed with `--runxfail` to carry the stated numbers. The Item Report agrees with the hand ledger on every check.
Not covered: percentage-restricted pools (F-05/F9 mapped targets), ARO allotments (F3), partial BOE allocations (F3b), hidden BOEs (F6d), reversal credits (F-11), currency leakage (F8), multi-notification groups, saved/dynamic pivot reports (see below), large-dataset performance, and browser rendering of the totals.

## Pivot ARO, partial-allocation and hidden-BOE cases (2026-12-31)
Same file, fixture L4 (credit 1000; item qty 1000 / cif 400). AT 100/40 outstanding; AT 50/20 of which 20/8 is realised by BOE-X via an active `BOEAllotmentAllocation`; AT 30/12 linked to BOE-Y (30/12); ARO 20/8 outstanding; BOE-X debit 20/8; hidden BOE-H 300/120 (`OTH` + HIDE log).
Hand ledger: BOE debits 50 qty / 20 CIF (H excluded); outstanding 100 + 30 (A2 remainder) + 20 (ARO) = 150 qty / 60 CIF; item available **800**; licence balance 1000 - hidden previous-owner 120 - BOE 20 - outstanding 60 = **800**.

| Check | Expected | Result |
|---|---|---|
| Pivot excludes the hidden BOE from debited qty/CIF and grand-total BOE CIF | 50 / 20 / 20 | PASS |
| Bare `OTH` invoice with no HIDE log still counts as a debit (+7 / 2.80) | 57 / 22.80 | PASS |
| A later RESTORE log brings the hidden BOE back | 350 / 140 | PASS |
| Item Report licence balance subtracts hidden utilisation once, and the ARO and partial remainder | 800 | PASS |
| Item Report item value never above licence balance | - | PASS |
| Pivot counts the ARO once (allotted 170 incl. ARO, debited 50) | 170 / 50 | PASS |
| Pivot allotted nets the partial allocation | 150 qty / 60 CIF | XFAIL: 170 / 68 (DEF-017) |
| Pivot balance qty | 800 | XFAIL: 780 (DEF-017) |
| Item Report available qty deducts the outstanding ARO | 800 | XFAIL: 820 (DEF-016) |

All three xfails were confirmed with `--runxfail`. Still not covered: percentage-restricted pools and mapped targets (F-05/F9), reversal credits (F-11), currency leakage (F8), cross-licence hide scoping.

## Percentage pools and mapped targets (2026-12-31)
Same file. Fixtures L5 (pools) and L6 (mapped targets); all expected values hand-worked.

**L5, credit 1000, items P1/P2 "10%", P3 "5%", Q open (item CIF 100/100/50/750).** Usage: BOE 30 on P1, outstanding allotment 20 on P2, direct SALE cif 10 on P1, BOE 10 on P3. Pool = N% x licence credit (not item CIF); used = non-hidden BOE + unlinked allotments + SALE lines.

| Check | Hand value | Result |
|---|---|---|
| Pool remaining 10% / 5% | 40 / 40 | PASS |
| Item available value P1 / P2 / P3 / Q (min(pool, licence balance); open item = own CIF) | 40 / 40 / 40 / 750 | PASS |
| Item Report available_balance, licence balance, is_restricted, available qty | 40,40,40,750 / 930 / T,T,T,F / 965,980,990,1000 | PASS |
| Usage on P1 (15) reduces its pool sibling P2 (shared pool) and not the 5% pool | 25 / 25 / 40 | PASS |
| Exhausted pool floors at 0 (50 - 10 - 60), item available 0 | 0 | PASS |
| Allocation with `is_restricted=true`: 50 over a 40 pool rejected (400); 40 accepted; sibling P1 then rejected | as listed | PASS (owner rule D-D) |
| Allocation WITHOUT `is_restricted`: 50 over the pool accepted (201) | n/a | CHARACTERIZED (OBS-002) |
| Pivot debit/allotment figures | 40/40, 20/20 | PASS |
| Pivot cell `balance_cif` respects the pools (licence can still serve 40 + 40 + 750 = 830) | <= 830 | XFAIL: 930 (DEF-019) |

**L6, source item I1 (1000 / 4000) planned into N1 600/2400 and N2 400/1600; BOE 200/800; allotments 100/400 + 50/200.** Conservation rule: the source's usage appears once across cells (debited 200/800, allotted 150/600, balance 650).

| Mapping | Result |
|---|---|
| All usage unmapped; all mapped to one target | PASS (150/600, 650) |
| BOE -> N1, allotments -> N2 (+ unmapped); BOE -> N1, both -> N2 | XFAIL: allotted 0/0, balance 800 (DEF-018) |
| Mirror: BOE -> N2, allotments -> N1 | XFAIL: BOE dropped (debited 0), balance 850 (DEF-018) |
| Licence row allotted CIF (600) vs sum of its cells (0) | XFAIL (DEF-018) |
| Item Report available qty in every mapping | 650, PASS |

Root cause (read, then confirmed by the variants): `_merge_plan_cell` (item_pivot_service.py ~L84-108) retains only the first plan row's usage when two plan rows share a source item, on the assumption that both carry the same whole-source usage. With mapped usage each target carries different rows, so the second target's usage is discarded.
**Branch gap:** the owner-approved attribution rules D1-D4 (proportional by planned CIF, `target_not_planned`, split-% apportionment) and their reconciliation tests exist only on `feature/v5` (`item_pivot_service.py`, `test_item_pivot_split_target_reconciliation.py`); `feature/v5` is not an ancestor of this branch and merging is blocked by branch policy. The D1-D4 behaviour is therefore NOT tested here because it is not implemented here.
Not covered: D1-D4 behaviour itself, percentage-plan targets (`percentage_target_qty`), SION-rule restriction percentages, reversal credits, currency leakage.

## Item Pivot totals as rendered in the browser (2026-12-31)
Spec: `frontend/e2e/pivot-render.real.spec.ts` (11 pass, 2 of them declared expected-fail). Disposable seeded DB, real UI, norm E2E2509 selected. Oracles: raw licence data summed in the test; the Item Report; exact deltas after real BOE / allocation operations.
The page calls `reports/item-pivot/?format=json` (the engine verified in `test_pivot_trusted_totals.py`). For a notification, the summary table is built **client-side** from the licence x item matrix; only the all-notification total reads the backend `item_summary`.

| Check | Result |
|---|---|
| Rendered licences / total CIF / total qty (28 / 29,066.75 / 3,600.00) equal the raw-data oracle | PASS |
| SUBTOTAL row equals the item row; unit price = PLAN $ / BALANCE QTY (28,064.12 / 3,599 = 7.80) | PASS |
| Rendered figures equal the sums of the API cells they come from | PASS |
| Rendered balance qty equals the Item Report availability (3,599) | PASS (was 3,600 vs 3,599 before the peer's uncommitted pivot/ARO/partial-allocation work) |
| Real BOE 500 FC / 50 qty: debited qty +50.00, debited CIF +500.00, balance -50, Item Report -50, unit price 7.91 | PASS |
| Real partial allocation 40 qty / 400 CIF: allotted +40 / +400.00, balance -40, Item Report -40, total CIF unchanged | PASS |
| Fully consumed licence leaves the default (min balance 200) view: licences -1, total CIF and qty shrink by exactly its credit and qty | PASS |
| Layout 1440 and 390: no page-level horizontal overflow, 2-decimal thousands formatting, no console errors, no failed requests | PASS |
| Excel download contains the rendered total CIF | PASS |
| No `NaN`, `undefined`, `Infinity`, `null` text anywhere on the page | PASS |
| Three distinct items render as three rows | EXPECTED FAIL: one row, named after the first (DEF-021) |
| Rendered BALANCE QTY equals the all-notification `item_summary` balance | EXPECTED FAIL: 3,599 vs 765 (DEF-014b) |

Not covered: percentage-pool and mapped-target licences in the browser (backend-verified only), the all-notification TOTAL SUMMARY table (hidden with one notification), C969 group summary, sticky headers while scrolling, keyboard/screen-reader access of the totals (accessibility run), large datasets, dark mode.
