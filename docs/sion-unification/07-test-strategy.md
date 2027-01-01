# 07 - Test strategy

Run: `cd backend && TEST_DB_NAME=test_sion_<agentname> pytest <files> -q` (unique DB per run). Never against `lmanagement`. Report only commands actually run.

## Characterisation first (before any delegate change)
1. Baseline: run `test_pivot_category_rules.py test_pivot_category_rule_api.py test_pivot_rule_preview.py test_a3627_classifier.py test_c969_pivot_categories.py test_product_classification_hsn_boundaries.py test_sion_generic_rule_engine.py test_sion_rule_engine_qa.py test_split_by_percent_strategy.py test_e132_plan.py`. Record pass/fail counts. Re-run after WP1; counts must match.

## New tests
| File | Covers |
|---|---|
| `test_sion_condition_tree.py` | Walker equivalence: corpus of trees (nested AND/OR/NOT, empty AND/OR = False, depth 12 ok / 13 error, 128 nodes ok / 129 error, NOT arity) run through old-behaviour expectations for both engines; parametrised on both specs. |
| `test_sion_rule_catalog.py` | `list_rules` returns both kinds, filters by norm/kind/active, Decimal percentages; `explain_line` with E132 fixture: split preview 40/60 of 100.000 qty -> 40.000 / 60.000, Decimal, sums to input; pivot UNMATCHED/AMBIGUOUS -> pivot None/flagged. Zero writes (assert query count / no row deltas). |
| `test_sion_rules_api.py` | GET list + filters, 400 bad kind, explain 200/400 (bad decimal, missing norm), 403 for unpermitted user, existing endpoints' shapes untouched (snapshot of keys). |
| `test_e132_split_parity.py` | Fixture `make_e132_veg_oil_split()` mirroring rule 58 (PKO 40 @1.80 / CHEESE 60 @7.00; NOT ids 80/69/81). Planner output vs `e132_plan._split_veg_oil_record` on same record. If they differ: test xfail(strict=False) with the documented delta, reported to owner. |
| `test_product_definition_parity.py` | Corpus of HSN/description samples (nuts, oils, cheese, citric acid) -> pivot `classify_scope` category vs `item_matcher` Q filter membership vs `classify_e132_record`; mismatches listed, not fixed. |
| audit (in API test) | Pivot rule create/update/delete writes one `ActivityLog` PIVOT_RULE row; logging failure does not fail request. |

## Edge cases
qty with >3dp rejected/quantised; percentages not summing to 100 (pool enforced at allocation: preview reports shortfall, does not raise); inactive rule history rows excluded by default; pivot table empty -> code defaults (fingerprint path); NULL strategy treated STANDARD; unicode/`%` in descriptions (`fold` keeps `%`).

## Not tested / out of scope
Real-browser E2E, performance, prod data. Re-verify the SQL facts in doc 03 against the current DB (it is re-synced) before relying on rule 58 specifics.
