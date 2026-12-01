# DFIA and financial regression matrix

This inventory ties owner decisions to the evidence needed for release. Candidate test
files are starting points for coverage inspection. The current suite results belong in the
[baseline](PHASE_0_BASELINE.md). Source decisions appear in the
[SAT decision register](../qa/SAT_USER_DECISION_REGISTER.md).

| Decision | Required cases | Candidate coverage and open evidence |
| --- | --- | --- |
| DEC-11 | Change posted utilisation after saving a plan. Reload the plan, allocation candidates, and export. Reconcile all balances to live items. | `test_plan_norms_command_live_balance.py`, `test_planning_usage_reconciliation.py`, `test_allocate_items_plan_line_balance.py`. Saved-plan reload across all surfaces still to verify. |
| SAT-DEF-102 | Hide and restore a BOE while comparing Plan tab CIF to canonical consumption. | `test_stored_available_quantity_hidden.py` distinguishes quantity from CIF. Add or locate the Plan tab end-to-end assertion. |
| SAT-DEF-120–132 | Positive, blank, zero, missing and mismatched quantities, including linked hidden BOEs and multiple rows. | `test_sale_trade_quantity_consumption.py`, `test_quantity_parity.py`. V5 brief specifies invoice-first for a positive invoice quantity. DEC-23 instead specifies the greater linked quantity and a flag if BOE exceeds invoice. Confirm precedence before changing expectations or calculations. |
| SAT-DEF-150 | Exact and non-exact candidates, short and full BOEs, cancellation, duplicate import, and grouped reservations. Verify each amount occupies one consumption bucket. | `test_balance_calculator.py`, `test_allocate_items_plan_line_balance.py`. Clarify the release scope using DEC-14 and exact-match review rules before changing the engine. |
| DEC-50 | Transfer eligible unused CIF across items on the same licence, keep licence total fixed, preserve quantity, and verify the audit trail. | `test_cross_surface_reconciliation.py`, `test_split_child_reconciliation.py` are adjacent coverage. Locate or implement approval-backed transfer and reconciliation cases. |
| SAT-DEF-140 | Test 100, 100.01, 200, 200.01, 500, 500.01 and negative balances. Check warning severity and eligibility on every surface. | V5 brief states INR discrepancy bands. C-4 specifies USD balance and a high exception only for a licence marked null or exhausted above 500. Confirm currency and trigger before any semantic change. |
| RC3/RC13 | Compare stored and live results after insert, edit, hide, restore, rollback and rebuild. Reconcile stale-cache flags to canonical transactions. | `test_cross_surface_reconciliation.py`, `test_stored_available_quantity_hidden.py`. Complete coverage of the stored-field reconciliation contract remains open. |
| Negative balances | Keep signed licence-level results in UI, API and Excel. Verify local allocation caps and documented item floors independently. | `test_balance_calculator.py`, `test_balance_ledger_views.py`, `test_balance_excel_export.py`. Verify plan/allocation callers before proposing rule changes. |
| Canonical mapping and reports | Product Description and HSN pair, HSN-only rejection, BOE and allotment inheritance, canonical ID × Norm grouping, shared Excel values, numeric cells, sorting and filters. | `test_mapping_propagation.py`, `test_item_name_mapping.py`, `test_item_pivot_split_target_reconciliation.py`. Resolve Item Report column order separately from Item Pivot. |
| Accounting | Check posting idempotency, reversals, bank reconciliation, and agreement between the ledgers and reports per entity and in consolidation. | Existing tests under `backend/apps/accounting/tests/`. Browser flows and role-policy comparison remain open. |
