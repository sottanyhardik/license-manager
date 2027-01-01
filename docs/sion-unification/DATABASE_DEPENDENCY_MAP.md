# SION planning database dependency map (Audit D)

Read from `apps/license/models/core.py` (lines in parens) and code search; DB counts from read-only ORM on `lmanagement` 2027-01-01 (snapshot).

```mermaid
erDiagram
  SionNormClassModel ||--o{ SionPlanningRule : "sion PROTECT"
  SionNormClassModel ||--o{ SionPlanningProfile : "sion PROTECT"
  ItemNameModel |o--o{ SionPlanningRule : "import_item PROTECT"
  SionPlanningRule ||--o{ SionPlanningUnitValueRow : "rule CASCADE"
  SionPlanningRule ||--o{ SionPlanningPercentageRow : "rule CASCADE"
  ItemNameModel ||--o{ SionPlanningUnitValueRow : "import_item PROTECT"
  ItemNameModel ||--o{ SionPlanningPercentageRow : "import_item PROTECT"
  SionPlanningRule ||--o{ SionPlanningOutputMapping : "source_rule PROTECT"
  SionPlanningProfile ||--o{ SionPlanningAction : "profile PROTECT"
  SionPlanningProfile ||--o{ SionPlanningOutputMapping : "profile"
  SionPlanningProfile ||--o{ SionPlanningRun : "profile"
  SionPlanningRule |o--o{ LicenseItemPlan : "planning_rule PROTECT + planning_rule_version"
```

## Tables
| Table/model | Key constraints | Local rows |
|---|---|---|
| SionPlanningRule (1423) | unique (sion,name,version); unique (sion,stable_key,version) when key not null; unique (sion,priority) WHERE is_active; check max_unit_price>=0; index (sion,is_active,priority) | 78 (31 active) |
| SionPlanningUnitValueRow (1522) | unique (rule,import_item); check max>=min price | E132 rule 44 has 2 |
| SionPlanningPercentageRow (1569) | unique per (rule,item); percentage, unit_price, max_quantity, cif% | rule 58: PKO 40 / CHEESE 60 |
| SionPlanningProfile / Action / OutputMapping / Run (1687-1838) | one active profile per SION; active action priority unique per profile | 1 profile (E5), 8 actions |
| LicenseItemPlan (1294) | `planning_rule` FK PROTECT + `planning_rule_version` | not counted here |
| PivotCategoryRule (`models/pivot_rules.py`) | `norm_scope` string, no FK | 85 (doc 03) |

## Deletion / change blockers
- Rules referenced by `LicenseItemPlan.planning_rule` or `SionPlanningOutputMapping.source_rule` cannot be deleted (PROTECT); keep inactive history rows (E132 37/38/40/68).
- `import_item` PROTECT on rules and rows: ItemNameModel merges must repoint rules and unit/percentage rows first (`merge_item_name_duplicates`, `audit_item_name_merge`, `verify_item_name_merge` all reference these models).
- Priority swap needs deactivate-first (partial unique index); `SionRulePriorityService` uses a 1,000,000 offset trick (`sion_rule_engine.py` ~247, 271).
- No DB constraint that percentage rows sum to 100 (enforced at allocation by owner decision).

## Code readers/writers (non-test)
- Engines: `sion_rule_engine.py`, `sion_rule_resolver.py`, `sion_planning_execution.py`, `canonical_planning_service.py`, `scoped_sion_planning.py`, `database_driven_sion_planner.py`, `sion_percentage_capacity.py`, `planning_actual_target_mapping.py`, `output_item_resolver.py`.
- Profile/importers: `sion_planning_profile.py`, `sion_legacy_importer.py`, `sion_planner_config/importer.py`, `e5_planner_seed.py`.
- Read-side: `item_pivot_service.py` (CIF restriction by sion/item), `sion/rule_catalog.py` (list/explain, read-only).
- API: `views/sion_planning_rule.py`, `views/license.py`, `urls.py`, `serializers/incentive.py`, `tasks.py`.
- Commands: `seed_browser_2509`, `correct_a3627_active_rules`, `audit_restricted_olive_oil`, `compare_sion_planner`, `compare_all_sion_planners`, core `merge/verify/audit_item_name_merge`.

## Stage separation
Rule tables are configuration only. Saving a plan writes `LicenseItemPlan` (planning stage); allotment and BOE debit tables are separate and are not touched by rule reads or explain/preview.
