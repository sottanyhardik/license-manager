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
