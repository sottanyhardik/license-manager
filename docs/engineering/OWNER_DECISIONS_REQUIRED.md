# Owner decisions required for V5

## Approved 2026-12-02 owner-decision closure

The owner approved these previously open decisions in the current Codex session on 2026-12-02.

| ID | Approved option | Current implementation status |
|---|---|---|
| SYS-OD-001 | Option A — canonical live stored import-item available quantity at three decimals, calculated with Decimal arithmetic and stored as a cache | Unblocked for implementation and regression testing |
| SYS-OD-002 | Option B — linked invoice/BOE consumption uses the greater valid linked quantity and flags BOE-greater-than-invoice mismatch | Unblocked for implementation; this supersedes invoice-first only for the linked-quantity scope |
| SYS-OD-003 | Option A — keep accounting role-level access across activated entity books | Unblocked for verification; no entity-scoped authorization or migrations in this pass |
| V5-02B | Option A — expose public `parse_condition_percentage` in `apps.license.services.condition_pool` | Unblocked for implementation and architecture guard verification |


## V5-02B public parser interface

Approve making the existing percentage parser public for use by allotment. Rename
`_parse_pct` to `parse_condition_percentage` in
`backend/apps/license/services/condition_pool.py`, update its five local uses and the
sole external caller in `backend/apps/allotment/api/views_actions.py`. The parser body,
Decimal input handling, branch conditions, pool lookup, licence cap and error message
are preserved. No database or API contract changes are needed.

The architecture test already fails on the private import. A characterization test
should pin absent, malformed, open, zero, negative and positive percentage values.
Run the architecture ratchet, D-C pool and allocation tests, CIF attribution,
signed balance, ledger and Excel suites, and the backend gate. Request independent
review from the CIF balance auditor. The [D-C decision](../decisions/2026-11-20-cross-surface-owner-decisions-da-df.md)
defines the allocation cap that this change must preserve.

## Domain contract decisions

- **Stored import-item available quantity precision.** Approved resolution: use SYS-OD-001 Option A. Historical Q-10/A-2 integer-floor expectations are superseded for the stored available-quantity cache; reconcile tests and reports to canonical three-decimal live quantity. Previous conflict was between
  Q-10/A-2 documentation in `test_stored_available_quantity_hidden.py`, which preserves
  an integer floor for stored `available_quantity`, and D-F documentation in
  `item_live_values.py` plus `test_quantity_parity.py`, which stores the 3-decimal
  live quantity. The 2026-12-02 backend app gate failed five hidden-BOE stored quantity
  tests because the active writer uses the D-F 3-decimal behavior. Changing either
  behavior affects allotment candidate gating, planning and displayed item balances.
- **Linked invoice quantity.** Approved resolution: SYS-OD-002 Option B makes DEC-23 greater linked quantity plus mismatch flag authoritative for linked invoice/BOE quantity consumption. Preserve invoice-first only for workflows outside this linked-quantity scope. Previous conflict asked whether SAT-DEF-120–132 invoice-first in the
  V5 brief or DEC-23's greater linked quantity and mismatch flag is authoritative.
  Invoice 30 and BOE 100 distinguishes the policies and affects item utilisation.
- **Null-DFIA.** Confirm whether the threshold applies to an INR discrepancy or USD
  licence balance as recorded in C-4. Confirm whether the high-priority band applies
  whenever a value exceeds 500, or only when the licence is marked null or exhausted
  with more than 500 available.
- **Reservation release.** Confirm how SAT-DEF-150 relates to the exact-match review
  policy in C-2 and the short BOE release in DEC-14, including prospective versus
  historical application. Historical data repair requires its own dry run and decision.
- **Item Report columns.** Confirm the position of ITEM NAME for the Item Report and
  confirm the separate scope of the Item Pivot specification. Current Item Report
  code places it eighth and a later historical checkpoint describes position fourteen.
- **Entity access.** Approved resolution: SYS-OD-003 Option A keeps the existing accounting role-level access policy across activated entity books. Do not introduce an entity authorization
  boundary in this pass. Previous open question asked whether V5 should introduce one. ADR-004 and OD-04 treat entities as an accounting dimension. Define which
  roles can view, change or consolidate cross-entity data before designing migration.
- **Signed balances.** Keep the current signed licence balance reporting and documented
  local caps while tracing callers. An approved impact analysis is needed for any change
  to calculation, display or eligibility rules.

The [domain regression matrix](DOMAIN_REGRESSION_MATRIX.md) links the cases and
candidate suites to the existing SAT records.


## ODR-2026-12-02-STORED-AVAILABLE-QTY-REPORTS

- Status: APPROVED 2026-12-02 — focused implementation and verification evidence recorded
- Area: stored import-item `available_quantity` and reports that aggregate it
- Evidence: `apps/license/tests/test_inventory_balance_report.py::test_json_response_matches_envelope_shape`
  fails because the report returns `available_quantity` 1000.0 while the test expects 700.0.
- Root cause observed: the test fixture creates an import item with `quantity=1000.000`,
  `debited_quantity=200.000`, `allotted_quantity=100.000`, and `available_quantity=700.000`,
  then refreshes after post-save recalculation. The report sums the persisted
  `LicenseImportItemsModel.available_quantity`, which is recalculated to 1000.000 in this
  isolated fixture.
- Related conflict: this is part of the same stored quantity policy conflict already noted
  between integer-floor legacy tests and D-F documentation that records 3-decimal stored
  live quantity.
- Decision recorded: SYS-OD-001 Option A approves canonical live stored import-item available quantity at three decimals, persisted as a cache and reconciled against canonical transactions.
- Focused verification: stored-quantity report/signal/planning regressions passed in the targeted approved-decision batch.

## E132 owner decisions recorded 2026-12-21 (items 1-3) — APPROVED
1. **Rule 58 / Cheese rate:** $5.50/kg effective 2026-12-21 approved. Deactivate rule 58 for future planning and create a new versioned $5.50 rule. Preserve rule 58 and all historical plans; NO retroactive recalculation of the 14 licences. *Status: decision recorded; rule deactivation/creation NOT executed (data write, awaits dry-run review).*
2. **Effective-date mechanism:** nullable `SionPlanningRule.effective_from` approved. Code + migration `0084_sionplanningrule_effective_from` prepared; NULL = legacy always-effective. *Status: migration NOT executed.*
3. **E8 — 62 resolvable rows:** data-only command `reresolve_unmapped_actual_targets` approved, dry-run default, `--apply` present but NOT executed. *Status: implemented, apply not run.*

Still open (no decision yet, untouched): 118 ambiguous E8 split rows, HSN 39139090 row (licence 5211007631), E3 plans, E4/E9 records, historical licence plans.
