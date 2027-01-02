# 03 Downstream dependency map: who reads the persisted plan, who re-derives it

Read-only audit, branch `feature/fix-to-production`, 2027-01-02. No source changed, no tests run, no DB read.
Paths are under `backend/apps/` unless marked `FE:` (= `frontend/src/`). Evidence is `file:line` from the working tree
(which has uncommitted edits to `item_pivot_report.py`, `pivot_rule_engine.py`, `pivot_column_preview.py`; line numbers may shift).
Marks: **V** verified in code, **U** unverified / inferred.

## 0. Headline

The persisted plan is `LicenseItemPlan` (`license/models/core.py:1294`). Every module below reads its rows
(filter `is_active, not is_deleted, not is_cancelled`), but only the **Item Report list** and **Licence import-item serializer**
use it as a pure read. The **Item Pivot** reads the rows and then re-derives item identity (`classify_product`), usage
attribution (BOE/allotment text matching), split reallocation and balance. **Allotment** reads the rows for caps but
re-derives group membership (`plan_group_key`) and counts a different usage set. **BOE** never reads plan rows: it validates
its target against `SionPlanningRule` directly. No consumer checks plan staleness before reading (section 9).

Reading rule used in the tables: "classifies itself" = decides which product/item an import line is without using
`LicenseItemPlan.item_name_id`.

## 1. Item Pivot (JSON + Excel)

| Aspect | Finding |
|---|---|
| Entry | `views/item_pivot_report.py:581` `get` -> `generate_report` (L641) -> `ItemPivotService.build` (L794, `return` ends the method). **V** |
| Dead code | L796 to about L1840 of `generate_report`/`_build_license_row` (legacy per-item path, its own plan reading at L819-905, L1511-1590) is unreachable after the L794 return; Excel (`export_to_excel_streaming` L1847, L1872) also calls `generate_report`, so JSON and Excel share one engine. **V** |
| Plan read | `services/item_pivot_service.py:200-209`: `LicenseItemPlan` active rows for the licences, ordered by `planning_rule_priority`. Uses `planned_quantity`, `planned_cif_fc`, `item_name`, `allocation_provenance` (keys `strategy`, `source_item_ids`, `theoretical_target_qty`, `percentage_base_qty`, `actual_target_*`, `audit_remaining_quantity`, `item_cif_cap`). **V** |
| Classifies itself | YES. Cell/column identity is `classify_product(hsn, description, norm)` (`item_pivot_service.py:462`, unplanned items L640, L728, C969 summary L990), mapped through `_display_category`. It is the **PivotCategoryRule** vocabulary (`services/product_classification.py`, `pivot_rule_engine.py`), separate from the planner's `SionPlanningRule` expressions. The plan's own `item_name` only wins for split (percent) members (L480-481). **V** |
| Re-evaluates planning rules | YES. `_rule_matches` (L185, used L373) runs `SionPlanningRule.expression` via `sion_rule_engine.evaluate_expression` to invent zero-qty split cells for source rows with no plan row (L365-392). Also fabricates unsaved `LicenseItemPlan(...)` objects with negative ids (L349-361, L376-388). **V** |
| Usage attribution | Own code. `get_item_usage_for_items` (L214) then a private `mapped_usage` map (L217-235) keyed on `planning_target_item_id` only, ignoring `planning_mapping_status`. Then text inference `infer_target_from_text` for unmapped BOE/allotment rows (L391-413). `planning_usage_reconciliation.aggregate_license_usage` (L81-125) does the same job but DOES honour `planning_mapping_status` (INVALID_PERSISTED_TARGET etc.). Two implementations. **V** |
| Own reallocation | Own live excess reallocation between split members (L421-448, `allow_excess_reallocation`), parallel to `planning_usage_reconciliation.reconcile_split_allocation` (L31). **V** |
| Own arithmetic | `adjusted_total_qty = target + own_excess - excess_other` (L527-533); `balance_qty` (L534-537); whole-source usage fallback when a non-percent line has no mapped usage (L522-526, matches OD-8 "falls back to whole-source usage"); D1 proportional share of untargeted allotments via `plan_views._unlinked_shares` (L210-212, L512-518). Rounding: `ROUND_HALF_UP` only in unit price (L48) and 0.001 quantise in fabricated cells. **V** |
| Tolerance | `PLANNING_STATUS_QTY_TOLERANCE = 10` (`planning_tolerances.py:16`) used by `item_pivot_item_summary.py:11,31,149`. Planner uses 200/500 (L9-10), reconciliation 100 (L11). Documented as conflict C6 in that file. **V** |
| Summary sheet | `item_pivot_item_summary.py` `project_item_summary` (L47) aggregates the cells; only re-sums, no classification. The Excel "Planning Splits" sheet reads `planning_split_rows.rows_for_splits` (`views/item_pivot_report.py:433-447`). **V** for the aggregation, **U** for every branch of the sheet builders. |
| Frontend | `FE: pages/reports/ItemPivotReport.tsx` displays backend cells. Recomputes only labels/unit price for display: `itemSummaryDisplayRows`, `summaryUnitPrice(row.planned_cif, row.balance_qty)` (L232-246) and CATEGORY (item) label composition. **V** (grep of L221-330); remaining 1600 lines **U**. |
| Stale detection | Response cache key `view:item_pivot:{PIVOT_BUILDER_VERSION="6"}:{registry_version()}:{sha256(query)}`, 300 s (`item_pivot_report.py:623`, L2331). `registry_version` (`a3627_classifier.py:101`) hashes four classifier source files plus `pivot_rule_engine.rules_fingerprint()` (L234). Invalidated by `view:item_pivot*` cache signals (`core/cache_signals.py:82,105,120,277`). It does **not** read `planning_source_revision`/`planning_applied_revision`, so a licence with a pending replan renders its old plan and the report shows no warning. **V** |

Disagreement risks (pivot):
1. Same import line has two names: plan `item_name` (Allotment, Item Report, Overview) vs `classify_product` category (pivot column). Editing a `PivotCategoryRule` changes pivot columns instantly but no plan row (only a rule **reorder** calls `mark_license_replan_source_changed`, `views/pivot_category_rule.py:154-196`). **V**
2. Pivot shows a zero-plan cell from a live rule match while Overview/Item Report show no plan line for it. **V**
3. Pivot usage for a split member can differ from Overview/`license.py:440-470` because of the `planning_mapping_status` difference above. **V**
4. Pivot code comment says "do not infer from descriptions here" (L486-488) but text inference runs a few lines earlier (L391-413). Comment is stale. **V**

## 2. Item Report list

| Aspect | Finding |
|---|---|
| Entry | `license/views/item_report.py` (783 lines) `generate_report`; FE consumes JSON and the Excel export in the same file. **V** |
| Plan read | Pure read: `LicenseItemPlan` active rows per licence (`item_report.py:335-363`), summed per `import_item_id` into `planned_quantity`, `planned_cif`; splits via `plan_reporting.plan_map_for_import_items` (`plan_reporting.py:13-60`). `plan_source` is `'manual'` if any plan row exists else `''` (L366-376). **V** |
| Classifies itself | NO classification. Item names shown are the import item's own M2M `items` tags (L383, `item_names`), not the plan's `item_name`. **V** |
| Own caps/rounding | Available quantity and value come from `ItemBalanceCalculator`/`LicenseBalanceCalculator` (L303-308). Floats, no quantise; unit price `cif_fc/quantity` (L398-406). **V** |
| Grouping | Adds `plan_group_key(item)` (`plan_grouping.py:73`); Excel merges rows by it (L562+). JSON stays one row per raw import item. A plan saved on the group's representative row shows on that row only. **V** (mechanism), **U** (user-visible gap) |
| Stale detection | None. **V** |

Risks: (a) grouped serial rows show plan qty 0 on non-representative rows (JSON) but merged plan in Excel; (b) "Item name" column can differ from pivot column and from Allotment planned item name; (c) `planned_report.py:114` is a second plan-rooted list with its own query. **V**

## 3. Allotment (caps, enforcement, available-licences plan mode)

| Aspect | Finding |
|---|---|
| Cap engine | `license/services/plan_enforcement.py:98` `plan_line_status_for`: original = `planned_quantity`/`planned_cif_fc`; used = `AllotmentItems` with `_ALLOTTED_FILTER` (`allotment.bill_of_entry IS NULL`, `type="AT"`, L25-28), `item_id in group_ids_of(import_item)`, `planning_target_item_id == plan.item_name_id`, `allocation_basis="PLAN"`. Stored `remaining_*` columns deliberately not used (docstring L99-108). **V** |
| Display adds | `sion/plan_views.py:91-110` `status_with_unlinked` adds D1/D2 shares of untargeted allotments (`_unlinked_shares` L29-88) for display and for the allocate check (`views_actions.py:1374`). **V** |
| Group identity | Re-derived: `plan_grouping.plan_group_key` = normalised HSN + description (`plan_grouping.py:73`, rules in its docstring), used in `group_ids_of`, `plan_enforcement`, `views_actions.py:954-1040`, `plan_views.py:53`. The pivot instead uses `allocation_provenance.source_item_ids` (`item_pivot_service.py:367-369`). Two membership definitions. **V** |
| Plan-mode list | `views_actions.py:743-1060` `_available_licenses_plan_mode`: one row per plan line; remaining = ledger residual; rows expanded to every source row of the group; fields aliased (`available_quantity = remaining`, L1040-1060). **V** |
| Write path | `views_actions.py:1320-1400`: locks plan rows for (licence, target item, group member), requires exactly one, rejects mismatch, checks qty and CIF against `status_with_unlinked_for`. `plan_line_id` from the client is ignored (L1334-1337). **V** |
| Target lookup | `_active_target_plan_lines` (L135-180) resolves SION per plan with its own query and fails closed (AMBIGUOUS/NO_ACTIVE_PLAN); parallel to `plan_lifecycle.resolve_plan_sion` (`plan_lifecycle.py:25`). **V** |
| Classifies itself | No classification. Uses `plan_group_key` only. **V** |
| Serializers | `allotment/serializers.py:148-165` `planning_options` reuses `license/serializers/license.py:91-108` `PlanningOptionSerializer`, which exposes the **stored** `remaining_quantity`/`remaining_cif_fc` columns the model marks as non-authoritative (`models/core.py:1348-1361`). **V** |
| Stale detection | None. The write path says it "resolves the freshly rebuilt canonical projection" (L1333) but never compares revisions. A plan saved before a BOE/rule change still caps allotments. **V** |

Risks: (1) **BOE debits are not in the cap**: `_ALLOTTED_FILTER` excludes allotments linked to a BOE and only `allocation_basis="PLAN"` rows count, while the pivot subtracts mapped BOE qty and all allotments (L523-537). A plan line can show remaining in Allotment and 0 in the pivot. **V** (filters), **U** (operational frequency). (2) Different group membership (see above). (3) `planning_options` stored remaining can drift from the ledger residual shown in the plan-mode list. (4) Plan-mode remaining is not capped at licence balance or source availability in this function; whether a later check applies it is **U** (memory decision D-A says item availability is capped at licence balance).

## 4. Licence Overview (FE + plan endpoints)

| Aspect | Finding |
|---|---|
| Plan tab | `FE: pages/sion/sionPlanApi.ts:44-47` calls `GET licenses/<id>/plan-overview/` and `license-item-plans/views/`. `FE: pages/masters/tables/LicensesTable.tsx` embeds the Planning tab and `ReplanStatus`. **V** |
| `plan-overview` | `services/sion/licence_plan_overview.py:54` `build_overview`. Reads saved `LicenseItemPlan` (L74) AND runs the planner (`_engine` L46-51, `plan_sion(..., persist=False)`) on every GET, then sets `engine_vs_saved` = SAME/DIFFERENT/NOT_SAVED (L121-137). Classifies import lines with `mapping_review.classify_import_item` (L117). So this is the only consumer that re-runs the engine, deliberately, as a stale-plan comparator. Compares on (target item, qty, cif) only. **V** |
| `plan-views` | `sion/plan_views.py:133` `plan_views`: groups persisted rows only; allotted/remaining from the ledger (`_add` L112-120). Docstring says "Decimal sums of persisted columns". **V** |
| Licence detail | `views/license.py:420-470` builds `plan_utilization` (`plan_utilization.plan_utilization_rows`), `planning_balance_cif` (tolerance 500), `aggregate_license_usage` and `reconcile_license_plans` (`planning_usage_reconciliation.py:251`) for "effective" values. This is a third reconciliation path next to the pivot's and the planner's. **V** |
| Header cards | `license_overview_summary.py:153-172` sums `planned_cif_fc` of active rows directly; explicitly avoids `plan_utilization_rows`. **V** |
| Stale detection | Present here only: `LicenseDetailsSerializer.planning_state` (`serializers/license.py:990-1013`), `LicenseReplanStatusView` (`views/replan_status.py:11-26`), FE `ReplanStatus.tsx` (renders nothing when CURRENT). **V** |

Risks: rounding differs (`q2/q3` ROUND_HALF_UP in overview vs floats in Item Report vs Decimal strings in pivot); three reconciliation code paths; tolerance 500/100/10 differ per surface.

## 5. Licence import-item serializers

| Aspect | Finding |
|---|---|
| `planned_quantity` | `serializers/license.py:334-348`: `plan_map_for_import_items` total (same query as Item Report). Pure read. **V** |
| `planning_options` | `serializers/license.py:438-451` over `obj.utilization_plans` (prefetch), **no active/deleted/cancelled filter** unless the view's prefetch queryset adds one (`allotment/serializers.py:21`, `allotment/views.py:235` use unfiltered `LicenseItemPlan.objects.select_related`). Superseded/cancelled rows can be listed. **V** (no filter in serializer), **U** (whether every caller prefetch filters) |
| `is_manually_planned` | `serializers/license.py:982-989` true when any plan row exists. Item Report `plan_source` uses a similar test (L366). Not shared. **V** |
| Classifies itself | No. Auto-link of M2M items is the separate `item_matcher` path (see `DUPLICATE_LOGIC.md` rows 1-3). |

## 6. BOE reconciliation

| Aspect | Finding |
|---|---|
| Target | `bill_of_entry/models.py:186-187` `planning_target_item` (ItemName FK), `planning_mapping_status`. Not a plan-line FK. **V** |
| Validation | `bill_of_entry/serializers.py:56-78` `assert_boe_target_legitimate` -> `planning_actual_target_mapping.resolve_targets_for_source` (L23-67): re-evaluates active `SionPlanningRule` expressions against the source row (`evaluate_expression`, L52) and collects rule target item ids. Never reads `LicenseItemPlan`. A target is legal if a rule lists it, even if no plan line exists. **V** |
| Auto map | `apply_deterministic_target_mapping` (L70): exactly-one target -> MAPPED_DETERMINISTIC; else UNMAPPED_*. **V** |
| Text inference | `infer_target_from_text` (L123) name tokens (PKO/PALM KERNEL/CRUDE, OLIVE, CHEESE...). Used by `aggregate_license_usage` (`planning_usage_reconciliation.py:102-125`), the pivot (L391-413) and `item_pivot_report.debits` (L2376-2400). **V** |
| Reconciliation | `planning_usage_reconciliation.py`: presentation-only; `aggregate_license_usage` (L81), `reconcile_split_allocation` (L31), `reconcile_license_plans` (L251), tolerance 100 (L316, L239) and CIF ceiling (L403). Callers: `views/license.py:440-451`, `serializers/incentive.py:260-265`, `planning_operational_snapshot.py`, `sion_planning_execution.py:422,1613`. Item Pivot no longer calls it (dead path L883). **V** |
| Stale detection | BOE save/delete enqueues replan (`signals.py:189-230`); BOE target change has its own signal (L200-227). No read-time check. **V** |

Risk: BOE target legality follows rules, plan follows rules at plan time; after a rule edit without a replan, a BOE can be mapped to a target that no plan line carries (pivot shows zero-plan cell, Allotment shows no line). **U** (needs a data example).

## 7. Other consumers of planned quantities

| Module | Read style |
|---|---|
| `services/plan_utilization.py` (`plan_utilization_rows`, used by licence detail and PDFs) | Groups by `plan_group_key`, uses `plan_status_for` and tolerance; own rounding. Own docstring says it is the "single place" (L1-12). **V** |
| `services/license_plan_presentation.py` | Docstring claims to consolidate `plan_enforcement`, `plan_utilization`, `plan_reporting`, but its dataclass comments still describe stored `remaining_*` (L79-82). Callers **U**. |
| `services/plan_reporting.py` | Shared map for Item Report, serializers, exports. Pure read. **V** |
| `services/exporters/license_balance_excel.py:1409-1445` | Own `LicenseItemPlan` values query, sums by import item; split sub-rows through `planning_split_rows.py:83` which picks `remaining_quantity` if present else `planned_quantity`. **V** |
| `views/planned_report.py:114` | Plan-rooted list; uses plan `item_name`. **V** |
| `services/norm_plan.py` | Pre-fills manual plan from E1/E5/E126/E132 waterfalls with its own classification (`norm_plan.py:10-17`). Write-side helper; **U** whether still called. |
| `serializers/incentive.py:77-265` | `LicenseItemPlanSerializer` plus reconciliation overlay for the plan editor. **V** |
| `tasks.py:160-270` | Replan worker; only writer path into `LicenseItemPlan` besides manual save (`plan_enforcement.save_plan_lines_for_license` L226). **V** |
| Management commands (`reconcile_item_pivot`, `audit_license_item_plan_lifecycle`, `audit_restricted_olive_oil`) | Audit scripts; not user-facing. **U** |

## 8. Recompute points (where a plan-derived number is recomputed outside the planner)

| # | Where | What is recomputed |
|---|---|---|
| R1 | `item_pivot_service.py:462,640,728,990` | product category by `classify_product` (PivotCategoryRule) |
| R2 | `item_pivot_service.py:365-392` | zero-qty split cells from live `SionPlanningRule` match |
| R3 | `item_pivot_service.py:217-235,391-413` | usage per target from BOE/allotment + text |
| R4 | `item_pivot_service.py:421-448` | live excess reallocation between split members |
| R5 | `item_pivot_service.py:520-537` | adjusted total and balance; whole-source fallback |
| R6 | `planning_usage_reconciliation.py:81-125,251` | usage + reconciliation (Licence detail, editor overlay) |
| R7 | `sion/plan_views.py:29-88` | D1/D2 shares of untargeted allotments (shared by pivot, allotment, overview; the one true shared helper) |
| R8 | `plan_grouping.plan_group_key` | product group membership (Allotment, Item Report Excel, plan_utilization) |
| R9 | `planning_actual_target_mapping.resolve_targets_for_source` | legal targets from rules (BOE save, usage mapping) |
| R10 | `licence_plan_overview.py:46-137` | full planner run per GET (`engine_vs_saved`) |
| R11 | `item_report.py:398-406`, FE `ItemPivotReport.tsx:243` | unit price from different bases |
| R12 | `planning_tolerances.py` | tolerances 200 / 500 / 100 / 10 in four places |

Existing-doc check: OD-8 (stage filter, whole-source fallback) **confirmed** at R5. `DATABASE_DEPENDENCY_MAP.md` says
`LicenseItemPlan` has `planning_rule_version`; the model has only `planning_rule` and `planning_rule_priority`
(`models/core.py:1294-1400`, grep `rule_version` finds nothing in `license/models`). **Doc is wrong or the field is not on this branch.**

## 9. Stale-plan handling (what exists)

| Mechanism | Where | Consumed by |
|---|---|---|
| `LicenseDetailsModel.planning_source_revision` (bumped by source-change signals, `replan_requests.py:93`) vs `planning_applied_revision` (set by worker, `tasks.py:211,273`) | `models/core.py:100-101` | licence serializer `planning_state` (L990-1013), replan-status view, FE `ReplanStatus` only |
| `LicenseReplanRequest` (PENDING/QUEUED/RUNNING/RETRY_PENDING/FAILED/SUCCEEDED/SUPERSEDED), coalesced per licence, unique active | `models/core.py:1221`, `replan_requests.py`, `tasks.py:160-300` | worker, status view |
| Triggers | `signals.py:115-230` (licence, import item, allotment item, BOE row, BOE target, item-name M2M), `pivot_category_rule.py:154-196` (rule reorder) | producers |
| Not triggers | edit of `SionPlanningRule`/percentage/unit-value rows: no `post_save` hook in `signals.py` (grep); only the explicit "Plan SION" action queues (`sion_planning_rule.py:581-602`). Edit of `PivotCategoryRule` other than reorder: none (it does not change plan rows) | |
| Pivot cache key | `PIVOT_BUILDER_VERSION` + `registry_version()` + `rules_fingerprint()` | pivot response only; invalidates on classification change, not on plan staleness |
| `engine_vs_saved` | `licence_plan_overview.py:121-137` | Overview plan tab only |

Gap: Item Pivot, Item Report, Allotment and BOE never check `planning_applied_revision == planning_source_revision`. **V**

## 10. What must change to make the persisted plan the single source (smallest first)

1. **Expose staleness everywhere (tiny, additive).** Add a cheap `plan_state` (`source_revision == applied_revision`) to Item Pivot cells/licence rows and Item Report rows, and include the licence-level revision pair in the pivot cache key. Files: `item_pivot_report.py:623`, `item_pivot_service.py`, `item_report.py`. No behaviour change.
2. **Fix the two stored-column leaks.** `PlanningOptionSerializer` (`serializers/license.py:91`) and `planning_split_rows.py:83` should use ledger residual (`status_with_unlinked`) or omit `remaining_*`; add the active filter to `get_planning_options` (L449). Small, additive.
3. **Hook rule edits to replan.** Add `post_save/post_delete` for `SionPlanningRule` + its rows calling `mark_license_replan_source_changed` for affected SION licences (batched), so section 9's "not triggers" row closes.
4. **Count BOE debits in the plan-line cap, or document the split.** Make `plan_line_status_for` and the pivot share one "used" definition (decide with the owner; `_ALLOTTED_FILTER` excludes BOE-linked allotments). Needs an owner decision; add a parity test like `allotment/tests/test_e2e_allotment_to_item_report.py:101` `_assert_modules_agree`.
5. **One usage aggregator.** Make the pivot call `aggregate_license_usage` (or a shared batched variant) instead of R3, so `planning_mapping_status` is honoured once. Medium; test with split E126/E132 licences.
6. **One reconciliation.** Move the pivot's R4/R5 into `planning_usage_reconciliation.reconcile_split_allocation` and call it from both (OD-8 territory; needs the owner's uncommitted `item_pivot_service.py` edits committed first).
7. **One group identity.** Persist the group (`source_item_ids` is already in `allocation_provenance`) and have Allotment/Item Report read it instead of recomputing `plan_group_key`; keep `plan_group_key` only as the planner's writer.
8. **Pivot identity from plan.** Column identity = plan `item_name` (plus a stored display category written at plan time), dropping R1/R2. Largest change; overlaps the in-progress `PivotColumnsTab`/`test_planning_drives_pivot_columns.py` (untracked, not reviewed, **U**). Needs owner sign-off on pivot rule semantics.
9. **Single tolerance regime** (C6) and one rounding helper (`q2/q3` from `licence_plan_overview.py:19-24`) for all surfaces; owner decision pending.
10. **Delete dead code** in `generate_report` after L794 and the stale comment at `item_pivot_service.py:486-488`; drop `license_plan_presentation.py` if no caller (**U**).

Not checked: runtime data; `license_plan_presentation` and `norm_plan` callers; the remaining ~1600 lines of `ItemPivotReport.tsx`; `reports/` exporters beyond those listed; Celery beat schedule for `dispatch_replan_requests` recovery.
