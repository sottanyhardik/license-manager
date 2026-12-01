"""D-C (owner 2026-11-20): allotment allocation enforces the remaining %-condition pool value."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.allotment.models import AllotmentModel
from apps.core.models import CompanyModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel

User = get_user_model()


@pytest.fixture
def client(db):
    user = User.objects.create_user(username="dc-pool-tester", password="RoleP@ssw0rd123")
    user.groups.add(Group.objects.get_or_create(name="ALLOTMENT_MANAGER")[0])
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return c


def _setup(condition, override):
    company = CompanyModel.objects.create(iec="4077771111", name="DC Pool Co")
    allotment = AllotmentModel.objects.create(
        company=company, required_quantity=Decimal("1000.000"), unit_value_per_unit=Decimal("1.000"))
    lic = LicenseDetailsModel.objects.create(
        license_number="DC-POOL-LIC", license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=90), exporter=company)
    LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("1000.00"))
    item = LicenseImportItemsModel.objects.create(
        license=lic, serial_number=1, quantity=Decimal("1000.000"), available_quantity=Decimal("1000.000"),
        cif_fc=Decimal("1000.00"), condition_type=condition)
    lic.individual_item_cif_override = override
    lic.save(update_fields=["individual_item_cif_override"])
    return allotment, item


def _post(client, allotment, item, amount):
    return client.post(f"/api/allotment-actions/{allotment.id}/allocate-items/", {
        "allocations": [{"item_id": item.id, "qty": str(amount), "cif_fc": str(amount)}]}, format="json")


@pytest.mark.django_db
@pytest.mark.parametrize("override", [False, True, None])
def test_over_pool_rejected_with_message(client, override):
    allotment, item = _setup("10%", override)  # pool = 100
    resp = _post(client, allotment, item, "150")
    assert resp.status_code == 400, resp.data
    assert "Allocation exceeds the remaining %-condition pool value for 10%: requested 150, remaining 100.00." in str(resp.data)


@pytest.mark.django_db
@pytest.mark.parametrize("override", [False, True])
def test_within_pool_succeeds(client, override):
    allotment, item = _setup("10%", override)
    resp = _post(client, allotment, item, "100")
    assert resp.status_code == 201, resp.data


@pytest.mark.django_db
def test_non_pool_item_unchanged(client):
    allotment, item = _setup("", False)
    resp = _post(client, allotment, item, "150")
    assert resp.status_code == 201, resp.data
