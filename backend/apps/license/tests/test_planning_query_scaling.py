"""Query-count scaling guards (N=1 vs N=20) for planning read endpoints."""
import time
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import CompanyModel, HeadSIONNormsModel, ItemNameModel, SionNormClassModel
from apps.license.models import (
    LicenseDetailsModel, LicenseExportItemModel, LicenseImportItemsModel, LicenseItemPlan,
    SionPlanningRule,
)

User = get_user_model()


@pytest.fixture
def client(db):
    user = User.objects.create_user(username="plan-scale", email="ps@example.com", password="RoleP@ssw0rd123")
    user.groups.add(Group.objects.get_or_create(name="LICENSE_MANAGER")[0])
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
    return c


def _measure(client, url, params=None):
    start = time.perf_counter()
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url, params or {})
    assert response.status_code == 200, response.content[:300]
    return len(ctx.captured_queries), (time.perf_counter() - start) * 1000


def _plan_license(n_lines):
    company = CompanyModel.objects.get_or_create(iec="7234567890", defaults={"name": "Scale Co"})[0]
    lic = LicenseDetailsModel.objects.create(
        license_number=f"SCALE-{n_lines}", license_date=date.today() - timedelta(days=30),
        license_expiry_date=date.today() + timedelta(days=30), exporter=company,
    )
    LicenseExportItemModel.objects.create(license=lic, cif_fc=Decimal("100000.00"))
    for i in range(1, n_lines + 1):
        name = ItemNameModel.objects.create(name=f"scale item {n_lines}-{i}")
        item = LicenseImportItemsModel.objects.create(
            license=lic, serial_number=i, description=f"d{i}",
            quantity=Decimal("100.000"), available_quantity=Decimal("100.000"),
            available_value=Decimal("100.00"),
        )
        item.items.add(name)
        LicenseItemPlan.objects.create(
            license=lic, import_item=item, item_name=name, planned_quantity=Decimal("10.000"),
            unit_price=Decimal("1.00"), planned_cif_fc=Decimal("10.00"),
        )
    return lic


@pytest.mark.django_db
def test_item_plan_list_query_count_is_bounded(client):
    lic1 = _plan_license(1)
    q1, ms1 = _measure(client, "/api/license-item-plans/", {"license": lic1.id})
    lic20 = _plan_license(20)
    q20, ms20 = _measure(client, "/api/license-item-plans/", {"license": lic20.id})
    print(f"ITEMPLAN_LIST N=1 {q1}q {ms1:.0f}ms | N=20 {q20}q {ms20:.0f}ms")
    assert q20 <= q1 + 3


@pytest.mark.django_db
def test_sion_rule_list_query_count_is_bounded(client):
    def make(n, tag):
        sion = SionNormClassModel.objects.create(head_norm=HeadSIONNormsModel.objects.create(name=f"H{tag}"), norm_class=f"Z{tag}", is_active=True)
        for i in range(n):
            name = ItemNameModel.objects.create(name=f"rule item {tag}-{i}")
            SionPlanningRule.objects.create(
                sion=sion, name=f"r{tag}{i}", expression={"op": "always"}, max_unit_price=Decimal("1"),
                unit="kg", import_item=name, strategy="STANDARD", is_active=True, priority=i + 1,
            )
        return sion
    s1 = make(1, "A")
    q1, ms1 = _measure(client, "/api/sion-planning-rules/", {"sion": s1.id})
    s20 = make(20, "B")
    q20, ms20 = _measure(client, "/api/sion-planning-rules/", {"sion": s20.id})
    print(f"RULE_LIST N=1 {q1}q {ms1:.0f}ms | N=20 {q20}q {ms20:.0f}ms")
    assert q20 <= q1 + 3



def _count(fn):
    start = time.perf_counter()
    with CaptureQueriesContext(connection) as ctx:
        fn()
    return len(ctx.captured_queries), (time.perf_counter() - start) * 1000


@pytest.mark.django_db
def test_plan_utilization_rows_query_count_is_bounded():
    from apps.license.services.plan_utilization import plan_utilization_rows
    lic1, lic20 = _plan_license(1), _plan_license(20)
    q1, ms1 = _count(lambda: plan_utilization_rows(LicenseDetailsModel.objects.get(pk=lic1.pk)))
    q20, ms20 = _count(lambda: plan_utilization_rows(LicenseDetailsModel.objects.get(pk=lic20.pk)))
    print(f"UTIL_ROWS N=1 {q1}q {ms1:.0f}ms | N=20 {q20}q {ms20:.0f}ms")
    assert q20 <= q1 + 3


@pytest.mark.django_db
def test_planning_norms_query_count_is_bounded(client):
    def licences(n, tag):
        head = HeadSIONNormsModel.objects.create(name=f"PN{tag}")
        sion = SionNormClassModel.objects.create(head_norm=head, norm_class=f"P{tag}", is_active=True)
        SionPlanningRule.objects.create(
            sion=sion, name=f"pn{tag}", expression={"op": "always"}, max_unit_price=Decimal("1"),
            unit="kg", strategy="STANDARD", is_active=True,
        )
        company = CompanyModel.objects.get_or_create(iec="7234567890", defaults={"name": "Scale Co"})[0]
        ids = []
        for i in range(n):
            lic = LicenseDetailsModel.objects.create(
                license_number=f"PN-{tag}-{i}", license_date=date.today() - timedelta(days=30),
                license_expiry_date=date.today() + timedelta(days=30), exporter=company,
            )
            LicenseExportItemModel.objects.create(license=lic, norm_class=sion, cif_fc=Decimal("1000.00"))
            LicenseImportItemsModel.objects.create(
                license=lic, serial_number=1, description="x", quantity=Decimal("10"),
                available_quantity=Decimal("10"), available_value=Decimal("10"),
            )
            ids.append(lic.id)
        return ",".join(map(str, ids))
    a, b = licences(1, "a"), licences(20, "b")
    first = client.get("/api/license-item-plans/planning-norms/", {"license_ids": a})
    # Regression: this used to 500 (ModuleNotFoundError: planner_factory).
    assert first.status_code == 200 and len(first.json()["sions"] if "sions" in first.json() else first.json()) >= 1
    q1, ms1 = _measure(client, "/api/license-item-plans/planning-norms/", {"license_ids": a})
    q20, ms20 = _measure(client, "/api/license-item-plans/planning-norms/", {"license_ids": b})
    print(f"PLANNING_NORMS N=1 {q1}q {ms1:.0f}ms | N=20 {q20}q {ms20:.0f}ms")
    # Balance, availability, usage and plan maps are computed once for all licences.
    assert q20 <= q1 + 3


@pytest.mark.django_db
def test_batched_plan_utilization_matches_per_licence_rows():
    """Batching across licences must not change a single value."""
    from apps.allotment.models import AllotmentItems, AllotmentModel
    from apps.license.services.plan_utilization import (
        plan_utilization_rows, plan_utilization_rows_for_licenses,
    )
    lics = [_plan_license(n) for n in (2, 3, 4)]
    # Consume part of one licence so balances/usage differ between licences.
    item = lics[1].import_license.first()
    AllotmentItems.objects.create(
        allotment=AllotmentModel.objects.create(company=lics[1].exporter), item=item,
        qty=Decimal("40"), cif_fc=Decimal("40"), cif_inr=Decimal("40"),
    )
    fresh = list(
        LicenseDetailsModel.objects.filter(pk__in=[lic.pk for lic in lics])
        .prefetch_related("import_license__items", "import_license__hs_code").order_by("pk")
    )
    batched = plan_utilization_rows_for_licenses(fresh)
    for lic in fresh:
        expected = plan_utilization_rows(LicenseDetailsModel.objects.get(pk=lic.pk))
        assert batched[lic.pk] == expected
        assert any(r["allocated_qty"] for r in expected) or lic.pk != lics[1].pk
