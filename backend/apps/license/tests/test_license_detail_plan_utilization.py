"""
Smoke test for the licence-detail endpoint's additive `plan_utilization` key
(see `apps.license.views.license.LicenseDetailsViewSet.retrieve` and
`apps.license.services.plan_utilization.plan_utilization_rows`).
"""
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import CompanyModel, PortModel
from apps.license.models import (
    LicenseDetailsModel,
    LicenseExportItemModel,
    LicenseImportItemsModel,
    LicenseItemPlan,
)

User = get_user_model()


def _client_for_user(user):
    token = RefreshToken.for_user(user)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return client


@pytest.fixture
def viewer(db):
    user = User.objects.create_user(
        username="license-detail-viewer",
        email="license-detail-viewer@example.com",
        password="RoleP@ssw0rd123",
    )
    group, _ = Group.objects.get_or_create(name="LICENSE_VIEWER")
    user.groups.add(group)
    return user


@pytest.fixture
def license_with_split_serials(db):
    company = CompanyModel.objects.create(iec="5234567890", name="Detail Exporter")
    port = PortModel.objects.create(code="INDET1", name="Detail Port")
    license_obj = LicenseDetailsModel.objects.create(
        license_number="LIC-DETAIL-PU-001",
        license_date=date.today(),
        license_expiry_date=date.today(),
        exporter=company,
        port=port,
    )
    for serial in (23, 3, 13):
        LicenseImportItemsModel.objects.create(
            license=license_obj,
            serial_number=serial,
            description="Refined Cane Sugar",
            quantity=Decimal("10.000"),
            available_quantity=Decimal("10.000"),
        )
    LicenseImportItemsModel.objects.create(
        license=license_obj,
        serial_number=5,
        description="Raw Sugar",
        quantity=Decimal("4.000"),
        available_quantity=Decimal("4.000"),
    )
    return license_obj


@pytest.mark.django_db
def test_license_detail_adds_grouped_plan_utilization_without_changing_import_license(
    viewer, license_with_split_serials,
):
    client = _client_for_user(viewer)

    response = client.get(reverse("license:licenses-detail", args=[license_with_split_serials.pk]))

    assert response.status_code == status.HTTP_200_OK
    data = response.data

    # Existing raw, ungrouped shape is untouched — still one entry per S.No.
    assert len(data["import_license"]) == 4

    # New grouped view: Refined Cane Sugar's 3 S.No rows collapse into one.
    util_rows = data["plan_utilization"]
    assert len(util_rows) == 2
    sugar_row = next(r for r in util_rows if r["description"] == "Refined Cane Sugar")
    assert sugar_row["serials"] == [3, 13, 23]
    assert sugar_row["available_quantity"] == "30.000"
    assert sugar_row["has_plan"] is False


@pytest.mark.django_db
def test_operational_reconciliation_excludes_superseded_plan_rows(
    viewer, license_with_split_serials,
):
    """Historical replaced plans must not create a false CIF overdraw."""
    license_obj = license_with_split_serials
    source = license_obj.import_license.order_by("pk").first()
    LicenseExportItemModel.objects.create(license=license_obj, cif_fc=Decimal("100.00"))
    active = LicenseItemPlan.objects.create(
        license=license_obj,
        import_item=source,
        planned_quantity=Decimal("5.000"),
        unit_price=Decimal("1.00"),
        planned_cif_fc=Decimal("5.00"),
    )
    stale = LicenseItemPlan.objects.create(
        license=license_obj,
        import_item=source,
        planned_quantity=Decimal("100.000"),
        unit_price=Decimal("1.00"),
        planned_cif_fc=Decimal("100.00"),
    )
    stale.is_active = False
    stale.save(update_fields=("is_active",))

    response = _client_for_user(viewer).get(
        reverse("license:licenses-detail", args=[license_obj.pk]),
    )

    assert response.status_code == status.HTTP_200_OK
    reconciliation = response.data["operational_reconciliation"]
    assert reconciliation["new_planned_cif"] == "5.00"
    assert reconciliation["total_accounted_cif"] == "5.00"
    assert reconciliation["overdrawn_cif"] == "0"
    assert active.is_active is True


@pytest.mark.django_db
def test_operational_reconciliation_kpi_identities_and_overdrawn(
    viewer, license_with_split_serials,
):
    """KPI relationships hold; an over-plan surfaces as overdrawn, not hidden."""
    license_obj = license_with_split_serials
    source = license_obj.import_license.order_by("pk").first()
    LicenseExportItemModel.objects.create(license=license_obj, cif_fc=Decimal("100.00"))
    LicenseItemPlan.objects.create(
        license=license_obj, import_item=source, planned_quantity=Decimal("130.000"),
        unit_price=Decimal("1.00"), planned_cif_fc=Decimal("130.00"),
    )

    rec = _client_for_user(viewer).get(
        reverse("license:licenses-detail", args=[license_obj.pk]),
    ).data["operational_reconciliation"]

    d = {k: Decimal(rec[k]) for k in (
        "license_total_cif", "actual_boe_cif", "actual_allotment_cif", "total_actual_cif",
        "actual_balance_cif", "new_planned_cif", "total_accounted_cif",
        "final_balance_cif", "overdrawn_cif")}
    assert d["total_actual_cif"] == d["actual_boe_cif"] + d["actual_allotment_cif"]
    assert d["actual_balance_cif"] == d["license_total_cif"] - d["total_actual_cif"]
    assert d["total_accounted_cif"] == d["total_actual_cif"] + d["new_planned_cif"]
    assert d["final_balance_cif"] == d["license_total_cif"] - d["total_accounted_cif"]
    assert d["overdrawn_cif"] == max(d["total_accounted_cif"] - d["license_total_cif"], 0)
    assert d["overdrawn_cif"] > 0 and d["final_balance_cif"] == -d["overdrawn_cif"]


@pytest.mark.django_db
def test_group_reconciled_totals_equal_sum_of_plan_line_values(viewer, license_with_split_serials):
    """Group totals come from the backend and equal the per-line plan API values (no client sum)."""
    license_obj = license_with_split_serials
    source = license_obj.import_license.order_by("pk").first()
    for qty in ("5.000", "3.000"):
        LicenseItemPlan.objects.create(
            license=license_obj, import_item=source, planned_quantity=Decimal(qty),
            unit_price=Decimal("2.00"), planned_cif_fc=Decimal(qty) * 2,
        )
    client = _client_for_user(viewer)
    detail = client.get(reverse("license:licenses-detail", args=[license_obj.pk])).data
    group = next(r for r in detail["plan_utilization"] if source.pk in r["member_ids"])
    totals = group["reconciled_totals"]
    lines = client.get(f"/api/license-item-plans/?license={license_obj.pk}&page_size=200").json()
    lines = lines.get("results", lines)
    assert len(lines) == 2

    def total(key):
        return sum((Decimal(line[key]) for line in lines), Decimal("0"))

    assert Decimal(totals["original_quantity"]) == total("theoretical_quantity") == Decimal("8.000")
    assert Decimal(totals["original_cif_fc"]) == total("theoretical_cif")
    assert Decimal(totals["used_quantity"]) == total("effective_used_quantity")
    assert Decimal(totals["remaining_quantity"]) == total("remaining_quantity")
    assert Decimal(totals["remaining_cif_fc"]) == total("remaining_cif")
    assert totals["manual_required"] is False
    other = next(r for r in detail["plan_utilization"] if source.pk not in r["member_ids"])
    assert "reconciled_totals" not in other
