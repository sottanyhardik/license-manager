from datetime import date, timedelta
from decimal import Decimal

import pytest

from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel
from apps.license.models import ImportItemNameOverride, LicenseDetailsModel, LicenseImportItemsModel
from apps.license.services.classification_facade import CONFLICT, MAPPED, UNMAPPED, classify_import_items

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    company = CompanyModel.objects.create(iec="9300000001", name="Facade Co")
    lic = LicenseDetailsModel.objects.create(
        exporter=company, license_number="FAC-1", license_date=date.today(),
        license_expiry_date=date.today() + timedelta(days=30),
    )
    hs = HSCodeModel.objects.create(hs_code="001701", product_description="Sugar", unit_price=Decimal("2"), unit="kg")

    def item(n):
        return LicenseImportItemsModel.objects.create(
            license=lic, serial_number=n, hs_code=hs, description=f"Sugar {n}", unit="kg",
            quantity=Decimal("1.000"), available_quantity=Decimal("1.000"),
        )
    return item, lambda name: ItemNameModel.objects.create(name=name)


def test_unique_link_is_mapped_conflict_is_flagged_unlinked_is_kept(world):
    item, name = world
    one, two, none = item(1), item(2), item(3)
    a, b = name("SUGAR A"), name("SUGAR B")
    one.items.add(a)
    two.items.add(a, b)
    res = classify_import_items([one, two, none])
    assert res[one.pk].status == MAPPED and res[one.pk].item_name == "SUGAR A" and res[one.pk].source == "LEGACY_LINK"
    assert res[two.pk].status == CONFLICT and res[two.pk].item_name == ""
    assert res[none.pk].status == UNMAPPED and res[none.pk].reason == "no_item_name"
    assert len(res) == 3  # nothing dropped


def test_row_override_is_the_deciding_source(world):
    item, name = world
    row, a = item(1), name("SUGAR A")
    row.items.add(a)
    ImportItemNameOverride.objects.create(import_item=row, item_ids=[a.pk])
    res = classify_import_items([row])[row.pk]
    assert res.status == MAPPED and res.source == "ROW_OVERRIDE"
