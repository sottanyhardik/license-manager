"""license_numbers filter: an explicit licence list overrides every other filter."""
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.constants import GE
from apps.core.models import CompanyModel, HeadSIONNormsModel, HSCodeModel, PurchaseStatus, SionNormClassModel
from apps.license.models import LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel

URL = "/api/reports/item-pivot/"
NORMAL, ODD_A, ODD_B = "LN-NORMAL", "LN-ODD-A", "LN-ODD-B"


@pytest.fixture
def client(db):
    user = get_user_model().objects.create_user(username="ln-pivot", email="ln@example.com", password="RoleP@ssw0rd123")
    user.groups.add(Group.objects.get_or_create(name="REPORT_VIEWER")[0])
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return c


@pytest.fixture
def licences(db):
    company = CompanyModel.objects.create(iec=f"98{uuid.uuid4().int % 10**8:08d}", name="LN Exporter")
    ge, _ = PurchaseStatus.objects.get_or_create(code=GE, defaults={"label": "Global Exim"})
    other, _ = PurchaseStatus.objects.get_or_create(code="ZZ", defaults={"label": "Other"})
    norm = SionNormClassModel.objects.create(
        head_norm=HeadSIONNormsModel.objects.create(name=f"LN{uuid.uuid4().hex[:6]}"), norm_class="A3627", is_active=True)
    hs, _ = HSCodeModel.objects.get_or_create(hs_code="39021000")

    def make(number, status, expiry):
        lic = LicenseDetailsModel.objects.create(
            license_number=number, license_date=date.today() - timedelta(days=400),
            license_expiry_date=expiry, exporter=company, purchase_status=status)
        LicenseExportItemModel.objects.create(license=lic, norm_class=norm, cif_fc=Decimal("100000"))
        LicenseImportItemsModel.objects.create(
            license=lic, serial_number=1, hs_code=hs, description="PACKING MATERIAL :- PP",
            quantity=Decimal("1000"), available_quantity=Decimal("1000"), cif_fc=Decimal("500"))

    make(NORMAL, ge, date.today() + timedelta(days=30))
    make(ODD_A, other, date.today() - timedelta(days=200))  # wrong purchase status + long expired
    make(ODD_B, other, date.today() - timedelta(days=200))


def _numbers(payload):
    return {r["license_number"] for g in payload["groups"] for r in g["licenses"]}


@pytest.mark.django_db
def test_default_filters_exclude_expired_other_status_licences(client, licences):
    assert _numbers(client.get(URL).json()) >= {NORMAL} and not {ODD_A, ODD_B} & _numbers(client.get(URL).json())


@pytest.mark.django_db
def test_license_numbers_overrides_all_other_filters(client, licences):
    # comma list with spaces/blank; restrictive filters (status, balance, purchase status, expiry) are ignored
    payload = client.get(URL, {
        "license_numbers": f" {ODD_A} , {ODD_B},", "license_status": "active", "min_balance": 10**9,
        "purchase_status": GE, "expiry_date_from": "2999-01-01"}).json()
    assert _numbers(payload) == {ODD_A, ODD_B}
