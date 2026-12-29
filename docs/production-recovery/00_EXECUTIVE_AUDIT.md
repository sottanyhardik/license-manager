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
| R-3 | Facade is consumed only by Item Pivot; planning/attribution call `load_source_identities` directly (same identity source, but `classify_product` product group is pivot-only). | OPEN |
| R-4 | `entitlement_planning_service.py:157` passes `None` as licence balance to `_item_context`. | OPEN (verify intent) |
| R-5 | `RULE_AUTO_LINK` still read in `signals.py:358,473` (documented OFF). | OPEN |
| R-6 | E132 cheese rate $7.00 vs $5.50 differs by DB (`license.0086`); owner decision pending. | OWNER DECISION |

## Evidence
`TEST_DB_NAME=test_lmanagement_recov`: `test_rule_auto_mapping.py` 18 passed (exit 0); with `test_parent_link_rule.py`,
`test_global_planning.py`, `test_classification_facade.py` the earlier run had 66 passed + 2 failing new-test constructions (since fixed, rerun of the first file only).
Not run: full backend gate, frontend gates, perf, Celery reliability, red-team review.

## Next
R-4, then R-3 (route planning through the facade), then mapping-confirmation atomicity audit (`import_item_approval.py`).
