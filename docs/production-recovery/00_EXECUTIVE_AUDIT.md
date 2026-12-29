# Production recovery — executive audit (started 2026-12-29, feature/v5, base 92049a72)

Status: **IN PROGRESS**. Only the items marked VERIFIED were run; everything else is audit evidence, not a pass.

## Existing architecture (do not rebuild)
- Four mapping stores, fixed precedence: `ImportItemNameOverride` > `NormImportApproval` > `ImportItemMappingApproval` > `ImportDescriptionMapping`
  (`docs/decisions/2026-12-21-unified-planning-mapping-engine.md`). Rule registry = `SionPlanningRule`. No fifth store.
- Read facade `classification_facade.py` (wraps `load_source_identities` + `classify_product`).

## Findings
| ID | Finding | State |
|---|---|---|
| R-1 | `rule_auto_mapping._matching_rule` evaluated rule conditions with licence balance **0** (planning uses the real capped balance) — mapping and planning could disagree on any `license_balance_cif` rule. | FIXED, VERIFIED |
| R-2 | Rules of **different SIONs** were ranked by one global `priority`; a rule from SION A could win over SION B on a multi-SION licence. Now first match per SION; differing targets across SIONs = ambiguous, counted as a conflict, nothing written. | FIXED, VERIFIED |
| R-3 | Facade is consumed only by Item Pivot. Analysis: every identity consumer (planning groups, attribution, pivot) already calls the one `load_source_identities`; `classify_product` (product group) has no planning consumer. No competing engine. Pinned by `test_product_group_classification_has_one_entry_point` (only the facade may call `classify_product`). | RESOLVED, VERIFIED |
| R-4 | `entitlement_planning_service._groups` passed `None` as licence balance to `_item_context`; now the same capped financial balance as the rule engine. No dedicated test for a balance-conditioned rule here. | FIXED, existing tests pass |
| R-5 | `RULE_AUTO_LINK` still read in `signals.py:358,473` (documented OFF). | OPEN |
| R-6 | E132 cheese rate $7.00 vs $5.50 differs by DB (`license.0086`); owner decision pending. | OWNER DECISION |

| A-1 | Atomicity audit of `import_item_approval` (`approve`, `revoke`, `repoint`, `_apply_records`): one `transaction.atomic`, row locks in a fixed order (identity → approval → licences → records), optimistic `expected_version` / `expected_links` / workspace revision checks, idempotent `UNCHANGED` path (no new version/MappingChange), replan requests are durable rows coalesced per licence and published only `on_commit`. No defect found. Gap closed: no test pinned rollback — added `test_failure_after_the_links_are_written_rolls_the_whole_confirmation_back` (approval, links, MappingChange, version, replan request all rolled back; no on_commit callbacks). | VERIFIED (47 passed) |
| A-2 | `repoint` relies on the caller's transaction (`select_for_update` raises outside one) — safe but undocumented by a test. Concurrent-approval behaviour is covered only by the version-conflict test, not a threaded test. | OPEN (low) |
| B-1 | Atomicity audit of `rule_bulk_mapping`: `submit` is idempotent by (user, request_id) with a payload digest (different payload = `RequestConflict`) and a receipt row written in one atomic block; the Celery publish happens `on_commit`, with a cache guard + 30 s recovery re-dispatch for a lost publish. `run` processes one batch (10 identities) per transaction and checkpoints `completed_batches` in the same transaction, so a crash/redelivery (`acks_late`) resumes without double work; each identity runs in its own savepoint (failure rolls back that identity only and is reported under `failed`); a batch-level exception rolls back that batch and marks the remainder FAILED. No defect found; existing tests cover rollback of one identity, redelivery and idempotent resubmit. | VERIFIED (22 passed) |
| B-2 | **Norm-confirmation path requests no replan.** `norm_import_mapping._apply` (used by norm `confirm`/`edit` and by the bulk/workspace `confirm_selected_parent` path) rewrites the M2M with `through.objects.create/delete` and `.update()` (both bypass `m2m_changed`/`post_save`), bumps `mapping_source_revision`, and only relabels *existing* plan rows whose Item Name is among the parent's products. It never calls `mark_mapping_replans`. Owner decision 2026-11-19 says mapping changes trigger automatic replanning through `LicenseReplanRequest`. No test pins either behaviour. Possible consequence: after a norm confirmation, plans whose product does not match stay stale until the next replan. | OWNER DECISION (not changed) |
| C-1 | Atomicity audit of `description_mapping` (`save_for_key`, `reapply`, `auto_apply`, `_apply`): each entry point is one `transaction.atomic` with `select_for_update` on the mapping, then the records; optimistic `expected_version`; `record_change` (plan archive) is written before the links; replan via `mark_license_replan_source_changed` (durable, published on commit); idempotent (`applied_version` + status check → `unchanged`); row overrides, active Description+HSN approvals, norm-configured and reapproval rows are skipped. No defect. Gap closed: added `test_failure_after_links_are_written_rolls_the_whole_save_back` (mapping, version, links, MappingChange, replan request rolled back; no on-commit callbacks). | VERIFIED (13 passed) |
| C-2 | `schedule_bulk_mapping` runs its apply in `transaction.on_commit(..., robust=True)`: a failure there is logged and swallowed, the inserted rows stay unmapped with no retry. Visible in the workspace as unmapped and recoverable via `apply_for_licence`, so not data-corrupting; no alert/metric. | OPEN (low) |

## Evidence
`TEST_DB_NAME=test_lmanagement_recov`: `test_rule_auto_mapping.py` 18 passed (exit 0); with `test_parent_link_rule.py`,
`test_global_planning.py`, `test_classification_facade.py` the earlier run had 66 passed + 2 failing new-test constructions (since fixed, rerun of the first file only).
Not run: full backend gate, frontend gates, perf, Celery reliability, red-team review.

## Next
R-4/R-3 done (42 passed, exit 0: entitlement, apply-targets, facade, architecture). Next: mapping-confirmation atomicity audit (`import_item_approval.py`).
