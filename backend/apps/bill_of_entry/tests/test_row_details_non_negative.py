from decimal import Decimal

import pytest

from apps.bill_of_entry.serializers import RowDetailsSerializer


@pytest.mark.parametrize("field,value", [("cif_fc", "-0.01"), ("cif_inr", "-1.00"), ("qty", "-0.001")])
def test_negative_debit_values_are_rejected(field, value):
    data = {"cif_fc": "10.00", "cif_inr": "10.00", "qty": "1.000", field: value}
    s = RowDetailsSerializer(data=data)
    s.is_valid()
    assert field in s.errors


def test_zero_and_positive_values_pass_field_validation():
    s = RowDetailsSerializer(data={"cif_fc": "0.00", "cif_inr": "0.00", "qty": Decimal("0.000")})
    s.is_valid()
    assert not {"cif_fc", "cif_inr", "qty"} & set(s.errors)
