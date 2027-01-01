# 03 - Database and architecture audit (Agent C)

Scope: SION planning rules vs Item Pivot category rules. Read-only audit; no source edits, no writes. Evidence from repo files and read-only SQL (`SET default_transaction_read_only=on`) on local `lmanagement` (a snapshot; it is re-synced, so re-verify).

## 1. Verdict: two distinct concepts, no duplicate tables

| | SionPlanningRule family | PivotCategoryRule family |
|---|---|---|
| Models | `SionPlanningRule`, `SionPlanningUnitValueRow`, `SionPlanningPercentageRow`, `SionPlanningProfile/Action/OutputMapping/Run` (`models/core.py` 1423-1838) | `PivotCategoryRule`, `PivotNormColumns` (`models/pivot_rules.py`; migrations 0057-0060) |
| Question answered | "How much of which import item may be planned, at what price/percent/CIF cap" (allocation) | "Which report column does a licence line belong to" (classification/display) |
| Key FKs | `sion -> core.SionNormClassModel` (PROTECT), `import_item -> core.ItemNameModel` (PROTECT) | none; `norm_scope` is a free CharField (e.g. `A3627`), no FK to SionNormClassModel |
| Rule language | `expression` JSON via `sion_rule_engine` | `condition` JSON tree via `pivot_rule_engine` |
| Rows locally | 78 rules (31 active): STANDARD 25, SPLIT_BY_UNIT_VALUE 7, SPLIT_BY_PERCENT 6, NULL 40 (legacy); 12 percentage rows | 85 rules: C969 37, A3627 21, generic 27; 0 for E132 |
| API | `/sion-planning-rules/` (`SionPlanningRuleViewSet`) | `/pivot-category-rules/` (`PivotCategoryRuleViewSet`, `PivotNormColumnsViewSet`) |

No shared table, no conflicting FK. Merging tables is not justified; the PivotCategoryRule has no price/percent/quantity columns and SionPlanningRule has no category/stage/outcome.

## 2. The actual overlap (real, code-level)

1. `item_pivot_service.py` ~246-280 already READS `SionPlanningRule` (+ unit_value_rows, percentage_rows) to build `cif_restriction_by_sion_item`. So Item Pivot consumes planning rules for CIF caps only. One-directional, read-only; no pivot-rule read of planning data.
2. **Third implementation of the 40/60 split**: `services/e132_plan.py` hard-codes `_VEG_OIL_SPLIT_TARGETS = {PKO: 0.4, CHEESE: 0.6}` (line 85) and a fixed-price classifier. Its only non-test importer is `core/management/commands/seed_e132_plan_items.py` (imports `NORM`, `PLANNING_ORDER`); the E132 item masters come from core migrations 0007-0011. So the hard-coded engine is effectively used for item-name seeding and its own tests (`test_e132_plan.py`, `test_e132_auto_plan.py`), not by the live planner. The live 40/60 is the data row in SionPlanningPercentageRow (below). Risk: two sources of truth for the same business number; `e132_plan.py` docstring itself says it does not replace `e132_debit`.
3. Other parallel engines named in code: `e126_plan.py`, `e132_debit`, `canonical_planning_service.py`, `scoped_sion_planning.py`, `sion_planning_execution.py` (has SPLIT_BY_PERCENT at lines 53, 627, 698, 907). Overlap among planning engines is a separate question from pivot-vs-planning.

## 3. Does the 40/60 / E132 example exist? (evidence)

Repo seeds/migrations/tests:
- E132 item masters seeded: core migrations 0007-0011, `seed_e132_plan_items` (Yeast, CHEESE CREAM BUTTER AND FATS, PKO, RBD, Aluminium Foil, Milk->SWP/DWP/WPC, NUT & NUTS, RAISIN, CEREALS FLAKES, CMC). Names carry "- E132" suffix; no percentages.
- 40/60 lives in code (`e132_plan.py` 65, 85, 179) and tests; NOT in any migration seed. `grep` for rule numbers 80/69/81 in migrations/tests found nothing rule-related (only an unrelated `remaining_cif == 80` assert). Rule ids are DB pks, not seeded constants.
- `0030_populate_rule_types.py` references `rule.output_item` (a since-removed field) through historical models; fine on the migration chain but would not run against the current model. Do not reuse it.

Local `lmanagement` (read-only):
- E132 rules (id/name/strategy/active/priority): 58 VEG OIL SPLIT_BY_PERCENT active p5; 37, 38, 40 VEG OIL SPLIT_BY_PERCENT inactive (p1,p2,p3) superseded; 39 CHEESE active p4; 68 PALM KERNEL OIL inactive p5; **69 PALM KERNEL OIL STANDARD active p7** (import_item_id 159, max_unit_price 1.80, no CIF cap); 72 RBD PALMOLEIN OIL active p6; 44 PACKING SPLIT_BY_UNIT_VALUE p8; 45 ALUMINIUM FOIL p9; 46 PP p10; 66 CEREALS FLAKES p11; 73 APPLE DICES p1; 74 FOOD FLAVOUR p2; 76 Yeast p3.
- Percentage rows, rule 58 (active): PALM KERNEL OIL 40.00 @1.80, CHEESE 60.00 @7.00. Inactive copies 37/38/40 carry the same 40/60. Rule 36 (inactive) OLIVE OIL 50 / PKO 50; rule 79 (active, other norm) OLIVE OIL 50 @5.50 / PKO 50 @1.70.
- **Rule 80 and Rule 81 do not exist** (max id 79, `count(id>=80)=0`). Rule 69 exists but is a STANDARD PKO rule, not a 40% split row. The "40/60 = rules 80/69/81" premise is not real in this data; the real 40/60 is rule 58 with two percentage rows.
- Consequence: tests for the scenario need a fixture mirroring rule 58 (two SionPlanningPercentageRow: PKO 40 / CHEESE 60 under an E132 SPLIT_BY_PERCENT rule); see `test_split_by_percent_strategy.py`, `test_split_by_percentage_*` for existing patterns.
- Potential data smell: active VEG OIL (58, p5) coexists with active standalone CHEESE (39, p4) and PKO (69, p7), so CHEESE/PKO quantity could be planned by both the split rule and standalone rules; inspect at planning level (single-entry-point tests: `test_planning_single_entry_point.py`).

## 4. Constraints and migration risks

- `uniq_active_sion_rule_priority` (sion, priority WHERE is_active): activating a rule at an occupied priority fails; swapping priorities needs deactivate-first ordering. Any "unify" data migration must respect it.
- `uniq_sion_planning_rule_version` (sion, name, version) and `uniq_sion_rule_stable_key_version`: historical versions stay as rows (docstring: audit). Do not delete inactive 37/38/40; they are history (and `SionPlanningRun` may reference them; 0 runs locally, prod may differ).
- `uniq_percentage_row_per_item` exists on percentage rows; `%-pool` enforced at allocation per owner decision, so no DB-level sum=100 constraint; adding one would break partial/legacy rows.
- `import_item`/`sion` are PROTECT: ItemNameModel merges (approved, unexecuted) must repoint rule rows first.
- `PivotCategoryRule.norm_scope` is a string, not FK: renaming a norm silently orphans rules. Migration 0058 seeds defaults; `PivotNormColumns.norm_scope` unique. Post-save/delete signal clears the engine cache.
- Adding columns to either table is additive and safe; anything that moves percent data into PivotCategoryRule (or the reverse) is NOT backward compatible with `/sion-planning-rules/` serializers (`serializers/incentive.py` 440-480) or the frontend `planningRuleApi.ts`.
- Latest migration is `license/0060_seed_pivot_norm_columns`; new work must chain from it (tree has uncommitted edits to `item_pivot_service.py`; avoid migrations touching it).

## 5. API compatibility

Keep `/sion-planning-rules/*` and `/pivot-category-rules/*` unchanged. Unification, if desired, should be a read-side facade: a single "rule view" endpoint composing both, leaving both routers in place. E132 has zero PivotCategoryRule rows, so no E132 conflict exists today.

## 6. Recommendation

1. Do not merge models. 2. Treat `SionPlanningPercentageRow` (rule 58) as the single source for 40/60; flag `e132_plan.py` hard-codes for retirement after confirming no runtime caller (only seed command + tests import it). 3. Add a fixture-based test mirroring rule 58 rather than asserting on ids 80/69/81. 4. Re-run the SQL above against the current DB before acting; it is a snapshot.
