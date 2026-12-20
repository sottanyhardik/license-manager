# Autonomous work state
Branch: feature/v5 (worktree ../license-manager-v5). Phase: 2 (security audit). Date: 2026-12-20.

## Audit so far (read-only; no code changed, no tests run)
- Default DRF permission is IsAuthenticated; 36 viewsets use role classes (Report/License/Trade/Accounting/...).
- AllowAny only on: health, login/register/password reset, invoice-document token view (hashed, expiring, view-capped, audited).
- 10 `permission_classes=[]` actions in license/api/views/item_pivot_intelligence.py: each guards in-body with `_can_approve` (requires authenticated + LICENSE_MANAGER); no bypass.
- Stale docstring: license/api/views/inventory_balance_viewset.py says "AllowAny" but class uses ReportPermission.
- Accounting views: AccountingPermission, safe/write/approve levels, default-deny for undeclared write level. Not-found handled as 404.

## Finding F1 (design gap, needs approval)
User model has no company/entity assignment (no FK/M2M). Any user with an accounting/report role can read every entity
(EntityBooks, CompanyModel) by id. Per-entity isolation does not exist. Fixing = new user-entity mapping + queryset scoping
across list/detail/export = auth-architecture change.

## P2 sweep (done, read-only except docstring)
- Raw SQL: all parameterized (compiled ORM or %s params); f-string SQL only in materialized-view admin code with internal names.
- ProtectedMediaView: traversal-safe, role-gated per owning model, accounting/* gated, inline-safe extensions only.
- TaskViewSet: scoped to creator/assignee (superuser all); modify checks present.
- No csrf_exempt / mark_safe usage.
- Low (P3, not fixed): media under `tl/` (TransferLetterModel templates) and `entity_logos|signature|stamp/` have no role gate, so any authenticated user can fetch by path.
- Fixed: stale AllowAny docstring in license/api/views/inventory_balance_viewset.py.

## Next
Await decision on F1; meanwhile check the 19 view files with no explicit permission_classes (inherit IsAuthenticated, role not enforced):
allotment/views*.py, bill_of_entry/*export*.py, reconciliation/views.py, trade/views.py, core/sync/views.py.

## Balance/allotment audit
- Live path `AllotmentActionViewSet.allocate_items`: atomic, locks allotment + licence item (+ plan line), idempotency key with fingerprint. OK.
- `AllocationService.allocate_item/update_allocation/deallocate_item/get_allocation_summary` (allotment/services/allocation_service.py): no callers, no locks, update double-counts existing allocation. Dead code: delete when owner agrees (not deleted).
- Fixed: `required_value_with_buffer` used float math (views_actions.py, 2 places); now Decimal. allotment tests: 149 passed.
- Open (P3): bill_of_entry/services/boe_service.py `fetch_allotment_item_details` builds prefill qty/CIF in float (binary noise, e.g. cif_fc*rate); needs frontend check before changing to strings. Same for license/models/header.py:632-645 float() in display dicts.

## balance_calculator.py audit (CIF/FOB)
- No float use; all money is Decimal, quantized once at the final balance (ROUND_HALF_UP, 2dp). No division except in `calculate_available_value_for_allocation`.
- Single-licence and bulk paths (`calculate_balance` vs `calculate_balance_for_licenses`) use the same formula `credit - (boe_debit + allotment)`, signed, same rounding.
- Item balance is floored at 0 and capped by the licence balance (D-A/D-B owner rules).
- Only observation: `ItemBalanceCalculator.calculate_available_value_for_allocation` divides without quantizing (qty can be a long fraction whose value exceeds the ceiling, the bug `paired_allocation_max` fixes). It has no production callers (tests only). Candidate for deletion with the dead AllocationService methods.
- Not covered: FOB paths outside this file; ledger builders; bulk-vs-single equivalence on real data (no DB data inspected).
- Tests: apps/license/tests/test_balance_calculator.py 50 passed.

## Dead code removed (7a39bd12)
AllocationService (whole module), ItemBalanceCalculator.calculate_available_value_for_allocation, and their 15 tests. Allotment, balance-calculator and test_all_conditions suites green afterwards.

## BOE write path audit (read + test run; no code changed)
- Create/update go through BillOfEntrySerializer -> boe_service.save_boe_with_rows in one atomic block.
- Guards present: hidden-BOE invoice_no lock (D1), frozen ledger rows immutable and rejected with 400 (D3), null-date duplicate check (D7), individual-mode CIF ceiling checked early then again under row locks (D12/D13), duplicate (source item, type) rejected, PDF upload content/size validation, Decimal quantization (CIF 2dp, qty 3dp, ROUND_HALF_UP).
- Observations, none a data-corruption risk:
  - Two concurrent creates of the same number+date+port: `update_or_create` merges, then the row create hits the (BOE, item, type) unique key -> 500 with rollback, not a clean 409. P3.
  - `_create_boe` / `_replace_allotments` set `allotment.is_boe` with plain `save()` and no row lock. P3.
  - Legacy-mode licences have no CIF ceiling at BOE write (by design: a BOE is a filed customs fact).
  - `to_representation` uses float only to display a derived exchange rate when the stored one is 0. Display only.
- Tests: apps/bill_of_entry 328 passed.

## BOE merge / hide / restore audit
- Merge: BOE_MANAGER only; both BOEs locked in id order; frozen-row survivor priority; rejects trade/invoice loss, protected duplicates, one-side-hidden; ReconciliationLog written.
- GAP FIXED (P2): rows skipped as duplicates cascade-delete but were logged by id only. Merge log `after.skipped_rows` now keeps sr_number, type, cif_fc, cif_inr, qty. Regression assertion added to test_boe_merge_frozen_priority.
- GAP FIXED (P3): hide read `invoice_no` / hidden state before taking any lock, so a concurrent invoice-no edit could leave a stale "previous" value that restore later reinstates. Hide now locks the BOE row and re-reads inside the transaction; restore locks before deriving the invoice no. No dedicated concurrency test (needs threads); existing hide/restore tests pass.
- Tests: apps/bill_of_entry 328 passed.
- Not covered: bulk hide/restore loop (per-item atomic, not one batch transaction), parse-pdf endpoint.

## Bulk hide/restore + parse-pdf audit
- Hide/restore/bulk endpoints (license_balance_ledger.py): need both financial manager roles; each BOE must be linked to the URL licence (no IDOR; 404 for foreign/missing).
- FIXED (P2): `_apply_restore` used a `hidden_ids` set computed before locking; a concurrent/repeated restore then found no HIDE episode and set invoice_no to None (wiped the real invoice no.). It now re-checks hidden state under the BOE lock. Regression test added; verified it fails without the fix.
- FIXED (P3): bulk endpoints accepted any `boe_ids` shape/size (non-list -> 500, huge list -> N queries). Now must be a list of <= 200 ids (400 otherwise). No dedicated test.
- Open (P3): bulk loop commits per BOE; a mid-loop exception leaves earlier BOEs hidden without the licence refresh.
- parse-pdf: BOE_MANAGER write role, size + structure + active-JS checks, parser errors not echoed, company auto-create needs explicit flag + company write role + no MDS cutover. Open (P3): parsing is synchronous with no time/page limit.
- Tests: test_boe_hide_service + ledger view tests 90 passed.
- NOTE: another session is modifying license/models/incentive.py, trade/models.py, lmanagement/settings.py in this tree; not mine, not committed.

## Ledger builders audit (license_balance_ledger_builder.py, 1,683 lines; read customs + financial final-balance sections)
- Customs ledger: running balance = opening - sum(full BOE cif_fc incl. hidden) - pending allotment contributions; compared against `calculate_customs_balance`, mismatch flagged, never forced. RowDetails cif_fc/qty are non-null Decimal(15,3) default 0, so no None arithmetic. All Decimal, quantized once.
- Observations (P3, design decisions for the owner, not changed):
  - `TOLERANCE = Decimal("10.00")`: a difference up to $10 is reported as reconciled.
  - Financial ledger: when `canonical_data` is supplied, `computed_balance` is replaced by the canonical running balance before the mismatch test, so drift in the ledger's own row-level running total is not what gets compared.
- Coverage: 27 ledger test files (golden, security, export parity, reconciliation) exist. 275 passed.
- Not read: remaining ~1,000 lines (timeline, warnings, invoice/BOE relationship builders), canonical_ledger_service.py, ledger package/export jobs.
