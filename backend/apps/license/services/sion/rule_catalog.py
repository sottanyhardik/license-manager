"""Read-only view over both rule families (planning + pivot) and a "why did this line land here" explainer.

No writes and no allocation logic: matching goes through the two existing engines, and the split
preview only applies the stored percentages with Decimal math (real allocation stays in the planner).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from django.core.exceptions import ValidationError

from apps.license.services import pivot_rule_engine, sion_rule_engine

Q3 = Decimal("0.001")
KINDS = ("planning", "pivot")


@dataclass(frozen=True)
class SplitRow:
    import_item_id: int
    item_name: str
    percentage: Decimal
    unit_price: Optional[Decimal]


@dataclass(frozen=True)
class RuleView:
    kind: str
    id: Optional[int]
    norm: str
    name: str
    priority: int
    is_active: bool
    strategy: Optional[str] = None
    category: Optional[str] = None
    condition: dict = field(default_factory=dict)
    split_rows: tuple = ()


@dataclass(frozen=True)
class ExplainResult:
    planning: list
    pivot: Optional[dict]
    split_preview: list


def _planning(norm, active_only):
    from apps.license.models import SionPlanningRule

    qs = SionPlanningRule.objects.select_related("sion").prefetch_related("percentage_rows__import_item")
    if norm:
        qs = qs.filter(sion__norm_class=norm)
    if active_only:
        qs = qs.filter(is_active=True)
    for r in qs.order_by("sion__norm_class", "priority", "pk"):
        rows = tuple(
            SplitRow(p.import_item_id, p.import_item.name, p.percentage, p.unit_price)
            for p in r.percentage_rows.all()
        ) if r.strategy == "SPLIT_BY_PERCENT" or r.rule_type == "SPLIT_BY_PERCENTAGE" else ()
        yield RuleView("planning", r.pk, r.sion.norm_class, r.name, r.priority, r.is_active,
                       strategy=r.rule_type, condition=r.expression, split_rows=rows)


def _pivot(norm, active_only):
    from apps.license.models import PivotCategoryRule

    qs = PivotCategoryRule.objects.all()
    if norm:
        qs = qs.filter(norm_scope=norm)
    if active_only:
        qs = qs.filter(is_active=True)
    for r in qs:
        yield RuleView("pivot", r.pk, r.norm_scope, r.key or r.category, r.priority, r.is_active,
                       category=r.category, condition=r.condition)


def list_rules(norm: Optional[str] = None, *, kinds=KINDS, active_only: bool = True) -> list[RuleView]:
    norm = (norm or "").strip().upper() or None
    out: list[RuleView] = []
    if "planning" in kinds:
        out += _planning(norm, active_only)
    if "pivot" in kinds:
        out += _pivot(norm, active_only)
    return out


def explain_line(*, norm: str, hs_code: str = "", description: str = "",
                 quantity: Optional[Decimal] = None, cif: Optional[Decimal] = None) -> ExplainResult:
    norm = (norm or "").strip().upper()
    ctx = {"hs_code": hs_code or "", "description": description or "",
           "available_qty": quantity, "total_qty": quantity, "cif_fc": cif}
    planning, split = [], []
    for r in _planning(norm, True):
        try:
            hit = sion_rule_engine.evaluate_expression(r.condition, ctx)
        except ValidationError:
            hit = False
        if not hit:
            continue
        planning.append({"id": r.id, "name": r.name, "priority": r.priority, "strategy": r.strategy,
                         "split_rows": [vars(s) for s in r.split_rows]})
        # Priority guard: order is (priority, pk); first hit wins, later hits are shadowed.
        planning[-1]["role"] = "WINNER" if len(planning) == 1 else "SHADOWED"
        # A percentage split that a non-split rule pre-empts is flagged, never silently reordered.
        planning[-1]["conflict"] = bool(r.split_rows) and not planning[0]["split_rows"]
        if r.split_rows and not split:  # first matching split rule, as the planner's priority order would pick
            for s in r.split_rows:
                share = s.percentage / Decimal("100")
                split.append({
                    "item": s.item_name, "percentage": s.percentage,
                    "quantity": (quantity * share).quantize(Q3, ROUND_HALF_UP) if quantity is not None else None,
                    "cif": (cif * share).quantize(Q3, ROUND_HALF_UP) if cif is not None else None,
                })
    m = pivot_rule_engine.classify_scope(norm, hs_code, description, norm)
    pivot = {"category": m.category, "rule_key": m.rule_key, "status": m.status, "reason": m.reason} \
        if m.status != pivot_rule_engine.UNMATCHED else None
    return ExplainResult(planning, pivot, split)
