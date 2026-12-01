"""Shared import-row predicates for both Item Report views."""
import json
from itertools import groupby

from django.core.exceptions import ValidationError
from django.db.models import Q

from apps.license.services.sion_rule_engine import FIELD_ALIASES, _op, compile_expression, normalize_expression

OPERATORS = {
    "description": {"contains", "not_contains", "eq", "ne", "starts_with"},
    "hs_code": {"starts_with", "eq", "ne", "contains"},
    "norm": {"eq", "ne", "is_empty", "is_not_empty"},
}


def parse_rule(value):
    if not value:
        return None
    try:
        expression = normalize_expression(json.loads(value))
    except (ValueError, RecursionError) as exc:
        raise ValidationError("Invalid rule JSON.") from exc

    def adapt(node):
        if node.get("operator") in ("AND", "OR"):
            return {**node, "conditions": [adapt(child) for child in node["conditions"]]}
        field = node.get("field")
        if not isinstance(field, str):
            raise ValidationError("Unsupported Item Report field.")
        field = FIELD_ALIASES.get(field, field)
        operator = _op(node)
        value = node.get("value")
        if operator not in OPERATORS.get(field, ()):
            raise ValidationError("Unsupported Item Report field or operator.")
        if operator in ("is_empty", "is_not_empty"):
            operator, value = ("eq" if operator == "is_empty" else "ne"), ""
        elif not isinstance(value, str) or not value.strip():
            raise ValidationError("Enter a value for each condition.")
        return {"field": field, "comparator": operator, "value": value}

    return compile_expression(adapt(expression), extra_fields={"norm"})


def match_items(items, search="", rule=None, *, restricted=None):
    if restricted in ("true", "false"):
        items = items.filter(is_restricted=restricted == "true")
    if search:
        items = items.filter(Q(description__icontains=search) | Q(hs_code__hs_code__startswith=search))
    if rule is None:
        return items
    # Stream the canonical name links. Evaluate a rule against each distinct
    # SION context for the import row, including an empty context if unmapped.
    candidates = items.order_by("pk").values_list(
        "pk", "description", "hs_code__hs_code", "items__sion_norm_class__norm_class",
    )
    matches = []
    for pk, rows in groupby(candidates.iterator(chunk_size=2000), key=lambda row: row[0]):
        _, description, hsn, first_norm = next(rows)
        norms = {norm for _, _, _, norm in rows if norm}
        if first_norm:
            norms.add(first_norm)
        if any(rule({"description": description, "hs_code": hsn, "norm": norm}) for norm in norms or {None}):
            matches.append(pk)
    return items.filter(pk__in=matches)


def report_page(query):
    if "page" not in query and "page_size" not in query:
        return None
    try:
        page = int(query.get("page", 1))
        size = int(query.get("page_size", 50))
    except ValueError as exc:
        raise ValidationError("Page and page size must be integers.") from exc
    if page < 1 or not 1 <= size <= 200:
        raise ValidationError("Page must be positive and page size must be between 1 and 200.")
    return page, size


def apply_report_page(report, field, pagination):
    if pagination is None:
        return report
    page, size = pagination
    rows = report[field]
    start = (page - 1) * size
    return {**report, field: rows[start:start + size], "page": page, "page_size": size, "count": len(rows)}
