# Duplicate logic: import item mapping (Audit B)

Method: read code via `.claude/index`, no source changed, no tests run. Paths are under `backend/apps/`.

## How an import line gets its item today
1. Licence write (`license/serializers/_license_write.py` L201/L290/L306) calls `bulk_auto_link_license_items`.
2. Signals in `license/signals.py` (L355-380 licence save; L455-490 import-item save) call `match_import_item_to_items` per item.
3. Both live in `license/utils/item_matcher.py`. Order: packaging rules (`classify_packaging_item`) first, then `get_item_filters()` (Django `Q` lists per base_name + norm). Result is named `"<BASE> - <NORM>"` and linked to `LicenseImportItemsModel.items` (M2M to `ItemNameModel`). Only rows with no link are touched.
4. Any M2M change enqueues a replan (`signals.enqueue_replan_for_import_item_mapping_change`).

## Duplicate implementations of "which item is this line"
| # | Copy A | Copy B | Difference / risk |
|---|---|---|---|
| 1 | `item_matcher.bulk_auto_link_license_items` (batched, bulk_create M2M) | `item_matcher.match_import_item_to_items` (per item, `break` per config after first filter hit) + signal loops | Same rules, two code paths; bulk path does not `break` between filters of one config but combines them with OR, so equal in effect; bulk path returns ids only for names that already exist (no create except packaging), as does the single path. Any change must be made twice. |
| 2 | `item_matcher.get_item_filters` (DB `Q`, HSN prefix + `icontains`/iregex) | `product_classification.E5_PRODUCT_CONDITIONS` + `pivot_rule_engine` (python, `fold`/`name` views) | Already recorded in 02-duplicate-functionality #3. Different normalisation (`icontains` vs folded text). |
| 3 | `item_matcher` (Q filters) | `services/sion_rule_engine.evaluate_expression` used by `planning_actual_target_mapping.resolve_targets_for_source` and planning `source_group` | A third vocabulary deciding the same product identity; planning rule expressions are evaluated on in-memory records, matcher on SQL. |
| 4 | `services/sion_rule_resolver.SionRuleResolver.normalize_product_name` (strip, collapse, upper) | `ItemNameModel.normalize_name` (core/models.py L~392, same regex) ; `output_item_resolver` naming; `pivot_rule_engine` `fold` | Three "normalised description" functions, none shared. |
| 5 | `SionProductClassifier.CANONICAL_ALIASES` (hard-coded dict in `sion_product_classifier.py` L103) | `SionInputAliasConfig` rows (DB) via `resolve_canonical_input` | Synonyms exist in code and in a table; classifier falls back between them. Only used by `sion_percentage_capacity`; no mapping UI. |
| 6 | `views/sion_planning_rule.py` import_items search (L252-275): alias expansion + acronym regex | `SionRuleResolver.resolve_canonical_input` | Synonym lookup reimplemented inline for UI search (substring `icontains` on aliases, not exact normalised match). |
| 7 | `a3627_classifier`, `c969_product_classifier` (+ `ImportItemSuggestionView`), `e5_plan`, `e132_plan.classify_e132_record` | `item_matcher` filters for the same norms | Per-norm hand-written classifiers; C969 suggestion endpoint is a separate path that never writes the link. |
| 8 | Commodity linking commands (`core/management/commands/_item_linking.py`, `update_sugar_items`, `update_aluminium_foil_items`, `link_packaging_items`, `populate_license_items`) | `item_matcher` | Command-line re-implementations of linking; `link_packaging_items` reuses matcher, others use HSN markers directly. |
| 9 | `planning_actual_target_mapping.resolve_targets_for_source` (import item -> planning TARGET item via active rules) | M2M `items` link (import item -> ItemName) | Two mappings by design (owner: "both mappings auto-replan"). They are separate concepts, not duplicates, but both are named "mapping" and only the second has status fields. |
| 10 | Item-name duplicate merge: `merge_item_name_duplicates`, `merge_norm_suffixed_item_names`, `merge_cardamom_item_names`, `clean_item_names`, `verify_item_name_merge` | each keeps its own FK repoint list (`SionInputAliasConfig.output_item`, ...) | FK lists are copied per command; a new FK to ItemNameModel is missed by whichever was not updated. Owner memory: never use auto-delete merge commands. |

## Dead / broken references
- `license/management/commands/parse_existing_license_copies.py` L363 imports `auto_link_license_item` from `item_matcher`; that function does not exist (grep). The `except Exception: pass` hides the ImportError, so that command never links items.
- `SionPlanningOutputMapping` / `SionPlanningRun` are not part of the live mapping path (see 01 audit).

## Recommended consolidation (not done; source edits forbidden)
1. One `normalize_description()` helper; point `ItemNameModel.normalize_name`, `SionRuleResolver`, matcher at it after a characterisation test.
2. One mapping service `resolve_import_item_mapping(import_item) -> {item, method, confidence, status, candidates}` wrapping `item_matcher`; the two matcher entry points become callers.
3. Move `CANONICAL_ALIASES` into `SionInputAliasConfig` rows (data migration, additive).
