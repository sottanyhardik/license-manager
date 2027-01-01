"""Increment 13 (owner decision 2027-01-01): 'active' is strict in the Item/Planned reports; recently expired
licences appear only through the explicit include_recently_expired_days option."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import CompanyModel, HSCodeModel, ItemNameModel
from apps.license.models import LicenseDetailsModel, LicenseFlags, LicenseImportItemsModel, LicenseItemPlan

User = get_user_model()
PLANNED = "/api/reports/planned-report/"


@pytest.fixture
def client(db):
    user = User.objects.create_user(username="expiry-window-viewer", email="ew@example.com", password="RoleP@ssw0rd123")
    user.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return c


def _planned_item(number, expiry_offset_days, exporter, hs, name, *, active):
    lic = LicenseDetailsModel.objects.create(
        license_number=number, license_date=date.today() - timedelta(days=400),
        license_expiry_date=date.today() + timedelta(days=expiry_offset_days), exporter=exporter)
    # The nightly task clears is_active on expired licences; mimic it so the fixture is realistic.
    LicenseFlags.objects.update_or_create(license=lic, defaults={"is_active": active, "is_expired": expiry_offset_days < 0})
    item = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, description="d", hs_code=hs, quantity=Decimal("100.000"),
        available_quantity=Decimal("50.000"), available_value=Decimal("500.00"))
    item.items.set([name])
    LicenseItemPlan.objects.create(import_item=item, item_name=name, planned_quantity=Decimal("10.000"),
                                   unit_price=Decimal("5.00"), planned_cif_fc=Decimal("50.00"))
    return item.id


@pytest.mark.django_db
def test_planned_report_active_is_strict_and_window_is_explicit(client):
    co = CompanyModel.objects.create(iec="4222222222", name="Expiry Window Co")
    hs = HSCodeModel.objects.create(hs_code="19053100", product_description="Biscuits")
    name = ItemNameModel.objects.create(name="Wheat - expiry window")
    live = _planned_item("EW-LIVE", 30, co, hs, name, active=True)
    y3 = _planned_item("EW-EXPIRED-3D", -3, co, hs, name, active=False)
    y40 = _planned_item("EW-EXPIRED-40D", -40, co, hs, name, active=False)

    ids = lambda params: {r["id"] for r in client.get(PLANNED, {"min_balance": 0, **params}).json()["items"]}
    assert ids({}) == {live}                                                  # strict default: no hidden 30-day grace
    assert ids({"include_recently_expired_days": 5}) == {live, y3}           # explicit window
    assert ids({"include_recently_expired_days": 60}) == {live, y3, y40}
    assert ids({"include_recently_expired_days": "junk"}) == {live}          # invalid input falls back to strict
