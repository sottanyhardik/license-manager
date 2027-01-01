# 03 Business rule inventory - Part B: SION / planning / mapping / pivot

Branch `feature/fix-to-production`, read-only, 2027-01-01. No tests run, no DB queried.
Paths are under `backend/apps/license/` unless prefixed. Line numbers are of the working tree; `item_pivot_service.py`,
`pivot_rule_engine.py`, `sion_rule_engine.py` and the untracked `services/sion/` have uncommitted edits from another session,
so lines there can drift.
Prior audits are cited, not recopied: `docs/clean-rules/audit-parts/sion-planning-pivot.md` (rules SPP-01..28, referred to as
"SPP-n"), `docs/clean-rules/MASTER_RULE_INVENTORY.md`, `docs/sion-unification/*`, `docs/dynamic-pivot/*`,
`docs/master-transformation/planning-mapping-audit.md`, `.../def-018-options-and-impact.md`.
Owner decisions (memory, applied not re-decided): Item Pivot is the canonical engine; mapping change auto-replans; missing
HSN/SION -> mapped + "Not verified"; E126 no REBALANCE; CIF-short keeps qty; D1-D4, D-A..D-F.

## 1. Pipeline map (stage -> where it lives)

```mermaid
flowchart LR
  A[SION registry<br/>core/models.py:453-555] --> B[Rule identification<br/>sion_rule_engine / pivot_rule_engine]
  B --> C[Export mapping<br/>SionPlanningOutputMapping models/core.py:1770]
  B --> D[Import mapping<br/>item_matcher + SionInputAliasConfig]
  C --> E[Matching / claim<br/>sion_planning_execution.py:472-498]
  D --> E
  E --> F[Rule evaluation + qty/% calc<br/>STANDARD / SPLIT_BY_PERCENT / UNIT_VALUE]
  F --> G[Planning<br/>LicenseItemPlan, canonical_planning_service]
  G --> H[Allotment validation<br/>condition_pool, views_actions]
  G --> I[Item Pivot<br/>item_pivot_service.py]
  H --> I
```

| Stage | Authority (file:line) | Notes |
|---|---|---|
| SION registry | `core/models.py:453` SionNormClassModel, `:469` SIONExportModel, `:494` SIONImportModel, `:530` notes, `:555` SionNormCondition | master-synced tables (MasterSyncMixin). Condition text "NN%" parsed by `services/condition_pool.py:33`. |
| Planning rule registry | `models/core.py:1423` SionPlanningRule (versioned, `expression` JSON, `priority`, `strategy`, `percentage_constraint`, `rule_type`); unit-value rows `:1522`; percentage rows `:1569`; profile/actions/output mapping/run `:1687-1838` | Unique active priority per SION (constraint near `:1500-1515`, SPP-01). |
| Rule identification (planning) | `services/sion_rule_engine.py:154` `evaluate_expression`; validation `:97`; priority service `:222`; planning service `:279` | AND/OR/NOT tree + leaf ops. Tree mechanics now in untracked `services/sion/condition_tree.py` (MAX_NODES 128, MAX_DEPTH 12). |
| Rule identification (pivot column) | `services/pivot_rule_engine.py:219` `classify_scope`; defaults `services/pivot_rule_defaults.py`; hard-coded fallback `services/product_classification.py:55-130,385-400`; model `models/pivot_rules.py:15`; admin view `views/pivot_category_rule.py` | Labels a line for the report column only. Separate leaf vocabulary (SPP-03). |
| Read-only explainer over both | `services/sion/rule_catalog.py:1-116` | No writes; calls both engines. |
| Import mapping (item name) | `utils/item_matcher.py:836-1000,1102` `match_import_item_to_items`; triggers `signals.py:368-380,466-480`; aliases `models/core.py:1607` + `services/sion_rule_resolver.py:56` | Filters per ItemName per norm; all matches linked (M2M). No confidence/priority (SPP-22, gap G1). |
| Export mapping (output item) | `models/core.py:1770` SionPlanningOutputMapping (`output_item`, `rate`, `conversion_factor`); legacy seed `services/sion_legacy_configurations.py:111-157` | `0030_populate_rule_types.py` references removed `output_item` on rule (SPP G9). |
| Actual-usage -> target mapping | `services/planning_actual_target_mapping.py:22,69,94` | Evaluates ALL active rules of the single SION (not first match); unique -> MAPPED_DETERMINISTIC, several -> UNMAPPED_AMBIGUOUS, none -> UNMAPPED_NO_TARGET. Callers: two backfill commands only (planning-mapping-audit P1-1). |
| Matching / claim | `services/sion_planning_execution.py:291-320,463,472-498,832,889,1107-1142` | Rules ordered `(priority, pk)`; a source is claimed only when its rule produced a line. |
| Qty/% calc | STANDARD `:543-600`; SPLIT_BY_PERCENT `:907-1115` + `services/percentage_group_solver.py:105-173`; UNIT_VALUE `:74-176`; capacity `services/sion_percentage_capacity.py:41-85`; tolerances `services/planning_tolerances.py:9-46` | See doc 04/05 for the duplicate/conflicting variants. |
| Planning persist/waterfall | `services/canonical_planning_service.py:1032-1181`, `services/planning_allocation.py:28-46`, `services/plan_lifecycle.py`, `services/replan_requests.py` | Canonical keeps qty and lowers rate on CIF-short. |
| Allotment validation (%-pool) | `services/condition_pool.py:46,131,241,250,298`; callers `allotment/views_actions.py:519,568,988,1465,1523` | Owner: %-pool enforced at allocation, item availability capped at licence balance. |
| Item Pivot | `services/item_pivot_service.py:176` `ItemPivotService`; cell merge `:107`; mapped usage `:204-215`; fallback `:368-372`; restriction `:244-276,400-405`; balance `:29-48` | Summary `services/item_pivot_item_summary.py`; aggregation `services/item_pivot_aggregation.py`; view `views/item_pivot_report.py` (dead legacy tail after ~`:793`, SPP D11). |
| Dynamic pivot | docs only (`docs/dynamic-pivot/*`); no backend code (grep for `dynamic_pivot` finds only a comment at `tests/test_pivot_trusted_totals.py:172`) | Design stage. Financial anchors defined in `05-financial-validation.md` s4. |

## 2. E132 semantics, verified in code and tests

Requirement under check: Rule 80 VEG OIL (PALM KERNEL OIL 40% + CHEESE 60%), Rule 69 independent PALM KERNEL OIL, Rule 81 independent CHEESE, never merged.

| # | Finding | Evidence | Status |
|---|---|---|---|
| E1 | The literals "Rule 80 / 69 / 81" do not occur as rule numbers in any `.py` under `backend/apps` (grep, excluding migrations numbered files; only docs mention them). Rule ids are DB primary keys, not constants. | `docs/sion-unification/01-existing-system-audit.md:26-28`; `docs/sion-unification/03-database-architecture.md:32-36`: DB has 58 VEG OIL split (PKO 40 @1.80 / CHEESE 60 @7.00), 39 CHEESE p4, 69 STANDARD PKO p7, max id 79. | Prior-audit DB claim **not re-verified here**. Owner's 80/69/81 numbering differs from the DB audit (58/69/39): needs owner decision whether this is a prod-vs-local id difference. |
| E2 | Code separates three things: split, PKO-alone, Cheese-alone. Split only when BOTH the 1513 signal and the strict Cheese signal (0401/0405/0406 + "vegetable" + "oil") are on the same record. | `services/e132_plan.py:154-185` `_rule_priority_3`; tests `tests/test_e132_plan.py:118-142` (`test_pko_alone_*`, `test_cheese_strict_*`, `test_split_when_both_signals_present`). | Confirmed. |
| E3 | Split targets 0.4 PKO / 0.6 Cheese, per record on CURRENT available qty, never original qty. | `e132_plan.py:85,260-276`; tests `test_e132_plan.py:326,336`. | Confirmed. |
| E4 | Explicit Cheese ("cheese"+"vegetable"+"oil" in description) is 100% Cheese, never split. | `e132_plan.py:140-141,173`; test `test_e132_plan.py:368`. | Confirmed. |
| E5 | Legacy profile config keeps separate rules: 005 VEG_OIL_SPLIT (p5), 006 PKO (p6), 007 STRICT_CHEESE (p7); split then REBALANCE action 005. | `services/sion_legacy_configurations.py:123-137`; golden test `tests/test_sion_legacy_configurations.py:40` (PKO 30 / CHEESE 70 after rebalance). | Confirmed; matches "not merged" in the seeded profile. |
| E6 | Live DB layout differs from the legacy profile: CHEESE p4 runs BEFORE split p5, PKO p7 after. | `docs/clean-rules/audit-parts/sion-planning-pivot.md` C4, G10; no test pins DB order. | Not verified in DB; risk in doc 05 C-B3. |
| E7 | Price: code uses CHEESE 5.50 (blended 4.02); DB rule 58 row uses 7.00 (blended 4.92). | `e132_plan.py:75-77`; `sion_legacy_configurations.py:146`; test `test_e132_plan.py:388-389` asserts 4.02. | Conflict, doc 05 C-B1. |
| E8 | Merge risk in reporting: pivot category "CHEESE" = HSN 0406 only, planning strict Cheese = 0401/0405/0406 + veg oil. | `services/product_classification.py:121-127` vs `e132_plan.py:144-148`. | Conflict, doc 05 C-B4. |
| E9 | Item-name linking: one veg-oil record (1513 + 0406) links to BOTH "PALM KERNEL OIL" and E132 "CHEESE" item names (separate filters, both norms). No merging of the two names. | `utils/item_matcher.py:364-376,474-484`. | Confirmed separate; consequence in doc 05 C-B5. |
| E10 | `e132_plan.py` is imported by production code only for names/order (`core/management/commands/seed_e132_plan_items.py:15`); planning runs through DB rules. Tests (`test_e132_plan.py`, golden in `test_sion_legacy_configurations.py:9`) pin only the hard-coded copy. | grep of `e132_plan` imports. | Parity with live engine not tested (docs/sion-unification/07-test-strategy.md proposes `test_e132_split_parity.py`; not present). |

Conclusion: no code path merges PKO/Cheese independent rules into the split; they are separate by construction. What is NOT guaranteed is that the split wins over the independent rules in the live DB (claim-order dependent, doc 05 C-B3).

## 3. Rule inventory (B scope)

ID = prior SPP id (see the audit part for full descriptions); this table adds current-tree status and what is missing.

| ID | Rule (short) | Impl | Tests (grep by name) | Status / gap |
|---|---|---|---|---|
| SPP-01 | First-match by priority, unique active priority, newest version per stable_key | `sion_planning_execution.py:291-320` | test_sion_planning_execution* | OK |
| SPP-02 | Expression evaluation (planning) | `sion_rule_engine.py:154` | test_sion_rule_engine_qa | Tree mechanics shared (uncommitted); leaf vocab separate |
| SPP-03 | Pivot category classification, DB rules with code fallback | `pivot_rule_engine.py:219` | test_pivot_category_rules, test_pivot_rule_preview | OK |
| SPP-04 | STANDARD: qty = min(rule qty, waterfall, CIF/price) 3dp down; short CIF reduces qty | `sion_planning_execution.py:543-600` | yes | Conflicts with owner CIF-short rule? doc 05 C-B2 |
| SPP-05 | Canonical waterfall: CIF-short keeps qty, lowers rate | `canonical_planning_service.py:1160-1181` | test_canonical_planning | Matches owner decision |
| SPP-06 | Declarative planner waterfall (floor to whole unit by default) | `database_driven_sion_planner.py:395-440` | test_database_driven_sion_planner | Third variant |
| SPP-08 | SPLIT_BY_PERCENT live strategy, %=100 exact, atomic group | `sion_planning_execution.py:907-1115` | test_split_by_percent_strategy | OK |
| SPP-10/11 | E132 hard-coded + legacy-profile 40/60 + REBALANCE | `e132_plan.py`, `sion_legacy_configurations.py` | test_e132_plan, test_sion_legacy_configurations | Not wired to live planner |
| SPP-12 | E126 fixed 50:50, no REBALANCE | `e126_plan.py`, `sion_legacy_configurations.py:59-99` | test_e126_plan | REBALANCE action still present at `:99` (planning-mapping-audit: "confirm no REBALANCE asserted") |
| SPP-14 | CIF restriction % (2/3/5/10/NULL) | `sion_planning_execution.py:639-672`; `item_pivot_service.py:244-276` | none found | Untested, planner vs pivot differ |
| SPP-15 | Tolerances 200 / 500 / 100 | `planning_tolerances.py:9-46` | test_planning_tolerances | Approved by owner; hard-coded |
| SPP-18 | Actual-usage -> target mapping | `planning_actual_target_mapping.py:22-105` | none | GAP; BOE write path does not call `validate_explicit_target` |
| SPP-19 | Pivot D1-D3 attribution | `item_pivot_service.py:186-215,348-395` | test_pivot_trusted_totals, test_item_pivot_* | DEF-018 option B landed uncommitted (`_merge_plan_cell(add_mapped_usage=...)` `:107,458-459`); D1/D2 (option C) not implemented |
| SPP-20 | Pivot balance qty / unit price | `item_pivot_service.py:29-48` | yes | Duplicate in summary (doc 04) |
| SPP-22 | Item-name auto-link by HSN/description | `utils/item_matcher.py:1102`; `signals.py:368-380,466-480` | test_item_matcher | Auto-link still active, see doc 05 C-B7 |
| SPP-26 | % capacity = export net qty x % (2dp half-up) | `sion_percentage_capacity.py:41-85` | test_sion_percentage_feature | 2dp vs 3dp elsewhere |
| Cond-pool | "NN%" condition pool per licence | `condition_pool.py:46-298` | several (audit D-4) | Single vs bulk duplicated by design |

## 4. Not checked
DB contents (rule ids, expressions of rules 39/58/69), frontend planner/pivot files, test assertions beyond names, `views/item_report.py`
alignment with pivot (another part owns it), allotment-side `%`-pool enforcement internals, export Excel of the pivot.
