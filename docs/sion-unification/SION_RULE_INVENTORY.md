# SION rule inventory and E132 behaviour (Audit D)

Evidence: read-only ORM reads on local `lmanagement` (transaction set `default_transaction_read_only=on`), 2027-01-01, plus `evaluate_expression` truth-table runs (pure function, no writes). The local DB is re-synced periodically, so re-verify before acting.

## 1. Totals
78 `SionPlanningRule` rows, 31 active, max id 79. Ids 80 and 81 do not exist. Only 1 `SionPlanningProfile` (id 1, E5, `E5:PROFILE`, ACTION_PIPELINE, v1, active, 8 actions). E132 has no profile; it runs on rule rows (legacy dispatch / rule engine).
Every row: `rule_type=PERCENTAGE_CAP` (default), `percentage_constraint`, `cif_restriction_percentage`, `rule_group_id` all NULL. Versioning: a "new version" is a new row; only one active row per (sion, priority) (`uniq_active_sion_rule_priority`).

## 2. Active rules by norm (id, name, strategy, item, max unit price, priority, version)
| Norm | Active rules |
|---|---|
| A3627 | 57 RUTILE SPLIT_BY_UNIT_VALUE (2 uv rows, 3.50, p1, v3); 19 TITANIUM DIOXIDE (item 89, 2.00, p2); 20 SODA ASH (91, 0.67, p3); 21 PP (94, 1.20, p4) |
| E1 | 23 OTHER CONFECTIONERY INGREDIENTS (181, 2.70, p1, v3); 25 MILK PRODUCTS SPLIT_BY_UNIT_VALUE (2 uv rows, 6.50, p2, v4); 34 FRUIT/COCOA (171, 10.00, p3, v5); 64 WPC (168, 25.00, p4, v4); 63 FRUIT JUICE (173, 2.50, p5, v8); 29 CITRIC/TARTARIC ACID (179, 1.50, p6, v3); 32 Packing SPLIT_BY_UNIT_VALUE (2 uv rows, 4.50, p7, v1); 30 ALUMINIUM FOIL (216, 4.50, p8, v3); 31 PP (94, 1.20, p9, v3) |
| E126 | 35 FOOD FLAVOUR (175, 2.70, p1); 79 VEG OIL SPLIT_BY_PERCENT (OLIVE OIL 50 / PALM KERNEL OIL 50, 5.00, p2, v2); 77 OLIVE OIL1 (153, 5.00, p3) |
| E132 | 73 APPLE DICES (288, 13.00, p1); 74 FOOD FLAVOUR (175, 4.00, p2, v4); 76 Yeast (256, 4.00, p3, v2); **39 CHEESE (138, 7.00, p4, v1)**; **58 VEG OIL SPLIT_BY_PERCENT (PKO 40 / CHEESE 60, 7.00, p5, v4)**; 72 RBD PALMOLEIN OIL (155, 1.20, p6); **69 PALM KERNEL OIL (159, 1.80, p7, v2)**; 44 PACKING SPLIT_BY_UNIT_VALUE (2 uv rows, 4.50, p8); 45 ALUMINIUM FOIL (216, 4.50, p9); 46 PP (94, 1.20, p10); 66 CEREALS FLAKES (165, 0.70, p11) |
| E5 | 48 DIETARY FIBRE (137, 2.70, p1); 54 PALM KERNEL OIL (159, 1.80, p2); 71 RBD PALMOLEIN OIL (155, 1.20, p3); 78 DWP (263, 6.50, p4, v5) |

Strategy column is NULL on all simple item rules (legacy dispatch = treated as STANDARD). Strategy set only on split rules (SPLIT_BY_PERCENT, SPLIT_BY_UNIT_VALUE). Prices are unit `kg`.
Inactive history (not listed): 47 rows (E132: 37/38/40 old VEG OIL 40/60 versions, 43/41/42 FOOD FLAVOUR, 65 Yeast, 68 PKO p5 inactive; E126 36, 70; E1 and E5 superseded versions; A3627 18/22). Do not delete: `LicenseItemPlan.planning_rule` (PROTECT, core.py ~1381) and `SionPlanningOutputMapping.source_rule` (PROTECT) reference rules.

## 3. E132 rules 39 / 58 / 69 (real expressions)
Field HSN = `hs_code` (non-alphanumerics stripped), PRODUCT_DESCRIPTION = description; text compares are casefolded.
- 39 CHEESE: `(HSN startswith 0406 AND desc contains "0406") AND desc contains CHEESE`. Plans item 138 at max 7.00/kg.
- 58 VEG OIL: `(HSN startswith 0406 OR desc contains 0406) AND (HSN startswith 1513 OR desc contains 1513) AND desc NOT contains CHEESE`. SPLIT_BY_PERCENT: rows PALM KERNEL OIL 40.00 and CHEESE 60.00, max 7.00. (Percentage rows' `unit_price` printed empty in my dump; the earlier doc 03 quoted 1.80 / 7.00 - not re-verified.)
- 69 PALM KERNEL OIL: `(HSN NOT startswith 0406 OR desc NOT contains 0406) AND (HSN startswith 1513 OR desc contains 1513)`. Plans item 159 at max 1.80/kg. Inactive sibling 68 used plain `1513` OR.

### Truth table (ran `evaluate_expression` on the three stored expressions)
| HSN | description | matches |
|---|---|---|
| 04061000 | CHEESE 0406 blend | 39 |
| 04061000 | CHEESE (no 0406 text) | none |
| 15131100 | PALM KERNEL OIL | 69 |
| 15132100 | PKO 1513 | 69 |
| 04061000 | VEG OIL 0406 1513 | 58 |
| 04069000 | DAIRY 0406 1513 oil | 58 |
| 04069000 | CHEESE 0406 1513 | 39 |
| **04061000** | **VEG OIL 1513 blend** | **58 AND 69** |
| **15132100** | **VEG OIL 0406 1513** | **58 AND 69** |
| **21069099** | **FOOD 0406 1513** | **58 AND 69** |

Findings:
1. 39 vs 58 and 39 vs 69 are mutually exclusive (CHEESE contains vs NOT contains; 39 requires both 0406 signals, 69 requires at least one missing).
2. **58 vs 69 are NOT mutually exclusive.** 69's first clause is `NOT(HSN0406 AND desc0406)` (De Morgan of an OR of negatives) while 58's is `HSN0406 OR desc0406`; a line with exactly one 0406 signal (HSN or description, not both) plus a 1513 signal and no CHEESE matches both. A line with neither 0406 signal matches only 69. The delivery report `08-final-delivery-report.md` line 59 ("mutually exclusive") and commit 9236dc6f are therefore incorrect for the 58/69 pair. Whether 69 should read "NOT (0406 AND-or-OR ...)" is a business decision -> see OWNER_DECISIONS (not invented here).
3. How overlap is resolved at runtime: `SionRulePlanningService` (`sion_rule_engine.py` ~325-350) picks the lowest priority number among competing rules (58 p5 beats 69 p7; the loser is recorded as "shadowed", only same-priority ties become conflicts), and `sion_planning_execution.py` tracks `claimed_source_item_ids` so a source line is not planned twice. So no double planning is expected by design, but it depends on priority ordering (58 before 69), not on the conditions. Reordering/reprioritising 69 above 58 would steal the veg-oil lines from the 40/60 split. Not verified end-to-end on real data in this audit.
4. The 40/60 split is data (rule 58 percentage rows), not code; legacy `e132_plan.py` was moved to `apps/license/tests/legacy/` as a golden oracle (commit fbc23afd).

## 4. Tests that touch E132 / 39-58-69
- `test_e132_split_parity.py` (3 tests): DB rule-58-style split vs legacy 40/60; invalid percent total reports, does not raise. Uses `explain_line` with HSN 15132110 + "Vegetable Oil" only.
- `test_sion_rule_catalog.py`, `test_sion_rules_api.py`: E132 explain 40/60 split preview.
- `test_e132_plan.py`, `test_e132_auto_plan.py`, `test_e132_display_sequence.py`: legacy classifier (cheese strict rule, PKO by HSN, split behaviour).
- `test_item_matcher.py` 180-257: E132 cheese needs dairy code + veg + oil; PKO via HSN 1513 (item_matcher Q filters, not the stored expressions).
- `test_sion_legacy_configurations.py`: only A3627 rutile/titanium exclusivity pattern (line 199).
- `test_sion_planning_rules.py`: generic E5 waterfall, uses NOT_STARTS_WITH.

## 5. Gaps
- No test loads the real stored expressions of 39/58/69 (fixtures or DB) and asserts who matches which line. Nothing tests NOT_STARTS_WITH/NOT_CONTAINS combos on 0406/1513.
- No test pins the 58-vs-69 overlap or that priority (58 before 69) resolves it; no test that rule 39's CHEESE item 138 is not double-claimed.
- No test of `explain_line` for a CHEESE line (39) or a plain PKO line (69), nor of the three together.
- Doc 08 statement of mutual exclusivity is wrong for 58/69 (see 3.2).
- Suggested (not written; source/test edits forbidden in this audit): a parametrised test with the three expressions copied verbatim and the truth table above; assert 58+69 overlap and 39 exclusivity; an integration test that 58 (p5) shadows 69 (p7) and the line is planned once.
