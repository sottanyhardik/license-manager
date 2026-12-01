import json

import pytest
from django.core.exceptions import ValidationError

from apps.license.services.item_report_matching import parse_rule


@pytest.mark.parametrize(("field", "operator", "value", "context", "expected"), [
    ("PRODUCT_DESCRIPTION", "CONTAINS", "strasse", {"description": "Straße"}, True),
    ("PRODUCT_DESCRIPTION", "NOT_CONTAINS", "oil", {"description": "Wheat"}, True),
    ("PRODUCT_DESCRIPTION", "EQUALS", "wheat flour", {"description": "WHEAT  FLOUR"}, True),
    ("PRODUCT_DESCRIPTION", "NOT_EQUALS", "rice", {"description": "wheat"}, True),
    ("PRODUCT_DESCRIPTION", "STARTS_WITH", "wh", {"description": "Wheat"}, True),
    ("HSN", "STARTS_WITH", "0012", {"hs_code": "00-123"}, True),
    ("HSN", "EQUALS", "0012", {"hs_code": "12"}, False),
    ("HSN", "NOT_EQUALS", "12", {"hs_code": "0012"}, True),
    ("HSN", "CONTAINS", "01", {"hs_code": "0012"}, True),
    ("norm", "EQUALS", "e1", {"norm": "E1"}, True),
    ("norm", "NOT_EQUALS", "E1", {"norm": "e1"}, False),
    ("norm", "IS_EMPTY", "", {"norm": None}, True),
    ("norm", "IS_NOT_EMPTY", "", {"norm": "E1"}, True),
])
def test_report_operators(field, operator, value, context, expected):
    rule = parse_rule(json.dumps({"field": field, "comparator": operator, "value": value}))
    assert rule(context) is expected


@pytest.mark.parametrize("value", [
    '{"field":"HSN","comparator":"STARTS_WITH","value":""}',
    '{"field":"HSN","comparator":"IS_EMPTY","value":""}',
    '{"operator":"AND","conditions":[null]}',
    '{"field":[],"comparator":"EQUALS","value":"x"}',
])
def test_invalid_conditions(value):
    with pytest.raises(ValidationError):
        parse_rule(value)


def test_nested_empty_groups_are_pruned_by_planning_normalization():
    rule = parse_rule('{"operator":"OR","conditions":[{"operator":"AND","conditions":[]}]}')
    assert rule({"description": "anything"}) is False
