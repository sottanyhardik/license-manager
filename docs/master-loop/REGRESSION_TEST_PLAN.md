# REGRESSION TEST PLAN (Phase 0)

**Status: P0b baseline measured 2026-12-29 — all gates green (exit 0).** Backend `pytest tests/` 258 passed/1 skipped; `pytest apps` 4,870 passed/1 skipped; check, migrations, flake8, ruff pass. Frontend lint, typecheck, vitest (168 files, 1,195 tests) and build pass. Playwright e2e not run.

## Baseline (P0b — done; historical numbers below no longer reproduce)
`scripts/dev/quality-gate.sh backend` and `frontend` -> record counts + exit codes in `docs/ERP_AUTONOMOUS_EXECUTION_STATUS.md`.
Historical: backend 1 xfail, ruff F401 failing, one recorded run with 18 failures; Playwright 52 failed / 19 skipped (51 legacy `responsive.spec.ts`). Separate pre-existing from new failures; never weaken or delete tests.

## Pinned suites that every phase must keep green
| Area | Files |
|---|---|
| E132 | `test_e132_auto_plan.py`, `test_e132_cheese_rate_switch.py`, `test_e132_display_sequence.py`, `test_group_pool_targets.py`, `test_sion_legacy_configurations.py` |
| Planning | `test_database_driven_sion_planner.py`, `test_license_planning_reconciliation.py`, `test_entitlement_planning_service.py`, `test_plan_grouping.py` |
| Mapping | `test_norm_import_mapping.py`, `test_rule_bulk_mapping.py`, `test_parent_link_rule.py`, `test_description_mapping.py`, `test_import_item_mapping_approval.py` |
| CIF / balance | `test_balance_calculator.py`, `test_balance_ledger_views.py`, `test_balance_excel_export.py` |
| Architecture ratchet | `backend/tests/architecture/test_architecture.py` |
| Frontend | `pages/mapping/*.test.tsx`, `pages/reports/ItemPivot*.test.tsx`; e2e `item-pivot.*.spec.ts`, `unified-product-mapping.spec.ts`, `norm-item-mapping.spec.ts` |

(Paths under `backend/apps/license/tests/` unless stated; verify names with `ls` before citing.)

## New tests required per phase
- P1a dedupe by (source, sha256), idempotent re-ingest. P1b state machine, retry bound, DLQ, pause/cancel, NEEDS_HUMAN.
- P1c ciphertext at rest, no plaintext in logs/serialisers/audit, wrong key fails closed.
- P1d session reuse and expiry, resource-block config, single-browser invariant (mocked; live portal never in CI).
- P2 classifier returns UNKNOWN when unsure; extraction never fabricates fields; duplicate detection.
- P3 band configuration; guard against entrenching a wrong alias; AI step cannot approve.
- P4 plan provenance contains rule version; E132 rates not silently replaced.
- P5 queue filters, confidence/evidence display, bulk approve only for eligible band.
- P6 end-to-end loop on fixtures, resumable after kill, no duplicate processing.

## Gates
Targeted tests per change (`.claude/scripts/smart-test.sh`, own `TEST_DB_NAME`) -> area gate once per integration -> full gates once at the end.
Financial/CIF/migration changes additionally need `cif-balance-auditor` review and a BUSINESS-RULE CHANGE note.
