# Existing system audit - Audit A: licence-first planning flow

Scope: how a user today goes licence -> export items -> SION -> rules -> mapped import items -> planned/remaining quantities -> save, and whether planning, approval, allotment and utilization are separate stages. Method: index-guided code reading. The only execution was one read-only ORM count against the dev DB (no writes). No source edited, no tests run for this audit. Statements marked (read) are from code reading only. Builds on `01-existing-system-audit.md` (SION Planning Workbench section); claims there were re-checked where noted.

## A1. Licence planning section

### A1.1 Entry points (what the user can press today)

| # | Surface | Control | Backend call | Sync? |
|---|---|---|---|---|
| 1 | Licence Overview page (`pages/license-overview/LicenseOverviewPage.tsx` L117, tab content `LicenseOverviewContent.tsx` L18) | Auto Plan button; embedded `PlanningEditor` | `POST licenses/{id}/auto-plan/` | Yes, one atomic transaction |
| 2 | `PlanningEditor` (`components/planning/PlanningEditor.tsx`, 1267 lines) | Auto Plan; per-row Edit / Save / Cancel / Add split / Remove split / Delete | `auto-plan`; `POST license-item-plans/bulk-upsert/`; `DELETE license-item-plans/{id}/` | Yes |
| 3 | `LicensePlanningPanel` (dialog wrapper of the same editor), opened from Masters list, Item Pivot report, Allotment action page | same as 2 | same | Yes |
| 4 | Masters `LicensesTable.tsx` L1059 | Auto Plan row action | `auto-plan` | Yes |
| 5 | `/planning` workspace (`LicensePlanningWorkspace.tsx`, LICENSE_MANAGER) | Plan new / Plan all / per-licence plan | `sion-planning-rules/plan-sion/`, `plan-license/` (202, queued), `preview-sion/`, `preview-scoped/`, `save-scoped/` | Queued (except scoped save) |
| 6 | Signals (`license/signals.py`) | none (automatic) | marks licence replan source changed; worker `replan_license_task` | Async |
| 7 | CLI | `manage.py plan_norms` | `SionPlanningExecutionService.plan_sion` | Sync |
| 8 | `/sion/:tab` SION workspace (Planning tab) | link card to `/planning` (read) | none of its own | - |

The brief's controls map to reality as follows. "Plan all" = Auto Plan (licence) or Plan all (SION workspace). "Plan selected" does not exist at licence level: the closest is the per-row Save, which actually submits every row (see A1.5-3). "Edit qty" = inline row editor (3-way qty / unit price / CIF auto-calc, capped by group available qty). "Recalc" = Auto Plan or any signal-triggered replan; there is no "recalculate this row only". "Reset" does not exist: Cancel discards unsaved row edits; Delete removes a row's saved lines; the only way back to the engine plan is Auto Plan, which wipes manual edits. No "plan selected items" API exists.

### A1.2 Step-by-step trace (licence -> one plan)

1. Licence: `LicenseDetailsModel` with `export_license` rows (`LicenseExportItemModel`, each has `norm_class` = SION) and `import_license` rows (`LicenseImportItemsModel`, qty / available_quantity / cif / hs_code / description, M2M `items` to `ItemNameModel`).
2. Applicable SIONs: `SionPlanningRuleViewSet._resolve_sions_for_license` (views/sion_planning_rule.py L670) loads the licence, errors `NO_EXPORT_MANIFEST` if no export rows, returns unique export-norm ids. Read-only discovery of the SION/rules for a licence is exposed only indirectly: `license-item-plans/planning-norms/` (per SION, population of licences) and `sion-rules/explain/` (per hs/description line). There is NO licence-scoped endpoint returning {export items, SION, applicable rules, mapped import items, per-rule outcome} in one response.
3. Rules: `SionPlanningRule` rows of the SION, newest active version per `stable_key`, ordered by `priority`. Match is JSON expression over the import item (hs_code, description, item_key, qty, unit...), or, if the expression is empty, the import item's ItemName link. One source import item is owned by the first rule that allocates from it.
4. Mapped import items: the rule's `import_item` (STANDARD) or child rows (SPLIT_BY_UNIT_VALUE / SPLIT_BY_PERCENT) give the TARGET item names; the SOURCE is the licence import row. So "one licence -> many import items" is realised as: many source rows, each yielding one or several target-name lines.
5. Quantities: pools per licence = `max(sum(import qty) - actual used qty, 0)` floored to 3 dp, and CIF ceiling = `min(live balance with <500 treated as 0, SION export CIF - actual debits)`. `add_line` caps every line by remaining qty and CIF.
6. Persist: `CanonicalPlanningService.build_theoretical_strategy_plan` -> `save_plan_lines_for_license(delete_existing=True)`: takes a row lock on the licence, DELETES every `LicenseItemPlan` of the licence, inserts the new lines stamped with `baseline_used_quantity/cif_fc` and `planning_rule` + provenance. Result is one consolidated plan per licence (a set of `LicenseItemPlan` rows; there is no plan header entity).
7. Display: `fetchLicense` + `fetchItemPlans` feed `PlanningEditor`, which groups plan lines by import item ("Group"), with split sub-rows per target item name, statuses (planned / partial / completed / over), theoretical vs effective (reconciled) numbers from `operational_reconciliation` and `planning_usage_reconciliation`. The React code computes display totals (`totals` useMemo) and a client-side cap check on save; authoritative quantities are recomputed server side.

```mermaid
flowchart TD
  L["Licence"] --> E["export items -> SION(s)"]
  E --> R["SionPlanningRule (priority order, newest version)"]
  L --> I["import items (source rows)"]
  I --> M["rule expression / ItemName link match"]
  R --> M
  M --> W["licence-wide waterfall: qty pool + CIF ceiling"]
  W --> P["LicenseItemPlan rows (target item name, qty, price, CIF)"]
  P --> ED["PlanningEditor groups by import item"]
  ED -->|row Save| BU["bulk-upsert = full replace"]
  BU --> P
  AP["Auto Plan / replan worker"] -->|full replace| P
```

### A1.3 Stage separation: planning vs approval vs allotment vs utilization

| Stage | Where it lives | Evidence |
|---|---|---|
| Planning | `LicenseItemPlan` rows. `lifecycle_state` (migrations 0043/0044) is only ACTIVE/superseded-type housekeeping via `PlanLifecycleService` (transition "supersede"); flags `is_active`, `is_deleted`, `is_cancelled`. | `services/plan_lifecycle.py`; `models/core.py` L1294+ |
| Approval | NOT PRESENT for plans. A saved or generated plan row is immediately `is_active` and immediately usable as the allocation cap. `review_status = MANUAL_PLANNING_REQUIRED/READY` exists only in engine provenance (excess CIF) and reconciliation output, not as a persisted gate. | grep `review_status` in `canonical_planning_service.py` L436-478, `plan_utilization.py` L283 |
| Allotment | `AllotmentItems` (apps/allotment) stores allocations with `planning_target_item`, `planning_sion_key`, legacy nullable `plan_line` FK (SET_NULL; "retained only for a rolling migration, not allocation authority"). Allocation reads the current plan via `get_current_allocation_plan` (exactly one ACTIVE line for licence + import item + SION + target name; 0 -> NO_ACTIVE_PLAN, >1 -> AMBIGUOUS_ACTIVE_PLAN) and availability via `allocation_availability.py` = min(actual, plan remaining). | `plan_lifecycle.py`, `allotment/views_actions.py` L64-100 |
| Utilization | BOE rows (`RowDetails`) and allotments. `planning_usage_reconciliation.aggregate_license_usage` deducts actual use from the plan; `baseline_used_*` stamped at plan time so "used since plan" works. | `plan_enforcement.py` L236-300 |

Verdict on the brief's constraint "saving a plan must NOT create an allotment or consume licence entitlement": CONFIRMED for the save path. `save_plan_lines_for_license`, `build_canonical_plan`, `auto_plan` and `bulk_upsert` write only `LicenseItemPlan` (and replan queue rows); none creates `AllotmentItems` or edits import-item `available_quantity` (read). `LicenseItemPlanViewSet.create/update` are hard-disabled (403). Plan DELETE of a line that has allotment links supersedes instead of removing, but full-replace save deletes all rows and the FK goes NULL (allocation identity is carried by `planning_target_item` + `planning_sion_key`, not by the plan row).

Gaps in the separation:
- There is no approval stage: the brief's "plan -> approve -> allot" has nothing to hook onto; draft vs approved would need a new persisted state (owner decision, see OWNER_DECISIONS.md if created by the orchestrator; nothing invented here).
- Plans act as allocation CAPS the moment they exist, so "planning" is not inert: replanning changes what can be allotted. Conversely allotment/BOE changes enqueue replans (signals L177-197), so the plan is a living projection of utilization, not an independent stage.
- Because plan rows are replaced wholesale, any future approval state on a row would be destroyed by every replan unless approval is stored outside `LicenseItemPlan` or replan preserves approved rows.

### A1.4 Validation and business rules actually enforced (licence-level)

- Qty 3 dp floor (engine), CIF 2 dp half-up; Decimal only; strict decimal input parsing in `CanonicalPlanningService._strict_decimal`.
- Manual (`bulk-upsert`) path: licence exists, items belong to licence, item names exist, qty >= 0; qty per line capped to group capacity `live_allotted_qty + sum(available_quantity)` of the plan group; CIF opens at LIVE balance (floor 0; overdrawn = 0, DEF-007) and the constrained branch rounds unit price DOWN; zero-quantity lines are dropped (they would pin the allotment cap to 0).
- Engine path: rules validated by `validate_declarative_rules` before any data is touched; no rules -> `NO_ACTIVE_PLANNING_RULES`; percentage rows must total 100.
- Permissions: `LicensePermission` on item-plan, replan-status and rule views; retry POST manager-only; FE manager check `hasRole("LICENSE_MANAGER")` sets `canWrite` in the overview; `LicensePlanningPanel` hard-codes `canWrite={true}` (server still enforces). Company isolation code exists but every caller passes `company_id=None` (single-org decision).

### A1.5 Findings (ranked; new items are marked NEW)

1. CONFIRMED multi-SION wipe risk (read + DB count). `save_plan_lines_for_license(delete_existing=True)` deletes all plan rows of the LICENCE, and `auto_plan` loops `plan_sion(sion_id, license_ids=[id])` per SION, so for a licence with two SIONs the second call replaces the first SION's lines. Read-only DB check: of 2261 licences, 0 have more than one distinct export norm and 400 have no export rows, so this is LATENT in current data, but it directly blocks a "one licence -> many SIONs -> one consolidated plan" brief. `resolve_plan_sion` also returns AMBIGUOUS for multi-norm licences because `LicenseItemPlan` has no SION FK. Needs an owner/design decision (plan-per-SION scope column vs consolidated rebuild in one transaction); not invented here.
2. NEW/CONFIRMED manual edit is a full replace. `PlanningEditor.saveGroup` (L790-825) builds `lines` from ALL groups (`groups.flatMap`), not just the edited row, and posts them to `bulk-upsert` (force_replan). Saving one row therefore rewrites the whole licence plan as manual lines: `planning_rule_id` / provenance are lost (dev DB: 49 of 2255 plan rows have no rule, consistent with manual saves) and the row no longer reflects rule logic. The FE toast says "Saved - <item>" implying a row-level save.
3. Manual edits are not durable (01 finding 9, re-confirmed): the next import-item, allotment, BOE, item-name mapping or balance signal (signals.py L159-204, L336) marks the licence for replan and the worker does a full replace. No "locked/manual" marker exists.
4. NEW Rule changes and item-name-to-SION mapping changes do not trigger licence replans. Signals enqueue on import item, allotment, BOE, balance and `LicenseImportItemsModel.items` (import row -> item name) changes. The `ItemNameModel.norms` M2M handler (signals.py L93) is only an olive-oil validation guard, and `SionPlanningRule` save has no replan hook (user must press Plan). The owner decision "both mappings auto-replan" is therefore only half implemented today: import-row mapping yes, item-name-to-SION mapping no. Verify by test before relying (read, not run).
5. NEW No consolidated preview for a single licence before commit. `auto_plan` is synchronous and destructive with no dry-run; the only licence-level preview is `preview-scoped` (different engine, see finding 6) or `preview-sion` (SION-wide population). The brief's "one consolidated plan" review step has no licence-scoped read endpoint.
6. Four calculation paths (01 finding 2) stand: live waterfall; per-rule test; `ScopedSionPlanningService` (writes plans directly, no baseline stamps, bypasses canonical writer); manual canonical. Any licence-first view must call path (a)+canonical only.
7. `mode` NEW/ALL is cosmetic; `force` in `auto_plan` is validated then ignored (always forced); response `planning_state` is hard-coded "COMPLETED". (read)
8. Plan all in the workspace queues then immediately previews (01 finding 8); licence overview shows `ReplanStatus` polling (CURRENT / REPLAN_PENDING / REPLAN_RUNNING / REPLAN_FAILED), PlanningEditor itself does not.
9. FE `AutoPlanResponse` typing mismatch (01 finding 11): only `message` is read, harmless.

### A1.6 Coverage against the brief

Brief chain: one licence -> export items -> applicable rules -> many import items -> one consolidated plan.

Covered today:
- Licence -> export items -> SION: `_resolve_sions_for_license`, `LicenseExportItemModel.norm_class`.
- SION -> applicable rules (priority order, versions): `SionPlanningRule`, `/api/sion-rules/` (list) and `explain` (per line).
- Rules -> many import items (split strategies, percentage, unit value): live engine, with theoretical vs operational quantities in provenance.
- One consolidated persisted plan per licence (single-SION licences): `LicenseItemPlan` set, overview `PlanningEditor`, `planned-report` export.
- Stage safety: saving a plan does not create allotments or reduce entitlement.
- Async recalculation and status: replan queue, `replan-status`.

Gaps:
1. No licence-scoped aggregate read API (export items + SION + rules + mapped items + per-rule result) for a licence-first screen.
2. No licence-level dry-run/preview on the canonical engine; no "plan selected items"; no row-level recalc; no "reset to engine plan".
3. Manual edits replace whole plan, lose rule provenance, and are not durable against replans (findings 2, 3).
4. No approval state; plans are immediately caps (A1.3).
5. Multi-SION licences: wipe + ambiguous SION resolution (finding 1); needs owner decision.
6. Item-name-to-SION mapping and rule edits do not auto-replan (finding 4).
7. 400 of 2261 licences have no export rows and so `NO_EXPORT_MANIFEST`; the licence-first UI must handle them (read-only DB count).

## A2. Evidence

- `git branch --show-current` at start: feature/fix-to-production (status given by harness).
- Read-only ORM (manage.py shell, no writes): licences 2261, multi-norm 0, no-export 400; LicenseItemPlan 2255 rows across 1176 licences, 49 without planning_rule.
- No tests were executed in this audit; the test pass recorded in `01-existing-system-audit.md` section 14 (86 passed) is from an earlier run.
