"""Walker equivalence corpus: limits, NOT arity, empty groups, for both engines."""
import pytest
from django.core.exceptions import ValidationError

from apps.license.services import pivot_rule_engine as pe
from apps.license.services import sion_rule_engine as se
from apps.license.services.sion import condition_tree as ct


def _chain_pivot(depth):
    node = {"op": "always"}
    for _ in range(depth):
        node = {"operator": "AND", "conditions": [node]}
    return node


def _chain_sion(depth):
    node = {"field": "HSN", "comparator": "CONTAINS", "value": "1"}
    for _ in range(depth):
        node = {"operator": "AND", "conditions": [node]}
    return node


def test_limits_constants_unchanged():
    assert (ct.MAX_NODES, ct.MAX_DEPTH) == (128, 12)
    assert (pe.MAX_NODES, pe.MAX_DEPTH, se.MAX_NODES, se.MAX_DEPTH) == (128, 12, 128, 12)


def test_pivot_depth_boundary():
    pe.validate_condition(_chain_pivot(12))
    with pytest.raises(ValidationError):
        pe.validate_condition(_chain_pivot(13))


def test_sion_depth_boundary():
    se.validate_expression(_chain_sion(12))
    with pytest.raises(ValidationError):
        se.validate_expression(_chain_sion(13))


def test_pivot_node_boundary():
    def flat(n):  # root + n leaves
        return {"operator": "OR", "conditions": [{"op": "always"}] * n}
    pe.validate_condition(flat(127))
    with pytest.raises(ValidationError):
        pe.validate_condition(flat(128))


def test_sion_node_boundary():
    def flat(n):
        return {"operator": "OR", "conditions": [
            {"field": "HSN", "comparator": "CONTAINS", "value": str(i)} for i in range(n)]}
    se.validate_expression(flat(127))
    with pytest.raises(ValidationError):
        se.validate_expression(flat(128))


@pytest.mark.parametrize("bad", [[], "x", {"operator": "NOT", "conditions": []},
                                 {"operator": "NOT", "conditions": [{"op": "always"}, {"op": "always"}]},
                                 {"operator": "XOR", "conditions": [{"op": "always"}]},
                                 {"operator": "AND", "conditions": [1]}])
def test_pivot_shape_errors(bad):
    with pytest.raises(ValidationError):
        pe.validate_condition(bad)


def _ctx(hs="15132110", desc="Vegetable oil"):
    return pe._Ctx(hs, desc, "E132")


@pytest.mark.parametrize("node,expected", [
    ({"op": "always"}, True),
    ({"operator": "AND", "conditions": []}, False),   # empty AND is False, not vacuous truth
    ({"operator": "OR", "conditions": []}, False),
    ({"operator": "NOT", "conditions": []}, False),
    ({"operator": "NOT", "conditions": [{"op": "always"}]}, False),
    ({"operator": "AND", "conditions": [{"op": "always"}, {"op": "hsn_prefix", "value": ["1513"]}]}, True),
    ({"operator": "AND", "conditions": [{"op": "always"}, {"op": "hsn_prefix", "value": ["9999"]}]}, False),
    ({"operator": "OR", "conditions": [{"op": "hsn_prefix", "value": ["9999"]}, {"op": "text_any", "value": ["oil"]}]}, True),
    ({"operator": "NOT", "conditions": [{"op": "hsn_prefix", "value": ["9999"]}]}, True),
])
def test_pivot_evaluate_corpus(node, expected):
    assert pe.evaluate(node, _ctx()) is expected


@pytest.mark.parametrize("expr,expected", [
    ({"operator": "AND", "conditions": []}, False),
    ({"operator": "OR", "conditions": [{"field": "HSN", "comparator": "CONTAINS", "value": "9999"},
                                       {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "oil"}]}, True),
    ({"operator": "AND", "conditions": [{"field": "HSN", "comparator": "CONTAINS", "value": "1513"},
                                        {"operator": "NOT", "conditions": [
                                            {"field": "PRODUCT_DESCRIPTION", "comparator": "CONTAINS", "value": "cheese"}]}]}, True),
    ({"operator": "NOT", "conditions": [{"field": "HSN", "comparator": "CONTAINS", "value": "1513"}]}, False),
])
def test_sion_evaluate_corpus(expr, expected):
    assert se.evaluate_expression(expr, {"hs_code": "15132110", "description": "Vegetable oil"}) is expected


def test_generic_walker_rejects_non_dict_and_leaf_callback_errors():
    kw = dict(group=lambda n, d: None, leaf=lambda n: None, error=ValueError, too_large="big", not_object="obj")
    with pytest.raises(ValueError, match="obj"):
        ct.validate_tree([], **kw)
    ct.validate_tree({}, **kw)
