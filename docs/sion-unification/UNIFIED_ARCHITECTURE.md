# Unified architecture: licence-first SION planning (2027-01-01)

Branch `feature/fix-to-production`. Inputs: docs 01-08 and the audits EXISTING_SYSTEM_AUDIT, DUPLICATE_LOGIC, CONFLICTING_RULES, PIVOT_RULE_INVENTORY, SION_RULE_INVENTORY, API_DEPENDENCY_MAP, DATABASE_DEPENDENCY_MAP. Nothing here was executed; it is a design from code reading and the audits. The brief itself was not in my input, see IMPLEMENTATION_TRACKER.md "Checklist basis".

## 1. Principle
The licence-first workflow needs no new engine. Every calculation already has an owner. The work is a read model that presents what exists in licence order, plus a few tests. Any write goes through the existing endpoints.

| Concern | Single owner (already exists) | New code may |
|---|---|---|
| Rule match / waterfall / pools | `SionPlanningExecutionService.plan_sion(persist=False)`, `CanonicalPlanningService` | call, never reimplement |
| Rule listing, explain, split preview | `services/sion/rule_catalog.py` | call |
| Condition evaluation | `services/sion/condition_tree.py` | call |
| Persist plan | `plan_enforcement.save_plan_lines_for_license` via `auto-plan` / `bulk-upsert` | call only through existing endpoints |
| Actual usage | `planning_usage_reconciliation`, `plan_utilization` | read |
| Target mapping of usage | `planning_actual_target_mapping` | read |
| Import item to ItemName link | `utils/item_matcher` + M2M `LicenseImportItemsModel.items` | read and classify |
| Item identity | `ItemNameModel.normalized_name` | read |

## 2. Target flow

```mermaid
flowchart TD
  L["Licence"] --> EX["Export items (norm_class = SION)"]
  EX --> S["SION(s)"]
  S --> R["Rules (rule_catalog, newest active version, priority)"]
  L --> IM["Import items (source rows)"]
  IM --> MAP["Mapping status (derived, read-only): MAPPED / MULTI_MATCH / UNMAPPED / NOT_VERIFIED"]
  R --> DRY["Dry run: plan_sion(persist=False)"]
  MAP --> DRY
  DRY --> OV["GET licence plan overview (NEW, read-only)"]
  PLANS[("LicenseItemPlan")] --> OV
  OV --> TAB["SION Planning tab (NEW UI)"]
  TAB -->|Auto plan| AP["existing POST licenses/id/auto-plan"]
  AP --> PLANS
  PLANS --> VIEWS["GET plan-views: by licence / export item / import item / rule / summary (NEW, read-only)"]
  VIEWS --> TAB
```

Stage separation is unchanged and is not touched by any package:

```mermaid
flowchart LR
  P["Planning: LicenseItemPlan"] -->|cap| A["Allotment: AllotmentItems"]
  A --> U["Utilization: BOE RowDetails"]
  U -->|signals| RP["Replan request"] --> P
```
No approval stage exists (OD-1). The new endpoints and UI label plan rows "Planned" only and never present them as approved.

## 3. New components (additive, no migration, no model change)

### 3.1 Licence plan overview API
`GET /api/licenses/{id}/plan-overview/` (read roles allowed, like `sion-rules/explain/`).
Response, Decimals as strings, qty 3dp:
```json
{"license": {"id": 1, "license_number": "..."},
 "sions": [{"norm": "E132", "export_items": [{"id": 1, "description": "...", "cif_fc": "0.00"}],
            "rules": [{"rule_id": 58, "name": "VEG OIL", "priority": 5, "strategy": "SPLIT_BY_PERCENT", "outcome": "MATCHED|SHADOWED|NO_MATCH", "shadowed_by": null}],
            "import_items": [{"id": 1, "hs_code": "...", "description": "...", "quantity": "0.000", "available_quantity": "0.000",
                              "mapping": {"status": "MAPPED|MULTI_MATCH|UNMAPPED|NOT_VERIFIED", "items": [{"id": 1, "name": "..."}], "reason": "..."},
                              "engine_plan": [{"target_item": "...", "quantity": "0.000", "cif": "0.00", "rule_id": 58}],
                              "saved_plan": [{"plan_id": 1, "target_item": "...", "quantity": "0.000", "cif": "0.00", "stage": "PLANNED"}]}],
            "engine_vs_saved": "SAME|DIFFERENT|NOT_SAVED"}],
 "warnings": ["NO_EXPORT_MANIFEST", "MULTI_SION"]}
```
Composition: export rows from the licence; SION list as `_resolve_sions_for_license` does; rules from `rule_catalog.list_rules`; engine plan and per-rule outcome from `plan_sion(persist=False)` (the same call as preview-sion, run per licence); saved plan rows read from `LicenseItemPlan`; mapping status by a small read-only classifier over the M2M and HSN/SION presence. No quantity is computed in the view or in React.
Errors: 404 unknown licence; `NO_EXPORT_MANIFEST` and `MULTI_SION` are returned as warnings with a 200, not 4xx, so the page can render (multi-SION is never written, see OD-2).

### 3.2 Mapping review (read-only)
Included in the overview and also as `GET /api/licenses/{id}/mapping-review/` (same payload slice, plus candidates). Status is derived only:
- `MAPPED`: exactly one ItemName linked and HSN and SION known.
- `NOT_VERIFIED`: linked, but HSN or SION missing (owner policy "map + Not verified"; this is not a block).
- `MULTI_MATCH`: more than one ItemName linked (flagged for review, not changed).
- `UNMAPPED`: no link.
- Target-side status reuses `planning_actual_target_mapping` values unchanged.
`method`, `confidence`, `approved_by` and history are not returned: no storage exists (OD-4). The response omits those fields rather than returning invented values.

### 3.3 Plan views
`GET /api/license-item-plans/views/?group_by=licence|export_item|import_item|rule&...filters`.
Aggregates stored `LicenseItemPlan` values and the stored `planning_rule` provenance (Decimal sums of persisted columns, no recompute of balances). Filters: `norm`, `license_number`, `rule_id`, `item_name`, `hs_code`, `stage` (fixed to PLANNED until OD-1). Export-item-wise shows the export row with the SION CIF pool and the sum of planned CIF of its SION. Summary is the same endpoint without grouping.
The pivot stays as it is. Its rule-wise and export-wise gaps are closed by this endpoint, not by editing `ItemPivotReport.tsx` or `item_pivot_service.py` (owner edits pending, OD-8).

### 3.4 SION Planning tab
Replaces the link card in `/sion/planning`. Licence picker, then the overview: per SION a table of export items, rules with outcome, import items with mapping badge, engine plan beside saved plan, and a group-by switch for the plan views. Buttons: "Auto plan" (existing endpoint, confirm dialog that says it replaces the saved plan and does not create an allotment), "Open full editor" (existing `PlanningEditor`), "Open rule" (links to Rules tab / explain). The Item Mapping tab gets a licence mapping-review table using 3.2. React only displays server values.

### 3.5 Regression tests for E132 39/58/69
Fixture copies the stored expressions verbatim (SION_RULE_INVENTORY section 3). Correction to the brief and to doc 08: 58 and 69 overlap (lines with exactly one 0406 signal plus 1513 and no CHEESE). Tests pin current behaviour: 39 exclusive of 58 and 69; 58 and 69 overlap; priority 58 (p5) shadows 69 (p7); a source line is planned once (`claimed_source_item_ids`). They assert the current state and do not pick OD option A/B/C from the E132 overlap entry in OWNER_DECISIONS.md. If the owner chooses B or C the pinned assertions change with that data edit.

## 4. Not built, with reason
| Item | Reason |
|---|---|
| Approve action, method/confidence, mapping history | OD-4, OD-5, OD-6 |
| Approval stage for plans | OD-1 |
| Multi-SION single plan | OD-2 |
| Plan selected, row-level recalc, reset-to-engine | "Reset" = existing Auto plan; per-row needs OD-3 (manual edit precedence) |
| Fix `saveGroup` full replace | OD-3 |
| Replan on rule save / norms change | OD-7 |
| Remove pivot recomputation (B1-B12, V1-V4, F1-F7) | file has owner edits, OD-8; the new views do not add any |
| Spelling unification | OD-9 |

## 5. Risks
- `plan_sion(persist=False)` per licence can be slow for licences with many rows; the endpoint is per licence only, never per SION population.
- Dev DB is re-synced; do not hard-code rule ids except in fixtures.
- New endpoints must not write, including no `ActivityLog` rows.
