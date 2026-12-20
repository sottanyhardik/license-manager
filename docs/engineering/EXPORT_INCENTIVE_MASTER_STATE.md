# Export Incentive Master State

Updated: 2026-12-20 (Phase 1 audit, no code changed)

## Verified findings (Phase 1)
- Apps: accounting, accounts, allotment, bill_of_entry, core, license, reconciliation, tasks, trade.
- DFIA exists: license.LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel,
  LicenseTransferModel, LicenseBalance, LicenseOwnership, SION planning models.
- Incentives: only `license.IncentiveLicense` (types RODTEP, ROSTL, MEIS) + trade.IncentiveTradeLine.
  Single table, stored/auto-calculated `sold_value`/`balance_value` (mutable, no ledger).
- NOT present: SEIS, RoSCTL naming (ROSTL only), shipping bill / export invoice registers,
  policy versioning/rule library, scrip ledger, scheme-rate engine, per-claim records.
- Present and reusable: core.CompanyModel (exporter), PortModel, HSCodeModel, SchemeCode,
  NotificationNumber, ExchangeRateModel, AuditModel, ActivityLog, reconciliation app,
  accounts groups-based roles (has_role).
- Role gap: spec roles (Superuser/Admin/Manager/Operator/Viewer/Auditor) vs existing group checks - not yet mapped.
- No organisation_id/entity_id tenancy found.

## Proposed order
1. Phase 3 first slice: append-only ScripLedger (Decimal, idempotency key, unique constraint) + balance
   recompute service, wired read-only against IncentiveLicense. New app `incentives`.
2. Add SEIS type; rename/alias ROSTL -> RoSCTL (data migration; needs approval).
3. PolicySource/PolicyRule versioning, then per-scheme claim models.

## Blockers / needs owner decision
- Branch: currently on `master` with unrelated dirty files; memory says work lands on feature/v5.
- New models + migrations (new app), ROSTL rename, tenancy (organisation/entity) scope.

## Tests run
None (docs only).

## Update 2026-12-20: Phase 3 slice landed
- New app `apps/incentives`: append-only `ScripLedgerEntry` (Decimal, idempotency key, sign/zero constraints, reversal-once).
- `IncentiveLicense` save()/update_sold_status() sync license value + SALE trade lines into the ledger (deltas only); `drift()` compares to `balance_value`.
- Fixed: IncentiveTradeLine delete handler was pre_delete, leaving balance_value reduced; now post_delete.
- Existing licences have no ledger rows until next save; backfill needs owner approval.
- Tests: apps/incentives + trade + incentive serializer/ledger suites, 138 passed (not full suite).
- Next: owner decision on backfill; then RBAC mapping / SEIS type / ROSTL->RoSCTL rename.
- Scope decision (owner, 2026-12-20): NO shipping bill or export invoice registers; skip reconciliation matching that depends on them.
