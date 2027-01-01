# 04 Duplicate logic - Part B: SION / planning / mapping / pivot

Read-only, branch `feature/fix-to-production`, 2027-01-01. Builds on `docs/clean-rules/DUPLICATE_RULES.md` and
`docs/clean-rules/audit-parts/sion-planning-pivot.md` s2 (D1-D12), `docs/sion-unification/02-duplicate-functionality.md`.
Those are cited by id; this file re-checks them against the current working tree and adds new items (marked NEW).
Paths under `backend/apps/license/` unless prefixed. No policy is decided here: "Pick authority" = proposal needing owner OK.
Verdict legend: SAME = same math/rule, DRIFT = same intent, different result.

## 1. Same rule implemented more than once

| # | Rule | Copies (file:line) | Verdict | Re-check now |
|---|---|---|---|---|
| B-D1 | E132 PKO 40% / CHEESE 60% split | `services/e132_plan.py:85,260-276`; `services/sion_legacy_configurations.py:134` (action 002 SPLIT); live DB percentage rows (rule 58 per `docs/sion-unification/03-database-architecture.md:33`) executed by `services/sion_planning_execution.py:907-1115` | DRIFT (price 5.50 vs 7.00; rebalance vs none; base current-available vs pooled original) | Copies in code confirmed. Only seed command imports `e132_plan` in production (`core/management/commands/seed_e132_plan_items.py:15`). |
| B-D2 | E132 PKO-alone / Cheese-alone / explicit-Cheese / RBD / Aluminium / Nuts / Yeast signals | hard-coded `e132_plan.py:115-200`; legacy profile rules `sion_legacy_configurations.py:114-134`; item-name filters `utils/item_matcher.py:364-376,455-484,674-690`; pivot fallback `services/product_classification.py:55-130,385-400`; pivot DB/defaults `services/pivot_rule_defaults.py` | DRIFT: four vocabularies for "is this PKO/CHEESE" | Cheese = 0401/0405/0406 + veg + oil (planning) vs 0406 only (pivot fallback) vs 0406 loose (`item_matcher.py:357-361`, E1/E5). |
| B-D3 | Boolean condition-tree walker | now `services/sion/condition_tree.py` used by both `sion_rule_engine.py:18` and `pivot_rule_engine.py:20` (uncommitted, untracked dir) | Tree mechanics consolidated in working tree; leaf ops, HSN normalisation, error text still separate | Improves prior D1. Leaf semantics remain DRIFT (doc 05 C-B6). Not committed: another session owns it. |
| B-D4 | HSN normalisation | digits-only `e132_plan.py:94`; alnum-lower in `pivot_rule_engine.py:44`; alnum casefold `sion_rule_engine.py:147-158`; `services/a3627_classifier.py` `normalize_hsn`; packaging `utils/item_matcher.py:862` | DRIFT (letters kept or stripped) | prior D8 confirmed by grep |
| B-D5 | Percent-split solver | `sion_planning_execution.py:907-1115` (live); `services/percentage_group_solver.py:13` `solve_percentage_group` (no production caller) and `:105` `solve_balancing_price_group` (live); `services/split_by_percentage_planner.py:375-400` (placeholder "simulate 85%"); `services/split_by_percentage_requirement_calculator.py`; `services/sion_percentage_capacity.py:41-85` | DRIFT (ROUND_DOWN vs HALF_UP; 3dp vs 2dp) | prior D3. Dead/placeholder copies are the merge-delete candidates. |
| B-D6 | CIF-short handling | reduce qty: `sion_planning_execution.py:555-572`; keep qty, lower rate: `canonical_planning_service.py:1160-1181`, `database_driven_sion_planner.py:411-424` (REDUCE_EFFECTIVE_RATE); floor whole unit: `database_driven_sion_planner.py` default; cut qty: `services/planning_usage_reconciliation.py:199-205` | DRIFT | owner decision "CIF-short keeps qty" not explicit on which path; doc 05 C-B2 |
| B-D7 | Waterfall price primitive `allocate_step` | `services/planning_allocation.py:31`; `e132_plan.py:244` `_allocate_step`; `services/e126_plan.py`; E1/E5 planners (`e5_plan.py`, `norm_plan.py`) | SAME math, 3+ copies | `planning_allocation.quantize_money` returns float (planning-mapping-audit P2-6) |
| B-D8 | Unit price = balance CIF / balance qty | `item_pivot_service.py:43-48`; `item_pivot_item_summary.py:42-44` | SAME | prior D4 |
| B-D9 | Item Summary "unit price" | JSON `views/item_pivot_report.py:120-123`; frontend `frontend/src/pages/reports/itemPivotReportUtils.ts:67`; service summary `item_pivot_item_summary.py:137-138` | DRIFT (planned CIF/balance qty vs balance CIF/balance qty) | prior C7 |
| B-D10 | Tolerance constants 200 / 500 / 100 / 10 / 0.99 | `planning_tolerances.py:9-11`; `item_pivot_item_summary.py:11` (10); `plan_normalization.py:5` (10, unused); `license_balance_ledger_builder.py:28`; `canonical_planning_service.py:116` (0.99) | DRIFT across surfaces | values approved by owner (200/500/100); the 10 and 0.99 are not listed as approved. |
| B-D11 | CIF restriction allowed values {2,3,5,10} | `serializers/incentive.py:426`; `frontend/src/pages/planning/AllocationStrategyEditor.tsx:251-254`; `LicensePlanningWorkspace.tsx:376` | SAME x3 | prior D9 |
| B-D12 | CIF restriction semantics | planner `sion_planning_execution.py:639-672` (skip at used >= limit); pivot `item_pivot_service.py:244-276,400-405` (display, with `"__rule__"` fallback to every item of the SION) | DRIFT | prior C9 |
| B-D13 | "Percent total = 100" | backend exact `serializers/incentive.py:589-605`, `sion_planning_execution.py:53-58`; frontend tolerance 0.001 `AllocationStrategyEditor.tsx:384` | near-SAME | prior D10 |
| B-D14 | Pivot read engine | `item_pivot_service.py` (live) vs ~500 unreachable float lines in `views/item_pivot_report.py` after `:793` and `_build_license_row` | dead duplicate | prior D11; owner says Item Pivot is the engine: delete candidate after owner OK |
| B-D15 | Strategy spelling `SPLIT_BY_PERCENT` vs `SPLIT_BY_PERCENTAGE` | choice `models/core.py:1481` vs `rule_type` `:1463`; `views/sion_planning_rule.py:71`; `database_driven_sion_planner.py:146`; pivot accepts both `item_pivot_service.py:348` | two vocabularies | prior D12; the pivot set `{"SPLIT_BY_PERCENT","SPLIT_BY_PERCENTAGE"}` is a workaround |
| B-D16 NEW | Target resolution: "which targets can a rule output" | `planning_actual_target_mapping.py:22-67` (re-evaluates every rule, rows per strategy) vs planner claim logic `sion_planning_execution.py:472-498,907-1115` (first-match with claim) | DRIFT by design: mapping = ALL matches, planner = FIRST match. A record matched by split rule AND independent PKO/CHEESE rules resolves to several targets -> UNMAPPED_AMBIGUOUS even though the planner assigns one | see doc 05 C-B5 |
| B-D17 NEW | Norm membership test "item belongs to SION" | M2M `item.norms` or FK `sion_norm_class_id` in `planning_actual_target_mapping.py:50-56`; elsewhere FK only or M2M only | transitional dual path (comment in code says so) | enumerate all readers before dropping the FK (not done; needs dependents grep on `sion_norm_class`) |
| B-D18 NEW | Item-name auto-link vs pivot column vs plan bucket | `item_matcher.py` filters, `pivot_rule_engine.classify_scope`, `sion_rule_engine.evaluate_expression` all decide "what is this line" independently | DRIFT (no shared matcher) | `services/sion/rule_catalog.py` explains across the two rule families but does not include `item_matcher` |
| B-D19 NEW | Planning-status thresholds | `item_pivot_item_summary.py:24-35,148-149` (remaining <= 10 = planned) vs planner skipping < 100/200/500 | DRIFT | prior C6 |
| B-D20 NEW | Pivot per-item cap `item_cif_cap` / restriction plus `condition_pool` restriction pooling | `item_pivot_service.py:244-276` vs `services/condition_pool.py:46-298` | two readers of the same condition text ("NN%") | `condition_pool._parse_pct` (`:33`) vs `cif_restriction_percentage` field; different sources, not verified to agree |

## 2. Overlap map (which engine is authoritative today, per owner decisions)

```mermaid
flowchart TB
  subgraph Authority
    P[Item Pivot: item_pivot_service - canonical per owner]
    L[Live planner: sion_planning_execution + canonical_planning_service]
  end
  subgraph Candidates_to_retire
    E[e132_plan / e126_plan hard-coded]
    S[split_by_percentage_planner v2]
    V[percentage_group_solver v1 solve_percentage_group]
    D[item_pivot_report dead tail]
  end
  subgraph Parallel_readers
    IR[views/item_report.py - not D1-D3]
    FE[frontend itemPivotReportUtils]
  end
  E -.seed names only.-> L
  S -.placeholder.-> L
  V -.no caller.-> L
  D -.unreachable.-> P
  IR -.disagrees.-> P
  FE -.re-aggregates.-> P
```

## 3. Suggested consolidation order (proposal only; each item needs owner OK and a test)

1. Delete-safe after dependents grep and owner OK: dead tail in `views/item_pivot_report.py`, `solve_percentage_group`, `split_by_percentage_planner.py` placeholder (check `grep '^backend/apps/license/services/...' .claude/index/dependents.tsv` first).
2. Add parity test: `e132_plan` vs live planner on the same 40/60 record (design exists: `docs/sion-unification/07-test-strategy.md:14`); then decide whether `e132_plan` is documentation-only.
3. Single shared HSN normaliser with per-engine wrapper, only if leaf behaviour can be proven unchanged (`tests/test_sion_rule_isolation_audit`).
4. Server-side Item Summary totals as the only aggregator; frontend consumes (F5/F6 in the audit part).
5. Constants module for 200/500/100 and CIF-restriction options (backend source of truth, exposed to UI). Values unchanged.

## 4. Not checked
Whether any other caller of `e126_plan`/`e5_plan`/`norm_plan` still reaches production paths (index grep not run for each); frontend duplicates beyond the three cited; Item Report duplicates (another part); quantity of dead code after `views/item_pivot_report.py:793` (taken from prior audit, not recounted).
