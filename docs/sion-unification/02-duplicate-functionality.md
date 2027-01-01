# Duplicate functionality: Pivot rules vs planning rules (Agent B)

Method: read both engines and their callers; no code changed, no tests run for this document. Verdict per item is evidence-based.

## Verdict up front
`PivotCategoryRule` and `SionPlanningRule` are NOT the same concept and must not be merged as tables:
- Planning rule: decides how a licence item's quantity/value is allocated to an output item (strategy STANDARD / SPLIT_BY_PERCENTAGE / unit-value, % caps, priority, balance maths). Writes plans.
- Pivot rule: pure label function (HSN + description + norm -> report column). Read-only, no quantity, no balance. Report reads planning results, then labels via `classify_product`.
What IS duplicated is the condition language, its validation, and several hand-written copies of the same product definitions.

## Confirmed overlaps
| # | Overlap | Pivot side | Planning side | Evidence / difference | Suggested reuse |
|---|---|---|---|---|---|
| 1 | Boolean condition tree evaluator | `pivot_rule_engine.evaluate` (AND/OR/NOT, leaf `{op,value[]}`) | `sion_rule_engine.evaluate_expression` (and/or/not, `{field,op,value}`) | Same shape, different leaf vocabulary. Pivot has fixed implicit fields and 3 description views; planning has explicit fields (hs_code, description, qty, cif, ...) and numeric ops. Both treat empty AND/OR as match-none. | Adapter: translate pivot leaves to planning ops (`hsn_prefix`->`starts_with hs_code`, `text_any`->`contains description`, `text_word/phrase_word`->`word_contains`, `NOT`), keep pivot regex/`name_*` leaves as pivot-only or add `regex` op to one shared engine. Needs a semantic equivalence test first (numeric-keyword HSN rule and `fold` normalisation differ from `_normalized_text`). |
| 2 | Condition validation and limits | `validate_condition` (MAX_NODES 128, MAX_DEPTH 12, regex compile check) | `validate_expression` (same MAX_DEPTH 12, MAX_NODES 128, plus conflict detection) | Identical limits, duplicated walkers. Planning additionally rejects contradictory leaves. | One shared walker; pivot keeps its leaf whitelist. |
| 3 | Product definitions written three+ times | `pivot_rule_defaults` rows built from `product_classification.E5_PRODUCT_CONDITIONS` | `utils/item_matcher.py` (~line 647: "Mirrors product_classification.E5_PRODUCT_CONDITIONS" as Django Q filters); `services/e132_plan.classify_e132_record`; SION planning rules in DB | HSN/description conditions for the same products (nuts, oils, cheese, citric acid) are restated in code per subsystem and can drift. | Make the pivot rule rows the single definition; have item_matcher and e132 derive from or be tested against them. Characterisation test comparing outputs on a fixture corpus before any removal. |
| 4 | E132 40/60 split | none (pivot only shows a column) | `services/e132_plan.py` hard-coded `_split_veg_oil_record` vs generic `SPLIT_BY_PERCENTAGE` planning strategy | e132_plan has no non-test importer (grep). Generic strategy already expresses percent splits. | Express the PKO/Cheese 40/60 as a SION planning rule with SPLIT_BY_PERCENTAGE; keep `e132_plan` until a test proves equal output (40 x 1.80 + 60 x 5.50 blended 4.02 example in `test_e132_plan.py`). |
| 5 | Rule editing UI | `pages/reports/pivotRules/ConditionEditor.tsx`, `RuleSheet.tsx`, `pivotRuleCondition.ts` | SION planning rule editor (`views/sion_planning_rule.py` + its frontend page) | Two condition editors for near-identical trees. Not audited in depth here (planning UI out of my scope). | Share one ConditionEditor component once engines share a vocabulary. |
| 6 | Priority / reorder / preview APIs | `reorder/`, `preview/`, `test/` on pivot viewset | `SionRulePriorityService`, `SionRulePlanningService.preview` | Same UX pattern (priority renumber, dry-run impact). Pivot stages + FIRST/UNIQUE resolution have no planning equivalent. | Reuse priority normalise/reorder service pattern; do not force stages onto planning. |

## Not duplicates (keep separate)
- `PivotNormColumns` (display order only; classification never reads it).
- `outcome=AMBIGUOUS` / `resolution=UNIQUE` / `multi_signals` (report-only semantics).
- Cache fingerprint (`rules_fingerprint`) joined into the report cache key.
- `output_item_resolver` (ItemNameModel creation for planning output): no pivot counterpart; pivot uses category strings, not ItemNameModel identity. Overlap only in naming normalisation (`" ".join(name.split())`), trivial.
- `product_classification` is the pivot facade, not a planning classifier, despite the name.

## Risks for any merge
- Classification semantics differ (HSN normalisation, `fold` keeps `%`, C969 upper-name regex). A naive swap changes which column lines land in; report cache and Excel export both depend on it.
- DB seed of 0058 means editing code defaults does not change live data (per module docstring).
- `PivotCategoryRule` is an admin-editable production table; removing or renaming endpoints (`pivot-category-rules/`, `pivot-column-orders/`) breaks `pivotRuleApi.ts`. Add aliases only.
- "Rule 80 / 69 / 81" and a pivot-side E132 40/60 do not exist in repo; tests must use a fixture.
