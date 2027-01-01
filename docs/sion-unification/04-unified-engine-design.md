# 04 - Unified engine design (smallest viable unification)

Inputs: 01 (audit), 02 (duplicates), 03 (DB). Decision basis: code read by the audit agents; the design adds nothing that already exists.

## 1. Decision summary
| Question | Decision |
|---|---|
| Merge `PivotCategoryRule` and `SionPlanningRule` tables? | NO. Different questions (label vs allocate). No shared columns beyond the condition JSON. |
| Merge the two rule engines? | NO. Only the boolean-tree walker + limits (MAX_NODES 128 / MAX_DEPTH 12, empty AND/OR = no match) are shared. Leaf vocabularies stay separate; pivot keeps regex/`fold`/`name` leaves, planning keeps numeric/field leaves. |
| New module? | One small package `backend/apps/license/services/sion/` with `condition_tree.py` (shared walker/validator) and `rule_catalog.py` (read-side facade). Nothing equivalent exists (`sion_rule_engine` and `pivot_rule_engine` each have a private copy of the walker). |
| Single source of truth for the E132 40/60 split | `SionPlanningPercentageRow` under an E132 `SPLIT_BY_PERCENT` rule (local rule 58: PKO 40 @1.80 / CHEESE 60 @7.00). `e132_plan.py` is NOT deleted; it gets a parity test and a deprecation note only. |
| Single source of truth for product definitions | Pivot rows seeded from `product_classification.E5_PRODUCT_CONDITIONS` (via `pivot_rule_defaults`). `utils/item_matcher.py` and `e132_plan.classify_e132_record` get a parity test against it; no rewrite now. |
| Versioning/audit | Reuse. Planning rules: existing version-append (`version`, `stable_key`, `ActivityLog SION_PLANNING`). Pivot rules: existing `created_by/modified_by`; add `ActivityLog` entry type `PIVOT_RULE` on write (no new model, no new column). |

Note on naming: the strategy string is `SPLIT_BY_PERCENTAGE` in code/tests (audit 01 saw `SPLIT_BY_PERCENT` in DB summaries); contracts below use the value from `SionPlanningRule.strategy` choices verbatim. BACKEND-CORE must confirm with a grep before coding.

## 2. What each side keeps
- Planning keeps: `sion_planning_execution` (only live planner), `CanonicalPlanningService`, solvers, `SionRulePriorityService`, versioned rule table, `/sion-planning-rules/`.
- Pivot keeps: `pivot_rule_engine` (stages, FIRST/UNIQUE, AMBIGUOUS, cache fingerprint), `PivotNormColumns`, `/pivot-category-rules/`, `/pivot-column-orders/`, `classify_product` facade.
- Pivot continues to READ planning (CIF caps in `item_pivot_service`); planning never reads pivot rules. Direction stays one-way.

## 3. Explicitly NOT merged (and why)
1. Tables/FKs: no overlapping columns; planning rows are PROTECT-linked to SION and ItemNameModel, pivot is string-scoped.
2. Pivot `stage`/`outcome=AMBIGUOUS`/`resolution=UNIQUE`/`multi_signals`: report-only semantics.
3. `PivotNormColumns`, `rules_fingerprint` cache key.
4. `output_item_resolver` (ItemNameModel creation): no pivot counterpart.
5. Leaf ops: numeric-keyword-as-HSN-prefix and `fold` normalisation differ from `_normalized_text`; swapping changes report columns and Excel export.
6. Legacy planners (`e126_plan`, `e132_plan`, `e5_plan`, `milk_planner`, ...): not touched; flagged only.
7. Editor UI: one shared `ConditionEditor` is a FRONTEND follow-up (phase 2), gated on the shared walker and a leaf-vocabulary contract; not in this delivery.

## 4. Shared Python interfaces (new)
```python
# backend/apps/license/services/sion/condition_tree.py
from dataclasses import dataclass
from typing import Any, Callable, Iterable

MAX_NODES = 128
MAX_DEPTH = 12

class ConditionError(ValueError):
    """Shape/limit violation. Each engine re-raises its own existing error type."""

@dataclass(frozen=True)
class TreeSpec:
    bool_ops: dict[str, str]            # engine spelling -> canonical 'and'|'or'|'not' (pivot 'AND', planning 'and')
    children_key: str                   # e.g. 'children' / 'items' - whatever each engine already uses
    is_leaf: Callable[[dict], bool]

def validate_tree(node: Any, spec: TreeSpec, validate_leaf: Callable[[dict], None]) -> None:
    """Enforces MAX_NODES/MAX_DEPTH, dict shape, NOT arity 1; calls validate_leaf per leaf."""

def evaluate_tree(node: dict, spec: TreeSpec, eval_leaf: Callable[[dict], bool]) -> bool:
    """AND/OR/NOT walk. Empty AND/OR -> False (matches both engines today)."""
```
Both `pivot_rule_engine.evaluate/validate_condition` and `sion_rule_engine.evaluate_expression/validate_expression` become thin delegates; public names and exceptions unchanged. Gate: existing tests `test_pivot_category_rules`, `test_sion_generic_rule_engine`, `test_sion_rule_engine_qa` pass unmodified plus a walker equivalence corpus (07).

```python
# backend/apps/license/services/sion/rule_catalog.py  (read-side facade, no writes)
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class SplitRow:
    import_item_id: int
    item_name: str
    percentage: Decimal      # 3dp-safe, Decimal only
    unit_price: Decimal | None

@dataclass(frozen=True)
class RuleView:
    kind: str                # 'planning' | 'pivot'
    id: int
    norm: str                # SION norm code or pivot norm_scope ('' = generic)
    name: str
    priority: int
    is_active: bool
    strategy: str | None     # planning only
    category: str | None     # pivot only
    condition: dict          # planning.expression or pivot.condition, as stored
    split_rows: tuple[SplitRow, ...]   # planning SPLIT_BY_PERCENTAGE only
    version: int | None

def list_rules(norm: str | None = None, *, kinds=("planning", "pivot"), active_only=True) -> list[RuleView]: ...

@dataclass(frozen=True)
class ExplainResult:
    planning: list[dict]     # rules matched for the line, in priority order, with strategy/split rows
    pivot: dict | None       # {category, rule_id, stage, outcome}
    split_preview: list[dict]  # [{item, percentage, quantity, cif}] computed with Decimal from given qty

def explain_line(*, norm: str, hs_code: str, description: str,
                 quantity: Decimal | None = None, cif: Decimal | None = None) -> ExplainResult: ...
```
`explain_line` calls `sion_rule_engine.evaluate_expression` (via `_item_context`-style context), `pivot_rule_engine.classify_scope`, and `SplitAllocationPreview` logic already in planning (`percentage_group_solver`); it must not re-implement allocation. If the planner has no pure preview function, explain returns percentages only and no quantities (shortcut: documented, upgrade later).

## 5. E132 40/60 handling
No pivot-side E132 rows exist (0 locally); rules "80/69/81" do not exist (max id 79; 69 = standalone PKO STANDARD). The real split = rule 58 percentage rows. Work:
- Fixture factory `make_e132_veg_oil_split()` in tests creating an E132 SION, `SPLIT_BY_PERCENTAGE` rule and two percentage rows (PKO 40 @1.80, CHEESE 60 @7.00), mirroring rule 58. No ids hard-coded.
- Parity test: `e132_plan._split_veg_oil_record` vs planner output on the same fixture. If outputs differ, record the difference (do not change either engine in this delivery).
- Data smell (active split 58 + standalone CHEESE 39 + PKO 69): owner decision; reported, not fixed here.

## 6. Migration plan (additive, reversible)
Goal: none required for core. Optional, in order:
1. `license/0061` (only if audit-on-pivot needs it): NONE. ActivityLog already exists; add a new `activity_type` string value only if the field has choices (check; if choices exist, choices change is a no-op migration).
2. No column moves, no data migration, no drops. Chain from `0060_seed_pivot_norm_columns` if a migration is later needed.
3. Dry-run only on a scratch DB (`TEST_DB_NAME` unique). Never against `lmanagement`.
Rollback = revert code; no schema change to undo.

## 7. Flow
```mermaid
flowchart LR
  subgraph Shared[services/sion]
    CT[condition_tree: validate/evaluate]
    RC[rule_catalog: list_rules / explain_line]
  end
  PE[pivot_rule_engine] --> CT
  SE[sion_rule_engine] --> CT
  RC --> PE
  RC --> SE
  RC --> PCT[percentage rows / solver preview]
  IPS[item_pivot_service] -->|classify_product| PE
  IPS -->|read CIF caps| SPR[(SionPlanningRule)]
  PLAN[sion_planning_execution] --> SE
  API1[/sion-planning-rules/] --> SPR
  API2[/pivot-category-rules/] --> PCR[(PivotCategoryRule)]
  API3[/sion-rules/ NEW/] --> RC
```

## Decision log
- **PIVOT_RULE activity-log type: approved by the owner.** `ActivityLog.module` is free text, so no migration. Create/update/delete/reorder write rows; reorder records old and new id order in `extra.before/after`.
