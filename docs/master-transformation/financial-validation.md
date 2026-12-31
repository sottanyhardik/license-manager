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
