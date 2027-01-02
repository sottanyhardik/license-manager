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
    # CIF-short keeps quantity: rate drops to the 50% floor (5/kg), so 50 CIF funds 10 kg, not 5.
    assert Decimal(line["new_planned_quantity"]) == Decimal("10.000")
    assert Decimal(line["new_planned_cif"]) == Decimal("50.00")


@pytest.mark.django_db
def test_cif_short_never_drops_rate_below_floor(planned_world):
    lic, sion = planned_world
    line = _calc(lic, sion, Decimal("20.00"))["lines"][0]
    assert Decimal(line["new_planned_quantity"]) == Decimal("4.000")  # 20 / (10 * 0.50)
    assert Decimal(line["new_planned_cif"]) == Decimal("20.00")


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


@pytest.mark.django_db
def test_scoped_save_uses_canonical_writer_and_keeps_other_sion_plans(planned_world):
    from apps.license.models import LicenseItemPlan
    lic, sion = planned_world
    item_row = lic.import_license.get()
    kept = LicenseItemPlan.objects.create(
        license=lic, import_item=item_row, planned_quantity=Decimal("1"), unit_price=Decimal("1"),
        planned_cif_fc=Decimal("1"), remaining_quantity=Decimal("1"), remaining_cif_fc=Decimal("1"))
    with patch.object(LicenseDetailsModel, "get_balance_cif", new_callable=PropertyMock, return_value=Decimal("50.00")):
        version = ScopedSionPlanningService.preview(lic.license_number, sion.norm_class)["preview_version"]
        ScopedSionPlanningService.save(lic.license_number, sion.norm_class, version)
    saved = LicenseItemPlan.objects.get(license=lic, planning_rule__sion=sion)
    assert saved.item_name.name == "OVERDRAFT ITEM"
    assert saved.planning_rule_priority == 1
    assert (saved.planned_quantity, saved.planned_cif_fc, saved.remaining_quantity) == (Decimal("10.000"), Decimal("50.00"), Decimal("10.000"))
    assert LicenseItemPlan.objects.filter(pk=kept.pk).exists()  # unrelated plan row untouched
