# API dependency map - licence-first planning flow

All routes under `/api/`. Permission classes from code (read). Frontend callers from grep of `frontend/src`. Backend impl: `backend/apps/license`.

| API | Method | View / service | Reads | Writes | Frontend caller | Notes |
|---|---|---|---|---|---|---|
| `licenses/{id}/` (+ detail serializer) | GET | `LicenseDetailsViewSet`, `serializers/license.py` (`planning_options`, `operational_reconciliation`, `get_planning_state`, `get_planning_revision`) | licence, export/import items, plans | - | `fetchLicense` in PlanningEditor | source of import-item qty, available qty, per-item plan options |
| `license-item-plans/?license=` | GET | `LicenseItemPlanViewSet` (`views/item_plan.py`), `LicenseItemPlanSerializer` | plans (active, not deleted/cancelled) | - | `fetchItemPlans` | LicensePermission |
| `license-item-plans/bulk-upsert/` | POST | `bulk_upsert` -> `CanonicalPlanningService.build_canonical_plan(force_replan=True)` -> `save_plan_lines_for_license` | licence (row lock), import items, live balance | DELETE all plan rows of licence, INSERT new | PlanningEditor `saveGroup` | full replace; no rule provenance |
| `license-item-plans/{id}/` | DELETE | `destroy` | AllotmentItems.plan_line | hard delete, or supersede via `PlanLifecycleService` if allotment-linked | PlanningEditor `deleteGroup` | POST/PATCH/PUT return 403 |
| `license-item-plans/planning-norms/` | GET | `planning_norms` -> `planning_sion_snapshot` / `applicable_planning_sions` | rules, plan utilization rows | - | planning pages (read) | status FEASIBLE/SHORT/CONFLICT/UNPLANNED/PARTIALLY_PLANNED |
| `licenses/{id}/auto-plan/` | POST | `LicenseDetailsViewSet.auto_plan` -> `_resolve_sions_for_license` -> `SionRulePlanningService.plan_sion` -> `SionPlanningExecutionService.plan_sion` -> `CanonicalPlanningService.build_theoretical_strategy_plan` -> `save_plan_lines_for_license` | rules, import/export items, live balance, BOE + allotment usage | DELETE + INSERT `LicenseItemPlan` | PlanningEditor, LicenseOverviewPage, LicensesTable | sync, atomic, per-SION loop (multi-SION wipe risk) |
| `licenses/{id}/replan-status/` | GET, POST | `LicenseReplanStatusView` | `LicenseReplanRequest`, licence revisions | POST queues a request (manager only) | `ReplanStatus.tsx` | CURRENT / REPLAN_PENDING / REPLAN_RUNNING / REPLAN_FAILED |
| `sion-planning-rules/` (+`{id}`) | CRUD | `SionPlanningRuleViewSet` | rules + child rows | version-append, ActivityLog `SION_PLANNING` | `/planning` workspace | edit drops `cif_restriction_percentage` (01 finding 1) |
| `sion-planning-rules/plan-sion/` | POST | queues `LicenseReplanRequest` per licence, `replan_sion_batch.delay` on commit | - | replan requests | workspace Plan new/all | 202 |
| `sion-planning-rules/plan-license/` | POST | `request_license_replan` | licence | replan request | `planLicense()` | 202, worker resolves SIONs |
| `sion-planning-rules/preview-sion/` | POST | `plan_sion(persist=False)` | as engine | none | workspace | SION-wide population |
| `sion-planning-rules/preview-scoped/`, `save-scoped/` | POST | `ScopedSionPlanningService` | percentage rows, live balance | save: direct plan delete/create | workspace with `license_number`+`sion` | separate engine; no baseline stamps |
| `sion-planning-rules/{id}/test/` | POST | `SionRulePlanningService.preview` | rule, items | none | workspace Test | per-rule, not waterfall |
| `sion-planning-rules/reorder/`, `import-items/`, `{id}/allocation-strategy/` | POST/GET/PATCH | see 01 | | priorities / SionPlanningAction | workspace | allocation-strategy deprecated |
| `sion-rules/`, `sion-rules/explain/` | GET, POST | `rule_catalog` (`services/sion/rule_catalog.py`) | planning + pivot rules | none | `sionRuleApi.ts`, `/sion/:tab` | read side; explain gives planning match, pivot category, split preview |
| `planned-report/`, `reports/planned-report/` | GET | `PlannedReportView(Set)` | plans + live balance | none | report pages | only planning export; ReportPermission |
| Allotment read of plans | internal | `allotment/views_actions.py`, `allocation_availability.py`, `plan_lifecycle.get_current_allocation_plan` | `LicenseItemPlan` | none | allotment action page | plan = cap; needs exactly one ACTIVE line per licence+item+SION+target |

## Internal dependency chain (backend)

```mermaid
flowchart LR
  FE1["PlanningEditor / Overview / Masters"] --> AP["licenses/id/auto-plan"]
  FE1 --> BU["license-item-plans/bulk-upsert"]
  FE2["/planning workspace"] --> PS["plan-sion / plan-license / preview-*"]
  SIG["signals: import item, allotment, BOE, balance, item-name mapping"] --> RQ["LicenseReplanRequest"]
  PS --> RQ
  RQ --> TSK["tasks.replan_license_task"]
  AP --> SRP["SionRulePlanningService.plan_sion"]
  TSK --> SRP
  SRP --> SPE["SionPlanningExecutionService"]
  SPE --> CPS["CanonicalPlanningService"]
  BU --> CPS
  CPS --> SAVE["plan_enforcement.save_plan_lines_for_license"]
  SAVE --> LIP[("LicenseItemPlan")]
  LIP --> ALLOT["allotment availability (plan = cap)"]
  LIP --> PIV["item_pivot_service / planned report / overview summary"]
  BOE[("RowDetails / AllotmentItems")] --> REC["planning_usage_reconciliation"]
  REC --> SPE
  REC --> PIV
```

## Blast radius notes
- Changing `save_plan_lines_for_license` affects auto-plan, worker replans, bulk-upsert, `plan_norms` CLI and canonical tests (`test_canonical_planning.py`, `test_item_plan_bulk_upsert.py`, `test_replan_requests.py`).
- Any new licence-scoped read endpoint should call `SionPlanningExecutionService.plan_sion(persist=False)` / `planning_sion_snapshot` and `rule_catalog`, not `ScopedSionPlanningService` or `SionRulePlanningService.preview`.
- `LicenseItemPlan` consumers: allotment (cap), item pivot, planned report, overview summary, license balance Excel; a schema change (for example a SION or approval column) touches all of them.
