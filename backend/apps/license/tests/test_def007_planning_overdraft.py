"""DEF-007 review follow-ups: an overdrawn (negative-balance) licence must plan/offer nothing, never negative values."""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import PropertyMock, patch

import pytest

from apps.core.models import CompanyModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseImportItemsModel, SionPlanningRule
from apps.license.services.scoped_sion_planning import ScopedSionPlanningService


@pytest.fixture
def planned_world(db):
    head = HeadSIONNormsModel.objects.create(name="OVERDRAFT head")
    sion = SionNormClassModel.objects.create(head_norm=head, norm_class="E5", is_active=True)
    item, _ = ItemNameModel.objects.get_or_create(name="OVERDRAFT ITEM")
    company = CompanyModel.objects.create(iec="5333333333", name="Overdraft Co")
    lic = LicenseDetailsModel.objects.create(
        license_number="OVD-001", license_date=date.today() - timedelta(days=5),
        license_expiry_date=date.today() + timedelta(days=300), exporter=company)
    row = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, description="Overdraft row",
        quantity=Decimal("100.000"), available_quantity=Decimal("100.000"))
    row.items.add(item)
    SionPlanningRule.objects.create(
        sion=sion, import_item=item, name="overdraft rule", unit="KG", max_unit_price=Decimal("10.00"),
        priority=1)
    return lic, sion


def _calc(lic, sion, balance):
    with patch.object(LicenseDetailsModel, "get_balance_cif", new_callable=PropertyMock, return_value=balance):
        return ScopedSionPlanningService._calculate(lic, sion)


@pytest.mark.django_db
def test_positive_balance_still_plans_what_it_can_afford(planned_world):
    lic, sion = planned_world
    result = _calc(lic, sion, Decimal("50.00"))
    line = result["lines"][0]
    assert Decimal(line["new_planned_quantity"]) == Decimal("5.000")  # 50 CIF / 10 per kg
    assert Decimal(line["new_planned_cif"]) == Decimal("50.00")


@pytest.mark.django_db
def test_overdrawn_licence_plans_nothing_and_never_goes_negative(planned_world):
    lic, sion = planned_world
    result = _calc(lic, sion, Decimal("-500.00"))
    assert Decimal(result["balance_cif"]) == 0
    assert Decimal(result["grand_totals"]["remaining_cif"]) == 0
    for line in result["lines"]:
        assert Decimal(line["new_planned_quantity"]) == 0
        assert Decimal(line["new_planned_cif"]) == 0
        assert Decimal(line["opening_balance_cif"]) >= 0 and Decimal(line["closing_balance_cif"]) >= 0
        assert line["priority_status"] == "PARTIALLY_PLANNED_CIF_EXHAUSTED"
