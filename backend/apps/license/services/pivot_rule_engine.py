"""Evaluate the Item Pivot classification rules (DB rows, or code defaults while the table is empty).

A rule's condition is JSON walked as data, never evaluated as code. Rules for one scope are
run stage by stage (then by priority). A FIRST stage returns the first matching rule; a UNIQUE
stage returns only when every matching rule names the same single category, otherwise the next
stage runs. An AMBIGUOUS match stops classification and leaves the line unclassified.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from itertools import groupby
from typing import Optional

from django.core.exceptions import ValidationError

from apps.license.services.sion.condition_tree import MAX_DEPTH, MAX_NODES, evaluate_tree, validate_tree  # noqa: F401
from apps.license.services.pivot_rule_defaults import (
    AMBIGUOUS, CONFIRMED, UNIQUE, RuleRow, default_column_order, default_rules,
)

logger = logging.getLogger(__name__)

UNMATCHED = "UNMATCHED"
_RECHECK_SECONDS = 2.0


@dataclass(frozen=True)
class Match:
    category: Optional[str]
    rule_key: str
    status: str
    reason: str
    multi_product: bool = False


NO_MATCH = Match(None, "", UNMATCHED, "")


# ---- text normalisation (three views of the same line, as the old classifiers used) --------
def _norm_hsn(value) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").strip().lower())


@lru_cache(maxsize=512)
def _regex(pattern: str, flags: int = 0) -> re.Pattern:
    return re.compile(pattern, flags)


class _Ctx:
    def __init__(self, hs_code, description, norm):
        self.hsn = _norm_hsn(hs_code)
        self.hsn_digits = re.sub(r"\D", "", hs_code or "")
        self.text = " ".join((description or "").strip().lower().split())          # E5 view
        self.fold = " ".join(re.sub(r"[^a-z0-9%]+", " ", (description or "").lower()).split())  # A3627 view
        self.name = self.fold.upper()                                              # C969 view
        self.norm = (norm or "").strip().upper()


def _keyword_in(keyword: str, text: str) -> bool:
    # A purely numeric keyword is an HSN prefix: it matches only where a number starts.
    if keyword.isdigit():
        return _regex(rf"(?<!\d){keyword}").search(text) is not None
    return keyword.lower() in text


def _word_in(word: str, text: str) -> bool:
    return _regex(rf"(?<![a-z0-9]){re.escape(word.lower())}(?![a-z0-9])").search(text) is not None


_LEAVES = {
    "always": lambda c, v: True,
    "hsn_prefix": lambda c, v: any(c.hsn.startswith(_norm_hsn(p)) for p in v),
    "hsn_equals": lambda c, v: c.hsn in {_norm_hsn(p) for p in v},
    "text_any": lambda c, v: any(_keyword_in(k, c.text) for k in v),
    "text_word": lambda c, v: any(_word_in(w, c.text) for w in v),
    "phrase_any": lambda c, v: any(p in c.fold for p in v),
    "phrase_word": lambda c, v: any(_word_in(w, c.fold) for w in v),
    "phrase_regex": lambda c, v: any(_regex(p).search(c.fold) for p in v),
    "name_regex": lambda c, v: any(_regex(rf"(?<![A-Z])(?:{p})(?![A-Z])").search(c.name) for p in v),
    "name_regex_start": lambda c, v: any(_regex(rf"(?<![A-Z])(?:{p})").search(c.name) for p in v),
    "name_equals": lambda c, v: c.name in {str(x).upper() for x in v},
    "norm_equals": lambda c, v: c.norm in {str(x).strip().upper() for x in v},
}
_REGEX_LEAVES = {"phrase_regex", "name_regex", "name_regex_start"}


def _group(node: dict):
    operator = str(node.get("operator", "")).upper()
    return (operator.lower(), node.get("conditions") or []) if operator else None


def evaluate(node: dict, ctx: _Ctx) -> bool:
    return evaluate_tree(node, group=_group, leaf=lambda n: _LEAVES[n["op"]](ctx, n.get("value") or []))


def _validate_group(n: dict, depth: int):
    operator = str(n.get("operator", "")).upper()
    if not operator:
        return None
    kids = n.get("conditions")
    if operator not in {"AND", "OR", "NOT"} or not isinstance(kids, list):
        raise ValidationError("Group needs operator AND/OR/NOT and a conditions list.")
    if operator == "NOT" and len(kids) != 1:
        raise ValidationError("NOT takes exactly one condition.")
    return kids


def _validate_leaf(n: dict) -> None:
    op, value = n.get("op"), n.get("value", [])
    if op not in _LEAVES:
        raise ValidationError(f"Unknown condition '{op}'.")
    if op != "always" and (not isinstance(value, list) or not value or not all(isinstance(x, str) for x in value)):
        raise ValidationError(f"'{op}' needs a non-empty list of text values.")
    for pattern in value if op in _REGEX_LEAVES else []:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValidationError(f"Invalid pattern {pattern!r}: {exc}")


def validate_condition(node) -> None:
    """Reject anything the evaluator would not understand. Used by the API before saving."""
    validate_tree(node, group=_validate_group, leaf=_validate_leaf, error=ValidationError,
                  too_large="Condition is too large or deeply nested.",
                  not_object="Every condition node must be an object.")


# ---- rule source: DB rows with code-default fallback, process-cached -----------------------
_cache = {"fp": None, "rules": None, "columns": None, "checked": 0.0, "scopes": {}}


def _agg(model) -> str:
    from django.db.models import Count, Max

    a = model.objects.aggregate(n=Count("id"), i=Max("id"), m=Max("modified_on"))
    return f"{a['n']}:{a['i']}:{a['m'].isoformat() if a['m'] else ''}" if a["n"] else ""


def _planning_signature() -> str:
    """Changes whenever an active planning rule is added, removed, reordered or re-pointed. Planning
    priorities are bulk-updated (no modified_on), so the values themselves are hashed."""
    import hashlib

    from apps.license.models import SionPlanningPercentageRow, SionPlanningRule

    rules = list(SionPlanningRule.objects.filter(is_active=True).values_list("id", "sion_id", "priority", "import_item_id"))
    if not rules:
        return ""
    rows = list(SionPlanningPercentageRow.objects.filter(rule__is_active=True).values_list("rule_id", "import_item_id", "priority", "id"))
    return hashlib.md5(repr((sorted(rules), sorted(rows))).encode()).hexdigest()[:12]


def _db_fingerprint() -> Optional[str]:
    from apps.license.models import PivotCategoryRule, PivotNormColumns

    rules, columns, plan = _agg(PivotCategoryRule), _agg(PivotNormColumns), _planning_signature()
    return f"db:{rules}|{columns}|plan:{plan}" if rules or columns or plan else None


def planning_column_orders() -> dict:
    """{norm: output item names} in planning-rule priority order. A split rule contributes its members in
    their own order, so VEG OIL (split) yields PALM KERNEL OIL then OLIVE OIL at the rule's position."""
    return {norm: [e["name"] for e in entries] for norm, entries in planning_column_entries().items()}


def planning_column_entries() -> dict:
    """{norm: [{"name", "rule_id", "rule_name"}]}: the planning-rule outputs behind planning_column_orders."""
    from apps.license.models import PivotNormColumns, SionPlanningRule

    stored = {r.norm_scope: [c.upper() for c in r.categories] for r in PivotNormColumns.objects.all()}
    rules = (SionPlanningRule.objects.filter(is_active=True, sion__isnull=False).select_related("sion", "import_item")
             .prefetch_related("percentage_rows__import_item").order_by("priority", "pk"))
    orders: dict = {}
    for rule in rules:
        norm = (rule.sion.norm_class or "").strip().upper()
        norm_order = stored.get(norm, [])  # members with the same priority keep the stored column order
        members = sorted(rule.percentage_rows.all(), key=lambda r: (
            r.priority, norm_order.index(r.import_item.name.upper()) if r.import_item.name.upper() in norm_order else len(norm_order), r.pk))
        names = [m.import_item.name for m in members] or ([rule.import_item.name] if rule.import_item_id else [])
        sequence = orders.setdefault(norm, [])
        for name in names:
            name = (name or "").strip()
            if name and name.upper() not in {e["name"].upper() for e in sequence}:
                sequence.append({"name": name, "rule_id": rule.pk, "rule_name": rule.name})
    return orders


def effective_column_order(norm: str) -> list:
    """The norm's columns as the pivot lays them out: planning-rule outputs first (with the rule behind each),
    then the stored columns no rule outputs, which have no planning rule."""
    from apps.license.models import PivotNormColumns

    norm = (norm or "").strip().upper()
    entries = list(planning_column_entries().get(norm, []))
    taken = {e["name"].upper() for e in entries}
    stored = PivotNormColumns.objects.filter(norm_scope=norm).values_list("categories", flat=True).first() or []
    rows = [{**e, "source": "planning_rule"} for e in entries]
    rows += [{"name": c, "rule_id": None, "rule_name": None, "source": "stored_column"} for c in stored if c.upper() not in taken]
    return rows


def with_planning_order(columns) -> tuple:
    """``columns`` ((norm, position, categories) rows) with each norm's planning-rule outputs in front, in
    planning priority. Columns no planning rule outputs keep their stored order after them."""
    orders = planning_column_orders()
    if not orders:
        return tuple(columns)
    merged, seen = [], set()
    for norm, position, categories in columns:
        lead = orders.get(norm, [])
        taken = {n.upper() for n in lead}
        merged.append((norm, position, tuple(lead) + tuple(c for c in categories if c.upper() not in taken)))
        seen.add(norm)
    merged.extend((norm, 1000, tuple(lead)) for norm, lead in orders.items() if norm not in seen)
    return tuple(merged)


def _row(rule) -> RuleRow:
    return RuleRow(
        category=rule.category, condition=rule.condition, norm_scope=rule.norm_scope, stage=rule.stage,
        priority=rule.priority, outcome=rule.outcome, resolution=rule.resolution, key=rule.key,
        reason=rule.reason, multi_signals=tuple(rule.multi_signals or ()), sort_order=rule.sort_order,
    )


def clear_cache() -> None:
    _cache.update(fp=None, rules=None, columns=None, checked=0.0, scopes={})


def rules_fingerprint() -> str:
    """Changes whenever a rule or a column order is added, edited, (de)activated or deleted.
    Part of the report cache key."""
    _rules()
    return _cache["fp"] or "defaults"


def _load() -> None:
    from apps.license.models import PivotCategoryRule, PivotNormColumns

    fp = _db_fingerprint()
    if _cache["rules"] is not None and fp == _cache["fp"]:
        return
    rules = tuple(_row(r) for r in PivotCategoryRule.objects.filter(is_active=True)) if fp and _agg(PivotCategoryRule) else default_rules()
    columns = tuple((c.norm_scope, c.position, tuple(c.categories)) for c in PivotNormColumns.objects.all()) \
        if fp and _agg(PivotNormColumns) else default_column_order()
    columns = with_planning_order(columns)
    _cache.update(fp=fp, rules=rules, columns=columns, scopes={})


def _rules() -> tuple[RuleRow, ...]:
    now = time.monotonic()
    if _cache["rules"] is not None and now - _cache["checked"] < _RECHECK_SECONDS:
        return _cache["rules"]
    try:
        _load()
    except Exception:  # DB unavailable (e.g. unit tests without DB): the defaults are the same rules
        logger.warning("Pivot rules: database unavailable, using code defaults", exc_info=True)
        if _cache["rules"] is None:
            _cache.update(fp=None, rules=default_rules(), columns=default_column_order(), scopes={})
    _cache["checked"] = now
    return _cache["rules"]


def rules_for(scope: str, rules: Optional[tuple[RuleRow, ...]] = None) -> list[RuleRow]:
    """Active rules owned by ``scope`` in evaluation order. ``rules`` evaluates a what-if set instead of
    the live one (used by the change preview); it never touches the shared cache."""
    scope = (scope or "").strip().upper()
    if rules is not None:
        return sorted((r for r in rules if r.norm_scope == scope), key=lambda r: (r.stage, r.priority))
    live = _rules()  # refreshes (and empties) the per-scope memo when the rule set changed
    if scope not in _cache["scopes"]:
        _cache["scopes"][scope] = sorted((r for r in live if r.norm_scope == scope), key=lambda r: (r.stage, r.priority))
    return _cache["scopes"][scope]


def has_rules_for(scope: str, rules: Optional[tuple[RuleRow, ...]] = None) -> bool:
    return bool(rules_for(scope, rules))


# ---- classification -------------------------------------------------------------------------
def _match(rule: RuleRow, ctx: _Ctx) -> Match:
    key = rule.key.replace("{hsn}", ctx.hsn_digits or "WOOD")
    multi = sum(1 for c in rule.multi_signals if evaluate(c, ctx)) > 1
    status = AMBIGUOUS if rule.outcome == AMBIGUOUS else CONFIRMED
    return Match(None if status == AMBIGUOUS else rule.category, key, status, rule.reason, multi)


def classify_scope(scope: str, hs_code, description, norm: str = "", rules: Optional[tuple[RuleRow, ...]] = None) -> Match:
    """Run the rules owned by ``scope`` ("" = generic). ``norm`` is the line's SION norm.
    ``rules`` evaluates a what-if rule set instead of the live one."""
    ctx = _Ctx(hs_code, description, norm or scope)
    for _stage, group in groupby(rules_for(scope, rules), key=lambda r: r.stage):
        group = list(group)
        if group[0].resolution == UNIQUE:
            hits = [r for r in group if evaluate(r.condition, ctx)]
            if hits and len({r.category for r in hits}) == 1:
                return _match(hits[0], ctx)
            continue
        for rule in group:
            if evaluate(rule.condition, ctx):
                return _match(rule, ctx)
    return NO_MATCH


# ---- column display order -------------------------------------------------------------------
def category_sort_order(category: Optional[str]) -> int:
    """Fallback display order of a category: its generic rule's sort_order, 99 if unknown, 999 for none."""
    if not category:
        return 999
    return {r.category: r.sort_order for r in rules_for("")}.get(category, 99)


def pivot_category_sort_key(category: Optional[str], norm: str = "", columns=None) -> tuple:
    """Column sort key under a SION norm: (block, position).

    A configured norm's categories sort inside that norm's block, first by its listed order, then by
    the fallback order. Blocks never interleave. Norms without a row come after every block, one
    block per SION, each in the fallback order.
    ``columns`` ((norm, position, categories) rows) sorts under a what-if column order instead of the live one.
    """
    live = _rules() and _cache["columns"]
    norm = (norm or "").strip().upper()
    blocks = sorted(columns if columns is not None else live, key=lambda c: (c[1], c[0]))
    names = [c[0] for c in blocks]
    if norm not in names:
        return (len(blocks), norm, category_sort_order(category))
    sequence = [c.upper() for c in blocks[names.index(norm)][2]]
    block = names.index(norm)
    if category and category.upper() in sequence:
        return (block, sequence.index(category.upper()))
    return (block, len(sequence) + category_sort_order(category))
