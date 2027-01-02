# 01 - Rule engine specification (as implemented, verified against code 2027-01-02)

Scope: both rule systems as they exist today. Every row cites code; "UNVERIFIED" marks things not confirmed in code or DB.
Paths are under `backend/apps/license/` unless stated. The uncommitted working tree (pivot_rule_engine.py, pivot_column_preview.py, views/pivot_category_rule.py) was read as-is.

## 1. The two systems at a glance

| | A. Pivot classification ("SION Rules" `/sion/rules`) | B. SION planning ("SION Planning" `/sion/planning`) |
|---|---|---|
| Question answered | Which Item Pivot column does this licence line sit in? | Which output item, quantity and price does this line plan to? |
| Model | `PivotCategoryRule`, `PivotNormColumns` (models/pivot_rules.py:15, 66) | `SionPlanningRule` (+ `SionPlanningUnitValueRow`, `SionPlanningPercentageRow`) (models/core.py:1422, 1526, 1573) |
| Engine | `services/pivot_rule_engine.py` (`classify_scope` L292) via `product_classification.classify_product` (L311) | `sion_planning_execution.py` (`plan_sion` L1545) using `sion_rule_engine.evaluate_expression` (L154) |
| Output | A category string, never persisted | `LicenseItemPlan` rows (persisted) |
| Condition format | `{"operator":"AND|OR|NOT","conditions":[...]}` with leaves `{"op":..., "value":[...]}` | `{"operator"/"op"/"comparator": ..., "field":..., "value":...}`; group keys `conditions` or `args` |
| Shared code | `services/sion/condition_tree.py` only (AND/OR/NOT walker, MAX_NODES 128, MAX_DEPTH 12, L11-12; an empty group matches nothing, L57-58). Nothing else is shared. | same |

## 2. Condition tree operations

### A. Pivot leaves (pivot_rule_engine.py:74-87). Every leaf takes a LIST of strings; matching is ANY-of.
| op | Meaning | Text it reads |
|---|---|---|
| `always` | true | - |
| `hsn_prefix` / `hsn_equals` | HSN (non-alphanumerics stripped, lower-cased, L44) starts with / equals any value | `hsn` |
| `text_any` | substring; a purely numeric keyword must START a number (`(?<!\d)1510`, L63-67) so "1510" does not hit "44151000" | `text` = description lower-cased, whitespace collapsed (L57) |
| `text_word` | whole word (L70) | `text` |
| `phrase_any` / `phrase_word` / `phrase_regex` | substring / whole word / regex | `fold` = description with everything but `a-z0-9%` turned to spaces (A3627 view, L58) |
| `name_regex`, `name_regex_start`, `name_equals` | regex bounded by non-letters / regex at word start / exact | `name` = `fold` upper-cased (C969 view, L59) |
| `norm_equals` | line's SION norm equals | norm |
Validation (L100-129): groups need AND/OR/NOT, NOT exactly one child, unknown op rejected, non-`always` leaves need a non-empty list of strings, regexes must compile. Three differently-normalised text views exist on purpose (legacy classifiers); the same text can match in one and miss in another.

### B. Planning comparators (sion_rule_engine.py:23-36, 154-202)
| Item | Detail |
|---|---|
| Fields (L23) | `available_qty, total_qty, available_value, cif_fc, license_balance_cif, hs_code, description, condition_type, is_restricted, unit, serial_number, item_key`. Aliases: `HSN`, `HSN_DIGITS` -> hs_code; `PRODUCT_DESCRIPTION` -> description; `ITEM_KEY` (L28). `item_key` = comma-joined names of the import item's linked ItemNameModel rows (`_item_context` L205). |
| Ops (L33) | `eq ne gt gte lt lte contains not_contains in starts_with not_starts_with word_contains`; `equals`/`not_equals` accepted as aliases. Bool ops `and or not`. |
| Text compare | casefolded, whitespace collapsed; for `hs_code` only alphanumerics are kept (L147-151). `contains` is a plain substring (so "0406" matches inside any number); `word_contains` uses digit/letter boundaries. |
| Numeric | `gt..lte` use Decimal; a non-numeric operand makes the leaf false (L176-181). |
| Validation (L97-138) | same 128/12 limits; empty NESTED group rejected; duplicate leaves rejected ("Duplicate rule conditions"); a `contains` with its own `not_contains` rejected. An empty ROOT is stored but matches nothing (L44-56 docstring). `evaluate_expression` re-validates on every call (L156), so an invalid stored expression RAISES inside planning (the pivot service wraps its own use in try/except, `item_pivot_service.py:186-191`). |
| Unit | `rule.unit` is compared to the item unit ONLY in the single-rule preview (`SionRulePlanningService.preview` L316). The multi-rule waterfall `source_group` (sion_planning_execution.py:469-491) does NOT filter by unit; unit only enters `plan_group_key` (plan_grouping.py:73) when lines are grouped. |

## 3. Priority, stage and resolution

| Concept | Pivot (A) | Planning (B) |
|---|---|---|
| Order | scope (norm or "") -> `stage` -> `priority` ascending (`rules_for` L268-277) | `priority` ascending per SION (`resolve_configuration` L292-350); one active rule per (sion, priority) (DB constraint core.py:1510) |
| Stage | yes; stages run in order; stage 0 default | none |
| Resolution | `FIRST`: first matching rule wins. `UNIQUE`: stage answers only if ALL matching rules name the same single category, else fall to next stage (L296-302). Resolution is read from the FIRST rule of each stage. | first matching rule CLAIMS the source item; later rules skip it (`claimed_source_item_ids`, sion_planning_execution.py:837, 894, 1148). A rule that produces 0 quantity does not claim (STANDARD L836). |
| Outcome | `CONFIRMED` (category) or `AMBIGUOUS` (stop, line stays unclassified, L285-289) | none; no-match lines are simply not planned (`SKIPPED_NO_MATCH`, L1667) |
| Ties | n/a (order is total) | only in single-rule preview: same priority = conflict, lower priority number = wins, loser "shadowed" (sion_rule_engine.py:333-346) |
| Scope fallback | norm with own rules: its rules first, a CONFIRMED hit ends it, AMBIGUOUS returns None; an uncovered line falls to generic rules (product_classification.py:325-335). C969 is exclusive: generic rules never run (L321-323). | one SION per run. No norm fallback. |
| Defaults | Seeds/fallback while table empty: A3627 (own rules), C969, and the generic "E5" table L43-308 (priority = index x 10, `pivot_rule_defaults.py:82-92`). There are NO code-default rules for E1, E126 or E132; they use the generic table. DB contents: UNVERIFIED (no DB access in this audit). | rules are DB-only; no active rule = `NO_ACTIVE_RULE` error (L44, L1205). No code defaults. |
| multi_signals | A rule may carry conditions; >1 true flags `multi_product` on the match (L287). Used by A3627 Sr.22 (defaults L118-125). | - |
| Guard | `guard_product_for_norm`: OLIVE OIL is never returned for A3627 or E132, returns None (product_norm_guard.py:22-59). Pivot only; planning has no such guard (the matcher has, item_matcher.py:1054, 1163). | - |

## 4. Planning strategies (sion_planning_execution.py `_compute_license_new_architecture` L395-1172)
Supported set L28: `STANDARD, SPLIT_BY_PERCENT, SPLIT_BY_UNIT_VALUE, REDUCE_EFFECTIVE_RATE`. Null strategy = STANDARD (L1190). `REDUCE_EFFECTIVE_RATE` passes validation but has NO branch in the waterfall; it only appears as an action `partial_mode` in `database_driven_sion_planner.py:411` and legacy configs (UNVERIFIED whether used at runtime).

| Strategy | Behaviour |
|---|---|
| STANDARD | Source group = matching unclaimed import items, grouped into physical groups by (HSN, normalised description, unit) (L500-520). Qty = sum of `available_quantity` (fallback `quantity`), 3dp ROUND_DOWN. Price = `rule.max_unit_price`. Target item = `rule.import_item`. |
| SPLIT_BY_UNIT_VALUE | Source unit value = item `cif_fc / quantity` (L75-88). Rows ordered by `priority` then higher max first (L120-131). `solve_unit_value_mix` (L134-176) splits the available qty between lowest and highest row price so total CIF is consumed: if CIF <= qty x lowest price, all at lowest; if >= qty x highest, all at highest; else an exact two-point linear mix. Price used per row = `preferred_unit_price` if > 0 else `max_unit_price` (L876). Band helper `select_unit_value_row` (L91-117) exists; the waterfall calls the mix solver, not the band picker. |
| SPLIT_BY_PERCENT | Rows must total exactly 100 (validator L54-63; serializers/incentive.py:597). One atomic group solve `solve_balancing_price_group` (percentage_group_solver.py:110) keeps proportions under CIF shortage. Nominal qty per row = base x % (3dp down, last row takes the rounding remainder, L985-997). Historical BOE/allotment use mapped to a member reduces that member's remaining share. `allow_excess_reallocation` (default True, core.py:1492): a member debited beyond its share moves the excess against siblings; off = reported as exception. Zero-qty percentage children are still emitted and persisted (L1143, canonical_planning_service.py:437-446). `max_quantity` on a row is "legacy/audit only", not enforced (L1003-1007). If rule % is not 100 but all percentage rows across rules total 100, a "global split" is used (L955-957, 985-992). |
| SPLIT_BY_PERCENTAGE | Spelling used ONLY by the allocation-strategy editor API (`views/sion_planning_rule.py:68-216`, `rule_type` choice core.py:1457) and `item_pivot_service.py:481` (accepts both). The generic engine rejects it as a strategy (L28, L45-49). Stored rows use `SPLIT_BY_PERCENT` (SION_RULE_INVENTORY, UNVERIFIED by me). |
| CIF restriction | `cif_restriction_percentage` on rule or row (row wins, L646-655): skip the source item once (planned + historical BOE/allotment CIF) >= pct x item `cif_fc` (L657-672). All-or-nothing skip, not a partial cap. Only 2, 3, 5, 10 or blank are accepted (`_validate_cif_restriction`, serializers/incentive.py:429-437). |
| Max price | `max_unit_price` is the ceiling price of the line. Effective rate may be lowered when CIF is short, floor 50% of price (`CIF_SHORT_RATE_FLOOR`, planning_tolerances.py:19): quantity is kept down to that floor, beyond it qty is cut (L555-572). Owner decision 2027-01-01. |
| Unused rule fields | `rule_type`, `rule_group_id`, `percentage_constraint` (all NULL on every stored row per SION_RULE_INVENTORY) are read only by `sion_rule_resolver.py`, `sion_product_classifier.py`, `sion_percentage_capacity.py` (no non-test importer outside that trio) and `scoped_sion_planning.py:136` (a label), plus `views/sion_planning_rule.py:480`. The waterfall ignores them. |

Effective budgets (plan_sion L1577-1625): CIF ceiling = min(live balance, gross export CIF minus BOE/allotment CIF). A live balance below 500 counts as 0 and available qty below 200 counts as 0 (`planning_tolerances.py:13-40`, planner tolerances; CONFLICT noted there with 100 and 10 used elsewhere). Licences flagged individual-CIF (`effective_cif_mode`) get a per-item CIF ceiling (L1579-1593).

## 5. Rounding and units
| Place | Rule |
|---|---|
| Rule engine quantity | 3dp, `ROUND_DOWN` everywhere in waterfall and solver (sion_planning_execution.py:432, 542, 555, 574, 758; percentage_group_solver.py:25-40 final group qty down, member qty HALF_UP then clamp) |
| Rule engine CIF / price | 2dp `ROUND_HALF_UP` (L445, 583-587, 1052) |
| Canonical writer | `quantize_qty` / `quantize_cif` HALF_UP (canonical_planning_service.py:127-134); constrained rate is rounded DOWN so qty x price never exceeds the pool (L1170-1178) |
| Columns | qty Decimal(15,3); price, CIF Decimal(15,2) (models/core.py LicenseItemPlan) |
| Units | Item `unit` string; rule `unit` validated against UNIT_CHOICES and lower-cased (serializers/incentive.py:524). No unit conversion in the rule engine; kg vs other units are not converted (UNVERIFIED for the legacy planners). |
| Docs drift | canonical_planning_service.py header says "ROUND_HALF_UP throughout"; the rule engine in front of it uses ROUND_DOWN for quantities. |

## 6. Existing special cases (code vs data)
| Case | Where | Note |
|---|---|---|
| A3627 | pivot defaults `_a3627_rows` L115-175: TITANIUM DIOXIDE, RUTILE (glass-former and HSN 3206 paths), AMBIGUOUS when only a rutile HSN or oxide+rutile text is present, ALUMINIUM OXIDE, SODA ASH, SILICA, BORAX, Sr.22 packaging by HSN/description with multi_signals | pivot only. Planning: rules 57 RUTILE unit-value 3.50, 19, 20, 21 (SION_RULE_INVENTORY, DB state UNVERIFIED) |
| C969 | `c969_product_classifier.py`; defaults `_c969_rows` L95-112: stage 0 UNIQUE name match, stage 1 NO DESCRIPTION, stage 2 generic, stage 3 UNRECOGNISED (`always`) | pivot only; pivot also builds a flat entitlement report (`item_pivot_service.py:948`) |
| E132 | planning rules 39 CHEESE, 58 VEG OIL 40/60 split, 69 PALM KERNEL OIL (DB). Invariant checker `e132_rule_invariants.py` (management command). Stored 58 and 69 overlap when a line has exactly one 0406 signal plus 1513 and no CHEESE; priority 58(p5) wins (SION_RULE_INVENTORY truth table; I re-read the matching logic, not the DB). | no E132 pivot rules; generic classifier decides the pivot column |
| E126 | planning: FOOD FLAVOUR (p1), VEG OIL split 50/50 OLIVE/PKO (p2), OLIVE OIL1 (p3), plus GLASS BOTTLE p7, SANITATION p8 added by migration 0064 (item name `SANITATION AND CLEANING CHEMICALS`, pivot category `SANITATION`) | pivot: generic rules only |
| E1 | planning rule 25 MILK PRODUCTS unit-value DWP/SWP, packing unit-value | pivot: generic rules; `OTHER CONFECTIONERY` rule is norm-gated to E1 (`norm_equals`) |
| Olive oil ban | pivot guard and matcher guard for A3627/E132 | not applied in planning rules |
| PKO naming | internal pivot key `PKO` is shown as `PALM KERNEL OIL` (`item_pivot_service.py:176-182`) | so split output and classifier meet in one column |

## 7. Precedence when pivot and planning disagree (verified in `item_pivot_service.py`)
1. The persisted plan line (planning output) decides WHETHER a line is in the pivot, its quantity, CIF, price and `item_name`. Planning never consults the pivot classifier.
2. The pivot COLUMN of a planned line is NOT the plan's `item_name`. It is `classify_product(HSN, description, norm)` of the plan's first source import item (L452-462), keyed `"<category>:<sion>"` (L482). The classifier reads HSN and description only; never the planning rule, never `item_name`.
3. Only exception: a percentage-split group with more than one target item overrides the column with the target item name (L480-481).
4. Unplanned items are classified the same way (L637-643, L728).
5. Result: two rules systems can file the same line differently, and the pivot shows the classifier's column while carrying `planning_rule_id/name` of the planning rule as an attribute (L590).
6. Uncommitted work (pivot_rule_engine.py:170-219, test_planning_drives_pivot_columns.py): planning rule order and outputs now drive column ORDER and the "effective columns" list; it does NOT change which category a line is classified into.

Concrete example (E126): a line HSN 0802xxxx, description containing `YEAST` and `2106`. Planning rule FOOD FLAVOUR (stored expression matches HSN 0802; expression text UNVERIFIED) plans it to item FOOD FLAVOUR. The generic classifier tries YEAST first (priority 80: `(HSN 2102/2106 OR text 2102/2106) AND text contains "yeast"`, defaults L112-120) before FOOD FLAVOUR (priority 170), so the pivot cell lands in column YEAST. If no active planning rule outputs YEAST, that column is a "stored column" without a rule (`effective_column_order` L192-203). Nothing in code reconciles the two; the DB `PivotCategoryRule` rows could differ from defaults (UNVERIFIED).

## 8. Contradictions between existing docs and code
| Doc claim | Code fact |
|---|---|
| SION_RULE_INVENTORY s1: "a new version is a new row" | `update()` edits in place, "no version history is kept" (views/sion_planning_rule.py:331-332); commit 0463cf3b removed version history; `SionPlanningRule` has no version column. `resolve_configuration` comment "version-appended" (sion_planning_execution.py:298) is stale. |
| 08-final-delivery report: E132 rules 58/69 mutually exclusive | Not exclusive (SION_RULE_INVENTORY s3 finding 2, consistent with expressions as described). |
| OWNER_DECISIONS OD-9: planning write path compares `SPLIT_BY_PERCENTAGE` | The engine compares `SPLIT_BY_PERCENT` only (L28, 54, 705, 912); `SPLIT_BY_PERCENTAGE` is the editor API spelling. |
| Rule update saves `cif_restriction_percentage` | View `update()` copies only name, expression, max_unit_price, unit, is_active, execution_output, import_item, strategy (views/sion_planning_rule.py:338-343); it does not copy `cif_restriction_percentage`, `percentage_constraint`, `rule_type`. Create path uses the serializer and saves it. Possible silent drop on edit; NOT run-tested. |
| `allow_excess_reallocation` is editable | No serializer field and no frontend reference; DB/admin only. |
| PIVOT_RULE_INVENTORY: E132 rules 39/58/69 "mutually exclusive" | see above. |
