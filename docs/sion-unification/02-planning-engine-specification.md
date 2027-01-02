# 02 - Planning engine specification (as implemented, verified against code 2027-01-02)

Paths under `backend/apps/license/` unless stated. "UNVERIFIED" = not confirmed in code or DB in this audit (no DB access, nothing run).

## 1. End-to-end picture

```mermaid
flowchart LR
  L[Licence + export items] -->|norm_class per export item| S[SION resolution]
  I[Import items] -->|M2M items| N[ItemNameModel mapping]
  S --> E[SionPlanningExecutionService.plan_sion]
  N --> E
  R[SionPlanningRule rows by priority] --> E
  U[BOE + allotment usage] --> E
  E -->|build_theoretical_strategy_plan| W[save_plan_lines_for_license]
  M[Manual /planning save] -->|bulk-upsert -> build_canonical_plan| W
  P[Scoped save by licence no. + SION] -->|scoped_sion_planning.save| X[(LicenseItemPlan)]
  W --> X
  X --> PV[Item Pivot / Item Report / Planned report / allotment cap]
  SIG[signals: import item, BOE, allotment, mapping, balance] -->|mark_license_replan_source_changed| Q[LicenseReplanRequest]
  Q -->|Celery replan_sion_batch| E
```

Three code paths write `LicenseItemPlan` (details in section 5): the rule engine, manual bulk-upsert, and the scoped preview/save. They do not share one writer semantics.

## 2. Licence -> SION resolution
| Step | Code | Behaviour |
|---|---|---|
| Source of SION | `LicenseExportItemModel.norm_class` (`views/sion_planning_rule.py:656-700` `_resolve_sions_for_license`) | distinct non-null norm ids from the licence's export manifest, sorted. No manifest = `NO_EXPORT_MANIFEST`; none = `NO_SION_NORMS`. A licence with no norms is a successful no-op in the worker (tasks.py:190-212). |
| Single-SION variant | `_resolve_sion_for_license` (L702-752) | rejects `MULTIPLE_SIONS`. Used by some HTTP paths; the worker deliberately plans every SION of a licence (tasks.py:181-187). |
| Eligibility | `SionPlanningExecutionService._eligible_licenses` (sion_planning_execution.py:352-392) | licence has the SION on an export item AND (`flags.is_active` OR already expired). Expiry never blocks planning. Company isolation checked via `exporter_id`. |
| Plan -> SION | `plan_lifecycle.resolve_plan_sion` (L25-44) | plans store no SION FK. SION is inferred from the licence's norms; more than one = `AMBIGUOUS` (OD-2). `provenance["sion"]` is used by the pivot when present (`item_pivot_service.py:451`). |
| Multi-SION risk | `save_plan_lines_for_license` deletes ALL plan rows of the licence on each call (plan_enforcement.py:273) | planning SION A then SION B on one licence leaves only B's rows. Not reproduced at runtime; read from code. |

## 3. Import item <-> ItemNameModel mapping (`utils/item_matcher.py`)
| Topic | Fact |
|---|---|
| Storage | Bare M2M `LicenseImportItemsModel.items` -> `ItemNameModel`. No method, confidence, status, approver or history columns. |
| Automatic linking | OFF: `RULE_AUTO_LINK = False` (item_matcher.py:17). Guards: `signals.py:385-388, 483-486`, `models/core.py:2027-2029`, `auto_link_license_items_on_save` (L1107-1115). The functions still work when called explicitly (`link_packaging_items` command, operator scripts). So today mappings come from people (licence serializer, review UI) or explicit commands. |
| Matcher shape | `get_item_filters()` (L30+) returns code-constant Django `Q` filters per `base_name` and `norms`; name resolved as `"<BASE> - <first applicable norm>"` and must already exist (`match_import_item_to_items` L1118-1190). Packaging is classified first (`classify_packaging_item` L894, `_resolve_packaging_norm` L841) and may `get_or_create` the name (L954). Description matching is `icontains`/regex (`_description_hsn_prefix_q` L20 makes a 4-digit HSN code match only at the start of a number). |
| Multi-match | Every matching filter adds a link; the first norm of the licence wins the suffix; olive-oil guard applies (`is_olive_oil_allowed` L1054, L1163). No ranking, no "needs review". |
| Only-if-unlinked | bulk and signal paths skip items that already have any link (item_matcher.py:1006; signals.py:399-401). A changed HSN/description never re-maps. |
| Review status | Read-only derived status in `services/sion/mapping_review.py:11-24`: `UNMAPPED`, `MULTI_MATCH` (>1 link), `NOT_VERIFIED` (linked but HSN or SION missing), `MAPPED`. Nothing is stored (OD-4). `CONFLICTING_RULES.md` says "Not verified" has no implementation; that predates `mapping_review.py`. |
| Synonyms | `SionInputAliasConfig` (core.py:1611) is read only by `sion_product_classifier.py` / `sion_rule_resolver.py`, which have no non-test importer outside their own trio. The matcher does not use it. |
| Where planning reads the mapping | `item_key` field in rule expressions (sion_rule_engine.py:205-218); `matching_group(item_name_id)` fallback only for rules with an EMPTY expression (sion_planning_execution.py:463-466, 493-498). Mapping changes enqueue a replan (`signals.py:229-232`, reason `import_item_mapping_changed`). |
| Actual usage -> planning target | A different mapping: BOE row `planning_target_item`, `planning_mapping_status`, `planning_mapping_source` (bill_of_entry/models.py:186-188). Auto-map only when EXACTLY one active-rule target matches (`planning_actual_target_mapping.py:23-68`); zero or many = `UNMAPPED_*`. Opposite policy to the matcher (multi-match links all). Changing a BOE target enqueues a replan (`signals.py:212-226`). |

## 4. Plan generation and persistence (rule engine)
1. Trigger: `POST sion-planning-rules/plan-sion/`, `plan-license/` (queues a replan, does not compute inline, views L754+), or the Celery worker (`tasks.py:154-245`). Preview (`preview-sion`, `preview-scoped`) runs the same waterfall with `persist=False` and writes nothing (sion_rule_engine.py:475-499).
2. `plan_sion` (sion_planning_execution.py:1545): lock the SION row; `resolve_configuration` loads active rules ordered by priority, newest row per `stable_key` (L292-350); missing execution output = `PlannerConfigurationError`.
3. Per licence: opening CIF ceiling = min(live balance with the 500 tolerance, gross export CIF - BOE/allotment CIF) (L1595-1625; `new_plan_cif_ceiling` L1622). Mode `NEW` skips licences already >= 99% planned (`ALREADY_PLANNED_THRESHOLD`, canonical_planning_service.py:116, 1005-1023); `ALL`/`force_plan` replans.
4. `_compute_license_new_architecture` (L395-1172): priority waterfall; each rule claims unclaimed matching source items; strategies per spec 01 section 4. Each emitted line carries `allocation_provenance` (strategy, source_item_ids, theoretical vs operational qty/CIF, `cif_status` CAPPED or FULLY_FUNDED, waterfall trace IDs, SION, member sequence, planning CIF ceiling).
5. Persist: `build_theoretical_strategy_plan` (canonical_planning_service.py:374-499). It does NOT run the live-balance waterfall; it keeps the strategy's qty and price and caps only `planned_cif_fc` at the operational CIF (so `planned_cif_fc` can be below qty x unit_price here, unlike the manual path). `excess_cif > 0` returns `review_status=MANUAL_PLANNING_REQUIRED`, reason `TOTAL_CIF_EXCEEDED` (the rows are still saved). Zero-qty rows are dropped except SPLIT_BY_PERCENT children.
6. `save_plan_lines_for_license(delete_existing=True)` (plan_enforcement.py:226-310): locks the licence, HARD-DELETES every existing `LicenseItemPlan` of the licence (including inactive/cancelled), merges duplicate (import_item, item_name, price, rule) lines, stamps `baseline_used_quantity/cif` from `group_used_snapshot`, creates rows. `plan_id` returned to the caller is a content hash (`_compute_plan_id` L1184) and is NOT stored.
7. No matching lines: status `SKIPPED_NO_MATCH`; an existing plan is cleared only when its CIF exceeds the live balance by more than 0.01 (`CLEARED_STALE_PLAN`, L1676-1685). Otherwise the old plan stays.
8. Idempotency: only the single-rule path compares content first (`_generated_plan_matches_current` L693-724); the SION-wide path rewrites every time (new row ids).

## 5. The three writers compared
| Writer | Entry | Replaces | Price stored | Rule provenance | Guard |
|---|---|---|---|---|---|
| Rule engine | `plan_sion` / worker | whole licence (all rows) | rule/row price (strategy) | yes (`planning_rule`, `planning_rule_priority`, `allocation_provenance`) | licence row lock + SION lock |
| Manual | `POST license-item-plans/bulk-upsert/` (views/item_plan.py:159-213) -> `build_canonical_plan(force_replan=True)` | whole licence (all rows) | effective rate: lowered when CIF pool short, rounded DOWN (canonical L1131-1181) | NONE: `planning_rule_id`, provenance, rule priority are not passed (L170-176), so rows get NULL/`{}` | group qty cap = live allotted + sum available (`_group_capacity` L1108-1129), shared CIF pool waterfall, item/licence ownership and ItemName existence checks |
| Scoped | `scoped_sion_planning.save` (L156-180), `save-scoped` endpoint needs `preview_version` | only rows of that licence whose `planning_rule` belongs to that SION | `cif / qty` | rule FK only | stale-preview check and blocked if unresolved mappings |
Direct `POST/PATCH license-item-plans/` are disabled (item_plan.py:125-137). The `planning_rule` FK is `PROTECT`, so a rule that produced rows cannot be deleted; rules are deactivated instead (views/sion_planning_rule.py:369-380).

## 6. Replan machinery
| Piece | Fact |
|---|---|
| Signals | `_enqueue_replan` (signals.py:115): import item save/delete/licence move, allotment item change, BOE row change, BOE planning-target change, import-item <-> ItemName M2M change, licence balance change (L364). Reasons are strings <= 100 chars. |
| Generation counters | `LicenseDetailsModel.planning_source_revision` / `planning_applied_revision` (models/core.py:100-101) - NOT fields of `LicenseItemPlan`. Source changes bump the first via `F()+1` (replan_requests.py:93); the worker advances the second only if the revision it started with is still current, else `SUPERSEDED` plus a fresh request (tasks.py:233-245). |
| Request ledger | `LicenseReplanRequest` (core.py:1221): one ACTIVE request per licence (unique partial index), statuses pending/queued/running/retry_pending/succeeded/failed/superseded, `scope` LICENSE or SION, `trigger_count` coalescing, attempts, retries, `result` JSON, error code/message. Rows are kept (history of runs exists here). |
| Status API | `GET licenses/<id>/replan-status/` returns CURRENT / REPLAN_PENDING / REPLAN_RUNNING / REPLAN_FAILED; `POST` queues `manual_retry` (views/replan_status.py). |
| Not triggers | Saving a planning rule or changing `ItemNameModel.norms` or a `PivotCategoryRule` edit does not replan (OD-7). Exception: reordering pivot rules queues replans for licences whose pivot column moved (`views/pivot_category_rule.py:154-195`). |
| Manual save | `bulk_upsert` does not bump `planning_source_revision`. The next signal-driven replan overwrites manual rows (OD-3); no flag marks a row as manual (only a free-text `note`). |

## 7. Saved-plan storage: `LicenseItemPlan` (models/core.py:1294-1419)
| Field | Meaning / note |
|---|---|
| `license`, `import_item` | licence (denormalised, set on save) and the SOURCE import row. `import_item` CASCADE. |
| `item_name` (nullable, SET_NULL) | the planning TARGET / split label. |
| `planned_quantity` (15,3), `unit_price` (15,2), `planned_cif_fc` (15,2), `planned_cif_inr` | the plan. Rule-engine rows may have CIF < qty x price (CAPPED). |
| `remaining_quantity`, `remaining_cif_fc` | legacy snapshots; explicitly not allocation authority (model comment). Initialised = planned on save. |
| `baseline_used_quantity/_cif_fc` | licence-group allotted usage when the row was created, for "used since plan" status. |
| `planning_rule` (PROTECT), `planning_rule_priority` | which rule made the line and its priority at that time (pivot sorts by it). NULL for manual rows. |
| `allocation_provenance` JSON | audit of how the line was derived (strategy, source ids, theoretical/operational qty and CIF, cif_status, CIF ceilings, excess-other-item qty, unit-value row priority, member sequence). Pivot reads `strategy`, `sion`, `source_item_ids`, `member_sequence`, `unit_value_row_priority`, `excess_other_item_quantity`, `canonical_item_name`. No schema/version field inside the JSON. |
| `is_active`, `is_deleted`, `is_cancelled` | lifecycle; DB check forbids active + (deleted or cancelled) (core.py:1405-1409). Readers filter `is_active and not deleted and not cancelled` (pivot, item report, viewset, `_is_already_planned`, allotment `views_actions.py:1338`). `PlanLifecycleService.transition` (plan_lifecycle.py:78-100) can cancel/delete/supersede, but the only callers I found are the plan DELETE endpoint (supersede when a debit links to the row, item_plan.py:139-157); every replan hard-deletes instead. |
| `note` | free text ("SION rule 12" from the single-rule path). |
| `created_on/by, modified_on/by` | from `AuditModel`. |
| NOT present | no SION FK, no plan/run id, no version, no approval state, no `planning_source_revision` (contradicts `01-existing-system-audit.md:69` wording that places it with the plan; it lives on the licence), no manual-vs-engine flag. |

## 8. Validations and warnings
| Where | Check |
|---|---|
| `_normalize_request` (canonical L751-847) | list of dicts; integer import_item id; qty >= 0 (Decimal, finite); price >= 0; integer/positive item_name id; sorted by (priority, import_item_id) |
| Writer | items must belong to the licence (L956); ItemName must exist (L981); company isolation (L931); live CIF balance never negative (opening clamps at 0, DEF-007) |
| Quantity cap | group capacity hard cap; excess reported as `capped_qty`/`was_quantity_capped`, not an error (L1034-1106); `normalize_requested_plan` in `plan_normalization.py` |
| Rule save | expression valid (serializers/incentive.py:511-518), STANDARD needs `import_item` belonging to the SION, unit-value rows non-overlapping, percent rows total exactly 100 with unique items, CIF restriction in {2,3,5,10,blank} |
| Engine config | `validate_declarative_rules` (sion_planning_execution.py:40-67): unique stable keys, strategy supported, percent total 100, rows exist |
| Warnings/diagnostics | `waterfall_trace` per rule (matched ids, requested vs allocated, remaining qty/CIF, `NO_MATCH`), percentage `shortage_reason BALANCE_OR_CIF_CAP` (L1139-1146), `balance_cif_ignored_by_tolerance`, group preview change status NEW/CHANGE/NO_CHANGE/SHORTAGE/SKIPPED (`_group_preview` L1365, called L1705) |
| Dead | `plan_grouping.validate_group_plan_lines` / `validate_fresh_plan_lines` (legacy "mandatory gate") have no non-test caller in `apps/` (grep); the claim in their docstrings is stale |

## 9. Runs, actions, audit: what exists
| Model / store | Written by (production code) | Note |
|---|---|---|
| `SionPlanningProfile`, `SionPlanningAction`, `SionPlanningOutputMapping` (core.py:1691-1840) | `sion_legacy_importer.py`, `sion_planning_profile.py`, `allocation-strategy` endpoint (views L420-505) | Versioned (`version` + `is_active`). Actions feed `rule_outputs` and unit-value SPLIT configs; the profile is optional for rule execution. |
| `SionPlanningRun` (core.py:1842) | none found outside tests/migrations | Model is designed as an immutable run envelope (config snapshot, result summary, status incl. SHADOW) but no live planner creates it (UNVERIFIED for `sion_shadow_comparison.py`). |
| `LicenseReplanRequest` | signals, views, worker | the only real run history (per licence, with result JSON). |
| `ActivityLog` (core.py:832) | `SionPlanningRuleViewSet._audit` (RULE_CREATED/UPDATED/DEACTIVATED/ACTIVATED/REORDERED/TESTED, module `SION_PLANNING`); `PivotCategoryRuleViewSet._audit` (rule events with before/after condition); `ActivityLogMiddleware` (every authenticated API call: user, endpoint, status) | audit is best-effort (exceptions swallowed). No entry records which plan rows a run changed. |
| `AuditModel` | created/modified by/on on rules and plan rows | modified_on only; no history table. |

## 10. History that exists vs does not
Exists: rule change events in ActivityLog; replan request ledger with result JSON; profile/action/mapping `version` numbers; plan-line lifecycle flags (unused by replans); per-line provenance JSON explaining how each current line was derived; licence-level revision counters showing whether the plan is current.
Does NOT exist:
- Rule versions: edits overwrite in place (views/sion_planning_rule.py:331-367; "version history" removed in commit 0463cf3b); percentage/unit-value rows are deleted and recreated on every edit (L352-357); no snapshot of which rule text produced a plan.
- Plan versions: every replan and every manual save hard-deletes all prior rows; no previous plan, diff, or restore; `plan_id` is not stored.
- Run records: `SionPlanningRun` is unused; replan `result` JSON does not list per-line changes.
- Manual vs engine origin, who saved a manual plan (only `modified_by`), approval/draft state (OD-1), mapping history (OD-4).
- Pivot rule versions: `PivotCategoryRule` edits are audited in ActivityLog with before/after condition JSON only.

## 11. Contradictions with existing docs
| Doc | Claim | Code |
|---|---|---|
| `01-existing-system-audit.md:69` | `planning_source_revision` sits with the replan queue "on the licence" | correct (licence field); but the task framing of it as a plan field is wrong. |
| `CONFLICTING_RULES.md` | "Not verified" has no implementation | `services/sion/mapping_review.py` derives `NOT_VERIFIED` (read-only, unstored). |
| `CONFLICTING_RULES.md` conflict 2 | auto-link runs when unlinked | the automatic link is switched OFF globally (`RULE_AUTO_LINK=False`). |
| `canonical_planning_service.py` header | planned CIF always equals qty x unit price | true only for `build_canonical_plan`; the strategy writer stores capped CIF with full price. |
| `plan_lifecycle.py` docstring "without deleting history" | lifecycle is not used by replans, which hard-delete (plan_enforcement.py:262-273). |
