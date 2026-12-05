from decimal import Decimal

import pytest

from apps.license.services.condition_pool import parse_condition_percentage


@pytest.mark.parametrize(
    ("condition_type", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("AU", None),
        ("OPEN", None),
        ("malformed%value", None),
        ("%", None),
        ("0%", Decimal("0")),
        ("-5%", Decimal("-5")),
        ("2%", Decimal("2")),
        ("  12.50%  ", Decimal("12.50")),
    ],
)
def test_parse_condition_percentage_preserves_existing_parser_contract(condition_type, expected):
    assert parse_condition_percentage(condition_type) == expected
