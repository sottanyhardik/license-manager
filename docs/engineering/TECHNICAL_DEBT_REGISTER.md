# Technical debt register


## TD-2026-12-02-BOE-CIF-SERIALIZATION

- Priority: P1
- Status: VERIFIED
- Area: BOE API serialization and query budgets
- Finding: `authoritative_available_cif` used per-row balance resolution on list responses,
  producing N+1 query growth.
- Change: batch preparation now supplies a context map for read serialization.
- Evidence: BOE query-budget pair passed and BOE API contract suite passed on 2026-12-02.
- Remaining risk: full quality gate still has unrelated protected-domain failures from the
  Phase 0 baseline.


## TD-2026-12-02-SNAPSHOT-DUPLICATE-AGGREGATES

- Priority: P1
- Status: VERIFIED
- Area: license balance snapshot and overview summary API
- Finding: the snapshot recomputed purchase credit and sale-debit aggregates that were
  already available in the composed financial-balance path.
- Change: the financial-balance bulk helper accepts an optional precomputed purchase-credit
  map and the snapshot reuses the helper's component output for sale debit.
- Evidence: overview summary focused test passed, and the overview plus cross-surface
  snapshot suites passed on 2026-12-02.
- Remaining risk: full quality gate still has unrelated protected-domain failures from the
  Phase 0 baseline.
