# ERP Implementation Plan — Requirements 01–24

**Baseline:** `develop`  
**Working branch:** `erp/business-requirements-continuation`  
**Execution target:** User's local MacBook only (BR-24)  
**Principle:** Reuse existing modules and preserve the current checkout. No production or remote staging writes.

## Delivery strategy

Implementation proceeds in gated phases. Each phase must update `ERP_PROGRESS.md` and `ERP_BLOCKERS.md` with concrete file paths, migrations, tests and evidence. A phase is not complete merely because code exists.

### Phase 0 — Local baseline and safety
1. Confirm local branch, dirty files and untracked files; do not reset, stash, clean or overwrite them.
2. Capture commit SHA and local DB backup/snapshot.
3. Record current Django checks, migration state, backend focused tests, frontend typecheck/lint and existing browser-test baseline.
4. Reconcile local checkout against this GitHub `develop` snapshot before cherry-picking or copying any remote change.
5. No production DB or remote staging access.

**Exit gate:** Reproducible baseline and safe recovery path.

### Phase 1 — Architecture and traceability
1. Build an inventory of allocation writers and readers.
2. Select one canonical allocation service and route all writers through it.
3. Map each BR to model, migration, service, API, UI, export and test.
4. Separate invoice–BOE relationship from BOE–Allotment relationship.
5. Document current approved norm-specific planner behaviour as compatibility contracts.

**Exit gate:** No unresolved competing write authority; all 24 BRs mapped.

### Phase 2 — Core data/configuration foundations (BR-01, 03, 06, 13, 17)
1. Global UOM conversion master and configurable display precision.
2. Immutable published allocation configuration and fixed source-basis snapshots.
3. Versioned logical groups with immutable run membership.
4. Versioned TDS rule configuration with effective dates; no unverified statutory values activated.
5. Decimal-only calculations and explicit quantity/CIF precision contracts.

**Exit gate:** Unit conversion, snapshot immutability, group history and UOM precision tests pass.

### Phase 3 — Allocation engine (BR-02, 04, 05)
1. Percentage allocation below 100% leaves residual unallocated.
2. Above 100% is constrained by available target/source capacity; no automatic redistribution.
3. Unit-price gap applies the configured maximum ceiling and leaves excess CIF unallocated.
4. Full eligible quantity is allocated subject to capacity; allocated CIF is capped by max rate.
5. Preserve original source quantity, source price and source CIF.
6. Persist allocated and unallocated quantity/CIF independently.
7. Add overlap/gap/boundary/currency/unit conversion validation.
8. Ensure simulation read-only and commit transactional/idempotent.

**Exit gate:** Golden numeric tests, capacity/concurrency tests, replay tests and persisted residual reconciliation pass.

### Phase 4 — Source attribution, BOE and allotment (BR-08, 09, 10, 11, 12, 15)
1. Default unattributed source transaction state.
2. Explicit single-licence or user-defined split attribution; reconcile quantity and CIF independently.
3. Possible duplicate invoice/BOE candidates go to review unless explicit link confirmed.
4. Remove/disable inferred historical BOE–Allotment linking. Preserve explicit historical links.
5. BOE quantity and CIF independently validated; authorised exception path records reason/approver.
6. Allotment cancellation before downstream use; explicit reversal after downstream linking/consumption.
7. Independent BOE and allotment utilisation by default; explicit user links avoid duplicate underlying utilisation.
8. Backfill commands default to dry-run and do not infer relationships.

**Exit gate:** No automatic BOE–Allotment link path; explicit link/unlink/reversal and excess cases pass database-backed tests.

### Phase 5 — Reporting and exports (BR-07, 14)
1. Original import item is the reporting row grain.
2. Group membership visible only through drilldown/details.
3. MITC/DFIA/All filters applied consistently to relevant reports.
4. Item Pivot and Item Report consume saved allocation outputs.
5. UI, PDF and Excel use the same backend display dataset.
6. UOM display precision applied consistently without mutating calculation values.

**Exit gate:** Golden screenshot/calculation fixtures and export parity tests pass.

### Phase 6 — Accounting (BR-16, 18, 19, 20, 21, 22)
1. Confirm ERP is authoritative ledger for invoices, receipts, payments, party balances, bank reconciliation and P&L.
2. Implement hybrid inventory movement and periodic valuation adjustment audit.
3. Apply no-GST configuration only to the defined licence-trade workflow; keep other invoice tax behaviour separate.
4. Implement versioned TDS rules and automatic calculation after accountant verification.
5. Direct payment posting for authorised roles; maintain atomic ledger posting and idempotency.
6. Full bank account visibility for accounting roles, subject to record-level permissions.
7. Audited suspense reopen/reversal/re-resolution without overwriting bank statement source.
8. Reconcile invoice/payment/ledger/bank/P&L totals.

**Exit gate:** Accounting invariant tests, permissions tests and reconciled fixtures pass.

### Phase 7 — Migration and regression (BR-23, 24)
1. Prepare sanitised historical payment dataset locally.
2. Rehearse migration in disposable local database.
3. Run synthetic edge cases.
4. Reconcile counts, debit/credit totals, opening balances, party ledgers and outstanding items with accountant.
5. Validate rollback and repeatability.
6. Run full relevant backend/frontend/browser regression locally.
7. Do not deploy to remote staging or production.

**Exit gate:** Accountant reconciliation sign-off, migration rollback proof and local end-to-end suite pass.

## Required test matrix

- UOM: global pair conversions, inverse conversions, unsupported pair, precision and rounding.
- Percentages: 0%, below 100%, exactly 100%, above 100%, capacity exhaustion and no redistribution.
- Snapshot: BOE/allotment consumption does not mutate initial basis.
- Price bands: inclusive/exclusive boundaries, gaps, max ceiling, target capacity and residual CIF.
- Groups: draft edits, publish immutability, historical run replay.
- Source links: matching values without link remain separate; explicit link recorded; duplicates reviewed.
- BOE: quantity-only excess, CIF-only excess, both excess, authorised exception, idempotency and concurrency.
- Allotment: unused cancellation, used reversal, linked BOE, partial reversal and balance restoration.
- Attribution: NOT ATTRIBUTED, single assignment, split assignment, quantity/CIF mismatch, correction after use.
- Reports: original-item-only rows, MITC filters, unit precision, PDF/Excel parity.
- Accounting: no GST in licence trade, TDS thresholds/effective dates, direct payment post, permissions, bank visibility, suspense reopen.
- Migration: real-data sanitised rehearsal, synthetic duplicates/reversals, reconciliation and rollback.

## Work ownership / parallelism

Use independent ownership boundaries; do not allow multiple agents to edit the same module concurrently:
- Workstream A: canonical allocation + planning configuration.
- Workstream B: source identity, BOE, allotment and reconciliation.
- Workstream C: Item Pivot, Item Report, PDF/Excel parity.
- Workstream D: accounting, payments, bank reconciliation and migration.
- Integrator: cross-module contracts, migration ordering, tests and progress docs.

Each workstream must first return a file-level inventory and API/data contract before editing. Integrator resolves shared model/service contracts before parallel implementation.

## Release evidence required

- BR traceability matrix with file paths and tests.
- Migration list and rollback evidence.
- Focused test logs and full regression logs.
- Typecheck/lint/build results.
- Browser workflow screenshots/results.
- Item Pivot/Item Report/Excel parity results.
- Accounting reconciliation results.
- Known blockers with owner and next action.

## Explicit non-goals / safety boundaries

- No production deployment.
- No remote staging deployment.
- No destructive production data changes.
- No automatic historical BOE–Allotment linking.
- No hardcoded example commodities, norms, HSNs, price bands or statutory tax rates.
- No weakening or deleting existing tests to make a suite pass.
