# Repository audit (2026-12-19, feature/v5 @ fcd88a61)

Evidence-based; items not verified are marked NOT AUDITED. See PHASE_0_BASELINE.md for the 2026-12-02 baseline.

## Verified
- Backend `apps/` pytest: 4692 passed, 1 skipped, exit 0 (13m54s, `TEST_DB_NAME=test_lmanagement_v5triage`, log /tmp/v5triage.log).
  The V5-05 failure clusters (CIF attribution, DEC-50, hidden-BOE stored qty, planning waterfall) did not reproduce.

## Existing capabilities (do not rebuild)
- Semantic product matching: `apps/license/models/product_matching.py`, `services/product_embedding.py`, `services/product_matching_semantic.py`.
- UDIN/DGFT discovery: `apps/core/.../dgft_discovery.py` (process_udin, extract_download_link).
- Accounting engine, allotment/BOE/trade reconciliation, item-name merge engine.

## NOT AUDITED yet
Frontend gates, MDS/mds-client gates, security/RBAC, N+1 and index review, Celery idempotency, race conditions, UDIN queue (max 1 active fetch, FIFO, prefetch 1).

## Policy constraints
- SYS-OD-003: accounting access is role-level across entity books; entity-scoped authz needs owner approval.
- Mapping: owner applies via UI; no agent DB writes; no silent auto-approval (98% auto-map tier conflicts, needs owner decision).
