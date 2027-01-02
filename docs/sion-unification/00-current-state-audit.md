# 00 - Current-state audit (one page)

Branch `feature/fix-to-production`, read-only, 2027-01-02. Code cites are `backend/apps/...`. Live counts are from the local dev DB, which is re-synced often: re-run before acting. "(unverified)" means not read or executed.

## 1. The two rule systems and the persisted plan
| | SION planning rules | Pivot category rules | Persisted plan |
|---|---|---|---|
| Question | how much of which item may be planned, at what price or percent | which report column a line belongs to | the result of planning, used as the allotment cap |
| Model | `SionPlanningRule` + unit/percentage rows (`license/models/core.py:1422`) | `PivotCategoryRule` (`license/models/pivot_rules.py:15`) | `LicenseItemPlan` (`core.py:1294`) |
| Scope key | FK `sion` (PROTECT) | free string `norm_scope` (no FK) | none. SION only reachable via `planning_rule.sion` |
| Condition | `expression` JSON | `condition` JSON | - |
| Engine | `sion_rule_engine.py`, `SionPlanningExecutionService`, `CanonicalPlanningService`; also `ScopedSionPlanningService`, `e126_plan.py`, `e132_plan.py` (seed/tests only) | `pivot_rule_engine.py` | written only by `plan_enforcement.save_plan_lines_for_license` (`services/plan_enforcement.py:226`) |
| Write API | `/sion-planning-rules/` | `/pivot-category-rules/` | `/license-item-plans/bulk-upsert/`, `/licenses/{id}/auto-plan/`, `save-scoped/` |
| Audit | `ActivityLog` `SION_PLANNING` (`views/sion_planning_rule.py:301`) | `ActivityLog` `PIVOT_RULE` with before/after condition (`views/pivot_category_rule.py:85-110`) | none per line beyond `allocation_provenance` JSON |

## 2. Already unified
| Piece | Evidence |
|---|---|
| Shared condition tree (`evaluate_tree`, `validate_tree`, depth/node limits) | both engines import `services/sion/condition_tree.py` (`sion_rule_engine.py:18`, `pivot_rule_engine.py:20`) |
| Read-side catalog and explain | `services/sion/rule_catalog.py` (`list_rules`, `explain_line`), `views/sion_rules.py`, route `sion-rules` (`urls.py:38`). Read-only |
| Replan queue | `LicenseReplanRequest` (`core.py:1221`), partial unique `one_active_replan_request_per_license`; producers in `signals.py:161-229` (import item, allotment, BOE, BOE target, item-name mapping) and pivot-rule reorder (`views/pivot_category_rule.py:154-196`) |
| One plan reader | `services/sion/plan_views.py` (`plan_views`, `status_with_unlinked`) reads allotted and remaining from the allotment ledger, not plan columns |
| Rule -> plan link | `LicenseItemPlan.planning_rule` FK PROTECT + `planning_rule_priority` |

## 3. NOT unified
| Gap | Evidence |
|---|---|
| Several planners write the same table | `save-scoped` deletes and creates directly (`API_DEPENDENCY_MAP.md`, `views/sion_planning_rule.py:643`), separate from `save_plan_lines_for_license`. Pivot builds virtual plan lines in memory (`item_pivot_service.py:336-427`), a second dataset |
| Two rule stores, two scope keys, two audits, two priority schemes | section 1 |
| Replan on rule save | SION rule `update()` (`views/sion_planning_rule.py:331`) and pivot rule create/update/delete enqueue nothing. Only pivot reorder and explicit `plan-sion`/`plan-license` do (OD-7 still open) |
| Manual edit vs replan | `bulk_upsert` is full replace; replan deletes every plan row of the licence (`plan_enforcement.py:268-273`) (OD-3) |
| Plan as approved dataset | a saved row is active and is the cap at once (OD-1) |
| Multi-SION licence | delete is per licence, not per SION (OD-2). 0 such licences locally |
| Spelling `SPLIT_BY_PERCENT` vs `SPLIT_BY_PERCENTAGE` | OD-9 |

## 4. Corrections to the existing docs (verified in code)
| Doc claim | Reality |
|---|---|
| 03-database-architecture 4, DATABASE_DEPENDENCY_MAP: `uniq_sion_planning_rule_version`, `planning_rule_version`, "version-append" edits | migration `0061_remove_sion_rule_versioning` removed `SionPlanningRule.version`, `LicenseItemPlan.planning_rule_version` and those constraints. `update()` now edits in place ("no version history is kept", `views/sion_planning_rule.py:332`). Current constraints: `uniq_sion_rule_stable_key`, `uniq_sion_planning_rule_name`, `uniq_active_sion_rule_priority` (`core.py:1497-1512`) |
| 05-api-contracts: explain/list return `"version": 2` | no rule version exists; the field would be null |
| DATABASE_DEPENDENCY_MAP: inactive E132 37/38/40 kept as history | history rows were collapsed by 0061 on this branch. Local E132 now has 11 rules, all active |
| Doc 03 local rule count 78 (31 active) | now 40 (34 active): stale snapshot |
| 05 "Audit: planning already audits via version-append" | it audits via `ActivityLog` only; no rule snapshot is kept |
| API map: allotment needs "one ACTIVE line per licence+item+SION+target" | enforced only in code; no DB constraint (section 6) |
| save_plan_lines docstring: allocation is "intentionally not linked" to plan rows | `AllotmentItems.plan_line` still exists, SET_NULL, and 0 of 12,423 rows use it. The durable keys are `planning_target_item` and `planning_sion_key` (`allotment/models/core.py:266-278`) |

## 5. Live data (local dev DB, read-only ORM)
| Fact | Value |
|---|---|
| `SionPlanningRule` per norm (total/active) | A3627 4/4, E1 9/9, E126 7/6, E132 11/11, E5 9/4 (total 40) |
| `PivotCategoryRule` per scope (total/active) | generic `''` 27/27, A3627 21/21, C969 37/37 (total 85). E132, E1, E5, E126: 0 |
| Active `LicenseItemPlan` lines per norm (via rule) | E1 1,470; E5 684; E132 329; A3627 99; E126 35; no rule 49 (manual or unlinked, all with empty provenance). Total 2,666, all active, none deleted or cancelled |
| `LicenseReplanRequest` statuses | succeeded 29,488; failed 6,711; nothing pending or running |
| `SionPlanningRun` rows | 0 (the model is a profile/E5 envelope, not used by the live planner) |
| Plan-version or rule-version columns | none. Version-like columns only on `LicenseReplanRequest` (`source_revision`, `planned_revision`, `started_source_revision`) and `SionPlanningRun.profile_version` |
| Duplicate active plan lines | 0 by (licence, import item, item name, price) and by (licence, import item, item name) |
| Multi-norm licences | 0 |
| Allotment items / with `plan_line` | 12,423 / 0 |
| Failed replans: 6,711 | cause not inspected (unverified). Needs triage before any migration relies on the queue |

## 6. Gaps against the target
| Target | Today | Gap |
|---|---|---|
| One engine | `plan_sion` -> `CanonicalPlanningService` is the main path; `ScopedSionPlanningService`, `e126_plan.py`, `e132_plan.py`, legacy dispatch (`strategy` NULL) remain | retire or route through one entry point; pivot rule engine stays a classifier |
| One plan dataset | `LicenseItemPlan` plus in-memory pivot virtual lines | pivot must read persisted lines only |
| Plan versioning with history referenced downstream | none. Replan hard-deletes all rows. Allotment and BOE debits keep only `planning_target_item`, `planning_sion_key`. No plan or run id is stored | add plan version id on lines and on debits; stop deleting superseded lines |
| Rule execution audit (matched rule, criteria, priority, percent, formula, inputs, rounded result, override, timestamp, version) | `allocation_provenance` JSON, free-form keys written in `sion_planning_execution.py:600-624`, `canonical_planning_service.py:405-435`; read by `serializers/incentive.py:165-314`. No rule expression snapshot, no override flag, no version. `planning_rule_priority` only. Timestamp = row `created_on` | define a versioned provenance schema and a rule snapshot |
| Duplicate-plan prevention | only `license_item_plan_active_not_deleted_or_cancelled` check; in-code dedupe by (item, item_name, price, rule) (`plan_enforcement.py:280-286`); licence row lock | DB partial unique index |
| Safety with allotments and BOE debits | delete-all replan; ledger keyed by item name and SION key survives, so caps are recomputed, but a replan can drop a cap below debits already taken; no "used exceeds new plan" report | guard and report at replan; keep superseded versions |
| Stale-plan detection | `LicenseReplanRequest` status per licence only; no flag for "rule changed since plan" | store rule-set fingerprint on the plan version (see `rules_fingerprint()` in `pivot_rule_engine.py:234`, same idea) |
